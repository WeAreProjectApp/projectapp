"""The only place where the cases of a discovery are written, and how everybody reads them.

A discovery is a list of cases with some texts around them. Whoever changes it, by sending a whole
document or a few fields, ends here with the discovery as it should be, and this module compares it with
what is saved. That comparison decides what is refused, what needs a confirmation, what is written and what
is told. A case that the client approved does not change here: ``requirement_versions`` replaces it on purpose.
"""
import json
from collections import defaultdict
from copy import deepcopy

from django.db import transaction
from django.db.models import Exists, OuterRef
from django.utils import timezone
from django.utils.crypto import salted_hmac
from rest_framework.exceptions import ValidationError

from accounts.models import (
    RequirementCase as Case, RequirementCaseVersion as Version, RequirementCategoryRequest as Operation,
    RequirementSection as Section, RequirementSignedCopy as SignedCopy,
)
from accounts.services import delivery_cases as deliveries
from accounts.services import requirement_categories as cat
from accounts.services.delivery_access import DeliveryConflict, fail
from content.services import discovery_document as document
from content.services.proposal_audit import log_proposal_change
from content.services.proposal_requirements_guide import current_grammar

CONTENT, TEAM = document.CONTENT, document.TEAM
SHORT = {'title': 300, 'module': 300, 'priority': 120}
MAX_TEXT, MAX_ITEMS, MAX_CHANGES = 20_000, 100, 100
MODES = ('add', 'update', 'move', 'withdraw')
FIELDS = frozenset({*CONTENT, *TEAM, 'internal_notes'})
_SHAPES = {
    'add': FIELDS | {'mode', 'before', 'after', 'categories'}, 'update': FIELDS | {'mode', 'code', 'if_match'},
    'move': {'mode', 'code', 'before', 'after'}, 'withdraw': {'mode', 'code', 'if_match'},
}


class ConfirmationRequired(DeliveryConflict):
    """Something would be taken away. Nothing is saved until somebody confirms exactly that."""

    def __init__(self, preview, message):
        super().__init__({
            'detail': message, 'code': 'cases_confirmation_required', 'requires_confirmation': True,
            'preview': preview, 'preview_hash': cat.digest(preview),
        })
        # DRF turns every value into text, and whoever confirms needs the preview as it is.
        self.detail['preview'], self.detail['requires_confirmation'] = preview, True


def confirm(data, preview, message):
    if data.get('confirm') is not True or data.get('preview_hash') != cat.digest(preview):
        raise ConfirmationRequired(preview, message)


# ── Reading ──

def discovered(proposal='pk'):
    """Condition for the rows whose proposal has a discovery."""
    return Exists(Case.objects.filter(proposal=OuterRef(proposal), withdrawn_at=None))


def phase_of(proposal):
    """The commercial phase that ties a proposal to its project, or None while it has none."""
    return proposal.project_phases.filter(project__isnull=False).select_related('project__client').first()


def phases_of(project, *, client=False):
    """Phases with a discovery, excluding a previous client's proposals when preparing or reading a delivery."""
    from accounts.services.project_phases import list_phases, list_phases_of_own_client
    phases = list_phases_of_own_client(project) if client else list_phases(project)
    return list(phases.filter(discovered('business_proposal')).select_related('project').order_by('order', 'pk'))


def exists(proposal):
    return Case.objects.filter(proposal=proposal, withdrawn_at=None).exists()


def withdrawn(proposal):
    """The cases that left after the client had seen them, as they were. Their codes are still theirs: one that comes back is the same case."""
    versions = Version.objects.current().filter(case__proposal=proposal, case__withdrawn_at__isnull=False).select_related('case')
    return {version.case.code: _read(version) for version in versions}


def codes(proposal):
    return dict(Case.objects.filter(proposal=proposal, withdrawn_at=None).values_list('code', 'pk'))


def _read(version):
    case = version.case
    return {
        'pk': case.pk, 'version': version.pk, 'number': version.number, 'edition': version.edition,
        'changed_at': version.changed_at, 'position': case.position, 'code': case.code,
        **{name: getattr(version, name) for name in CONTENT}, **{name: getattr(case, name) for name in TEAM},
        'internal_notes': case.internal_notes,
    }


def load(proposals):
    """Return the discovery of each proposal. The queries do not grow with its cases."""
    found = {proposal.pk: {'cases': [], 'sections': []} for proposal in proposals}
    versions = Version.objects.current().filter(case__proposal__in=list(found), case__withdrawn_at=None).select_related('case')
    for version in versions.order_by('case__position', 'case_id'):
        found[version.case.proposal_id]['cases'].append(_read(version))
    for row in Section.objects.filter(proposal__in=list(found)):
        found[row.proposal_id]['sections'].append(
            {'position': row.position, 'level': row.level, 'title': row.title, 'body': row.body})
    return {pk: document.placed(parts) for pk, parts in found.items()}


def of(proposal):
    return load([proposal])[proposal.pk]


def etag(case):
    """Fingerprint of everything a person edits in one case. Two people in different cases never collide."""
    return cat.digest([case[name] for name in (*CONTENT, *TEAM, 'internal_notes')])


def missing(case):
    """What a case still needs so that somebody can test it. Until then it is kept, unfinished."""
    lacking = {'description': not case['description'], 'workflows': not any(flow['steps'] for flow in case['workflows']),
               'expected_result': not case['expected_result']}
    return [name for name, empty in lacking.items() if empty]


def write_document(proposal, parts, *, tags=None):
    return document.write(parts, current_grammar(), lang=proposal.language, tags=tags)


# ── Comparing ──

def compare(current, incoming, gone=None):
    """Say what changes from one discovery to another. A case is the same one when its code is the same.

    ``gone`` are the ones that ``withdrawn`` gives. Whoever sends one of them again does not add a case: it brings that one back.
    """
    before, gone = {case['code']: case for case in current['cases']}, gone or {}
    after = {case['code']: case for case in incoming['cases']}
    arriving = [code for code in after if code not in before]
    withdrawn = [code for code in before if code not in after]
    shared = [code for code in after if code in before]
    displaced = _displaced(current, incoming)
    return {
        'added': [code for code in arriving if code not in gone], 'withdrawn': withdrawn,
        'returned': {code: document.changed_parts(gone[code], after[code]) for code in arriving if code in gone},
        'changed': {code: parts for code in shared if (parts := document.changed_parts(before[code], after[code]))},
        'internal': [code for code in shared if any(before[code][name] != after[code][name] for name in (*TEAM, 'internal_notes'))],
        # The code of a case never changes: the same text with another code is one case that leaves and another that arrives.
        'same_text': [[old, new] for old in withdrawn for new in arriving if not document.changed_parts(before[old], after[new])],
        'moved': [code for code in shared if code in displaced],
        'texts': _sections(current) != _sections(incoming),
    }


def _sections(parts):
    return [[row['level'], row['title'], row['body']] for row in sorted(parts['sections'], key=lambda row: row['position'])]


def _displaced(current, incoming):
    """The cases that somebody moved, not the ones that only make room for them. Crossing a title is moving too."""
    before, after = _order(current), _order(incoming)
    shared = set(before) & set(after)
    order, target = [row for row in before if row in shared], [row for row in after if row in shared]
    if order == target:
        return set()
    # The heaviest run that keeps its order stays. The texts weigh more than all the cases, so whatever crosses one is the case.
    place, heavy, best = {row: index for index, row in enumerate(order)}, len(order) + 1, {}
    for row in target:
        weight, run = max((best[other] for other in best if place[other] < place[row]), key=lambda pair: pair[0], default=(0, ()))
        best[row] = (weight + (1 if isinstance(row, str) else heavy), (*run, row))
    kept = set(max(best.values(), key=lambda pair: pair[0])[1])
    return {row for row in target if isinstance(row, str) and row not in kept}


def _order(parts):
    """Cases by their code and texts by what they say, in reading order. Two equal texts are told apart by their turn."""
    found, turns = [], defaultdict(int)
    for row in document.ordered(parts):
        if 'code' in row:
            found.append(row['code'])
        else:
            text = (row['level'], row['title'], row['body'])
            found.append((*text, turns[text]))
            turns[text] += 1
    return found


def changes_anything(difference):
    return any(difference.values())


# What a write of test data changes in the cases themselves.
SAME = {'added': [], 'withdrawn': [], 'returned': {}, 'changed': {}, 'internal': [], 'same_text': [], 'moved': [], 'texts': False}


# ── Writing ──

def replace(proposal, current, incoming, actor):
    """Leave the discovery as ``incoming`` says. The caller already took its turn and checked the difference."""
    known = {case['code']: case for case in current['cases']}
    places = []
    for case in incoming['cases']:
        before = known.pop(case['code'], None)
        if before is None:
            _create(proposal, case, actor)
        else:
            _update(before, case)
            if before['position'] != case['position']:
                places.append(Case(pk=before['pk'], position=case['position']))
    Case.objects.bulk_update(places, ['position'])
    leaving = [case['pk'] for case in known.values()]
    # Whatever the client already saw stays, with what he answered. The rest takes its version and its own data with it.
    seen = deliveries.release(leaving)
    Case.objects.filter(pk__in=seen).update(withdrawn_at=timezone.now())
    Case.objects.filter(pk__in=set(leaving) - set(seen)).delete()
    if _numbered(current) != _numbered(incoming):
        Section.objects.filter(proposal=proposal).delete()
        Section.objects.bulk_create(Section(proposal=proposal, **row) for row in incoming['sections'])


def _numbered(parts):
    return sorted((row['position'], row['level'], row['title'], row['body']) for row in parts['sections'])


def _create(proposal, case, actor):
    before = Version.objects.current().filter(case__proposal=proposal, case__code=case['code']).select_related('case').first()
    if before is not None:
        # A code that was withdrawn is the same case, with its history. What only the team wrote in it is not lost.
        before = _read(before)
        _update(before, {**case, 'internal_notes': case['internal_notes'] or before['internal_notes']})
        Case.objects.filter(pk=before['pk']).update(withdrawn_at=None, position=case['position'])
        return
    row = Case.objects.create(proposal=proposal, code=case['code'], position=case['position'],
                              internal_notes=case['internal_notes'], **{name: case[name] for name in TEAM})
    Version.objects.create(case=row, created_by=actor, **{name: case[name] for name in CONTENT})


def _update(before, case):
    if values := {name: case[name] for name in (*TEAM, 'internal_notes') if case[name] != before[name]}:
        Case.objects.filter(pk=before['pk']).update(**values)
    if parts := document.changed_parts(before, case):
        version = Version.objects.get(pk=before['version'])
        for name in parts:
            setattr(version, name, case[name])
        version.save(update_fields=parts)


def add_version(case, content, *, note, actor):
    """Put another text in force for a case that was approved. The approved one stays as it was."""
    number = case.versions.latest('number').number + 1
    return Version.objects.create(case=case, number=number, created_by=actor, change_note=note,
                                  **{name: content[name] for name in CONTENT})


def keep_signed_copy(proposal, current):
    """Keep the exact text that was signed, just before the first change that arrives after the signature."""
    from content.services.discovery_categories import signatures
    from content.services.proposal_requirements_discovery import SCHEMA_VERSION
    last = max(signatures(proposal), default=None)
    if last is None or not current['cases']:
        return
    registered_at, signed_at = last
    revision, copies = document.revision(current), proposal.requirement_signed_copies
    changed_since = proposal.change_logs.filter(field_name='requirements_discovery', created_at__gt=registered_at).exists()
    if changed_since or copies.filter(created_at__gte=registered_at).exists() or copies.filter(revision=revision).exists():
        return
    SignedCopy.objects.create(proposal=proposal, signed_at=signed_at, schema_version=SCHEMA_VERSION,
                              markdown=write_document(proposal, current), revision=revision)


def check_limits(parts):
    """Refuse what a column cannot hold, naming where it is."""
    for case in parts['cases']:
        for name, limit in SHORT.items():
            if len(case[name]) > limit:
                fail(f"{case['code']}: usa hasta {limit} caracteres en {_NAMES[name]}.", 'case_too_long')
    for section in parts['sections']:
        if len(section['title']) > 500:
            fail(f"Usa hasta 500 caracteres en el título «{section['title'][:60]}…».", 'case_too_long')


def check_reading(proposal, parts, codes_to_check):
    """Refuse a text that the document would read as another field. That keeps both saying the same."""
    problems = [row for row in document.unreadable(parts, current_grammar(), lang=proposal.language) if row['code'] in codes_to_check]
    if problems:
        first = problems[0]
        why = (f"el documento leería como otra cosa la línea «{first['row']}». Escríbela de otra forma." if first['row']
               else 'el documento lo leería distinto. Revísalo.')
        raise ValidationError({
            'detail': f"{first['code']}, {_NAMES[first['part']]}: {why}", 'code': 'case_text', 'cases': problems,
        })


_NAMES = {**document.PARTS, **document.TEAM_PARTS, 'internal_notes': 'las notas internas'}


def describe(difference):
    """One sentence for the history of the proposal. It names cases and parts, never their text."""
    sentences = []
    if difference['added']:
        sentences.append(f"añadió {', '.join(difference['added'])}")
    for verb, moved in (('volvió a poner', difference['returned']), ('cambió', difference['changed'])):
        if moved:
            sentences.append(f'{verb} ' + '; '.join(
                f"{code} ({', '.join(document.PARTS[name] for name in parts)})" if parts else code for code, parts in moved.items()))
    if internal := [code for code in difference['internal'] if code not in difference['changed']]:
        sentences.append(f"cambió lo interno de {', '.join(internal)}")
    if difference['moved']:
        sentences.append(f"movió {', '.join(difference['moved'])}")
    if difference['withdrawn']:
        sentences.append(f"retiró {', '.join(difference['withdrawn'])}")
    if difference['texts']:
        sentences.append('cambió los textos que no son casos')
    return '; '.join(sentences)


def record(proposal, actor, before, after, difference):
    """Leave who changed what in the history, with both fingerprints of the discovery."""
    log_proposal_change(
        proposal, 'updated', actor_type='seller', field_name='requirements_discovery',
        old_value=document.revision(before) if before['cases'] else '', new_value=document.revision(after),
        description=f"{actor.get_username() if actor else 'El sistema'} {describe(difference)}.",
    )


# ── A few fields of a few cases ──

def _text(value, name, limit=MAX_TEXT):
    if not isinstance(value, str) or len(value) > limit:
        fail(f'Usa un texto de hasta {limit} caracteres en {name}.', 'case_format')
    try:
        value.encode('utf-8')
    except UnicodeEncodeError:
        fail(f'Hay un carácter que no se puede guardar en {name}.', 'case_format')
    if '\x00' in value:
        fail(f'Hay un carácter nulo en {name}.', 'case_format')
    return value


def _rows(value, name, texts, lists=()):
    if not isinstance(value, list) or len(value) > MAX_ITEMS:
        fail(f'Usa una lista de hasta {MAX_ITEMS} elementos en {name}.', 'case_format')
    for row in value:
        if not isinstance(row, dict) or set(row) - {*texts, *lists}:
            fail(f"En {name}, cada elemento admite {', '.join((*texts, *lists))}.", 'case_format')
        for key in texts:
            _text(row.get(key, ''), name)
        for key in lists:
            steps = row.get(key, [])
            if not isinstance(steps, list) or len(steps) > MAX_ITEMS:
                fail(f'Usa una lista de hasta {MAX_ITEMS} pasos.', 'case_format')
            for step in steps:
                _text(step, name)


def _supplied(change):
    """Check the shape of what somebody wrote and return it the way a document would give it back."""
    for name in FIELDS & change.keys():
        if name == 'roles':
            _rows(change[name], _NAMES[name], ('name', 'actions', 'visibility'))
        elif name == 'workflows':
            _rows(change[name], _NAMES[name], ('trigger', 'note'), ('steps',))
        else:
            _text(change[name], _NAMES[name], SHORT.get(name, MAX_TEXT))
    clean = document.tidy({name: change[name] for name in FIELDS & change.keys()})
    clean['internal_notes'] = change.get('internal_notes', '').strip()
    clean['roles'] = [role for role in clean['roles'] if any(role.values())]
    clean['workflows'] = [flow for flow in clean['workflows'] if any(flow.values())]
    return {name: clean[name] for name in FIELDS & change.keys()}


def content_of(values):
    """The parts that a client reads, checked and written the way a document would give them back."""
    if not isinstance(values, dict) or set(values) - set(CONTENT):
        fail(f"En content usa {', '.join(CONTENT)}.", 'case_format')
    supplied = _supplied(values)
    if 'title' in supplied and not supplied['title']:
        fail('Escribe el título del caso.', 'case_title')
    return supplied


def note_of(value, limit):
    """Why an approved case is replaced. Without it nobody could tell later."""
    if not isinstance(value, str) or not value.strip():
        fail('Escribe la nota interna con el porqué del cambio. Sólo la ve el equipo.', 'version_note_required')
    return _text(value, 'la nota interna', limit).strip()


def _shape(change):
    if not isinstance(change, dict) or change.get('mode') not in MODES:
        fail(f"Usa {', '.join(MODES)} en mode.", 'case_format')
    if unknown := set(change) - _SHAPES[change['mode']]:
        fail(f"Con {change['mode']} no se usa {', '.join(sorted(unknown))}.", 'case_format')
    if len({'before', 'after'} & change.keys()) > 1:
        fail('Usa before o after, no los dos.', 'case_format')
    if change['mode'] in ('update', 'withdraw') and not change.get('if_match'):
        fail(f"Falta if_match para {change.get('code') or 'el caso'}: es el etag que trae ese caso al leer el levantamiento.", 'case_format')
    if change['mode'] == 'move' and not {'before', 'after'} & change.keys():
        fail('Indica before o after para mover un caso.', 'case_format')


def _next_code(proposal, taken):
    """The number after the highest one, also among the cases that were withdrawn."""
    used = {*taken, *Case.objects.filter(proposal=proposal).values_list('code', flat=True)}
    return f'REQ-{max((int(code.rpartition("-")[2]) for code in used), default=0) + 1:03}'


class _Draft:
    """The discovery that a list of changes leaves, still only in memory."""

    def __init__(self, proposal, current):
        self.proposal, self.rows = proposal, document.ordered(deepcopy(current))
        self.tags = {}

    def _find(self, code):
        index = next((index for index, row in enumerate(self.rows) if row.get('code') == code), None)
        if not isinstance(code, str) or index is None:
            fail('El caso no está en el levantamiento.', 'case_target')
        return index

    def _put(self, row, change):
        """Next to the case that somebody names. A title above a case stays above whatever goes before it."""
        if 'before' in change:
            self.rows.insert(self._find(change['before']), row)
        elif 'after' in change:
            self.rows.insert(self._find(change['after']) + 1, row)
        else:
            self.rows.append(row)

    def _current(self, change):
        case = self.rows[self._find(change['code'])]
        if change.get('if_match') != etag(case):
            raise DeliveryConflict({'detail': f"Otra persona cambió {case['code']}. Revisa cómo quedó antes de guardar.",
                                    'code': 'stale_case', 'case': case['code']})
        return case

    def add(self, change):
        values = _supplied(change)
        if not values.get('title'):
            fail('Escribe el título del caso.', 'case_title')
        code = _next_code(self.proposal, [row['code'] for row in self.rows if 'code' in row])
        blank = {**document.tidy({}), 'internal_notes': ''}
        self._put({'code': code, **blank, **values}, change)
        if change.get('categories'):
            self.tags[code] = change['categories']

    def update(self, change):
        case, values = self._current(change), _supplied(change)
        if 'title' in values and not values['title']:
            fail('Escribe el título del caso.', 'case_title')
        case.update(values)

    def move(self, change):
        case = self.rows.pop(self._find(change.get('code')))
        self._put(case, change)

    def withdraw(self, change):
        self._current(change)
        del self.rows[self._find(change['code'])]

    def parts(self):
        for position, row in enumerate(self.rows, 1):
            row['position'] = position
        return document.placed({'cases': [row for row in self.rows if 'code' in row], 'sections': [row for row in self.rows if 'code' not in row]})


def request_mark(name, *values):
    """Recognize a repeated request without keeping what it said, nor a digest anyone could guess from."""
    return salted_hmac(name, json.dumps(values, sort_keys=True, default=str), algorithm='sha256').hexdigest()


def replayed(actor, data, mark):
    request_id = data.get('request_id')
    if not isinstance(request_id, str) or not request_id.strip() or len(request_id) > 100:
        fail('Indica request_id.')
    previous = Operation.objects.filter(actor=actor, request_id=request_id).first()
    if previous and previous.digest != mark:
        raise DeliveryConflict('El identificador ya pertenece a otra operación.')
    return previous


@transaction.atomic
def write(actor, data, proposal):
    """Add, change, move or withdraw cases by their fields, all or none. The panel and the MCP share it."""
    scope = cat.owner(proposal, lock=True)
    catalog = cat.catalog_for(scope, lock=True)
    if set(data) - {'request_id', 'changes', 'confirm', 'preview_hash'}:
        fail('Usa request_id, changes, confirm y preview_hash.', 'case_format')
    mark = request_mark('requirement-cases', scope, proposal.pk, data)
    if previous := replayed(actor, data, mark):
        return previous.result
    changes = data.get('changes')
    if not isinstance(changes, list) or not 1 <= len(changes) <= MAX_CHANGES:
        fail(f'Indica entre 1 y {MAX_CHANGES} cambios.', 'case_format')
    current = of(proposal)
    draft = _Draft(proposal, current)
    for change in changes:
        _shape(change)
        getattr(draft, change['mode'])(change)
    incoming = draft.parts()
    difference = compare(current, incoming)
    stages = settle(proposal, data, current, difference, incoming=incoming)
    check_reading(proposal, incoming, {*difference['added'], *difference['changed'], *difference['internal']})
    apply(proposal, current, incoming, difference, actor, catalog, source='manual')
    if draft.tags:
        cat.change_tags(catalog, actor, [{'req_id': code, 'mode': 'replace', 'categories': pairs}
                                         for code, pairs in draft.tags.items()], proposal=proposal)
    result = {
        'added': difference['added'], 'changed': sorted({*difference['changed'], *difference['internal']}),
        'moved': difference['moved'], 'withdrawn': difference['withdrawn'], 'revision': document.revision(of(proposal)),
        'delivery': stages,
    }
    Operation.objects.create(actor=actor, request_id=data['request_id'], digest=mark, result=result)
    return result


def settle(proposal, data, current, difference, *, incoming=None, own_data=(), leaving=(), used=(), apart=()):
    """Refuse what cannot change and ask once about what somebody has to know. Return what it does to the deliveries.

    ``incoming`` is the discovery that would be saved, when its texts change. ``own_data`` are the cases whose own test
    data change with the same write, ``leaving`` the data that it removes from them, ``used`` the upper data that it
    removes while some case points to them and ``apart`` the ones that it removes from what a previous client left.
    """
    from content.services.discovery_categories import refuse_if_signed, signed_since
    changed = {code: list(difference['changed'].get(code, ())) + (['test_data'] if code in own_data else [])
               for code in (*difference['changed'], *(code for code in own_data if code not in difference['changed']))}
    returned = {code: [*parts, *(['test_data'] if code in own_data else [])] for code, parts in difference['returned'].items()}
    changed = {code: parts for code, parts in changed.items() if code not in difference['added'] and code not in returned}
    deliveries.refuse_approved(proposal, {**changed, **dict.fromkeys(difference['withdrawn'])})
    if incoming:
        deliveries.refuse_unfinished(proposal, {
            case['code']: case for case in incoming['cases'] if case['code'] in difference['changed'] or case['code'] in returned})
    if difference['texts']:
        refuse_if_signed(proposal)
    stages = deliveries.impact(proposal, changed=changed, withdrawn=difference['withdrawn'], added=difference['added'], returned=returned)
    preview, message = {}, []
    if difference['withdrawn'] or leaving:
        preview.update(removal_preview(proposal, current, difference), test_data_removed=list(leaving))
        message.append(_goes_away(preview))
    if apart:
        preview['apart_removed'] = list(apart)
        message.append(_goes_from_apart(apart))
    if used:
        preview['removed'] = list(used)
        message.append('Hay casos que usan un dato que se va a quitar.')
    if deliveries.reaches_client(stages):
        preview['delivery'] = stages
        message.append(deliveries.told(stages))
    if (difference['added'] or returned or difference['withdrawn']) and signed_since(proposal):
        preview['signed'] = True
        message.append('El contrato ya está firmado, y el levantamiento dejará de decir lo mismo. La copia firmada no cambia.')
    if preview:
        confirm(data, preview, ' '.join([*message, 'Revísalo y confirma.']))
    return stages


def _goes_away(preview):
    """By name, for whoever confirms it without the preview in front."""
    cases = '; '.join(f"{row['req_id']}, «{row['title']}»" for row in preview['withdrawn'])
    data = ', '.join(dict.fromkeys(row['req_id'] for row in preview['test_data_removed']))
    return ' '.join(filter(None, (
        cases and f'Se retiran del levantamiento: {cases}.', data and f'Se borran datos de prueba de {data}.', 'No se puede deshacer.')))


def _goes_from_apart(entries):
    """Nobody else keeps what a previous client left, so it is asked even when no case uses it."""
    total, secrets = len(entries), sum(entry['has_password'] for entry in entries)
    goes = 'Se borra 1 dato' if total == 1 else f'Se borran {total} datos'
    with_secrets = 'sin contraseña' if not secrets else 'con su contraseña' if total == 1 else f'{secrets} con contraseña'
    return f'{goes} de un cliente anterior, {with_secrets}. No se puede deshacer.'


def removal_preview(proposal, current, difference):
    """What somebody has to see before a case leaves: its title, how many data go with it and its twin, if any."""
    from accounts.models import RequirementDatum
    leaving = {case['code']: case for case in current['cases'] if case['code'] in difference['withdrawn']}
    counts = defaultdict(int)
    for version in RequirementDatum.objects.filter(
        case_version__in=[case['version'] for case in leaving.values()]).values_list('case_version_id', flat=True):
        counts[version] += 1
    return {
        'withdrawn': [{'req_id': code, 'title': case['title'], 'test_data': counts[case['version']], 'etag': etag(case)}
                      for code, case in leaving.items()],
        'added': difference['added'], 'same_text': difference['same_text'],
    }


def apply(proposal, current, incoming, difference, actor, catalog, *, source='markdown'):
    """Write a checked difference with its history. The labels of a case that leaves go first, one by one."""
    if not changes_anything(difference):
        return {}
    counts = {}
    if tagged := set(difference['withdrawn']) & set(cat.tags(cat.axes(catalog), case__proposal=proposal)):
        counts = cat.change_tags(catalog, actor, [
            {'req_id': code, 'mode': 'replace', 'categories': []} for code in sorted(tagged)
        ], proposal=proposal, source=source)
    keep_signed_copy(proposal, current)
    replace(proposal, current, incoming, actor)
    record(proposal, actor, current, incoming, difference)
    deliveries.follow(proposal, [*difference['added'], *difference['returned']])
    return counts
