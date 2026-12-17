"""Published Markdown grammar and diagnostics for functional requirements."""

import re
from copy import deepcopy
from dataclasses import dataclass

SCHEMA_VERSION = 1
LABELS = {
    'description': ['Descripción', 'Description'],
    'expected_result': ['Resultado esperado', 'Expected result'],
    'role': ['Rol', 'Role'],
    'actions': ['Qué puede hacer', 'What they can do'],
    'visibility': ['Qué puede ver', 'What they can see'],
    'trigger': ['Evento desencadenante', 'Trigger'],
    'workflow': ['Flujo de trabajo', 'Workflow'],
}
FORMATS = ('inline', 'list', 'table')
SEPARATORS = '—–:-'
HEADING_LEVELS = tuple(range(2, 7))
DEFAULT_GRAMMAR = {
    'heading_levels': list(HEADING_LEVELS),
    'title_separators': list(SEPARATORS),
    'field_formats': list(FORMATS),
    'labels': LABELS,
    'minimum_workflow_steps': 1,
}
GRAMMAR_KEY = 'x-markdown-grammar'
_HEADING = re.compile(r'^ {0,3}(#{2,6})[ \t]+(REQ-\d{3,})\s*([—–:-])\s*(\S.*)$', re.IGNORECASE)
_REQ_PREFIX = re.compile(r'^ {0,3}#{1,6}[ \t]+REQ-', re.IGNORECASE)
_FENCE = re.compile(r'^ {0,3}(\x60{3,}|~{3,})')
_STEP = re.compile(r'^\s*\d+[.)]\s+\S')
_LIST_MARKER = re.compile(r'^[-+*]\s+')
_SECTION_MARKER = re.compile(r'^#{1,6}\s+')
_BREAK = re.compile(r'<br\s*/?>', re.IGNORECASE)


def schema_for(grammar):
    """Describe the parsed document and its configurable Markdown syntax."""
    text = {'type': 'string', 'minLength': 1}
    role = {
        'type': 'object',
        'required': ['name', 'actions', 'visibility'],
        'additionalProperties': False,
        'properties': {'name': text, 'actions': text, 'visibility': text},
    }
    workflow = {
        'type': 'object',
        'required': ['trigger', 'steps'],
        'additionalProperties': False,
        'properties': {
            'trigger': text,
            'steps': {'type': 'array', 'minItems': grammar['minimum_workflow_steps'], 'items': text},
        },
    }
    requirement = {
        'type': 'object',
        'required': ['id', 'title', 'description', 'expected_result'],
        'anyOf': [{'required': ['roles']}, {'required': ['workflows']}],
        'additionalProperties': False,
        'properties': {
            'id': {'type': 'string', 'pattern': r'^REQ-\d{3,}$'},
            'title': text, 'description': text, 'expected_result': text,
            'roles': {'type': 'array', 'minItems': 1, 'items': role},
            'workflows': {'type': 'array', 'minItems': 1, 'items': workflow},
        },
    }
    version = {'const': SCHEMA_VERSION}
    if 'categories' in grammar['labels']:
        version = {'type': 'integer', 'enum': [1, 2]}
        requirement['properties']['categories'] = {
            'type': 'array', 'uniqueItems': True, 'items': {
                'type': 'object', 'additionalProperties': False, 'required': ['category', 'subcategory'],
                'properties': {'category': text, 'subcategory': text},
            },
        }
    return deepcopy({
        '$schema': 'https://json-schema.org/draft/2020-12/schema',
        'type': 'object',
        'required': ['schema_version', 'requirements'],
        'additionalProperties': False,
        'properties': {
            'schema_version': version,
            'requirements': {'type': 'array', 'minItems': 1, 'items': requirement},
        },
        GRAMMAR_KEY: grammar,
    })


def grammar_from_schema(schema, current_schema):
    """Validate the configurable syntax and regenerate its derived JSON Schema."""
    if not isinstance(schema, dict) or set(schema) != set(current_schema):
        raise ValueError('Usa el esquema devuelto por la guía y edita x-markdown-grammar.')
    grammar = schema[GRAMMAR_KEY]
    if not isinstance(grammar, dict) or set(grammar) != set(DEFAULT_GRAMMAR):
        raise ValueError('Conserva los campos de x-markdown-grammar.')
    for key, options in (
        ('heading_levels', HEADING_LEVELS),
        ('title_separators', tuple(SEPARATORS)),
        ('field_formats', FORMATS),
    ):
        values = grammar[key]
        if not isinstance(values, list) or not values or any(
            type(value) is not type(options[0]) or value not in options for value in values
        ) or len(set(values)) != len(values):
            raise ValueError(f'Usa opciones únicas y admitidas en {key}.')
    minimum = grammar['minimum_workflow_steps']
    if type(minimum) is not int or not 1 <= minimum <= 100:
        raise ValueError('minimum_workflow_steps debe ser un entero de 1 a 100.')
    fields = grammar['labels']
    if not isinstance(fields, dict) or set(fields) not in (set(LABELS), set(LABELS) | {'categories'}):
        raise ValueError('Conserva un conjunto de etiquetas para cada campo obligatorio.')
    seen = set()
    for labels in fields.values():
        if not isinstance(labels, list) or not 1 <= len(labels) <= 20:
            raise ValueError('Cada campo admite entre 1 y 20 etiquetas.')
        for label in labels:
            if (
                not isinstance(label, str) or not 1 <= len(label) <= 80
                or not re.fullmatch(r'[\w][\w /()-]*', label)
                or label != label.strip() or label.casefold() in seen
            ):
                raise ValueError('Usa etiquetas de texto únicas, sin Markdown ni espacios externos.')
            seen.add(label.casefold())
    derived = {key: value for key, value in schema.items() if key != GRAMMAR_KEY}
    if not any(
        derived == {key: value for key, value in candidate.items() if key != GRAMMAR_KEY}
        for candidate in (current_schema, schema_for(grammar))
    ):
        raise ValueError('Edita x-markdown-grammar; los campos derivados del esquema se generan al guardar.')
    return deepcopy(grammar)


@dataclass
class Requirement:
    line: int
    heading: str
    identifier: str
    rows: list
    level: int = 0
    separator: str = ''
    module: str = ''


def _scan(markdown):
    requirements, current, fence, module = [], None, None, ''
    for number, line in enumerate(markdown.splitlines(), 1):
        if marker := _FENCE.match(line):
            delim = marker[1]
            if fence is None:
                fence = delim
            elif delim[0] == fence[0] and len(delim) >= len(fence) and not line[marker.end():].strip():
                fence = None
            continue
        if fence is not None:
            continue
        if group := re.match(r'^#{1,6}\s+m[oó]dul(?:o|e)\s+\d+\s*[·:—–-]\s*(.+)', line, re.I):
            module = group[1].strip()
        if heading := _HEADING.match(line):
            current = Requirement(number, line, heading[2].upper(), [], len(heading[1]), heading[3], module)
            requirements.append(current)
        elif _REQ_PREFIX.match(line):
            identifier = re.search(r'REQ-\d+', line, re.IGNORECASE)
            current = Requirement(number, line, identifier[0].upper() if identifier else '', [])
            requirements.append(current)
        elif current is not None:
            current.rows.append((number, line))
    return requirements


def requirement_blocks(markdown):
    """Read historical blocks independently of the active guide configuration."""
    return (
        (item.identifier, [item.heading, *(text for _, text in item.rows)])
        for item in _scan(markdown) if item.level
    )


def _marker_for(grammar):
    labels = {label.casefold(): field for field, names in grammar['labels'].items() for label in names}
    pattern = '|'.join(re.escape(label) for label in sorted(labels, key=len, reverse=True))
    return re.compile(rf'^({pattern})(?=$|[\s:*_.])', re.IGNORECASE), labels


def _field_line(line):
    text = _SECTION_MARKER.sub('', line.strip())
    if text.startswith('|') and text.endswith('|'):
        cells = [part.strip() for part in text[1:-1].split('|', 1)]
        if len(cells) == 2:
            return 'table', ': '.join(cells).lstrip('*_')
    if _LIST_MARKER.match(text):
        return 'list', _LIST_MARKER.sub('', text).lstrip('*_')
    return 'inline', text.lstrip('*_')


def _fields(rows, grammar, marker, aliases):
    fields, body = [], None
    for number, row in rows:
        style, line = _field_line(row)
        match = marker.match(line) if style in grammar['field_formats'] else None
        name = aliases.get(match[1].casefold()) if match else None
        if name:
            body = _BREAK.split(line[match.end():].strip(' \t:*_.'))
            fields.append((name, number, row, body))
        elif body is not None:
            body.append(row)
    return fields


def _has_value(fields, field):
    return any(name == field and any(line.strip() for line in body) for name, _, _, body in fields)


def _diagnostic(item, rule, message, example, *, location=None):
    line, text = location or (item.line, item.heading)
    return {
        'requirement_id': item.identifier or None, 'line': line, 'found': text[:500],
        'rule': rule, 'message': message, 'example': example,
    }


def _examples(grammar, lang):
    labels = grammar['labels']
    translated = lang == 'en'
    separator = grammar['title_separators'][0]
    level = 3 if 3 in grammar['heading_levels'] else grammar['heading_levels'][0]
    style = grammar['field_formats'][0]

    def label(key):
        choices = labels[key]
        preferred = LABELS[key][-1] if translated else LABELS[key][0]
        return preferred if preferred in choices else choices[0]

    def field(key, value):
        token = label(key)
        if style == 'table':
            return f'| {token} | {value} |'
        if style == 'list':
            return f'- **{token}:** {value}'
        return f'**{token}:** {value}'

    heading = f'{"#" * level} REQ-001 {separator} ' + ('Review requests' if translated else 'Consultar solicitudes')
    description = field('description', 'Staff reviews open requests.' if translated else 'El equipo consulta solicitudes abiertas.')
    result = field('expected_result', 'Only assigned requests are shown.' if translated else 'Se muestran las solicitudes asignadas.')
    role = [
        field('role', 'Agent' if translated else 'Agente'),
        field('actions', 'Open the list.' if translated else 'Abrir el listado.'),
        field('visibility', 'Assigned requests.' if translated else 'Solicitudes asignadas.'),
    ]
    trigger = field('trigger', 'The request closes.' if translated else 'La solicitud pasa a cerrada.')
    steps = [
        f'{i}. ' + (f'Record control {i}.' if translated else f'Registrar el control {i}.')
        for i in range(1, grammar['minimum_workflow_steps'] + 1)
    ]
    if style == 'table':
        workflow = [field('workflow', '<br>'.join(steps))]
        table = ['| Field | Value |', '| --- | --- |'] if translated else ['| Campo | Valor |', '| --- | --- |']
    else:
        workflow = [field('workflow', ''), *steps]
        table = []
    workflow_heading = heading.replace('REQ-001', 'REQ-002').rsplit(f' {separator} ', 1)[0]
    workflow_heading += f' {separator} ' + ('Record closure' if translated else 'Registrar cierre')
    return {
        'heading': heading, 'description': description, 'expected_result': result,
        'role': '\n'.join(role), 'workflow': '\n'.join([trigger, *workflow]),
        'template': '\n\n'.join([
            heading + '\n\n' + '\n'.join([*table, description, *role, result]),
            workflow_heading + '\n\n' + '\n'.join([*table, description, trigger, *workflow, result]),
        ]) + '\n',
    }


def grammar_rules(lang='es'):
    common = {
        'heading_pattern': _HEADING.pattern,
        'case_insensitive': True,
        'categories': {
            'path': 'category › subcategory', 'alternate_separator': '>', 'clear': '—',
            'inline': [';', ';;'], 'list': 'bullet', 'table': '<br>', 'accent_insensitive': True,
        },
        'code_fences_ignored': True,
        'workflow_step_pattern': _STEP.pattern,
    }
    if lang == 'en':
        return {
            **common,
            'heading_id': 'REQ-NNN with at least three digits. References in the body are allowed.',
            'field_formats': {
                'inline': '**Label:** value or a block on the following lines.',
                'list': '- **Label:** value. The -, + and * markers are accepted.',
                'table': '| Label | Value |. Use <br> to separate steps in a cell.',
            },
            'order': (
                'Description, expected result and trigger may appear in any order. '
                'Actions and visibility follow the role name and precede the next role. '
                'Numbered steps follow the workflow label and end at the next field.'
            ),
        }
    return {
        **common,
        'heading_id': 'REQ-NNN, con tres o más dígitos. Las referencias dentro del cuerpo se permiten.',
        'field_formats': {
            'inline': '**Etiqueta:** valor o bloque en las líneas siguientes.',
            'list': '- **Etiqueta:** valor. Admite los marcadores -, + y *.',
            'table': '| Etiqueta | Valor |. Usa <br> para separar pasos en una celda.',
        },
        'order': (
            'Descripción, resultado y desencadenante pueden aparecer en cualquier orden. '
            'Las acciones y la visibilidad de cada rol van después de su nombre y antes del siguiente rol. '
            'Los pasos numerados van después de la etiqueta de flujo, hasta el siguiente campo.'
        ),
    }


def markup_template(grammar, lang):
    return _examples(grammar, lang)['template']


def template_examples(markdown, grammar):
    marker, aliases = _marker_for(grammar)
    return {
        name for item in _scan(markdown)
        for name, _, _, _ in _fields(item.rows, grammar, marker, aliases)
        if name in ('role', 'workflow')
    }


def diagnose(markdown, grammar, *, lang='es'):
    """Return field-level issues while reading each requirement only once."""
    examples = _examples(grammar, lang)
    marker, aliases = _marker_for(grammar)
    report = {'valid': True, 'valid_count': 0, 'invalid_count': 0, 'requirements': [], 'diagnostics': []}
    requirements, seen = _scan(markdown), set()
    if not requirements:
        issue = Requirement(1, markdown.splitlines()[0] if markdown.splitlines() else '', '', [])
        report['diagnostics'].append(_diagnostic(
            issue, 'requirement_missing', 'Incluye al menos un requerimiento con identificador y título.', examples['heading'],
        ))
    for item in requirements:
        issues = _requirement_diagnostics(item, seen, grammar, marker, aliases, examples)
        report['diagnostics'].extend(issues)
        report['requirements'].append({
            'id': item.identifier or None, 'line': item.line, 'found': item.heading[:500], 'valid': not issues,
        })
        report['invalid_count' if issues else 'valid_count'] += 1
        if item.level:
            seen.add(item.identifier)
    report['valid'] = not report['diagnostics']
    return report


def _requirement_diagnostics(item, seen, grammar, marker, aliases, examples):
    if item.level not in grammar['heading_levels'] or item.separator not in grammar['title_separators']:
        return [_diagnostic(item, 'heading', 'Usa un encabezado con identificador y título.', examples['heading'])]
    if item.identifier in seen:
        return [_diagnostic(item, 'duplicate_id', 'El identificador está repetido.', examples['heading'].replace('REQ-001', 'REQ-003'))]

    fields = _fields(item.rows, grammar, marker, aliases)
    issues = []
    for name, label in (('description', 'descripción'), ('expected_result', 'resultado esperado')):
        if not _has_value(fields, name):
            issues.append(_diagnostic(item, name, f'Completa {label}.', examples[name]))
    roles = [i for i, field in enumerate(fields) if field[0] == 'role']
    workflows = [field for field in fields if field[0] == 'workflow']
    if not (roles or workflows):
        issues.append(_diagnostic(item, 'role_or_workflow', 'Describe un rol o un flujo de trabajo.', examples['role']))
    for start, end in zip(roles, [*roles[1:], len(fields)]):
        if not all(_has_value(fields[start:end], key) for key in ('role', 'actions', 'visibility')):
            issues.append(_diagnostic(
                item, 'role_fields', 'Cada rol requiere nombre, acciones y visibilidad.', examples['role'],
                location=fields[start][1:3],
            ))
    has_trigger = _has_value(fields, 'trigger')
    for _, number, line, body in workflows:
        enough_steps = sum(bool(_STEP.match(row)) for row in body) >= grammar['minimum_workflow_steps']
        if not enough_steps or not has_trigger:
            issues.append(_diagnostic(
                item, 'workflow_fields', 'El flujo requiere un evento desencadenante y pasos numerados.',
                examples['workflow'], location=(number, line),
            ))
    return issues


CATEGORY_LABELS = ['Categorías', 'Categories']


def category_grammar(grammar):
    result = deepcopy(grammar)
    result['labels'].setdefault('categories', CATEGORY_LABELS)
    return result


def interpreted(markdown, grammar):
    """Return REQs and exact category spans. Markers in code fences are ignored."""
    grammar = category_grammar(grammar)
    grammar['labels']['module'] = ['Módulo', 'Module', 'Modulo']
    marker, aliases = _marker_for(grammar)
    result = []
    for item in _scan(markdown):
        if not item.level:
            continue
        row = {'id': item.identifier, 'line': item.line, 'title': _HEADING.match(item.heading)[4],
               'description': '', 'expected_result': '', 'roles': [], 'role_labels': [],
               'module_labels': [item.module] if item.module else [], 'annotations': []}
        fields = _fields(item.rows, grammar, marker, aliases)
        lines = dict(item.rows)
        for field, number, raw, body in fields:
            if field == 'categories':
                value = body[0].strip()
                style, _ = _field_line(raw)
                values = _BREAK.split('<br>'.join(body[:len(_BREAK.split(raw))])) if style == 'table' else re.split(r';{1,2}', value)
                row['annotations'].append((number, raw, values if value else []))
                if not value:
                    n = number + 1
                    while n in lines and _LIST_MARKER.match(lines[n].strip()):
                        bullet = _LIST_MARKER.sub('', lines[n].strip())
                        if marker.match(bullet.lstrip('*_')):
                            break
                        row['annotations'].append((n, lines[n], [bullet]))
                        n += 1
                continue
            # A v1 label may introduce a block. Names use the first actual
            # value; actions and visibility include all their continuation rows.
            parts = [_LIST_MARKER.sub('', line.strip()) for line in body
                     if line.strip() and not _SECTION_MARKER.match(line.strip())]
            value = parts[0] if parts else ''
            if field == 'module' and not _SECTION_MARKER.match(raw):
                row['module_labels'] = [value]
            if field == 'role':
                row['role_labels'].append(value)
                row['roles'].append({'name': value, 'actions': '', 'visibility': ''})
            if field in ('actions', 'visibility') and row['roles']:
                row['roles'][-1][field] = '\n'.join(parts)
            if field in ('description', 'expected_result'):
                row[field] = '\n'.join(line for line in body if not _SECTION_MARKER.match(line)).strip()
        result.append(row)
    return result
