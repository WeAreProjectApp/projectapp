"""Private, versioned functional requirements for a business proposal."""

import re
from hashlib import sha256

from django.db import transaction
from django.db.models import Q

from accounts.services import requirement_categories as cat
from content.services import discovery_categories as overlay
from rest_framework.exceptions import APIException, ValidationError

from content.models import BusinessProposal
from content.services.proposal_audit import log_proposal_change
from content.services import proposal_requirements_grammar as grammar
from content.services import proposal_requirements_guide as guide

JSON_KEY = 'requirementsDiscovery'
SCHEMA_VERSION = grammar.SCHEMA_VERSION
REVISION = re.compile(r'^[0-9a-f]{64}$')

class RequirementsDiscoveryConflict(APIException):
    status_code = 409
    default_detail = {
        'detail': 'El levantamiento cambió. Consulta la versión actual y revisa tus cambios.',
        'code': 'stale_requirements_discovery',
    }


def panel_availability(proposal):
    status = BusinessProposal.Status
    if proposal.status in (status.NEGOTIATING, status.ACCEPTED, status.FINISHED):
        return True, 'active_negotiation_or_later'
    if proposal.status in (status.REJECTED, status.EXPIRED) and proposal.change_logs.filter(
        field_name='status',
    ).filter(Q(old_value=status.NEGOTIATING) | Q(new_value=status.NEGOTIATING)).exists():
        return True, 'previous_negotiation'
    return False, 'negotiation_required_for_panel'


def available(proposal):
    return panel_availability(proposal)[0]


def requirement_revisions(markdown):
    return {
        key: sha256('\n'.join(lines).encode()).hexdigest()
        for key, lines in grammar.requirement_blocks(markdown)
    }


class RequirementsMarkupError(ValidationError):
    """Keep numeric line locations alongside the Panel's Markdown error field."""

    def __init__(self, report):
        self.report = report
        messages = [
            f"{item['requirement_id']}: {item['message']}" if item['requirement_id'] else item['message']
            for item in report['diagnostics']
        ]
        super().__init__({'markdown': messages})


def validate_markdown(markdown, proposal=None):
    if not isinstance(markdown, str) or not markdown.strip():
        raise ValidationError({'markdown': 'Ingresa el Markdown del levantamiento.'})
    if '\x00' in markdown:
        raise ValidationError({'markdown': 'El Markdown contiene un carácter nulo.'})
    try:
        markdown.encode('utf-8')
    except UnicodeEncodeError as exc:
        raise ValidationError({'markdown': 'El Markdown debe poder guardarse en UTF-8.'}) from exc
    config = guide.current_grammar()
    report = grammar.diagnose(markdown, grammar.category_grammar(config))
    if proposal is not None:
        overlay.extract(markdown, config, cat.catalog_for(cat.owner(proposal)), report, proposal)
    return report


def validate_block(value):
    if not isinstance(value, dict) or value.keys() - {
        'schema_version', 'markdown', 'revision', 'categories_etag', 'test_data_etag',
    }:
        raise ValidationError('Usa un objeto con schema_version, markdown y una revision opcional.')
    if type(value.get('schema_version')) is not int or value['schema_version'] not in (1, 2):
        raise ValidationError({'schema_version': 'Usa la versión 1 o 2.'})
    report = validate_markdown(value.get('markdown'))
    if not report['valid']:
        raise RequirementsMarkupError(report)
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


def payload(proposal, *, include_categories=True):
    from accounts.services.requirement_query import rows_for, tree
    catalog = cat.catalog_for(cat.owner(proposal))
    items, rows = rows_for(catalog, None, proposal=proposal)
    current = document(proposal)
    if current and include_categories:
        current['markdown'] = overlay.project_text(current['markdown'], rows, items)
    panel_enabled, reason = panel_availability(proposal)
    return {
        'proposal_id': proposal.pk,
        'available_in_panel': panel_enabled,
        'panel_availability_reason': reason,
        'document': current, 'requirements': rows,
        'categories_etag': cat.etag(catalog), 'category_tree': tree(items, rows),
        'text_locked': overlay.locked(proposal),
        'related_documents': {
            'commercial': {'proposal_id': proposal.pk, 'source': 'sections'},
            'technical': {'proposal_id': proposal.pk, 'source': 'sections.technicalDocument'},
        },
    }


@transaction.atomic
def save(proposal, value, *, creating_proposal=False, actor=None):
    """Persist a validated block while the proposal is locked or being created."""
    previous = document(proposal)
    expected = None if creating_proposal else value.get('revision')
    if expected != (previous['revision'] if previous else None):
        raise RequirementsDiscoveryConflict()
    catalog = cat.catalog_for(cat.owner(proposal, lock=True), lock=True)
    report = validate_markdown(value['markdown'])
    text, assignments = overlay.extract(value['markdown'], guide.current_grammar(), catalog, report, proposal)
    if not report['valid']:
        raise RequirementsMarkupError(report)
    changed = previous is None or text != previous['markdown']
    if (changed or assignments) and overlay.locked(proposal):
        raise ValidationError({'markdown': 'Documento firmado o anexo. Usa la asignación independiente.'})
    removed = set(requirement_revisions(previous['markdown'])) - set(requirement_revisions(text)) if previous else set()
    obsolete = removed.intersection(cat.tags(cat.axes(catalog), proposal=proposal))
    if assignments or obsolete:
        cat.check(catalog, value.get('categories_etag'))
    if removed:
        from accounts.services.requirement_test_data import forget_requirements
        forget_requirements(proposal, removed, value.get('test_data_etag'))
    counts = {}
    if obsolete:
        counts = cat.change_tags(catalog, actor, [
            {'req_id': key, 'mode': 'replace', 'categories': []} for key in sorted(obsolete)
        ], proposal=proposal, source='markdown')
    if changed:
        proposal.requirements_discovery = {'schema_version': value['schema_version'], 'markdown': text}
        proposal.save(update_fields=['requirements_discovery'])
        log_proposal_change(
            proposal, 'updated', actor_type='seller', field_name='requirements_discovery',
            old_value=previous['revision'] if previous else '', new_value=document(proposal)['revision'],
            description='Se guardó el levantamiento de requerimientos.',
        )
    if assignments:
        edits = cat.change_tags(catalog, actor, assignments, proposal=proposal, source='markdown')
        # The removed REQs and those still in the document are disjoint.
        counts = {key: counts.get(key, 0) + value for key, value in edits.items()}
    return {'category_changes': counts, 'aliases': report['aliases']}


def template_metadata():
    return {
        'schema_version': SCHEMA_VERSION,
        'description': (
            'Bloque opcional de Markdown funcional. Usa REQ-001 por requerimiento, '
            'descripción, roles o flujos, y resultado esperado. Consulta '
            'get_requirements_discovery_guide para la gramática vigente. Para reemplazar '
            'el documento existente, conserva la revision de la exportación vigente.'
        ),
    }
