"""Private, versioned functional requirements for a business proposal."""

import re
from hashlib import sha256

from django.db.models import Q
from rest_framework.exceptions import APIException, ValidationError

from content.models import BusinessProposal
from content.services.proposal_audit import log_proposal_change

JSON_KEY = 'requirementsDiscovery'
SCHEMA_VERSION = 1
REVISION = re.compile(r'^[0-9a-f]{64}$')
_HEADING = re.compile(r'^ {0,3}#{2,6}[ \t]+(REQ-\d{3,})\s*[—–:-]\s*(\S.*)$', re.IGNORECASE)
_REQ_PREFIX = re.compile(r'^ {0,3}#{1,6}[ \t]+REQ-', re.IGNORECASE)
_FENCE = re.compile(r'^ {0,3}(\x60{3,}|~{3,})')
_MARKER = re.compile(
    r'^(Descripción|Resultado esperado|Rol|Qué puede hacer|Qué puede ver|'
    r'Evento desencadenante|Workflow|Flujo de trabajo|Description|Expected result|Role|'
    r'What they can do|What they can see|Trigger)(?=$|[\s:*_.])',
    re.IGNORECASE,
)
_STEP = re.compile(r'^\s*\d+[.)]\s+\S')


class RequirementsDiscoveryConflict(APIException):
    status_code = 409
    default_detail = {
        'detail': 'El levantamiento cambió. Consulta la versión actual y revisa tus cambios.',
        'code': 'stale_requirements_discovery',
    }


def available(proposal):
    status = BusinessProposal.Status
    if proposal.status in (status.NEGOTIATING, status.ACCEPTED, status.FINISHED):
        return True
    if proposal.status not in (status.REJECTED, status.EXPIRED):
        return False
    return proposal.change_logs.filter(field_name='status').filter(
        Q(old_value=status.NEGOTIATING) | Q(new_value=status.NEGOTIATING),
    ).exists()


def _requirements(markdown):
    requirements, current, fence = [], None, None
    for line in markdown.splitlines():
        if marker := _FENCE.match(line):
            delim = marker[1]
            if fence is None:
                fence = delim
            elif delim[0] == fence[0] and len(delim) >= len(fence) and not line[marker.end():].strip():
                fence = None
            continue
        if fence is not None:
            continue
        if heading := _HEADING.match(line):
            current = (heading[1].upper(), [line])
            requirements.append(current)
        elif _REQ_PREFIX.match(line):
            raise ValidationError('Usa un encabezado con identificador y título, por ejemplo «REQ-001 — Nombre».')
        elif current is not None:
            current[1].append(line)
    return requirements


def requirement_revisions(markdown):
    return {key: sha256('\n'.join(lines).encode()).hexdigest() for key, lines in _requirements(markdown)}


_MARKER_ALIASES = {
    'description': 'descripción',
    'expected result': 'resultado esperado',
    'role': 'rol',
    'what they can do': 'qué puede hacer',
    'what they can see': 'qué puede ver',
    'trigger': 'evento desencadenante',
}


def _fields(lines):
    fields, current = [], None
    for line in lines:
        normalized = re.sub(r'^(?:#{1,6}|[-+*])\s+', '', line.strip()).lstrip('*_')
        if marker := _MARKER.match(normalized):
            name = marker[1].casefold()
            current = (_MARKER_ALIASES.get(name, name), [normalized[marker.end():].strip(' \t:*_.')])
            fields.append(current)
        elif current is not None:
            current[1].append(line)
    return fields


def _has_value(fields, name):
    return any(key == name and any(line.strip() for line in body) for key, body in fields)


def _validate_markdown(markdown):
    requirements = _requirements(markdown)
    if not requirements:
        raise ValidationError('Incluye al menos un requerimiento con identificador y título.')
    seen, errors = set(), []
    for identifier, lines in requirements:
        if identifier in seen:
            errors.append(f'{identifier}: el identificador está repetido.')
            continue
        seen.add(identifier)
        fields = _fields(lines)
        for name in ('descripción', 'resultado esperado'):
            if not _has_value(fields, name):
                errors.append(f'{identifier}: completa {name}.')
        roles = [index for index, (name, _) in enumerate(fields) if name == 'rol']
        workflows = [body for name, body in fields if name in ('workflow', 'flujo de trabajo')]
        if not (roles or workflows):
            errors.append(f'{identifier}: describe un rol o un flujo de trabajo.')
        for start, end in zip(roles, [*roles[1:], len(fields)]):
            role_fields = fields[start:end]
            if not all(_has_value(role_fields, name) for name in ('rol', 'qué puede hacer', 'qué puede ver')):
                errors.append(f'{identifier}: cada rol requiere nombre, acciones y visibilidad.')
        if workflows and (
            not _has_value(fields, 'evento desencadenante')
            or any(not any(_STEP.match(line) for line in body) for body in workflows)
        ):
            errors.append(f'{identifier}: el flujo requiere un evento desencadenante y pasos numerados.')
    if errors:
        raise ValidationError(errors)


def validate_block(value):
    if not isinstance(value, dict) or value.keys() - {'schema_version', 'markdown', 'revision'}:
        raise ValidationError('Usa un objeto con schema_version, markdown y una revision opcional.')
    if type(value.get('schema_version')) is not int or value['schema_version'] != SCHEMA_VERSION:
        raise ValidationError({'schema_version': f'Usa la versión {SCHEMA_VERSION}.'})
    markdown = value.get('markdown')
    if not isinstance(markdown, str) or not markdown.strip():
        raise ValidationError({'markdown': 'Ingresa el Markdown del levantamiento.'})
    if '\x00' in markdown:
        raise ValidationError({'markdown': 'El Markdown contiene un carácter nulo.'})
    try:
        markdown.encode('utf-8')
        _validate_markdown(markdown)
    except UnicodeEncodeError:
        raise ValidationError({'markdown': 'El Markdown debe poder guardarse en UTF-8.'})
    except ValidationError as exc:
        raise ValidationError({'markdown': exc.detail})
    revision = value.get('revision')
    if revision is not None and (not isinstance(revision, str) or not REVISION.fullmatch(revision)):
        raise ValidationError({'revision': 'Usa la revisión devuelta al consultar el levantamiento.'})
    return dict(value)


def document(proposal):
    content = proposal.requirements_discovery
    if not content:
        return None
    source = f"{content['schema_version']}\0{content['markdown']}".encode()
    return {**content, 'revision': sha256(source).hexdigest()}


def payload(proposal):
    return {
        'proposal_id': proposal.pk,
        'available_in_panel': available(proposal),
        'document': document(proposal),
        'related_documents': {
            'commercial': {'proposal_id': proposal.pk, 'source': 'sections'},
            'technical': {'proposal_id': proposal.pk, 'source': 'sections.technicalDocument'},
        },
    }


def save(proposal, value, *, creating_proposal=False):
    """Persist a validated block while the proposal is locked or being created."""
    previous = document(proposal)
    expected = None if creating_proposal else value.get('revision')
    if expected != (previous['revision'] if previous else None):
        raise RequirementsDiscoveryConflict()
    data = {'schema_version': value['schema_version'], 'markdown': value['markdown']}
    if data == proposal.requirements_discovery:
        return
    proposal.requirements_discovery = data
    proposal.save(update_fields=['requirements_discovery'])
    log_proposal_change(
        proposal, 'updated', actor_type='seller', field_name='requirements_discovery',
        old_value=previous['revision'] if previous else '', new_value=document(proposal)['revision'],
        description='Se guardó el levantamiento de requerimientos.',
    )


def template_metadata():
    return {
        'schema_version': SCHEMA_VERSION,
        'description': (
            'Bloque opcional de Markdown funcional. Usa REQ-001 por requerimiento, '
            'descripción, roles o flujos, y resultado esperado. Para reemplazar el '
            'documento existente, conserva la revision de la exportación vigente.'
        ),
    }
