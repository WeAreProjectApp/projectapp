"""From one long text to cases, and the way back. Both prove themselves before they end.

``inspect`` only reads the old form, so it also runs before the new tables exist. ``convert`` writes what
``inspect`` saw and reads it again: if anything is missing or different, nothing is saved. ``restore``
writes the old form with the latest of everything, for whoever has to install the previous version. Each one
leaves a note of who has the last word since then, so none of them steps on something newer.

The old form is the text of the proposal, the lists of ``RequirementTestData`` and the code that each label
names. Nobody else reads or writes it, and it leaves with the possibility of going back.
"""
import re
from dataclasses import dataclass, field
from hashlib import sha256
from types import SimpleNamespace

from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from content.services import discovery_document as document
from content.services import proposal_requirements_grammar as grammar

STATE = 'requirement_cases'
CONVERTED, RESTORED = 'converted', 'restored'
_TABLES = {
    'accounts': ('ContractSignatureEvidence', 'RequirementAssignment', 'RequirementCase', 'RequirementCaseVersion',
                 'RequirementCatalog', 'RequirementCategoryEvent', 'RequirementDatum', 'RequirementSection',
                 'RequirementSignedCopy', 'RequirementTestData'),
    'content': ('BusinessProposal', 'Document', 'ProposalChangeLog'),
}
_LEVELS = ('catalog', 'category', 'subcategory')
_INTERNAL_LINE = re.compile(r'^\W*(?:notas? internas?|internal notes?)\b', re.IGNORECASE)


class ConversionError(Exception):
    """Something would be lost or read differently. It names where, never the text."""

    def __init__(self, reading):
        self.reading = reading
        super().__init__(f"Propuesta {reading.proposal.pk}: {'; '.join(reading.problems)}")


class NewerOldForm(Exception):
    """The previous version wrote after going back, and that has not become cases yet."""

    def __init__(self, what):
        super().__init__(f'La versión anterior cambió {what} después de volver. Corre primero «requirement_cases convert».')


@dataclass
class Reading:
    """What the text of one proposal becomes, and everything somebody has to know about it."""

    proposal: object
    revision: str
    markdown: str
    signed_at: object = None
    parts: dict = field(default_factory=lambda: {'cases': [], 'sections': [], 'scaffolding': []})
    in_text: int = 0
    saved: int = 0
    apart: list = field(default_factory=list)
    warnings: list = field(default_factory=list)
    problems: list = field(default_factory=list)


def tables(registry=None):
    """The models of a migration, or the ones in use."""
    if registry is None:
        from django.apps import apps as registry
    return SimpleNamespace(**{name: registry.get_model(app, name) for app, names in _TABLES.items() for name in names})


def _text_of(proposal):
    content = proposal.requirements_discovery or {}
    return content.get('schema_version', grammar.SCHEMA_VERSION), content.get('markdown', '')


def _text_revision(version, markdown):
    """The fingerprint that the history and the references already quote."""
    return sha256(f'{version}\0{markdown}'.encode()).hexdigest() if markdown else ''


def _old_form(t, proposal):
    """Fingerprint of what only the previous version writes: its text and its data. Both versions share the labels."""
    return document.digest([_text_of(proposal), list(
        t.RequirementTestData.objects.filter(proposal=proposal).order_by('req_id').values_list('req_id', 'entries'))])


def _old_levels(t, catalog):
    rows = t.RequirementTestData.objects.filter(_of_catalog(catalog)).order_by('catalog', 'category', 'subcategory')
    return document.digest([list(row) for row in rows.values_list('catalog', 'category', 'subcategory', 'entries')])


def _of_catalog(catalog):
    return Q(catalog=catalog) | Q(category__catalog=catalog) | Q(subcategory__category__catalog=catalog)


def _facts(entries):
    return [(entry['group'], entry['label'], entry['value'], entry.get('password_encrypted', '')) for entry in entries]


def _lines_with(markdown, words):
    """The first rows that hold some words, to look for them without showing what they say."""
    found = [number for number, row in enumerate(markdown.splitlines(), 1) if document.words(row).keys() & words]
    return ', '.join(map(str, found[:5]))


# ── Looking ──

def inspect(t, proposal, config):
    """Read the old form of one proposal and say what it becomes. It writes nothing."""
    from accounts.services.requirement_test_data import exposed
    from content.services.discovery_categories import signed_since

    version, markdown = _text_of(proposal)
    reading = Reading(proposal, _text_revision(version, markdown), markdown,
                      signed_at=signed_since(proposal, documents=t.Document, evidence=t.ContractSignatureEvidence))
    # A case without some of its parts is unfinished, not lost: the team completes it whenever it wants.
    issues = grammar.diagnose(markdown, grammar.category_grammar(config))['diagnostics']
    broken = [issue for issue in issues if issue['rule'] not in grammar.UNFINISHED]
    if broken:
        reading.problems = [f"{issue['requirement_id'] or 'el documento'}, renglón {issue['line']}: {issue['message']}" for issue in broken]
        return reading
    reading.warnings = [f"{issue['requirement_id']} · renglón {issue['line']}: {issue['message']}" for issue in issues]
    reading.parts = grammar.parts(markdown, config)
    kept = dict(t.RequirementTestData.objects.filter(proposal=proposal).values_list('req_id', 'entries'))
    for case in reading.parts['cases']:
        code, in_text = case['code'], case['test_data']
        reading.in_text += len(in_text)
        reading.apart += [f'{code} · renglón {line}, sin campo → notas internas' for line in case['apart']]
        if code in kept:
            case['test_data'] = kept.pop(code)
            reading.saved += len(case['test_data'])
            _hide(reading, case, in_text)
        if exposed([*case['test_data'], *in_text]):
            reading.warnings.append(f'{code} · parece que tiene una contraseña a la vista')
    reading.warnings += _internal_lines(reading)
    reading.warnings += [f'{code} · la lista de datos se corta en un nombre de campo' for code in _cut(markdown, config)]
    labelled = set(t.RequirementAssignment.objects.filter(proposal=proposal).values_list('req_id', flat=True))
    orphans = (labelled | kept.keys()) - {case['code'] for case in reading.parts['cases']}
    reading.warnings += [f'{code} · tiene etiquetas o datos y ya no está en el texto: no se convierte' for code in sorted(orphans)]
    if state_of(t, proposal) is None:
        reading.warnings += _after_signing(t, reading)
    _check(reading, config)
    return reading


def _hide(reading, case, in_text):
    """Data of the text that saved ones had replaced. Nobody used them, and they are still somebody's words."""
    known = [(entry['label'], entry['value']) for entry in case['test_data']]
    hidden = [entry for entry in in_text if (entry['label'], entry['value']) not in known]
    if hidden:
        rows = '\n'.join(f"- {': '.join(filter(None, (entry['label'], entry['value'])))}" for entry in hidden)
        note = f'Datos de prueba que traía el documento y ya no se usaban:\n{rows}'
        case['internal_notes'] = '\n\n'.join(filter(None, (case['internal_notes'], note)))
        reading.apart.append(f"{case['code']} · {len(hidden)} datos del texto, ocultos por los guardados → notas internas")


def _internal_lines(reading):
    """A note for the team inside a field or its data is read by the client. Only the team can say where it belongs."""
    apart = {case['code']: {row.strip() for name in ('internal_notes', 'scope', 'verification') for row in case[name].split('\n')}
             for case in reading.parts['cases']}
    return [f'{code} · renglón {number}: una nota interna que el cliente lee'
            for code, rows in grammar.requirement_rows(reading.markdown) for number, row in rows
            if _INTERNAL_LINE.match(row) and row.strip() not in apart[code]]


def _cut(markdown, config):
    return [case['id'] for case in grammar.cases(markdown, config) if case['cut_by']]


def _after_signing(t, reading):
    """A text that moved after a signature is not the one that was signed. Whoever converts has to know."""
    last = _last_change(t, reading.proposal)
    if last and last.new_value and last.new_value != reading.revision:
        return ['el texto no es el último que anotó el historial']
    if last and reading.signed_at and last.created_at > reading.signed_at:
        return ['el texto cambió después de la firma o del anexo']
    return []


def _last_change(t, proposal):
    return t.ProposalChangeLog.objects.filter(proposal=proposal, field_name='requirements_discovery').order_by('-pk').first()


def _check(reading, config):
    """Every word has a place, every column holds its value and the document reads back the same."""
    parts, lang = reading.parts, reading.proposal.language
    if lost := document.unplaced(reading.markdown, parts):
        reading.problems.append(f'{sum(lost.values())} palabras sin casa, renglones {_lines_with(reading.markdown, lost.keys())}')
    for case in parts['cases']:
        for name, limit in (('title', 300), ('module', 300), ('priority', 120)):
            if len(case[name]) > limit:
                reading.problems.append(f"{case['code']}: {document.TEAM_PARTS.get(name) or document.PARTS[name]} pasa de {limit} caracteres")
        if any(len(entry['label']) > 120 for entry in case['test_data']):
            reading.problems.append(f"{case['code']}: el nombre de un dato pasa de 120 caracteres")
    if any(len(section['title']) > 500 for section in parts['sections']):
        reading.problems.append('un título pasa de 500 caracteres')
    for problem in document.unreadable(parts, config, lang=lang):
        reading.problems.append(f"{problem['code']}: el documento se leería distinto, renglón "
                                f"{_lines_with(reading.markdown, document.words(problem['row']).keys()) or '—'}")


# ── Converting ──

def _last_note(t, proposal):
    return t.ProposalChangeLog.objects.filter(proposal=proposal, field_name=STATE).order_by('-pk').first()


def state_of(t, proposal):
    """Whether the cases or the old form have the last word for a proposal. None: it was never converted."""
    last = _last_note(t, proposal)
    return last and last.new_value


def untouched(t, proposal):
    """Whether a proposal went back and nobody wrote on it with the previous version. Its cases still have the last word."""
    last = _last_note(t, proposal)
    return bool(last and last.new_value == RESTORED and last.old_value == _old_form(t, proposal))


def _last_event(t, catalog):
    return t.RequirementCategoryEvent.objects.filter(catalog=catalog, action__in=(CONVERTED, RESTORED)).order_by('-pk').first()


def _levels_untouched(t, catalog):
    last = _last_event(t, catalog)
    return bool(last and last.action == RESTORED and last.detail.get('old_form') == _old_levels(t, catalog))


def _note(t, proposal, state, fingerprint, description):
    t.ProposalChangeLog.objects.create(proposal=proposal, change_type='updated', actor_type='system', field_name=STATE,
                                       old_value=fingerprint, new_value=state, description=description)


def pending(t):
    """The proposals whose old text has not become cases, or came back to have the last word."""
    return [proposal for proposal in t.BusinessProposal.objects.exclude(requirements_discovery={}).order_by('pk')
            if _text_of(proposal)[1] and state_of(t, proposal) != CONVERTED]


@transaction.atomic
def convert(t=None, config=None):
    """Turn every pending text into cases, all of them or none. Doing it twice changes nothing."""
    t, done = t or tables(), []
    for proposal in pending(t):
        if untouched(t, proposal):
            _join_labels(t, proposal)
            _note(t, proposal, CONVERTED, _text_revision(*_text_of(proposal)), 'Los casos conservan la última palabra: nadie cambió el texto anterior.')
            continue
        if config is None:
            # An empty database never asks for the guide, whose table may still have to change.
            from content.services.proposal_requirements_guide import current_grammar
            config = current_grammar()
        reading = inspect(t, proposal, config)
        if reading.problems:
            raise ConversionError(reading)
        known = t.RequirementCase.objects.filter(proposal=proposal).exists()
        (_read_again if known else _create)(t, reading)
        _join_labels(t, proposal)
        if not known:
            _prove(t, reading, config)
        _note(t, proposal, CONVERTED, reading.revision, 'El levantamiento pasó de un solo texto a casos.')
        done.append(reading)
    _convert_levels(t)
    return done


def _create(t, reading):
    proposal, parts = reading.proposal, reading.parts
    last = _last_change(t, proposal)
    when = last.created_at if last else timezone.now()
    if reading.signed_at:
        version, markdown = _text_of(proposal)
        t.RequirementSignedCopy.objects.get_or_create(proposal=proposal, revision=reading.revision, defaults={
            'signed_at': reading.signed_at, 'schema_version': version, 'markdown': markdown})
    t.RequirementSection.objects.bulk_create(t.RequirementSection(proposal=proposal, **row) for row in parts['sections'])
    t.RequirementCase.objects.bulk_create(t.RequirementCase(
        proposal=proposal, **{name: case[name] for name in ('code', 'position', 'internal_notes', *document.TEAM)}) for case in parts['cases'])
    ids = dict(t.RequirementCase.objects.filter(proposal=proposal).values_list('code', 'pk'))
    t.RequirementCaseVersion.objects.bulk_create(t.RequirementCaseVersion(
        case_id=ids[case['code']], number=1, created_at=when, changed_at=when,
        **{name: case[name] for name in document.CONTENT}) for case in parts['cases'])
    versions = dict(t.RequirementCaseVersion.objects.filter(case__proposal=proposal).values_list('case__code', 'pk'))
    # Without the manager that marks a change: a case keeps the date of the document it comes from.
    t.RequirementDatum._base_manager.bulk_create(
        t.RequirementDatum(case_version_id=versions[case['code']], **row) for case in parts['cases'] for row in _rows(case['test_data']))


def _rows(entries):
    return [{'position': position, 'group': group, 'label': label, 'value': value, 'password_encrypted': password}
            for position, (group, label, value, password) in enumerate(_facts(entries))]


def _join_labels(t, proposal):
    """The labels that the previous version wrote name a code. Give them the case it belongs to."""
    for code, pk in t.RequirementCase.objects.filter(proposal=proposal, withdrawn_at=None).values_list('code', 'pk'):
        t.RequirementAssignment.objects.filter(proposal=proposal, req_id=code, case=None).update(case=pk)


def _saved(t, proposal):
    """What the tables say of a proposal, read without any of the services."""
    fields = ('case__code', 'case__position', *document.CONTENT, *(f'case__{name}' for name in (*document.TEAM, 'internal_notes')))
    data = {}
    for code, *row in t.RequirementDatum.objects.filter(case_version__case__proposal=proposal).order_by('position', 'pk').values_list(
            'case_version__case__code', 'group', 'label', 'value', 'password_encrypted'):
        data.setdefault(code, []).append(dict(zip(('group', 'label', 'value', 'password_encrypted'), row)))
    cases = [{name.removeprefix('case__'): value for name, value in row.items()}
             for row in t.RequirementCaseVersion.objects.filter(case__proposal=proposal).order_by('case__position').values(*fields)]
    return {
        'cases': [{**case, 'test_data': data.get(case['code'], [])} for case in cases],
        'sections': list(t.RequirementSection.objects.filter(proposal=proposal).order_by('position').values('position', 'level', 'title', 'body')),
        'scaffolding': [],
    }


def _prove(t, reading, config):
    """Compare what was saved with the original, read by the reader that people had until now."""
    proposal, saved = reading.proposal, {**_saved(t, reading.proposal), 'scaffolding': reading.parts['scaffolding']}
    today = grammar.cases(reading.markdown, config)
    if [case['id'] for case in today] != [case['code'] for case in saved['cases']]:
        reading.problems.append('los casos no son los mismos, o cambió su orden')
    for before, after, expected in zip(today, saved['cases'], reading.parts['cases']):
        if any(before[name] != after[name] for name in document.CONTENT):
            reading.problems.append(f"{after['code']}: no dice lo mismo que antes")
        if _facts(after['test_data']) != _facts(expected['test_data']):
            reading.problems.append(f"{after['code']}: sus datos de prueba no son los mismos")
    if lost := document.unplaced(reading.markdown, saved):
        reading.problems.append(f'{sum(lost.values())} palabras sin casa, renglones {_lines_with(reading.markdown, lost.keys())}')
    again = grammar.parts(document.write(saved, config, lang=proposal.language), config)
    if document.revision(again) != document.revision(saved):
        reading.problems.append('el documento que sale de los casos no se lee igual')
    codes = {case['code'] for case in saved['cases']}
    labels = t.RequirementAssignment.objects.filter(proposal=proposal, req_id__in=codes)
    if any(case_code != code for code, case_code in labels.values_list('req_id', 'case__code')):
        reading.problems.append('las etiquetas no son las mismas')
    if reading.problems:
        raise ConversionError(reading)


def _convert_levels(t):
    """Give each shared datum its own row. A level is converted once and then only its rows count."""
    pending = {}
    for row in t.RequirementTestData.objects.filter(proposal=None).select_related('category', 'subcategory__category'):
        catalog = row.catalog_id or (row.category.catalog_id if row.category_id else row.subcategory.category.catalog_id)
        pending.setdefault(catalog, []).append(row)
    last = {catalog: event and event.action for catalog in t.RequirementCatalog.objects.all() for event in [_last_event(t, catalog)]}
    restored = {catalog.pk for catalog, state in last.items() if state == RESTORED}
    for catalog, state in last.items():
        if state == CONVERTED or catalog.pk not in pending.keys() | restored:
            continue
        if _levels_untouched(t, catalog):
            t.RequirementCategoryEvent.objects.create(catalog=catalog, action=CONVERTED, detail={})
            continue
        owners = [({f'{name}_id': getattr(row, f'{name}_id') for name in _LEVELS if getattr(row, f'{name}_id')}, row.entries)
                  for row in pending.get(catalog.pk, [])]
        if catalog.pk in restored:
            _levels_again(t, catalog, owners)
        else:
            t.RequirementDatum.objects.bulk_create(t.RequirementDatum(**owner, **row) for owner, entries in owners for row in _rows(entries))
        for owner, entries in owners:
            kept = t.RequirementDatum.objects.filter(**owner).order_by('position', 'pk').values('group', 'label', 'value', 'password_encrypted')
            if _facts(kept) != _facts(entries):
                raise ValueError(f'Catálogo {catalog.pk}: los datos de un nivel no son los mismos.')
        t.RequirementCategoryEvent.objects.create(catalog=catalog, action=CONVERTED, detail={})


# ── Going back, and forward again ──

def _store_again(t, owner, entries):
    """Give each datum the row it had, by its number or because it says the same. Whoever points to it does not lose it."""
    from accounts.services.requirement_test_data import store

    saved = list(t.RequirementDatum.objects.filter(**owner).order_by('position', 'pk').values(
        'pk', 'group', 'label', 'value', 'password_encrypted'))
    rows = dict(zip((str(row['pk']) for row in saved), _facts(saved)))
    entries = [{**entry, 'id': str(entry.get('id', '')).removeprefix('d')} for entry in entries]
    free = {pk: facts for pk, facts in rows.items() if pk not in {entry['id'] for entry in entries}}
    for entry, facts in zip(entries, _facts(entries)):
        if entry['id'] not in rows and (same := next((pk for pk in free if free[pk] == facts), None)):
            entry['id'] = same
            del free[same]
    store(owner, entries)


def _read_again(t, reading):
    """The previous version had the last word: match its text with the cases and keep what it could not see."""
    from accounts.services import requirement_cases as cases

    proposal, current = reading.proposal, cases.of(reading.proposal)
    notes = {case['code']: case['internal_notes'] for case in current['cases']}
    for case in reading.parts['cases']:
        saved, extra = notes.get(case['code'], ''), case['internal_notes']
        case['internal_notes'] = saved if extra in saved else '\n\n'.join(filter(None, (saved, extra)))
    difference = cases.compare(current, reading.parts)
    if cases.changes_anything(difference):
        cases.replace(proposal, current, reading.parts, None)
        cases.record(proposal, None, current, reading.parts, difference)
    versions = {case['code']: case['version'] for case in cases.of(proposal)['cases']}
    for case in reading.parts['cases']:
        _store_again(t, {'case_version_id': versions[case['code']]}, case['test_data'])


def _levels_again(t, catalog, owners):
    kept = {tuple(owner.items()): entries for owner, entries in owners}
    for owner in _owners(t, catalog) | kept.keys():
        _store_again(t, dict(owner), kept.get(owner, []))


def _owners(t, catalog):
    """Every level of a catalog that has data, as the keys that name it."""
    found = set()
    for name, path in zip(_LEVELS, ('catalog', 'category__catalog', 'subcategory__category__catalog')):
        found |= {((f'{name}_id', pk),) for pk in t.RequirementDatum.objects.filter(**{path: catalog}).values_list(f'{name}_id', flat=True)}
    return found


def _old_entries(rows):
    """Data the way the previous version keeps them."""
    return [{'id': f"d{row['pk']}", 'group': row['group'], 'label': row['label'], 'value': row['value'],
             **({'password_encrypted': row['password_encrypted']} if row['password_encrypted'] else {})} for row in rows]


@transaction.atomic
def restore(config=None):
    """Write the old form with the latest of everything. The cases stay where they are, and repeating it changes nothing."""
    from accounts.services import requirement_cases as cases
    from content.services.proposal_requirements_guide import current_grammar

    t, config, done = tables(), config or current_grammar(), []
    with_cases = t.BusinessProposal.objects.filter(cases.discovered())
    for proposal in (with_cases | t.BusinessProposal.objects.exclude(requirements_discovery={})).order_by('pk'):
        before, state = _old_form(t, proposal), state_of(t, proposal)
        if state is None and _text_of(proposal)[1]:
            # It never became cases, so the old form is the only one there is.
            continue
        if state == RESTORED and not untouched(t, proposal):
            raise NewerOldForm(f'la propuesta {proposal.pk}')
        written = _restore_text(proposal, cases.of(proposal), config)
        _restore_data(t, proposal, config)
        for label in t.RequirementAssignment.objects.filter(case__proposal=proposal, proposal=None).select_related('case'):
            t.RequirementAssignment.objects.filter(pk=label.pk).update(proposal=proposal, req_id=label.case.code)
        if state != RESTORED or _old_form(t, proposal) != before:
            _note(t, proposal, RESTORED, _old_form(t, proposal), 'Se rehízo el texto del levantamiento para volver a la versión anterior.')
        done.append((proposal, written))
    for catalog in t.RequirementCatalog.objects.all():
        last, before = _last_event(t, catalog), _old_levels(t, catalog)
        if last is None and t.RequirementTestData.objects.filter(_of_catalog(catalog)).exists():
            continue
        again = bool(last and last.action == RESTORED)
        if again and not _levels_untouched(t, catalog):
            raise NewerOldForm('los datos de prueba de un nivel')
        _restore_levels(t, catalog)
        if not again or _old_levels(t, catalog) != before:
            t.RequirementCategoryEvent.objects.create(catalog=catalog, action=RESTORED, detail={'old_form': _old_levels(t, catalog)})
    return done


def _restore_text(proposal, current, config):
    """Where nothing changed, the text keeps its bytes."""
    _, markdown = _text_of(proposal)
    if markdown and document.revision(grammar.parts(markdown, config)) == document.revision(current):
        return False
    proposal.requirements_discovery = {
        'schema_version': grammar.SCHEMA_VERSION, 'markdown': document.write(current, config, lang=proposal.language),
    } if current['cases'] else {}
    proposal.save(update_fields=['requirements_discovery'])
    return True


def _restore_data(t, proposal, config):
    """A case without data stays «saved and empty», so that the ones its old text had do not come back."""
    _, markdown = _text_of(proposal)
    in_text = {case['id']: case['test_data'] for case in grammar.cases(markdown, config)}
    old = dict(t.RequirementTestData.objects.filter(proposal=proposal).values_list('req_id', 'entries'))
    saved = _data_by(t.RequirementDatum.objects.filter(case_version__case__proposal=proposal), 'case_version__case__code')
    for code, text in in_text.items():
        entries = saved.get(code, [])
        if _facts(old.get(code, text)) != _facts(entries):
            t.RequirementTestData.objects.update_or_create(proposal=proposal, req_id=code, defaults={'entries': entries})
    t.RequirementTestData.objects.filter(proposal=proposal).exclude(req_id__in=in_text).delete()


def _data_by(rows, key):
    result = {}
    for row in rows.order_by('position', 'pk').values(key, 'pk', 'group', 'label', 'value', 'password_encrypted'):
        result.setdefault(row[key], []).extend(_old_entries([row]))
    return result


def _restore_levels(t, catalog):
    for name, path in zip(_LEVELS, ('catalog', 'category__catalog', 'subcategory__category__catalog')):
        saved = _data_by(t.RequirementDatum.objects.filter(**{path: catalog}), f'{name}_id')
        old = {getattr(row, f'{name}_id'): row for row in t.RequirementTestData.objects.filter(**{path: catalog})}
        for pk, entries in saved.items():
            if pk not in old or _facts(old[pk].entries) != _facts(entries):
                t.RequirementTestData.objects.update_or_create(**{f'{name}_id': pk}, defaults={'entries': entries})
        t.RequirementTestData.objects.filter(pk__in=[row.pk for pk, row in old.items() if pk not in saved]).delete()
