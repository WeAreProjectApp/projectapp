#!/usr/bin/env python3
"""Propose which test data of a requirements discovery move up to a shared level.

A discovery often repeats an account or a link in several requirements, or lists
them in a section of its own that no requirement can see. This script reads the
documents of one project and proposes to keep each of them once: in the general
data, in a category or in a subcategory. Every requirement keeps the name of its
account, so nobody loses which one to use.

It only reads files and writes the proposal in a folder. Nothing is saved in the
Panel: review the proposal, publish the new documents and send the changes with
set_requirement_discovery_test_data.

    python3 scripts/propose_requirement_test_data.py \\
        --phase first.md first.json --phase second.md second.json --output proposal/

Each JSON is the answer of read_requirement_discovery_outline, or the one of
get_proposal_requirements_discovery. It gives the keys of the categories and the
data that they already have. The classification is read from the category lines
of the document and, without them, from the JSON.

What moves:
  - A «Test data» section outside the requirements. Its bullets are general and
    each heading inside it goes to the category or subcategory with that name.
  - An email or a link that stands alone in several requirements. It goes to the
    subcategory or category that covers them, or to the general data.
A file, or a value inside a sentence, is only reported: the text needs it.
The script writes nothing if a requirement would lose an email or a link.
"""
import argparse
import importlib.util
import json
import re
import sys
import unicodedata
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path

GRAMMAR = Path(__file__).resolve().parents[1] / 'backend/content/services/proposal_requirements_grammar.py'
ADDRESS = re.compile(r'https?://[^\s<>()`]*[^\s<>()`.,;:]|[\w.+-]+@[\w-]+(?:\.[\w-]+)+', re.IGNORECASE)
FILE = re.compile(r'[\w.-]+\.(?:xlsx?|csv|pdf|docx?|pptx?|zip|png|jpe?g|txt|json)\b', re.IGNORECASE)
LINE = re.compile(r'^(?P<bullet>\s*(?:(?:[-+*]|\d+[.)])\s+)?)'
                  r'(?P<label>(?:(?:\*\*|__).+?(?:\*\*|__)\s*:?|[^:`*_<>·]{1,60}:(?=\s|$))\s*)?(?P<body>.*)$')
DOT = re.compile(r'([ \t]*·[ \t]*)')
HEADING = re.compile(r'^ {0,3}(#{1,6})[ \t]+(.+?)[ \t#]*$')
MAX_ENTRIES = 40


def load_grammar():
    """The same reader as the server, without starting Django."""
    name = 'proposal_requirements_grammar'
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, GRAMMAR)
        sys.modules[name] = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(sys.modules[name])
    return sys.modules[name]


def plain(text):
    decomposed = unicodedata.normalize('NFKD', str(text).casefold())
    return ' '.join(''.join(char for char in decomposed if not unicodedata.combining(char)).split())


def canonical(address):
    """An email reads the same in capitals. The path of a link does not."""
    return address if '://' in address else address.lower()


def addresses(text):
    return {canonical(match) for match in ADDRESS.findall(text)}


@dataclass(frozen=True, order=True)
class Level:
    """Where a datum lives: general, a category or one of its subcategories."""

    category: str = ''
    subcategory: str = ''

    def target(self):
        if not self.category:
            return {'general': True}
        return {'category': self.category, **({'subcategory': self.subcategory} if self.subcategory else {})}


@dataclass
class Datum:
    label: str
    value: str
    users: list = field(default_factory=list)
    saved: bool = False

    @property
    def who(self):
        """The name that a requirement can keep: the first part that is not the address."""
        return next((part for part in map(clean, DOT.split(self.value)[::2]) if part and not addresses(part)), '') or (
            self.label if self.label != 'Cuenta' else '')


def clean(text):
    return text.strip(' \t`*_«»"()').rstrip('.,;:')


class Catalog:
    """Categories in order, with their names and the data that they already have."""

    def __init__(self, payloads):
        self.order, self.names, self.data = [], {Level(): 'Generales'}, defaultdict(list)
        for payload in payloads:
            self._add(Level(), 'Generales', payload)
            for axis in payload.get('dimensions') or payload.get('category_tree') or []:
                if axis['key'] is None:
                    continue
                if axis['key'] not in self.order:
                    self.order.append(axis['key'])
                self._add(Level(axis['key']), axis['name'], axis)
                for sub in axis.get('subcategories') or axis.get('children') or []:
                    if sub['key'] is not None:
                        self._add(Level(axis['key'], sub['key']), f"{axis['name']} › {sub['name']}", sub)

    def _add(self, level, name, node):
        self.names[level] = name
        for entry in node.get('general' if level == Level() else 'test_data', []):
            if entry['value'] not in {datum.value for datum in self.data[level]}:
                self.data[level].append(Datum(entry['label'], entry['value'], saved=True))

    def find(self, name):
        """A level by the name that people write: «Reader» or «Roles › Reader»."""
        wanted = plain(name)
        found = [level for level, full in self.names.items() if level.category and wanted in (
            plain(full), plain(full.split(' › ')[-1]), plain(level.subcategory or level.category))]
        return min(found, key=lambda level: (self.order.index(level.category), level.subcategory), default=None)

    def choose(self, users, inherited):
        """The level that covers every requirement that uses a value."""
        common = set.intersection(*(set(inherited[user]) for user in users)) - {Level()}
        if len(users) == len(inherited) or not common:
            return Level()
        sizes = Counter(level for levels in inherited.values() for level in levels)
        closest = [level for level in common if level.subcategory] or common
        return min(closest, key=lambda level: (self.order.index(level.category), sizes[level], level.subcategory))


class Phase:
    """One document: its lines, the ones with test data and how each requirement is classified."""

    def __init__(self, name, markdown, payload, catalog):
        grammar = load_grammar()
        config = grammar._interpretation_grammar(grammar.DEFAULT_GRAMMAR)
        marker, aliases = grammar._marker_for(config)
        self.name, self.markdown, self.lines = name, markdown, markdown.splitlines()
        self.blocks, inside = {}, set()
        for item in grammar._scan(markdown):
            inside.update(number - 1 for number, _ in item.rows)
            fields = grammar._fields(item.rows, config, marker, aliases)
            ends = [number for _, number, _, _ in fields[1:]] + [float('inf')]
            if item.level:
                self.blocks[item.identifier] = [
                    number - 1 for (name, start, _, _), end in zip(fields, ends) if name == 'test_data'
                    for number, _ in item.rows if number == start or start < number < end]
        self.section = self._section(inside)
        known = {row['id']: [Level(tag['category'], tag['subcategory']) for tag in row['categories']]
                 for row in payload.get('requirements', [])}
        self.levels = {}
        for row in grammar.interpreted(markdown, config):
            written = [catalog.find(value) for _, _, values in row['annotations'] for value in values]
            subs = [level for level in written if level] if row['annotations'] else known.get(row['id'], [])
            self.levels[row['id']] = [*subs, *dict.fromkeys(Level(level.category) for level in subs), Level()]

    def _section(self, inside):
        """Rows of the common section, by heading. The first part has no name: it is general."""
        names = {plain(label) for label in load_grammar()._EXTRA_LABELS['test_data']}
        parts, depth = [], 0
        for index, line in enumerate(self.lines):
            heading = None if index in inside else HEADING.match(line)
            if heading and depth and len(heading[1]) <= depth:
                break
            if heading and not depth and plain(heading[2]) in names:
                depth = len(heading[1])
                parts.append(('', [index]))
            elif heading and depth:
                parts.append((heading[2], [index]))
            elif depth:
                parts[-1][1].append(index)
        return parts


def section_data(lines):
    """Data of one part of the common section: bullets, notes and tables of purpose and accounts."""
    result, text, table = [], [], []
    for line in lines[1:]:
        (table if line.lstrip().startswith('|') else text).append(line)
    for entry in load_grammar().entries(text):
        caption = re.match(r'\*\*(.{1,118}?)\.\*\*\s+(.+)', entry['value'], re.DOTALL)
        label, value = caption.groups() if caption and not entry['label'] else (entry['label'], entry['value'])
        result.append(Datum(label, value))
    for line in table[2:]:
        purpose, *cells = [cell.strip() for cell in line.strip().strip('|').split('|')]
        for value in re.split(r'<br\s*/?>', ' · '.join(filter(None, cells)), flags=re.IGNORECASE):
            if value.strip():
                result.append(Datum(purpose, value.strip()))
    return result


def introduction(lines):
    """The paragraph that opens the common section. It talks about the section, so it is not a datum."""
    opening = '\n'.join(lines[1:]).strip().split('\n\n')[0]
    is_list = load_grammar()._LIST_ITEM.match(opening) or opening.startswith('|')
    return '' if is_list or addresses(opening) or FILE.search(opening) else ' '.join(opening.split())


def join(level_data, new):
    """Add a datum to a level once. The same account with another purpose keeps both."""
    same = next((datum for datum in level_data if datum.value == new.value or addresses(datum.value) & addresses(new.value)), None)
    if same is None:
        level_data.append(new)
        return new
    if new.label and plain(new.label) not in plain(f'{same.label} {same.value}'):
        same.value += f'\n- También: {new.label}'
        same.saved = False
    return same


def segments(line):
    """The bullet and the name of a line, and its parts with the dots between them."""
    match = LINE.match(line)
    return match['bullet'] + (match['label'] or ''), match['label'] or '', DOT.split(match['body'])


def alone(line, value):
    """Whether a value is a part of its line, and not a word of a sentence."""
    return any(canonical(clean(part)) == value for part in segments(line)[2][::2])


def without(line, value):
    """The line without the part that is only this value."""
    head, _, parts = segments(line)
    index = next(i for i in range(0, len(parts), 2) if canonical(clean(parts[i])) == value)
    # Its dot goes with it: the one before, or the one after when it was the first part.
    start = max(0, index - 1)
    del parts[start:start + 2]
    return (head + ''.join(parts)).rstrip()


def propose(phases, catalog):
    """Fill the shared levels and write the documents again. Returns (moves, levels, documents, pending)."""
    levels = {level: list(data) for level, data in catalog.data.items()}
    placed, pending = defaultdict(set), []
    for phase in phases:
        for name, rows in phase.section:
            level = catalog.find(name) if name else Level()
            lines = [phase.lines[row] for row in rows]
            data = section_data(lines)
            if level is None:
                if data:
                    pending.append(f'- {phase.name}: «{name}» no es ninguna categoría. Su parte se queda en el texto.')
                continue
            if not name and (opening := introduction(lines)):
                del data[0]
                pending.append(f'- {phase.name}: la introducción del apartado común no se propone como dato: «{opening}»')
            for datum in data:
                join(levels.setdefault(level, []), datum)
            placed[phase.name].update(rows)
    inherited = {(phase.name, req_id): phase.levels[req_id] for phase in phases for req_id in phase.blocks}
    uses = defaultdict(lambda: defaultdict(list))
    for phase in phases:
        for req_id, rows in phase.blocks.items():
            for row in rows:
                for value in addresses(phase.lines[row]):
                    if alone(phase.lines[row], value):
                        uses[value][phase.name, req_id].append(phase.lines[row])
    for value, users in uses.items():
        # A value that already has a place is not proposed again, even if some requirement cannot reach it.
        found = [datum for data in levels.values() for datum in data if value in addresses(datum.value)]
        if not found and len(users) > 1:
            seen = [line for lines in users.values() for line in lines]
            people = Counter(filter(None, (Datum('', segments_text(line)).who for line in seen))).most_common(1)
            labels = Counter(filter(None, (clean(segments(line)[1]) for line in seen))).most_common(1)
            name = (people or labels) if '@' in value else (labels or people)
            datum = Datum(name[0][0] if name else 'Cuenta' if '@' in value else 'Enlace', f'`{value}`')
            levels.setdefault(catalog.choose(users, inherited), []).append(datum)
            found = [datum]
        for datum in found:
            datum.users = sorted({*datum.users, *users})
    documents = {phase.name: rewrite(phase, levels, placed[phase.name]) for phase in phases}
    moves = {level: fresh for level, data in levels.items() if (fresh := [datum for datum in data if not datum.saved])}
    return moves, levels, documents, pending


def segments_text(line):
    return ''.join(segments(line)[2])


def rewrite(phase, levels, dropped):
    """Write a document again. Only test data change, and an empty block or section goes away."""
    lines = [None if index in dropped else line for index, line in enumerate(phase.lines)]
    for req_id, rows in phase.blocks.items():
        for row in rows:
            for value in sorted(addresses(lines[row])):
                level, datum = next(((level, datum) for level in phase.levels[req_id] for datum in levels.get(level, [])
                                     if value in addresses(datum.value)), (None, None))
                if datum is None or not alone(lines[row], value):
                    continue
                lines[row] = without(lines[row], value)
                head, label, parts = segments(lines[row])
                if clean(''.join(parts)):
                    continue
                same = [other for other in levels[level] if plain(other.label) == plain(datum.label)]
                if clean(label) and plain(clean(label)) == plain(datum.label) and len(same) == 1:
                    lines[row] = None  # It is inherited with the same name.
                    break
                # Among several accounts the requirement still has to say which one is its own.
                lines[row] = f'{head.rstrip()} {datum.who or value.split("@")[0]}'
        if rows and not any(lines[row] and clean(segments_text(lines[row])) for row in rows):
            for row in rows:
                lines[row] = None
    ending = '\r\n' if '\r\n' in phase.markdown else '\n'
    text = ending.join(line for line in lines if line is not None)
    return text + ending if phase.markdown.endswith('\n') else text


def lost(phases, levels, documents, payloads, catalog):
    """Addresses that a requirement had and would no longer find, in its text or above it."""
    result = []
    for phase, payload in zip(phases, payloads):
        after = Phase(phase.name, documents[phase.name], payload, catalog)
        for req_id, rows in phase.blocks.items():
            had = set().union(*(addresses(phase.lines[row]) for row in rows))
            has = set().union(*(addresses(after.lines[row]) for row in after.blocks[req_id]))
            above = set().union(*(addresses(datum.value) for level in phase.levels[req_id] for datum in levels.get(level, [])))
            result += [(phase.name, req_id, value) for value in sorted(had - has - above)]
        for name, rows in phase.section:
            kept = set().union(*(addresses(datum.value) for data in levels.values() for datum in data), addresses(documents[phase.name]))
            result += [(phase.name, name, value) for row in rows for value in sorted(addresses(phase.lines[row]) - kept)]
    return result


def changes_of(moves):
    """The argument of set_requirement_discovery_test_data, one change per level."""
    return [{**level.target(), 'mode': 'add', 'entries': [
        {'group': 1, 'label': datum.label, 'value': datum.value} for datum in moves[level]]} for level in sorted(moves)]


def report(moves, levels, catalog, phases, pending):
    lines = ['# Datos que suben de nivel', '']
    for level in sorted(moves):
        lines += [f'## {catalog.names[level]}', '']
        for datum in moves[level]:
            lines.append(f"- **{datum.label or 'Nota'}:** " + datum.value.replace('\n', '\n  '))
            if datum.users:
                lines.append(f"  Estaba en {', '.join(' '.join(user) for user in datum.users)}.")
        if len(moves[level]) > MAX_ENTRIES:
            lines += ['', f'Son más de {MAX_ENTRIES}: revisa cuáles hacen falta.']
        lines.append('')
    lines += ['# Para decidir a mano', '', *pending]
    whole, files, foreign = defaultdict(set), defaultdict(set), []
    shared = {value: level for level, data in levels.items() for datum in data for value in addresses(datum.value)}
    for phase in phases:
        for req_id, rows in phase.blocks.items():
            for row in rows[1:]:
                line, user = phase.lines[row].strip(), f'{phase.name} {req_id}'
                for name in FILE.findall(line):
                    files[name].add(user)
                if line and not addresses(line):
                    whole[line].add(user)
                foreign += [f'- {user} usa `{value}`, que está en {catalog.names[shared[value]]}. Conserva su copia, o clasifica el caso ahí.'
                            for value in sorted(addresses(line)) if value in shared and shared[value] not in phase.levels[req_id]]
    lines += foreign
    lines += [f"- `{name}` se nombra en {', '.join(sorted(users))}." for name, users in sorted(files.items()) if len(users) > 1]
    lines += [f"{line}\n  Se repite entero en {', '.join(sorted(users))}." for line, users in sorted(whole.items()) if len(users) > 1]
    return '\n'.join(lines) + '\n'


def main(arguments=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--phase', nargs=2, action='append', required=True, type=Path, metavar=('MARKDOWN', 'JSON'))
    parser.add_argument('--output', type=Path, required=True)
    options = parser.parse_args(arguments)
    payloads = [json.loads(reading.read_text(encoding='utf-8')) for _, reading in options.phase]
    catalog = Catalog(payloads)
    phases = [Phase(markdown.stem, markdown.read_bytes().decode('utf-8'), payload, catalog)
              for (markdown, _), payload in zip(options.phase, payloads)]
    moves, levels, documents, pending = propose(phases, catalog)
    if missing := lost(phases, levels, documents, payloads, catalog):
        print('Se perderían datos. No se escribió nada.', *(' · '.join(item) for item in missing), sep='\n', file=sys.stderr)
        return 1
    options.output.mkdir(parents=True, exist_ok=True)
    (options.output / 'changes.json').write_text(
        json.dumps(changes_of(moves), ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    (options.output / 'report.md').write_text(report(moves, levels, catalog, phases, pending), encoding='utf-8')
    for name, text in documents.items():
        (options.output / f'{name}.md').write_bytes(text.encode('utf-8'))
    print(f'{sum(map(len, moves.values()))} datos suben de nivel y ningún correo o enlace se pierde. '
          f'Revisa {options.output / "report.md"}.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
