"""The requirements discovery as parts: written as one document, compared and checked word by word.

The discovery is stored in rows. A document is only how people read it, send it
and sign it, so nothing here touches the database: the same functions serve what
somebody sends, the conversion of what was saved and the proof that both match.
"""
import json
import re
from collections import Counter
from hashlib import sha256
from itertools import zip_longest
from textwrap import dedent

from content.services import proposal_requirements_grammar as grammar

# What a client reads and approves. Everything else about a requirement belongs to the team.
CONTENT = ('title', 'description', 'roles', 'workflows', 'expected_result')
TEAM = ('module', 'priority', 'scope', 'verification')
PARTS = {
    'title': 'el título', 'description': 'la descripción', 'roles': 'quién lo hace',
    'workflows': 'los pasos', 'expected_result': 'el resultado esperado',
}
TEAM_PARTS = {'module': 'el módulo', 'priority': 'la prioridad', 'scope': 'el alcance', 'verification': 'la verificación'}
_OPENS_BLOCK = re.compile(r'\s*(?:[-+*]\s|\d+[.)]\s|[|>#]|`{3}|~{3})')
_HEADING = re.compile(r'^ {0,3}(#{1,6})[ \t]', re.MULTILINE)
_BREAK = re.compile(r'<br\s*/?>', re.IGNORECASE)
_WORD = re.compile(r'[^\W_]+')


def digest(value):
    return sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def _block(text):
    return grammar.block(str(text).splitlines())


def _step(text):
    first, *rest = _block(text).split('\n')
    return _block('\n'.join([first, *dedent('\n'.join(rest)).split('\n')]))


def tidy(case):
    """Return the fields of a requirement the way a document gives them back."""
    return {
        'title': ' '.join(case.get('title', '').split()),
        'description': _block(case.get('description', '')),
        'roles': [
            {'name': ' '.join(role.get('name', '').split()).strip('*_ '), 'actions': _block(role.get('actions', '')),
             'visibility': _block(role.get('visibility', ''))}
            for role in case.get('roles', ())
        ],
        'workflows': [
            {'trigger': _block(flow.get('trigger', '')), 'note': _block(flow.get('note', '')),
             'steps': [step for step in map(_step, flow.get('steps', ())) if step]}
            for flow in case.get('workflows', ())
        ],
        'expected_result': _block(case.get('expected_result', '')),
        'module': ' '.join(case.get('module', '').split()), 'priority': ' '.join(case.get('priority', '').split()),
        'scope': _block(case.get('scope', '')), 'verification': _block(case.get('verification', '')),
    }


def ordered(parts):
    """Texts and requirements in reading order."""
    return sorted([*parts['sections'], *parts['cases']], key=lambda row: row['position'])


def _texts(case):
    """Every text of a requirement, in the order in which a document has them."""
    yield from (case[name] for name in ('scope', 'verification', 'description'))
    for role in case['roles']:
        yield from (role['actions'], role['visibility'])
    for flow in case['workflows']:
        yield from (flow['trigger'], flow['note'], *flow['steps'])
    yield case['expected_result']


def read(markdown, config):
    """The parts of a document. A requirement keeps a module only when it is not the one of its place."""
    return placed(grammar.parts(markdown, config))


def places(parts):
    """The title that gives its module to each requirement: the last one above it, as a reader of the document finds it.

    ``None`` has the one that is open at the end, where a new requirement goes.
    """
    found, place = {}, ''
    for row in ordered(parts):
        if 'code' in row:
            found[row['code']] = place
            titles = [line for text in _texts(row) for line in text.split('\n')]
        else:
            titles = [f"{'#' * row['level']} {row['title']}"] if row['level'] else []
        for title in titles:
            place = grammar.place_of(title) or place
    return {**found, None: place}


def placed(parts):
    """Name the place of each requirement and drop the module that says the same: it takes it from there."""
    found = places(parts)
    for case in parts['cases']:
        case['module_place'] = found[case['code']]
        if case['module'] == grammar.module_of(case['module_place']):
            case['module'] = ''
    return parts


def _level(parts, config):
    """Choose a heading that every text after a requirement closes and no title inside one does."""
    rows = ordered(parts)
    start = next((index for index, row in enumerate(rows) if 'code' in row), len(rows))
    after = max((row['level'] for row in rows[start:] if 'level' in row), default=1)
    inside = min((len(mark) for case in parts['cases'] for text in _texts(case) for mark in _HEADING.findall(text)), default=7)
    levels = sorted(config['heading_levels'], key=lambda level: (abs(level - 3), level))
    return next((level for level in levels if after <= level < inside), levels[0])


class _Writer:
    """One way of writing every field, with the labels and the format of the published guide."""

    def __init__(self, config, lang):
        self.labels = grammar.names(config, lang)
        self.style = next(style for style in ('inline', 'list', 'table') if style in config['field_formats'])

    def field(self, name, value):
        label = self.labels[name]
        if self.style == 'table':
            return f"| {label} | {'<br>'.join(value.split(chr(10)))} |"
        head = f"{'- ' if self.style == 'list' else ''}**{label}:**"
        return head + ('\n' if _OPENS_BLOCK.match(value) else ' ' if value else '') + value

    def case(self, case, tags):
        rows = []
        first = [self.field(name, case[name]) for name in ('module', 'priority') if case[name]]
        rows += [' · '.join(first)] if self.style == 'inline' and '·' not in case['module'] else first
        rows += [self.field(name, case[key]) for name, key in (
            ('scope_refs', 'scope'), ('verification', 'verification'), ('description', 'description')) if case[key]]
        for role in case['roles']:
            rows.append(self.field('role', role['name']))
            rows += [self.field(name, role[name]) for name in ('actions', 'visibility') if role[name]]
        rows += self._flows(case['workflows'])
        if case['expected_result']:
            rows.append(self.field('expected_result', case['expected_result']))
        heading = [self.field('categories', '; '.join(tags))] if tags else []
        return heading, '\n'.join(filter(None, rows))

    def _flows(self, flows):
        """An empty label keeps its place when a later flow has one, so that the pairs do not move."""
        rows = []
        for index, flow in enumerate(flows):
            later = flows[index + 1:]
            if flow['trigger'] or any(other['trigger'] for other in later):
                rows.append(self.field('trigger', flow['trigger']))
            if flow['note'] or flow['steps'] or any(other['note'] or other['steps'] for other in later):
                rows.append(self._workflow(flow))
        return rows

    def _workflow(self, flow):
        steps = []
        for number, step in enumerate(flow['steps'], 1):
            mark = f'{number}. '
            first, *rest = step.split('\n')
            steps += [mark + first, *(' ' * len(mark) + row if row else '' for row in rest)]
        if self.style == 'table':
            return self.field('workflow', '\n'.join([*filter(None, [flow['note']]), *steps]))
        return '\n'.join([self.field('workflow', flow['note']), *steps])


def write(parts, config, *, lang='es', tags=None):
    """Write the whole discovery as one document. It never carries test data nor internal notes.

    A requirement says its module only when it is not the one of the title above it.
    """
    parts = placed({**parts, 'cases': [dict(case) for case in parts['cases']]})
    writer, mark, blocks = _Writer(config, lang), '#' * _level(parts, config), []
    for row in ordered(parts):
        if 'code' in row:
            heading, body = writer.case(row, (tags or {}).get(row['code'], ()))
            title = f"{mark} {row['code']} {config['title_separators'][0]} {row['title']}"
            blocks += ['\n'.join([title, *heading]), body]
        else:
            blocks += [f"{'#' * row['level']} {row['title']}" if row['level'] else '', row['body']]
    return '\n\n'.join(filter(None, blocks)) + '\n'


def revision(parts):
    """Fingerprint of what the discovery says. The way of writing it does not move it."""
    return digest([
        [row['code'], *(row[name] for name in (*CONTENT, *TEAM))] if 'code' in row
        else [row['level'], row['title'], row['body']]
        for row in ordered(parts)
    ])


def case_revision(case):
    return digest([case[name] for name in (*CONTENT, *TEAM)])


def changed_parts(before, after):
    """Name what a client would read differently, in reading order."""
    return [name for name in CONTENT if before[name] != after[name]]


def unreadable(parts, config, *, lang='es'):
    """Return the requirements that would be read as something else, with the part that changes and the row that causes it."""
    again = {case['code']: case for case in read(write(parts, config, lang=lang), config)['cases']}
    problems = []
    for case in parts['cases']:
        found = again.get(case['code'])
        if found is None or any(found[name] != case[name] for name in (*CONTENT, *TEAM)):
            problems.append({'code': case['code'], **_culprit(case, found or {})})
    return problems


def _culprit(case, found):
    """The part that lost something when it was read again and its first lost row, or the first part that only gained."""
    changed = [name for name in (*CONTENT, *TEAM) if found.get(name) != case[name]]
    for name in changed:
        kept = Counter(row.strip() for row in rows_of(found.get(name, '')))
        for row in rows_of(case[name]):
            if row.strip() and not kept[row.strip()]:
                return {'part': name, 'row': row.strip()[:200]}
    return {'part': changed[0], 'row': ''}


def rows_of(value):
    if isinstance(value, str):
        return value.split('\n')
    return [row for part in (value.values() if isinstance(value, dict) else value) for row in rows_of(part)]


def words(text):
    return Counter(word.casefold() for word in _WORD.findall(_BREAK.sub('\n', text)))


def unplaced(markdown, parts):
    """Words of a document without a home in its parts, apart from its labels and its step numbers.

    Each requirement answers for its own rows and nothing else, so a word that is also in another place never
    hides the one that is missing. Every row belongs to one requirement or to the texts around them.
    """
    rest, lost = dict(enumerate(markdown.splitlines(), 1)), Counter()
    for passage, case in zip_longest(parts['passages'], parts['cases']):
        written = '\n'.join(rest.pop(number) for number in passage['rows']) if passage else ''
        lost += words(written) - words('\n'.join(passage['scaffolding'] if passage else ())) - _home(case, passage)
    around = words('\n'.join(f"{section['title']}\n{section['body']}" for section in parts['sections']))
    return lost + (words('\n'.join(rest.values())) - around)


def _home(case, passage):
    """The words that a requirement keeps from its own rows. The module of its place is written somewhere else."""
    if not (case and passage):
        return Counter()
    names = [name for name in ('code', *CONTENT, *TEAM, 'internal_notes') if name != 'module']
    module = passage['module'] if passage['module'] == grammar.module(case) else ''
    data = [f"{entry['label']} {entry['value']}" for entry in case['test_data']]
    return words('\n'.join(rows_of([*(case[name] for name in names), module, *data])))
