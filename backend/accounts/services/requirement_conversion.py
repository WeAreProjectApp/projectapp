"""From one long text to cases, and the way back. Both prove themselves before they end.

``inspect`` only reads the previous form, so it also runs before the new tables exist. ``convert`` writes what
``inspect`` saw and reads it again: if anything is missing or different, nothing is saved. ``restore`` writes the
previous form with the latest of everything, for whoever has to install the previous version. ``catch_up`` runs at
the end of every ``migrate``, so nobody has to remember that the previous version was in use for a while.

``requirement_forms`` says which form changed since both said the same. If only one did, it has the last word. If
both did, nothing is written until a person says which one stays.
"""
import logging
import re
from collections import Counter
from dataclasses import asdict, dataclass, field
from hashlib import sha256

from django.db import transaction
from django.utils import timezone

from accounts.services import requirement_forms as forms
from accounts.services.requirement_forms import CONVERTED, RESTORED, facts
from content.services import discovery_document as document
from content.services import proposal_requirements_grammar as grammar

logger = logging.getLogger(__name__)
PREVIOUS, CASES = 'previous', 'cases'
TEXTS, ORDER, UNREADABLE = 'los textos que no son casos', 'el orden de los casos', 'el texto, que no se puede leer'
_HIDDEN = 'Datos de prueba que traía el documento y ya no se usaban:'
_INTERNAL_LINE = re.compile(r'^\W*(?:notas? internas?|internal notes?)\b', re.IGNORECASE)


class ConversionError(Exception):
    """Something would be lost or read differently. It names where, never the text."""

    def __init__(self, reading):
        self.reading = reading
        super().__init__(f"Propuesta {reading.proposal.pk}: {'; '.join(reading.problems)}")


class Clash(Exception):
    """Both forms changed since they last said the same, or one wrote over what a client approved. It names what is
    different, never what it says."""

    def __init__(self, subject, different, approved=()):
        self.subject, self.different, self.approved = subject, different, approved
        why = ('cambió con la versión anterior y también en ésta desde la última vez que decían lo mismo' if not approved
               else f"la versión anterior cambió lo que el cliente ya aprobó: {', '.join(approved)}. Lo aprobado sólo cambia con una versión nueva")
        super().__init__(f"{subject.name}: {why}. No se tocó ninguna de las dos. Son distintos: {', '.join(different)}.")


class Unconfirmed(Exception):
    """Nobody has seen what would be deleted, or not as it is now. It carries all of it, and the mark that confirms it."""

    def __init__(self, parts, seen):
        self.parts, self.seen = parts, seen
        super().__init__('Nothing was deleted: somebody has to see it first.')


@dataclass
class Part:
    """One of the things that are not alike, with everything that one of the forms has of it."""

    name: str
    text: str = ''
    # Each one says whether its password is ``lost`` with it and which cases it is ``used_by``.
    data: list = field(default_factory=list)
    notes: str = ''
    labels: list = field(default_factory=list)
    uses: list = field(default_factory=list)
    only_here: bool = False


@dataclass
class Reading:
    """What the text of one proposal becomes, and everything somebody has to know about it."""

    proposal: object
    revision: str
    markdown: str
    signed_at: object = None
    parts: dict = field(default_factory=lambda: {'cases': [], 'sections': [], 'passages': []})
    in_text: int = 0
    saved: int = 0
    apart: list = field(default_factory=list)
    warnings: list = field(default_factory=list)
    problems: list = field(default_factory=list)


def _text_revision(version, markdown):
    """The fingerprint that the history and the references already quote."""
    return sha256(f'{version}\0{markdown}'.encode()).hexdigest() if markdown else ''


def _lines_with(markdown, words):
    """The first rows that hold some words, to look for them without showing what they say."""
    found = [number for number, row in enumerate(markdown.splitlines(), 1) if document.words(row).keys() & words]
    return ', '.join(map(str, found[:5]))


# ── Looking ──

def inspect(t, proposal, config):
    """Read the old form of one proposal and say what it becomes. It writes nothing."""
    from accounts.services.requirement_test_data import exposed
    from content.services.discovery_categories import signed_since

    version, markdown = forms.text_of(proposal)
    reading = Reading(proposal, _text_revision(version, markdown), markdown,
                      signed_at=signed_since(proposal, documents=t.Document, evidence=t.ContractSignatureEvidence))
    # A case without some of its parts is unfinished, not lost: the team completes it whenever it wants.
    issues = grammar.diagnose(markdown, grammar.category_grammar(config))['diagnostics']
    broken = [issue for issue in issues if issue['rule'] not in grammar.UNFINISHED]
    if broken:
        reading.problems = [f"{issue['requirement_id'] or 'el documento'}, renglón {issue['line']}: {issue['message']}" for issue in broken]
        return reading
    reading.warnings = [f"{issue['requirement_id']} · renglón {issue['line']}: {issue['message']}" for issue in issues]
    reading.parts = document.read(markdown, config)
    kept = dict(t.RequirementTestData.objects.filter(proposal=proposal).values_list('req_id', 'entries'))
    for case in reading.parts['cases']:
        code, in_text = case['code'], case['test_data']
        case['in_text'] = in_text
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
    if forms.Discovery(t, proposal).last() is None:
        reading.warnings += _after_signing(t, reading)
    _check(reading, config)
    return reading


def _said(entries):
    return Counter((entry['label'], entry['value']) for entry in entries)


def _hide(reading, case, in_text):
    """Data of the text that saved ones had replaced. Nobody used them, and they are still somebody's words."""
    hidden = list((_said(in_text) - _said(case['test_data'])).elements())
    if hidden:
        rows = '\n'.join(f"- {': '.join(filter(None, entry))}" for entry in hidden)
        case['internal_notes'] = '\n\n'.join(filter(None, (case['internal_notes'], f'{_HIDDEN}\n{rows}')))
        case['hidden'] = len(hidden)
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


def _check_words(reading, cases, sections):
    """Every word of the text has a place. What was never in it, such as data saved apart, answers for none of them."""
    placed = []
    for case, read in zip(cases, reading.parts['cases']):
        data = (_said(read['in_text']) & _said(case['test_data'])).elements()
        before, _, after = case['internal_notes'].rpartition(_HIDDEN) if read.get('hidden') else (case['internal_notes'], '', '')
        placed.append({**case, 'internal_notes': before + after, 'test_data': [{'label': label, 'value': value} for label, value in data]})
    if lost := document.unplaced(reading.markdown, {**reading.parts, 'cases': placed, 'sections': sections}):
        reading.problems.append(f'{sum(lost.values())} palabras sin casa, renglones {_lines_with(reading.markdown, lost.keys())}')


def _check(reading, config):
    """Every word has a place, every column holds its value and the document reads back the same."""
    parts, lang = reading.parts, reading.proposal.language
    _check_words(reading, parts['cases'], parts['sections'])
    for case in parts['cases']:
        for name, limit in (('title', 300), ('module', 300), ('priority', 120)):
            if len(case[name]) > limit:
                reading.problems.append(f"{case['code']}: {document.TEAM_PARTS.get(name) or document.PARTS[name]} pasa de {limit} caracteres")
        if any(len(entry['label']) > 120 for entry in case['test_data']):
            reading.problems.append(f"{case['code']}: el nombre de un dato pasa de 120 caracteres")
    if any(len(section['title']) > 500 for section in parts['sections']):
        reading.problems.append('un título pasa de 500 caracteres')
    for problem in document.unreadable(parts, config, lang=lang):
        name = document.PARTS.get(problem['part']) or document.TEAM_PARTS[problem['part']]
        reading.problems.append(f"{problem['code']}: el documento leería distinto {name}, renglón "
                                f"{_lines_with(reading.markdown, document.words(problem['row']).keys()) or '—'}")


# ── Converting ──

def _guide(config=None):
    """The guide in force, read once and only if something needs it: an empty database may not have it yet."""
    def read():
        nonlocal config
        if config is None:
            from content.services.proposal_requirements_guide import current_grammar
            config = current_grammar()
        return config
    return read


@transaction.atomic
def convert(t=None, config=None):
    """Turn into cases whatever the previous version wrote, all of it or none. Doing it twice changes nothing."""
    guide = _guide(config)
    return [done for subject in forms.subjects(t or forms.tables()) if (done := _bring(subject, guide))]


@transaction.atomic
def keep(subject, side, seen='', config=None):
    """End a clash with the decision of a person. Both forms say the same afterwards, so what loses never comes back alone.

    It can be the last time that anybody reads what loses. So the first time it only tells it, with a mark, and it deletes
    when ``seen`` is that mark. If anything moved since then, it tells it again. Say whether there was something to decide.
    """
    guide = _guide(config)
    subject.lock()
    previous, both = forms.moved(subject)
    unlike, approved = compare(subject, guide()) if previous else ([], [])
    if not (both and unlike or approved or UNREADABLE in unlike):
        return False
    if side == PREVIOUS and UNREADABLE in unlike:
        raise ConversionError(inspect(subject.t, subject.proposal, guide()))
    if side == PREVIOUS and approved:
        raise Clash(subject, unlike, approved)
    parts = told(subject, CASES if side == PREVIOUS else PREVIOUS, unlike, guide(), leaving=True)
    now = forms.mark([side, subject.previous(), subject.cases(), [asdict(part) for part in parts]])[:12]
    if seen != now:
        raise Unconfirmed(parts, now)
    if side == PREVIOUS:
        _bring(subject, guide, decided=True)
    else:
        _send_back(subject, guide())
    return True


def told(subject, side, unlike, config, *, leaving=False):
    """Read everything that one form has of what is not alike. With ``leaving``, only what goes away if the other one stays."""
    if isinstance(subject, forms.Levels):
        return _told_levels(subject, side, unlike)
    if UNREADABLE in unlike:
        return _told_unreadable(subject) if side == PREVIOUS else []
    now, other = (_parts_of(subject, form, config) for form in (side, CASES if side == PREVIOUS else PREVIOUS))
    elsewhere, kept = {case['code']: case['internal_notes'] for case in other['cases']}, _passwords(case['test_data'] for case in other['cases'])
    labels, lonely, uses = _labels(subject, side), _labels(subject, side, only_here=True), _uses(subject) if side == CASES else {}
    found = []
    for case in (case for case in now['cases'] if case['code'] in unlike):
        code, notes, only_here = case['code'], case['internal_notes'], case['code'] not in elsewhere
        # The previous version knows nothing of the notes nor of the data in use, so a case that goes on keeps both.
        stays = leaving and side == CASES and not only_here
        found.append(Part(
            code, document.write({'cases': [case], 'sections': []}, config, lang=subject.proposal.language), _lost(case['test_data'], kept),
            notes='' if stays or leaving and notes in elsewhere.get(code, '') else notes,
            labels=(lonely if leaving and not only_here else labels).get(code, []), uses=[] if stays else uses.get(code, []), only_here=only_here))
    if ORDER in unlike:
        found.append(Part(ORDER, ', '.join(case['code'] for case in now['cases'])))
    if TEXTS in unlike:
        found.append(Part(TEXTS, document.write({'cases': [], 'sections': now['sections']}, config)))
    return found


def _parts_of(subject, side, config):
    return forms.saved(subject.t, subject.proposal) if side == CASES else inspect(subject.t, subject.proposal, config).parts


def _passwords(boxes):
    return {entry.get('password_encrypted') for entries in boxes for entry in entries} - {None, ''}


def _lost(entries, kept):
    return [{**entry, 'lost': bool(_passwords([[entry]]) - kept)} for entry in entries]


def _labels(subject, side, *, only_here=False):
    """The names of the labels of each case in one form, or only of the ones that the other form does not have."""
    if side == CASES:
        rows, code = subject.t.RequirementAssignment.objects.filter(case__proposal=subject.proposal), 'case__code'
        rows = subject.only_cases() if only_here else rows
    else:
        rows, code = subject.t.RequirementAssignment.objects.filter(proposal=subject.proposal), 'req_id'
        rows = subject.only_previous() if only_here else rows
    found = {}
    for owner, category, name in rows.order_by('subcategory').values_list(code, 'subcategory__category__name', 'subcategory__name'):
        found.setdefault(owner, []).append(f'{category} › {name}')
    return found


def _uses(subject):
    """The data of other levels that each case points to."""
    found, code = {}, 'pointed_by__code'
    for row in subject.t.RequirementDatum.objects.filter(pointed_by__proposal=subject.proposal).order_by(
            'position', 'pk').values(code, *forms.DATUM):
        found.setdefault(row.pop(code), []).append(row)
    return found


def _told_unreadable(subject):
    """Nobody can say what is in it, so it goes whole, with the data that were saved apart."""
    saved = subject.t.RequirementTestData.objects.filter(proposal=subject.proposal).order_by('req_id').values_list('req_id', 'entries')
    kept = _passwords(case['test_data'] for case in forms.saved(subject.t, subject.proposal)['cases'])
    return [Part(UNREADABLE, forms.text_of(subject.proposal)[1], only_here=True),
            *(Part(f'los datos de {code}', data=_lost(entries, kept), only_here=True) for code, entries in saved if entries)]


def _told_levels(subject, side, unlike):
    now, other = subject.by_owner(side), subject.by_owner(CASES if side == PREVIOUS else PREVIOUS)
    kept, using = _passwords(other.values()), {}
    if side == CASES:
        for datum, proposal, code in subject.t.RequirementCase.pointed_data.through.objects.filter(
                requirementdatum__in=[row['pk'] for rows in now.values() for row in rows]).order_by('requirementcase').values_list(
                'requirementdatum', 'requirementcase__proposal', 'requirementcase__code'):
            using.setdefault(datum, []).append(f'{code} de la propuesta {proposal}')
    return [Part(name, data=[{**row, 'used_by': using.get(row.get('pk'), [])} for row in _lost(rows, kept)], only_here=owner not in other)
            for owner, rows in sorted(now.items()) if (name := level_name(owner)) in unlike]


def catch_up():
    """Bring what the previous version wrote, one discovery at a time. Return what was converted and what was not, in words.

    What clashes stays as it is on both sides and never stops the rest: a discovery that waits would be edited over a text
    that is not the last one, and then it would clash too.
    """
    done, stuck, guide = [], [], _guide()
    for subject in forms.subjects(forms.tables()):
        try:
            with transaction.atomic():
                if _bring(subject, guide):
                    done.append(subject.name)
        except (Clash, ConversionError) as error:
            stuck.append(str(error))
        except Exception:  # noqa: BLE001 — a deployment never falls because of one text, and it is never silent either.
            logger.exception('A requirement discovery could not be converted: %s %s', subject.option, subject.pk)
            stuck.append(f'{subject.name}: no se pudo leer por un error inesperado. El registro del servidor dice cuál.')
    return done, stuck


def waiting(subjects, config=None):
    """What the previous version wrote and the cases do not know yet, as (subject, whether a person has to choose, what is different)."""
    guide = _guide(config)
    for subject in subjects:
        previous, both = forms.moved(subject)
        unlike, approved = compare(subject, guide()) if previous else ([], [])
        if unlike:
            yield subject, both or bool(approved) or UNREADABLE in unlike, unlike


def unread(proposal, catalog):
    """Name what the previous version of the system wrote here and the cases do not have. Whoever edits them has to know."""
    t = forms.tables(ready=True)
    subjects = [forms.Discovery(t, proposal), *([forms.Levels(t, catalog)] if catalog.pk else [])]
    return [name for _, _, unlike in waiting(subjects) for name in unlike]


def compare(subject, config):
    """Name what the two forms do not say alike, and the approved cases among it that the previous version touched."""
    if isinstance(subject, forms.Levels):
        now, read = subject.by_owner(CASES), subject.by_owner(PREVIOUS)
        return [level_name(owner) for owner in sorted(now.keys() | read.keys()) if facts(now.get(owner, [])) != facts(read.get(owner, []))], []
    reading = inspect(subject.t, subject.proposal, config)
    if reading.problems:
        return [UNREADABLE], []
    unlike = _unlike(subject, reading.parts)
    return unlike, _written_over(subject, reading.parts) if unlike else []


def level_name(owner):
    from accounts.models import RequirementCategory, RequirementSubcategory
    name, pk = owner
    if name == 'catalog_id':
        return 'los datos generales'
    if name == 'category_id':
        return f'los datos de {RequirementCategory.objects.get(pk=pk).name}'
    sub = RequirementSubcategory.objects.select_related('category').get(pk=pk)
    return f'los datos de {sub.category.name} › {sub.name}'


def _unlike(subject, read):
    """What does not say the same in both forms. The notes that the team wrote are only in one of them, and never differ."""
    now = forms.saved(subject.t, subject.proposal)
    before, after = ({case['code']: case for case in parts['cases']} for parts in (now, read))
    codes = {code for code in before.keys() | after.keys() if _other(before.get(code), after.get(code), (*document.CONTENT, *document.TEAM))
             # A row without a field is a note for the team, and the previous version can write one too.
             or after[code]['internal_notes'] not in before[code]['internal_notes']}
    codes |= set(subject.only_previous().filter(req_id__in=after).values_list('req_id', flat=True))
    codes |= set(subject.only_cases().values_list('case__code', flat=True))
    texts = [[(row['level'], row['title'], row['body']) for row in parts['sections']] for parts in (now, read)]
    return [*sorted(codes), *([ORDER] if [c for c in before if c in after] != [c for c in after if c in before] else []),
            *([TEXTS] if texts[0] != texts[1] else [])]


def _other(before, after, names=document.CONTENT):
    """Whether two readings of a case are not the same one. What a client approves is its text and its own data."""
    return (before is None or after is None or any(before[name] != after[name] for name in names)
            or facts(before['test_data']) != facts(after['test_data']))


def _written_over(subject, read):
    """The approved cases that the previous version, which does not know that they are closed, changed or took away."""
    from accounts.services import delivery_cases as deliveries
    if not (closed := deliveries.approved(subject.pk)):
        return []
    now, after = ({case['code']: case for case in parts['cases']} for parts in (forms.saved(subject.t, subject.proposal), read))
    return [code for code in closed if _other(now.get(code), after.get(code))]


def _bring(subject, guide, *, decided=False):
    """Take one discovery, or the shared data of one catalog, from the form of the previous version to the cases."""
    subject.lock()
    previous, both = forms.moved(subject)
    if not (previous or decided):
        return None
    if isinstance(subject, forms.Levels):
        return _bring_levels(subject, clashes=both and not decided)
    t, reading = subject.t, inspect(subject.t, subject.proposal, guide())
    if reading.problems:
        raise ConversionError(reading)
    if t.RequirementCase.objects.filter(proposal=subject.proposal).exists() or t.RequirementSection.objects.filter(proposal=subject.proposal).exists():
        if unlike := _unlike(subject, reading.parts):
            approved = _written_over(subject, reading.parts)
            if approved or (both and not decided):
                raise Clash(subject, unlike, approved)
            _keep_signed(t, reading)
            _read_again(t, reading)
            _take_labels(subject)
            if left := _unlike(subject, reading.parts):
                reading.problems.append(f"después de convertir siguen distintos: {', '.join(left)}")
                raise ConversionError(reading)
    else:
        _create(t, reading)
        _take_labels(subject)
        _prove(t, reading, guide())
    subject.note(CONVERTED, 'El levantamiento pasó de un solo texto a casos.')
    return subject


def _bring_levels(subject, *, clashes):
    now, read = subject.by_owner(CASES), subject.by_owner(PREVIOUS)
    unlike = [owner for owner in sorted(now.keys() | read.keys()) if facts(now.get(owner, [])) != facts(read.get(owner, []))]
    if unlike and clashes:
        raise Clash(subject, [level_name(owner) for owner in unlike])
    for owner in unlike:
        if now:
            _store_again(subject.t, dict([owner]), read.get(owner, []))
        else:
            subject.t.RequirementDatum.objects.bulk_create(
                subject.t.RequirementDatum(**dict([owner]), **row) for row in _rows(read[owner]))
    kept = subject.by_owner(CASES)
    if {owner: facts(rows) for owner, rows in kept.items()} != {owner: facts(rows) for owner, rows in read.items()}:
        raise ValueError(f'{subject.name}: los datos de un nivel no son los mismos.')
    subject.note(CONVERTED)
    return subject


def _create(t, reading):
    proposal, parts = reading.proposal, reading.parts
    last = _last_change(t, proposal)
    when = last.created_at if last else timezone.now()
    _keep_signed(t, reading)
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


def _keep_signed(t, reading):
    """The exact text that was signed. The previous version closed it with the signature, so it is still the one it has."""
    if reading.signed_at:
        version, markdown = forms.text_of(reading.proposal)
        t.RequirementSignedCopy.objects.get_or_create(proposal=reading.proposal, revision=reading.revision, defaults={
            'signed_at': reading.signed_at, 'schema_version': version, 'markdown': markdown})


def _rows(entries):
    return [{'position': position, 'group': group, 'label': label, 'value': value, 'password_encrypted': password}
            for position, (group, label, value, password) in enumerate(facts(entries))]


def _take_labels(subject):
    """Leave each case with the labels that the previous version sees, one row for both."""
    subject.only_cases().delete()
    for code, pk in subject.t.RequirementCase.objects.filter(proposal=subject.proposal, withdrawn_at=None).values_list('code', 'pk'):
        subject.only_previous().filter(req_id=code).update(case=pk)


def _give_labels(subject):
    """Leave the previous version with the labels that each case has now."""
    codes = subject.t.RequirementCase.objects.filter(proposal=subject.proposal, withdrawn_at=None).values_list('code', flat=True)
    subject.only_previous().filter(req_id__in=list(codes)).delete()
    for pk, code in list(subject.only_cases().values_list('pk', 'case__code')):
        subject.t.RequirementAssignment.objects.filter(pk=pk).update(proposal=subject.proposal, req_id=code)


def _prove(t, reading, config):
    """Compare what was saved with what was read, and with the original read by the reader that people had until now."""
    proposal, saved = reading.proposal, forms.saved(t, reading.proposal)
    today = grammar.cases(reading.markdown, config)
    if [case['id'] for case in today] != [case['code'] for case in saved['cases']]:
        reading.problems.append('los casos no son los mismos, o cambió su orden')
    for before, after, expected in zip(today, saved['cases'], reading.parts['cases']):
        if (any(before[name] != after[name] for name in document.CONTENT)
                or any(expected[name] != after[name] for name in (*document.TEAM, 'internal_notes'))):
            reading.problems.append(f"{after['code']}: no dice lo mismo que antes")
        if facts(after['test_data']) != facts(expected['test_data']):
            reading.problems.append(f"{after['code']}: sus datos de prueba no son los mismos")
    if saved['sections'] != reading.parts['sections']:
        reading.problems.append('los textos que no son casos no son los mismos')
    _check_words(reading, saved['cases'], saved['sections'])
    again = document.read(document.write(saved, config, lang=proposal.language), config)
    if document.revision(again) != document.revision(saved):
        reading.problems.append('el documento que sale de los casos no se lee igual')
    codes = {case['code'] for case in saved['cases']}
    labels = t.RequirementAssignment.objects.filter(proposal=proposal, req_id__in=codes)
    if any(case_code != code for code, case_code in labels.values_list('req_id', 'case__code')):
        reading.problems.append('las etiquetas no son las mismas')
    if reading.problems:
        raise ConversionError(reading)


# ── Going back, and forward again ──

def _store_again(t, owner, entries):
    """Give each datum the row it had, by its number or because it says the same. Whoever points to it does not lose it."""
    from accounts.services.requirement_test_data import store

    saved = list(t.RequirementDatum.objects.filter(**owner).order_by('position', 'pk').values('pk', *forms.DATUM))
    rows = dict(zip((str(row['pk']) for row in saved), facts(saved)))
    entries = [{**entry, 'id': str(entry.get('id', '')).removeprefix('d')} for entry in entries]
    free = {pk: said for pk, said in rows.items() if pk not in {entry['id'] for entry in entries}}
    for entry, says in zip(entries, facts(entries)):
        if entry['id'] not in rows and (same := next((pk for pk in free if free[pk] == says), None)):
            entry['id'] = same
            del free[same]
    store(owner, entries)


def _read_again(t, reading):
    """The previous version had the last word: match its text with the cases and keep what it could not see."""
    from accounts.services import delivery_cases as deliveries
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
        deliveries.follow(proposal, difference['added'])
    versions = {case['code']: case['version'] for case in cases.of(proposal)['cases']}
    for case in reading.parts['cases']:
        _store_again(t, {'case_version_id': versions[case['code']]}, case['test_data'])


def _old_entries(rows):
    """Data the way the previous version keeps them."""
    return [{'id': f"d{row['pk']}", 'group': row['group'], 'label': row['label'], 'value': row['value'],
             **({'password_encrypted': row['password_encrypted']} if row['password_encrypted'] else {})} for row in rows]


@transaction.atomic
def restore(config=None):
    """Write the previous form with the latest of everything, all of it or none. The cases stay where they are.

    Return each discovery with what happened to its text: ``written``, ``same`` or ``previous``, when the last one who
    wrote was the previous version and its form is already the latest. What was delivered gets a text of its own, because
    the previous version only knows guides written by hand.
    """
    from accounts.services import delivery_cases as deliveries
    guide, done = _guide(config), []
    for subject in forms.subjects(forms.tables()):
        subject.lock()
        previous, both = forms.moved(subject)
        if both and (unlike := compare(subject, guide())[0]):
            raise Clash(subject, unlike)
        what = 'previous' if previous else 'same'
        if not previous and forms.cases_moved(subject):
            what = 'written' if _send_back(subject, guide()) else 'same'
        if isinstance(subject, forms.Discovery):
            deliveries.write_by_hand(case__proposal=subject.pk)
            done.append((subject.proposal, what))
    return done


def _send_back(subject, config):
    """Write the form of the previous version from the cases. Say whether its text changed."""
    if isinstance(subject, forms.Levels):
        _restore_levels(subject)
        subject.note(RESTORED)
        return False
    from accounts.services import requirement_cases as cases
    written = _restore_text(subject.proposal, cases.of(subject.proposal), config)
    _restore_data(subject.t, subject.proposal, config)
    _give_labels(subject)
    subject.note(RESTORED, 'Se rehízo el texto del levantamiento para volver a la versión anterior.')
    return written


def _restore_text(proposal, current, config):
    """Where nothing changed, the text keeps its bytes."""
    _, markdown = forms.text_of(proposal)
    if markdown and document.revision(document.read(markdown, config)) == document.revision(current):
        return False
    proposal.requirements_discovery = {
        'schema_version': grammar.SCHEMA_VERSION, 'markdown': document.write(current, config, lang=proposal.language),
    } if current['cases'] else {}
    proposal.save(update_fields=['requirements_discovery'])
    return True


def _restore_data(t, proposal, config):
    """A case without data stays «saved and empty», so that the ones its old text had do not come back."""
    _, markdown = forms.text_of(proposal)
    in_text = {case['id']: case['test_data'] for case in grammar.cases(markdown, config)}
    old = dict(t.RequirementTestData.objects.filter(proposal=proposal).values_list('req_id', 'entries'))
    saved = _data_by(t.RequirementDatum.objects.filter(case_version__case__proposal=proposal), 'case_version__case__code')
    for code, text in in_text.items():
        entries = saved.get(code, [])
        if facts(old.get(code, text)) != facts(entries):
            t.RequirementTestData.objects.update_or_create(proposal=proposal, req_id=code, defaults={'entries': entries})
    t.RequirementTestData.objects.filter(proposal=proposal).exclude(req_id__in=in_text).delete()


def _data_by(rows, key):
    result = {}
    for row in rows.order_by('position', 'pk').values(key, 'pk', 'group', 'label', 'value', 'password_encrypted'):
        result.setdefault(row[key], []).extend(_old_entries([row]))
    return result


def _restore_levels(subject):
    t = subject.t
    for name, path in forms.LEVELS.items():
        saved = _data_by(t.RequirementDatum.objects.filter(**{path: subject.catalog}), f'{name}_id')
        old = {getattr(row, f'{name}_id'): row for row in t.RequirementTestData.objects.filter(**{path: subject.catalog})}
        for pk, entries in saved.items():
            if pk not in old or facts(old[pk].entries) != facts(entries):
                t.RequirementTestData.objects.update_or_create(**{f'{name}_id': pk}, defaults={'entries': entries})
        t.RequirementTestData.objects.filter(pk__in=[row.pk for pk, row in old.items() if pk not in saved]).delete()
