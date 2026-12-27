"""Published Markdown grammar and diagnostics for functional requirements."""

import re
from copy import deepcopy
from dataclasses import dataclass, field as attribute
from itertools import zip_longest
from textwrap import dedent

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
_SECTION_MARKER = re.compile(r'^ {0,3}(#{1,6})[ \t]+')
_CLOSING_HASHES = re.compile(r'(?:^|[ \t]+)#+[ \t]*$')
_COMPOUND_SEPARATOR = re.compile(r'[ \t]+·[ \t]+')
_EXTRA_LABELS = {
    'module': ['Módulo', 'Module', 'Modulo'],
    'priority': ['Prioridad', 'Priority'],
    'scope_refs': ['Alcance', 'Scope'],
    'verification': ['Verificación', 'Verification'],
    'test_data': ['Datos de prueba', 'Test data'],
}
# Fields of a single row: whatever hangs from them is not part of their value.
_MODULE_TITLE = re.compile(r'^#{1,6}\s+(m[oó]dul(?:o|e)\s+\d+\s*[·:—–-]\s*(.+))', re.IGNORECASE)
_ONE_LINE = ('module', 'priority')
# A sentence can begin with these words: they are a label only once something closes them.
_CLOSED_FIELDS = frozenset({'test_data'})
# A requirement can carry these without an error, so nobody would notice that one was meant as a datum.
_QUIET_FIELDS = frozenset({
    'description', 'expected_result', 'module', 'priority', 'scope_refs', 'verification', 'trigger',
})
_LIST_ITEM = re.compile(r'^([ \t]*)(?:[-+*]|\d+[.)])[ \t]+(.*)$')
_NAMED = re.compile(r'^(\*\*|__)(?P<name>[^\s*_].*?)\1[ \t]*(?P<colon>:?)[ \t]*(?P<value>.*)$', re.DOTALL)
_PLAIN_NAMED = re.compile(r'^(?P<name>[^:`*_<>\n]{1,60}):[ \t]+(?P<value>\S.*)$', re.DOTALL)
_THEMATIC_BREAK = re.compile(r'^ {0,3}([-*_])(?:[ \t]*\1){2,}[ \t]*$')
_STEP_NUMBER = re.compile(r'^\s*\d+[.)]\s+')
_DATA_TAIL = re.compile(r'(?:%s)[*_ \t]*:.*$' % '|'.join(_EXTRA_LABELS['test_data']), re.IGNORECASE)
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
        requirement['properties'].update({
            'module_labels': {'type': 'array', 'items': text},
            'priority': text,
            'scope_refs': {'type': 'array', 'items': text},
            'verification': text,
            'test_data': {'type': 'array', 'items': {
                'type': 'object', 'additionalProperties': False, 'required': ['group', 'label', 'value'],
                'properties': {'group': {'type': 'integer', 'minimum': 1},
                               'label': {'type': 'string'}, 'value': {'type': 'string'}},
            }},
        })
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
    # The title that gives a module to whatever is below it, such as «MÓDULO 1 · Préstamos».
    place: str = ''
    fenced: list = attribute(default_factory=list)


def _fence_after(line, fence):
    """Return the code fence that stays open after a row."""
    if not (marker := _FENCE.match(line)):
        return fence
    if fence is None:
        return marker[1]
    closes = marker[1][0] == fence[0] and len(marker[1]) >= len(fence) and not line[marker.end():].strip()
    return None if closes else fence


def place_of(line):
    """The title of a row that opens a module, as it was written, or an empty text."""
    match = _MODULE_TITLE.match(line)
    return _CLOSING_HASHES.sub('', match[1]).strip() if match else ''


def module_of(place):
    """The module that a title gives to the requirements below it."""
    match = _MODULE_TITLE.match(f'# {place}')
    return match[2].strip() if match else ''


def _scan(markdown):
    requirements, current, fence, place = [], None, None, ''
    for number, line in enumerate(markdown.splitlines(), 1):
        opened, fence = fence, _fence_after(line, fence)
        if opened is not None or fence is not None:
            # Nobody reads what a code block says, but it still belongs to its requirement.
            if current is not None:
                current.fenced.append((number, line))
            continue
        place = place_of(line) or place
        if heading := _HEADING.match(line):
            current = Requirement(number, line, heading[2].upper(), [], len(heading[1]), heading[3], place)
            requirements.append(current)
        elif _REQ_PREFIX.match(line):
            identifier = re.search(r'REQ-\d+', line, re.IGNORECASE)
            current = Requirement(number, line, identifier[0].upper() if identifier else '', [])
            requirements.append(current)
        elif current is not None:
            section = _SECTION_MARKER.match(line)
            if section and len(section[1]) <= current.level:
                current = None
            else:
                current.rows.append((number, line))
    return requirements


def requirement_rows(markdown):
    """Every row of each requirement with its number, to say where something is."""
    return [(item.identifier, item.rows) for item in _scan(markdown) if item.level]


def _marker_for(grammar):
    labels = {label.casefold(): field for field, names in grammar['labels'].items() for label in names}
    ordered = sorted(labels, key=len, reverse=True)
    pattern = '|'.join(re.escape(label) for label in ordered if labels[label] not in _CLOSED_FIELDS)
    closed = '|'.join(re.escape(label) for label in ordered if labels[label] in _CLOSED_FIELDS)
    strict = rf'|(?:{closed})(?=[*_]|[ \t]*(?::|$))' if closed else ''
    return re.compile(rf'^((?:{pattern})(?=$|[\s:*_.]){strict})', re.IGNORECASE), labels


def _field_text(line):
    """Return the style of a row and its text, with the emphasis as written."""
    text = _SECTION_MARKER.sub('', line.strip())
    if text.startswith('|') and text.endswith('|'):
        cells = [part.strip() for part in text[1:-1].split('|', 1)]
        if len(cells) == 2:
            return 'table', ': '.join(cells)
    if _LIST_MARKER.match(text):
        return 'list', _LIST_MARKER.sub('', text)
    return 'inline', text


def _field_line(line):
    style, text = _field_text(line)
    return style, text.lstrip('*_')


def _compound_fields(line, marker):
    """Split only when the dot introduces another known Markdown field."""
    parts, start, separator = [], 0, ''
    for boundary in _COMPOUND_SEPARATOR.finditer(line):
        following = line[boundary.end():].lstrip('*_')
        match = marker.match(following)
        if match and following[match.end():].lstrip(' *_\t').startswith(':'):
            parts.append((separator, line[start:boundary.start()]))
            start, separator = boundary.end(), boundary[0]
    parts.append((separator, line[start:]))
    return parts


def _written(segment, marker):
    """Return the value after a label, removing only the marks that close the label."""
    text = segment.strip()
    opened = re.match(r'[*_]*', text)[0]
    rest = text[len(opened):]
    rest = rest[marker.match(rest).end():]
    closing = re.match(r'([*_]*)[ \t]*[:.]?', rest)
    value = rest[closing.end():].strip()
    if opened and not closing[1]:
        # «**Label:** text» closes after the colon and «**Label: text**» at the end.
        value = value.replace(opened, '', 1)
    return value.strip()


def _indent(row):
    row = row.expandtabs(4)
    return len(row) - len(row.lstrip())


def _fields(rows, grammar, marker, aliases, *, exact=False, scaffolding=None):
    """Split the rows by label. Exact values keep the marks that belong to the text.

    Whatever hangs from the test data stays in them: a form can have a field called «Description».
    ``scaffolding`` collects the labels that were found, as they were written.
    """
    fields, body, margin, listed = [], None, None, False
    for number, row in rows:
        style, text = _field_text(row)
        line = text.lstrip('*_')
        hangs = margin is not None and row.strip() and (listed or style == 'list') and _indent(row) >= margin + 2
        if hangs or style not in grammar['field_formats'] or not marker.match(line):
            if body is not None:
                body.append(row)
            if margin is not None and style == 'list' and not listed:
                margin, listed = min(margin, _indent(row)), True
            continue
        for _, field in _compound_fields(text if exact else line, marker):
            label = field.strip().lstrip('*_') if exact else field.lstrip('*_')
            match = marker.match(label)
            name = aliases[match[1].casefold()]
            if scaffolding is not None:
                scaffolding.append(match[1])
            value = _written(field, marker) if exact else label[match.end():].lstrip(' \t:*_.').rstrip(' \t*_')
            body = _BREAK.split(value)
            fields.append((name, number, row, body))
        margin, listed = (_indent(row) if name == 'test_data' else None), style == 'list'
    return fields


def _cut_by(fields, marker):
    """Names of the bullets that ended a list of test data because a field of the requirement is called like them."""
    names = []
    for (name, first, label, body), (following, number, row, _) in zip(fields, fields[1:]):
        listed = [_indent(line) for line in body if _LIST_ITEM.match(line)]
        if (name == 'test_data' and following in _QUIET_FIELDS and number != first
                and _field_text(label)[0] == 'inline' and _field_text(row)[0] == 'list'
                and (_indent(row) in listed or not any(line.strip() for line in body))):
            names.append(marker.match(_field_line(row)[1])[1])
    return names


def _has_value(fields, field):
    return any(name == field and any(line.strip() for line in body) for name, _, _, body in fields)


def quoted(text):
    """Quote a row of the document, without the test data it may carry."""
    return _DATA_TAIL.sub('…', text)[:500]


def _diagnostic(item, rule, message, example, *, location=None):
    line, text = location or (item.line, item.heading)
    return {
        'requirement_id': item.identifier or None, 'line': line, 'found': quoted(text),
        'rule': rule, 'message': message, 'example': example,
    }


def names(grammar, lang='es'):
    """The label that each field is written with in one language."""
    known = {**LABELS, 'categories': CATEGORY_LABELS, **_EXTRA_LABELS}
    return {
        field: next((label for label in (known[field][1 if lang == 'en' else 0], *labels) if label in labels), '')
        for field, labels in _interpretation_grammar(grammar)['labels'].items()
    }


def _examples(grammar, lang):
    labels = names(grammar, lang)
    translated = lang == 'en'
    separator = grammar['title_separators'][0]
    level = 3 if 3 in grammar['heading_levels'] else grammar['heading_levels'][0]
    style = grammar['field_formats'][0]

    def field(key, value):
        token = labels[key]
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
            'storage': (
                'Each requirement is stored by fields and the document is generated from them. Use '
                'set_requirement_discovery_cases to change one or more requirements. Send the whole document only to '
                'load it or replace it.'
            ),
            'test_data': {
                'label': (
                    '**Test data:** is read when a document arrives, and becomes the own data of that requirement. The '
                    'generated document never carries it.'
                ),
                'entry': 'One datum per bullet, with its name in bold: - **Account:** reader.one@example.test',
                'group': 'A blank line separates the data of different accounts. Indented bullets belong to the datum above.',
                'levels': (
                    'Write each datum once, at the highest level that covers the requirements using it: general when it '
                    'serves all of them, category or subcategory when it serves several of its own, and requirement when '
                    'only that one needs it. Each requirement inherits what is above. If two levels use the same name, '
                    'the one closest to the requirement prevails. No level is mandatory.'
                ),
                'shared': 'General, category and subcategory data are saved with set_requirement_discovery_test_data.',
                'pointed': 'A requirement points to the data of other levels it is tested with. They show in it without being repeated.',
                'reserved_names': (
                    'At the first level do not name a datum like a field of the requirement, such as Role, Module, Scope or '
                    'Description. Indented under another datum it can have that name.'
                ),
                'passwords': (
                    'Never write a password in the document. Save it in the password field of '
                    'set_requirement_discovery_test_data, which stores it encrypted.'
                ),
            },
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
        'storage': (
            'Cada caso se guarda con sus campos y el documento se genera con ellos. Para cambiar uno o varios casos usa '
            'set_requirement_discovery_cases. Envía el documento completo sólo para cargarlo o reemplazarlo.'
        ),
        'test_data': {
            'label': (
                '**Datos de prueba:** se lee cuando llega un documento y pasa a ser lo propio de ese caso. El documento que '
                'se genera nunca lo lleva.'
            ),
            'entry': 'Un dato por viñeta, con su nombre en negrilla: - **Cuenta:** lector.uno@example.test',
            'group': 'Una línea en blanco separa los datos de cuentas distintas. Las viñetas sangradas son parte del dato de arriba.',
            'levels': (
                'Escribe cada dato una sola vez, en el nivel más alto que cobije a los casos que lo usan: general si sirve '
                'a todos, categoría o sub-categoría si sirve a varios de los suyos, y caso si sólo lo necesita uno. '
                'Cada caso hereda lo de arriba. Si dos niveles usan el mismo nombre, manda el más cercano al caso. '
                'Ningún nivel es obligatorio.'
            ),
            'shared': 'Los datos generales, de categoría y de sub-categoría se guardan con set_requirement_discovery_test_data.',
            'pointed': 'Un caso señala los datos de otros niveles con que se prueba. Se ven en él sin repetirse.',
            'reserved_names': (
                'En el primer nivel no llames a un dato como un campo del caso: Rol, Módulo, Alcance o Descripción, por '
                'ejemplo. Sangrado bajo otro dato sí puede llevar ese nombre.'
            ),
            'passwords': (
                'Nunca escribas una contraseña en el documento. Guárdala en el campo password de '
                'set_requirement_discovery_test_data, que la cifra.'
            ),
        },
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
    grammar = _interpretation_grammar(grammar)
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


# What a requirement still needs. It can be read and kept without it, so it is not lost, only unfinished.
UNFINISHED = frozenset({'description', 'expected_result', 'role_or_workflow', 'role_fields', 'workflow_fields'})


def allow_unfinished(report, codes):
    """Stop asking for what some requirements still need."""
    report['diagnostics'] = [issue for issue in report['diagnostics']
                             if issue['rule'] not in UNFINISHED or issue['requirement_id'] not in codes]
    named = {issue['requirement_id'] for issue in report['diagnostics']}
    for item in report['requirements']:
        if item['id'] in codes and item['id'] not in named:
            item['valid'] = True
    report['valid_count'] = sum(item['valid'] for item in report['requirements'])
    report['invalid_count'] = len(report['requirements']) - report['valid_count']
    report['valid'] = not report['diagnostics']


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


def _interpretation_grammar(grammar):
    result = category_grammar(grammar)
    declared = {label.casefold() for labels in result['labels'].values() for label in labels}
    for field, labels in _EXTRA_LABELS.items():
        result['labels'][field] = [label for label in labels if label.casefold() not in declared]
    return result


def without_categories(raw, grammar):
    """Remove a category annotation while retaining neighboring fields on its row."""
    line = raw.rstrip('\r\n')
    ending = raw[len(line):]
    marker, aliases = _marker_for(_interpretation_grammar(grammar))
    parts = _compound_fields(line, marker)
    if len(parts) == 1:
        return ''

    kept = []
    for index, (separator, part) in enumerate(parts):
        if index == 0 and part.lstrip().startswith('|'):
            match = marker.match(part.lstrip(' |*_\t'))
        else:
            match = marker.match(_field_line(part)[1])
        if not match or aliases[match[1].casefold()] != 'categories':
            kept.append((index, separator, part))
    if not kept:
        return ''
    index, _, first = kept[0]
    rest = ''.join(separator + part for _, separator, part in kept[1:])
    if index != 0 and line.lstrip().startswith('|'):
        label = marker.match(first.lstrip('*_'))
        value = first.lstrip('*_')[label.end():].lstrip(' *_:\t')
        first = f'| {label[1]} | {value}'
    elif index != 0:
        first = re.match(r'^([ \t]*(?:[-+*][ \t]+)?)', line)[1] + first
    result = first + rest
    if line.lstrip().startswith('|') and not result.rstrip().endswith('|'):
        result += ' |'
    return result + ending


def interpreted(markdown, grammar):
    """Return REQs and exact category spans. Markers in code fences are ignored."""
    grammar = _interpretation_grammar(grammar)
    marker, aliases = _marker_for(grammar)
    result = []
    for item in _scan(markdown):
        if not item.level:
            continue
        row = {'id': item.identifier, 'line': item.line, 'title': _HEADING.match(item.heading)[4],
               'description': '', 'expected_result': '', 'roles': [], 'role_labels': [],
               'module_labels': [module_of(item.place)] if item.place else [], 'annotations': []}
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
            if field == 'scope_refs' and parts:
                row.setdefault('scope_refs', []).extend(
                    ref.strip() for part in parts for ref in part.split(';') if ref.strip()
                )
            if field == 'priority' and value:
                row['priority'] = value
            if field == 'verification' and parts:
                row['verification'] = '\n'.join(parts)
            if field == 'role':
                row['role_labels'].append(value)
                row['roles'].append({'name': value, 'actions': '', 'visibility': ''})
            if field in ('actions', 'visibility') and row['roles']:
                row['roles'][-1][field] = '\n'.join(parts)
            if field in ('description', 'expected_result'):
                row[field] = '\n'.join(line for line in body if not _SECTION_MARKER.match(line)).strip()
        if any(name == 'test_data' for name, *_ in fields):
            row['test_data'] = _case_data(_fields(item.rows, grammar, marker, aliases, exact=True))
        result.append(row)
    return result


def block(rows, *, rule=True):
    """Join the rows of a field, without blank edges or the rule that closes a section."""
    rows = [row.rstrip() for row in rows]
    while rows and (not rows[-1] or rule and _THEMATIC_BREAK.match(rows[-1])):
        rows.pop()
    while rows and not rows[0]:
        rows.pop(0)
    return '\n'.join(rows)


def _named(text):
    """Split «**Name:** value». Text without a name stays whole."""
    match = _NAMED.match(text)
    if match and (match['colon'] or match['name'].endswith(':')):
        return match['name'].rstrip(': '), match['value'].strip()
    if not match and (match := _PLAIN_NAMED.match(text)):
        return match['name'].strip(), match['value'].strip()
    return '', text.strip()


def entries(rows):
    """Read one datum per list item. A blank line starts another group."""
    result, group, gap, margin, offset = [], 1, False, None, 0
    for row in rows:
        row = row.expandtabs(4).rstrip()
        if not row or _THEMATIC_BREAK.match(row):
            gap = bool(result)
            continue
        indent = len(row) - len(row.lstrip())
        item = _LIST_ITEM.match(row)
        nested = margin is not None and indent > margin
        if result and (nested or not (item or gap)):
            result[-1]['rows'].extend(([''] if gap else []) + [row[min(indent, offset):]])
        else:
            group += int(gap)
            text = item[2] if item else row.strip()
            if item:
                margin, offset = indent, len(row) - len(text)
            label, value = _named(text)
            result.append({'group': group, 'label': label, 'rows': [value]})
        gap = False
    return [{'id': f't{number}', 'group': entry['group'], 'label': entry['label'], 'value': block(entry['rows'])}
            for number, entry in enumerate(result, 1)]


def _case_data(fields):
    return entries([row for name, _, _, body in fields if name == 'test_data' for row in ('', *body)])


def _steps(body, scaffolding=None):
    """Separate the numbered steps of a workflow from the text around them."""
    note, steps, margin = [], [], None
    for row in body:
        indent = len(row) - len(row.lstrip())
        if _STEP.match(row) and (margin is None or indent <= margin):
            margin = indent
            steps.append([_STEP_NUMBER.sub('', row)])
            if scaffolding is not None:
                scaffolding.append(row[:len(row) - len(steps[-1][0])])
        else:
            (steps[-1] if steps else note).append(row)
    return block(note), [block([first, *dedent('\n'.join(rest)).split('\n')]) for first, *rest in steps]


def cases(markdown, grammar):
    """Return each requirement with the Markdown of its parts, as it was written.

    ``interpreted`` serves the counts, the suggestions and the category lines.
    This reader serves people: it keeps lists, emphasis and workflow steps.
    """
    grammar = _interpretation_grammar(grammar)
    marker, aliases = _marker_for(grammar)
    result = []
    for item in _scan(markdown):
        if not item.level:
            continue
        case = {'id': item.identifier, 'title': _HEADING.match(item.heading)[4].strip(),
                'description': '', 'roles': [], 'expected_result': ''}
        fields = _fields(item.rows, grammar, marker, aliases, exact=True)
        triggers, flows = [], []
        for field, _, _, body in fields:
            text = block(body)
            if field in ('description', 'expected_result'):
                case[field] = '\n\n'.join(part for part in (case[field], text) if part)
            elif field == 'role':
                name = next((_LIST_MARKER.sub('', row.strip()).strip('*_ \t') for row in body if row.strip()), '')
                case['roles'].append({'name': name, 'actions': '', 'visibility': ''})
            elif field in ('actions', 'visibility') and case['roles']:
                case['roles'][-1][field] = text
            elif field == 'trigger':
                triggers.append(text)
            elif field == 'workflow':
                flows.append(_steps(body))
        case['workflows'] = [
            {'trigger': trigger or '', 'note': flow[0] if flow else '', 'steps': flow[1] if flow else []}
            for trigger, flow in zip_longest(triggers, flows)
        ]
        case['test_data'], case['cut_by'] = _case_data(fields), _cut_by(fields, marker)
        result.append(case)
    return result


def _plain_rows(text):
    rows = (row.strip() for row in text.split('\n'))
    return [_LIST_MARKER.sub('', row) for row in rows if row and not _SECTION_MARKER.match(row)]


def module(case):
    """The module that counts for a requirement: its own or, without one, the one of its place."""
    return case['module'] or module_of(case['module_place'])


def summary(case):
    """The flat row of a requirement that counts, searches and suggests categories, from its parts."""
    def body(name):
        return '\n'.join(row for row in case[name].split('\n') if not _SECTION_MARKER.match(row)).strip()

    row = {'title': case['title'], 'description': body('description'), 'expected_result': body('expected_result'),
           'roles': [{'name': role['name'], **{name: '\n'.join(_plain_rows(role[name])) for name in ('actions', 'visibility')}}
                     for role in case['roles']],
           'role_labels': [role['name'] for role in case['roles']], 'module_labels': [module(case)] if module(case) else []}
    if refs := [ref.strip() for text in _plain_rows(case['scope']) for ref in text.split(';') if ref.strip()]:
        row['scope_refs'] = refs
    if case['priority']:
        row['priority'] = case['priority']
    if case['verification']:
        row['verification'] = '\n'.join(_plain_rows(case['verification']))
    return row


def _texts_around(markdown, taken):
    """Return what surrounds the requirements, each text with the heading that opens it."""
    found, current, fence = [], None, None
    for number, line in enumerate(markdown.splitlines(), 1):
        opened, fence = fence, _fence_after(line, fence)
        if number in taken:
            current = None
            continue
        heading = _SECTION_MARKER.match(line) if opened is None and fence is None else None
        if heading:
            title = _CLOSING_HASHES.sub('', line[heading.end():]).strip()
            current = {'level': len(heading[1]), 'title': title, 'rows': []}
            found.append((number, current))
        elif current is not None:
            current['rows'].append(line)
        elif line.strip():
            current = {'level': 0, 'title': '', 'rows': [line]}
            found.append((number, current))
    return [(number, {'level': text['level'], 'title': text['title'], 'body': block(text['rows'], rule=False)})
            for number, text in found]


def _set_apart(item, fields, scaffolding):
    """Read what only the team sees of a requirement, and collect whatever no field keeps.

    ``scaffolding`` starts with one label for each field. A label that stays written in the notes leaves it.
    """
    first, opening = min(((number, row) for _, number, row, _ in fields), default=(float('inf'), ''))
    before = [(number, row) for number, row in item.rows if number < first]
    while opening.lstrip().startswith('|') and before and before[-1][1].lstrip().startswith('|'):
        # The heading of a table of fields, such as «Campo | Valor», says nothing of the requirement.
        scaffolding.append(before.pop()[1])
    apart = before + item.fenced
    kept, roles, seen = {}, [], {}
    for index, (name, number, row, body) in enumerate(fields):
        rows, text = [(number + offset, line) for offset, line in enumerate(body) if line.strip()], block(body)
        if name in _ONE_LINE and not _SECTION_MARKER.match(row):
            if kept.get(name):
                apart.append((number, f'{scaffolding[seen[name]]}: {kept[name]}'))
                scaffolding[seen[name]] = ''
            seen[name] = index
            kept[name] = _LIST_MARKER.sub('', rows[0][1].strip()) if rows else ''
            apart += rows[1:]
        elif name in ('scope_refs', 'verification'):
            kept[name] = '\n'.join(filter(None, (kept.get(name), text)))
        elif name == 'workflow':
            _steps(body, scaffolding)
        elif name == 'role':
            roles.append({})
            apart += rows[1:]
        elif name in ('actions', 'visibility') and roles:
            if name in roles[-1]:
                apart.append((number, roles[-1][name]))
            roles[-1][name] = text
        elif name in ('categories', 'actions', 'visibility', *_ONE_LINE):
            # Its row and every one below it, until another field begins: the value may start in the next one.
            following = fields[index + 1][1] if index + 1 < len(fields) else float('inf')
            below = [pair for pair in item.rows if number < pair[0] < following]
            if sum(other == number for _, other, _, _ in fields) > 1:
                # Another field in the same row keeps its own part of it.
                row = f"{scaffolding[index]}: {' '.join(body[:len(body) - len(below)])}"
            apart += [(number, row), *below]
            scaffolding[index] = ''
    return kept, *_gather(apart)


def _gather(rows):
    """Join the rows that were together and separate the ones that were not. Say where each group begins."""
    chunks, lines, last = [], [], None
    for number, row in sorted(((number, row) for number, row in rows if row.strip()), key=lambda pair: pair[0]):
        if last is not None and number <= last + 1:
            chunks[-1].append(row)
        else:
            chunks.append([row])
            lines.append(number)
        last = number
    return '\n\n'.join(filter(None, (block(chunk) for chunk in chunks))), lines


def parts(markdown, grammar):
    """Return the whole document: each requirement, the texts around them and what no field keeps.

    ``cases`` decides what people read. Here nothing is dropped: what it skips goes to the internal
    notes of its requirement, and ``apart`` says in which rows it was. Texts and requirements share one
    numbering, which is their order.
    ``module`` is the one that counts for each requirement, written in it or in the title above it.
    ``passages`` has, for each requirement, its rows in the document, the module that is written among them
    and its scaffolding: the labels and the step numbers, which are the only words without a home.
    """
    syntax = _interpretation_grammar(grammar)
    marker, aliases = _marker_for(syntax)
    items, passages, taken, found = [item for item in _scan(markdown) if item.level], [], set(), []
    for item, case in zip(items, cases(markdown, grammar)):
        rows, scaffolding = [item.line, *(number for number, _ in [*item.rows, *item.fenced])], []
        taken.update(rows)
        fields = _fields(item.rows, syntax, marker, aliases, exact=True, scaffolding=scaffolding)
        kept, notes, apart = _set_apart(item, fields, scaffolding)
        passages.append({'rows': sorted(rows), 'module': kept.get('module', ''), 'scaffolding': scaffolding})
        found.append((item.line, {
            'code': case['id'], **{name: case[name] for name in ('title', 'description', 'roles', 'workflows', 'expected_result')},
            'module': kept.get('module') or module_of(item.place), 'priority': kept.get('priority', ''),
            'scope': kept.get('scope_refs', ''), 'verification': kept.get('verification', ''),
            'internal_notes': notes, 'apart': apart,
            'test_data': [{name: entry[name] for name in ('group', 'label', 'value')} for entry in case['test_data']],
        }))
    found = sorted([*found, *_texts_around(markdown, taken)], key=lambda pair: pair[0])
    numbered = [{'position': position, **row} for position, (_, row) in enumerate(found, 1)]
    return {
        'cases': [row for row in numbered if 'code' in row], 'sections': [row for row in numbered if 'code' not in row],
        'passages': passages,
    }
