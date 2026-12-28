"""Test data of the requirements discovery, each kept once and outside the contract text.

A datum belongs to the whole catalog, to a category, to a subcategory or to one
case, and every case inherits what its levels hold. A case can also point to a
datum of any level: it is shown whole there and is still kept only once.
"""
import re
from collections import defaultdict
from dataclasses import dataclass, field
from itertools import count

from django.core.exceptions import ImproperlyConfigured
from django.db import transaction
from django.db.models import Q
from django.utils.crypto import get_random_string
from rest_framework.exceptions import APIException, NotFound

from accounts.models import (
    RequirementCase as Case, RequirementCaseVersion as Version, RequirementCategoryRequest as Operation,
    RequirementDatum as Datum,
)
from accounts.services import delivery_cases as deliveries
from accounts.services import requirement_cases as cases
from accounts.services import requirement_categories as cat
from accounts.services.archive import OWN_CLIENT_PHASE
from accounts.services.credential_cipher import decrypt_secret, encrypt_secret
from accounts.services.delivery_access import DeliveryConflict, fail
from content.services import proposal_requirements_grammar as grammar
from content.services.proposal_audit import log_proposal_change
from content.utils import today_bogota

MAX_CHANGES, MAX_ENTRIES, MAX_LABEL, MAX_VALUE, MAX_PASSWORD = 100, 40, 120, 2000, 300
MODES = ('add', 'update', 'remove', 'replace', 'point')
FIELDS = frozenset({'id', 'group', 'label', 'value', 'password'})
TARGETS = frozenset({'general', 'category', 'subcategory', 'req_id'})
PASSWORD_NAMES = frozenset({'contrasena', 'clave', 'password'})
_ID_CHARACTERS = 'abcdefghijkmnpqrstuvwxyz23456789'
_PASSWORD_WORD = re.compile(r'`?[^\s`]*\d[^\s`]*`?')
_REUSABLE = re.compile(
    r'https?://[^\s<>()`]*[^\s<>()`.,;:]'
    r'|[\w.+-]+@[\w-]+(?:\.[\w-]+)+'
    r'|[\w.-]+\.(?:xlsx?|csv|pdf|docx?|pptx?|zip|png|jpe?g|txt|json)\b',
    re.IGNORECASE,
)


class CipherUnavailable(APIException):
    status_code = 503
    default_detail = {
        'detail': 'El servidor no tiene su llave de cifrado. La contraseña no se guardó ni se puede leer.',
        'code': 'test_data_cipher',
    }


@dataclass
class Levels:
    """Saved data of a catalog and of the cases of some proposals."""

    general: list = field(default_factory=list)
    categories: dict = field(default_factory=dict)
    subcategories: dict = field(default_factory=dict)
    cases: dict = field(default_factory=dict)
    # The data of upper levels that each case points to, in the order they are kept.
    pointed: dict = field(default_factory=dict)


def _at_any_level(catalog):
    return Q(catalog=catalog) | Q(category__catalog=catalog) | Q(subcategory__category__catalog=catalog)


def _in_force(proposals):
    """Versions that say what a case says today. The data of an approved version stay with it."""
    return Version.objects.current().filter(case__proposal__in=[proposal.pk for proposal in proposals], case__withdrawn_at=None)


def _entry_of(row):
    entry = {'id': str(row.pk), 'group': row.group, 'label': row.label, 'value': row.value}
    return {**entry, 'password_encrypted': row.password_encrypted} if row.password_encrypted else entry


def load(catalog, proposals=()):
    query = Q(case_version__in=_in_force(proposals))
    if catalog.pk:
        query |= _at_any_level(catalog)
    levels = Levels()
    for row in Datum.objects.filter(query).select_related('case_version__case'):
        if row.catalog_id:
            entries = levels.general
        elif row.category_id:
            entries = levels.categories.setdefault(row.category_id, [])
        elif row.subcategory_id:
            entries = levels.subcategories.setdefault(row.subcategory_id, [])
        else:
            case = row.case_version.case
            entries = levels.cases.setdefault((case.proposal_id, case.code), [])
        entries.append(_entry_of(row))
    for proposal_id, code, datum in Case.pointed_data.through.objects.filter(
        requirementcase__proposal__in=[proposal.pk for proposal in proposals],
    ).order_by('requirementdatum__position', 'requirementdatum').values_list(
        'requirementcase__proposal_id', 'requirementcase__code', 'requirementdatum_id',
    ):
        levels.pointed.setdefault((proposal_id, code), []).append(str(datum))
    return levels


def of_version(version_id):
    """The own data of one version. The ones of an approved version stay with it."""
    return [_entry_of(row) for row in Datum.objects.filter(case_version=version_id)]


def public(entries):
    """Describe the data. A password is announced and never returned."""
    return [
        {'id': entry['id'], 'group': entry['group'], 'label': entry['label'], 'value': entry['value'],
         'has_password': bool(entry.get('password_encrypted'))}
        for entry in entries
    ]


def etag(proposal, levels):
    """Fingerprint of everything a person edits here. Any change moves it."""
    return cat.digest([
        proposal.pk, levels.general, sorted(levels.categories.items()), sorted(levels.subcategories.items()),
        *(sorted((code, entries) for (pk, code), entries in kept.items() if pk == proposal.pk)
          for kept in (levels.cases, levels.pointed)),
    ])


def current_etag(proposal):
    return etag(proposal, load(cat.catalog_for(cat.owner(proposal)), [proposal]))


def check(proposal, token):
    if not token or token != current_etag(proposal):
        raise DeliveryConflict({
            'detail': 'Los datos de prueba cambiaron. Consúltalos de nuevo antes de guardar.',
            'code': 'stale_test_data',
        })


def _encrypt(password):
    try:
        return encrypt_secret(password)
    except ImproperlyConfigured:
        raise CipherUnavailable() from None


def _text(supplied, name, limit):
    value = supplied[name]
    if not isinstance(value, str) or len(value) > limit:
        fail(f'Usa un texto de hasta {limit} caracteres en {name}.', 'test_data_text')
    try:
        value.encode('utf-8')
    except UnicodeEncodeError:
        fail(f'Hay un carácter que no se puede guardar en {name}.', 'test_data_text')
    if '\x00' in value:
        fail(f'Hay un carácter nulo en {name}.', 'test_data_text')
    return value


def _entry(supplied, base):
    """Apply the supplied fields over a known datum. The rest stays as it was."""
    if not isinstance(supplied, dict) or set(supplied) - FIELDS:
        fail('Cada dato admite id, group, label, value y password.', 'test_data_format')
    entry = dict(base)
    if 'label' in supplied:
        entry['label'] = ' '.join(_text(supplied, 'label', MAX_LABEL).split())
    if 'value' in supplied:
        entry['value'] = _text(supplied, 'value', MAX_VALUE).replace('\r\n', '\n').strip()
    if 'group' in supplied:
        if type(supplied['group']) is not int or supplied['group'] < 1:
            fail('Usa un número de grupo desde 1.', 'test_data_format')
        entry['group'] = supplied['group']
    # The same password again is not a change, although its token would be another one.
    if 'password' in supplied and (password := _text(supplied, 'password', MAX_PASSWORD)) != _plain(entry):
        entry.pop('password_encrypted', None)
        if password:
            entry['password_encrypted'] = _encrypt(password)
    if not (entry['label'] or entry['value']):
        fail('Escribe el nombre o el valor de cada dato.', 'test_data_empty')
    return entry


def _ordered(entries):
    """Keep each group together, numbered in the order it appears."""
    groups = defaultdict(list)
    for entry in entries:
        groups[entry['group']].append(entry)
    return [{**entry, 'group': number} for number, group in enumerate(groups.values(), 1) for entry in group]


def _new_id(entries):
    taken = {entry['id'] for entry in entries}
    while (candidate := get_random_string(8, _ID_CHARACTERS)) in taken:
        continue
    return candidate


def _known(entries, ids):
    """Check the identifiers a change mentions. None may be unknown or repeated."""
    known = {entry['id'] for entry in entries}
    if not ids or any(not isinstance(pk, str) or pk not in known for pk in ids) or len(set(ids)) != len(ids):
        fail('Usa los identificadores que devuelve la consulta de los datos.', 'test_data_unknown')
    return ids


def _apply(change, current):
    """Return the data a level keeps after one change."""
    mode, supplied = change['mode'], change.get('entries')
    if mode == 'remove':
        ids = change.get('ids')
        ids = _known(current, ids if isinstance(ids, list) else [])
        return [entry for entry in current if entry['id'] not in ids]
    if not isinstance(supplied, list) or (not supplied and mode != 'replace'):
        fail('Indica los datos en entries.', 'test_data_format')
    if mode == 'update':
        ids = [item.get('id') if isinstance(item, dict) else None for item in supplied]
        edits = dict(zip(_known(current, ids), supplied))
        return [_entry(edits[entry['id']], entry) if entry['id'] in edits else entry for entry in current]
    kept = {} if mode == 'add' else {entry['id']: entry for entry in current}
    result = list(current) if mode == 'add' else []
    for item in supplied:
        pk = item.get('id') if isinstance(item, dict) else None
        if pk is not None and (not isinstance(pk, str) or pk not in kept or any(e['id'] == pk for e in result)):
            fail('Usa los identificadores que devuelve la consulta de los datos.', 'test_data_unknown')
        blank = {'id': _new_id([*current, *result]), 'group': result[-1]['group'] if result else 1,
                 'label': '', 'value': ''}
        result.append(_entry(item, kept.get(pk, blank)))
    if len(result) > max(MAX_ENTRIES, len(current)):
        fail(f'Cada nivel admite hasta {MAX_ENTRIES} datos.', 'test_data_limit')
    return result


def arranged(change, current):
    """The data that a level keeps after one change, with its groups together."""
    return _ordered(_apply(change, current))


def _target(change, items, requirements):
    """Resolve the single level that a change names, and how the history describes it."""
    if not isinstance(change, dict) or set(change) - TARGETS - {'mode', 'entries', 'ids'}:
        fail('Cada cambio lleva un nivel, mode y entries o ids.', 'test_data_format')
    if change.get('mode') not in MODES:
        fail('Usa add, update, remove, replace o point.', 'test_data_format')
    named = [name for name in ('general', 'category', 'req_id') if name in change]
    if len(named) != 1 or change.get('general', True) is not True or ('subcategory' in change and named != ['category']):
        fail('Indica un solo nivel: general, category con subcategory opcional, o req_id.', 'test_data_target')
    if change['mode'] == 'point' and named != ['req_id']:
        fail('Sólo un caso puede señalar datos de otros niveles.', 'test_data_target')
    if named == ['req_id']:
        if not isinstance(change['req_id'], str) or change['req_id'] not in requirements:
            fail('El REQ no está en el levantamiento.', 'test_data_target')
        return 'case', change['req_id'], {'req_id': change['req_id']}
    if named == ['general']:
        return 'general', None, {'general': True}
    axis = next((axis for axis in items if axis['key'] == change['category']), None)
    if axis and 'subcategory' not in change:
        return 'category', axis['id'], {'category': axis['key']}
    sub = next((sub for sub in (axis or {'subcategories': ()})['subcategories']
                if sub['key'] == change.get('subcategory')), None)
    if not sub:
        fail('La categoría o la sub-categoría no está en el catálogo.', 'unknown_category')
    return 'subcategory', sub['id'], {'category': axis['key'], 'subcategory': sub['key']}


def _owner(kind, pk, *, catalog, versions):
    return {'general': {'catalog': catalog}, 'category': {'category_id': pk}, 'subcategory': {'subcategory_id': pk},
            'case': {'case_version_id': versions.get(pk)}}[kind]


def store(owner, entries):
    """Leave a level with exactly these data. A datum that stays keeps its row, and whoever points to it."""
    rows = {str(row.pk): row for row in Datum.objects.filter(**owner)}
    for position, entry in enumerate(entries):
        row = rows.pop(entry['id'], None) or Datum(**owner)
        values = {'position': position, 'group': entry['group'], 'label': entry['label'], 'value': entry['value'],
                  'password_encrypted': entry.get('password_encrypted', '')}
        if row.pk is None or any(getattr(row, name) != value for name, value in values.items()):
            for name, value in values.items():
                setattr(row, name, value)
            row.save()
    for row in rows.values():
        row.delete()


def difference(before, after):
    """How many data one list adds, changes or removes from another. It counts, and never says them."""
    old, new = ({entry['id']: entry for entry in entries} for entries in (before, after))
    return {'added': len(new.keys() - old.keys()), 'removed': len(old.keys() - new.keys()),
            'updated': sum(old[pk] != new[pk] for pk in old.keys() & new.keys())}


def state(proposal, catalog):
    """What a writer needs afterwards: the new fingerprint and the notices."""
    levels = load(catalog, [proposal])
    return {'test_data_etag': etag(proposal, levels),
            'notices': notices(proposal, cat.axes(catalog), levels, cases.codes(proposal))}


@transaction.atomic
def write(actor, data, proposal):
    """Change one or more levels at once. The panel and the MCP share this entry point."""
    scope = cat.owner(proposal, lock=True)
    catalog = cat.catalog_for(scope, lock=True)
    if set(data) - {'if_match', 'request_id', 'changes', 'confirm', 'preview_hash'}:
        fail('Usa if_match, request_id, changes, confirm y preview_hash.', 'test_data_format')
    changes = data.get('changes')
    # The receipt outlives the data: it keeps neither the values nor a digest anyone could guess from.
    mark = cases.request_mark('requirement-test-data', scope, proposal.pk, data)
    if previous := cases.replayed(actor, data, mark):
        return {**previous.result, **state(proposal, catalog)}
    if not isinstance(changes, list) or not 1 <= len(changes) <= MAX_CHANGES:
        fail(f'Indica entre 1 y {MAX_CHANGES} cambios.', 'test_data_format')
    check(proposal, data.get('if_match'))
    receipt = _write_levels(actor, changes, proposal, catalog, data)
    Operation.objects.create(actor=actor, request_id=data['request_id'], digest=mark, result=receipt)
    return {**receipt, **state(proposal, catalog)}


def _write_levels(actor, changes, proposal, catalog, data):
    items = cat.axes(catalog)
    versions = dict(_in_force([proposal]).values_list('case__code', 'pk'))
    closed = deliveries.approved(proposal)
    left_behind = catalog.project_id and not proposal.project_phases.filter(OWN_CLIENT_PHASE, project=catalog.project_id).exists()
    totals = {'added': 0, 'updated': 0, 'removed': 0, 'pointed': 0}
    requirements, pointing, losing, apart, upper = [], [], [], [], []
    for change in changes:
        kind, pk, detail = _target(change, items, versions)
        # No client ever reads what is apart, so the team can take it away from any proposal of the project.
        if left_behind and kind != 'case' and not detail.get('category', '').startswith(cat.APART):
            fail('Esta propuesta es de otro cliente. Los datos generales, de categoría y de sub-categoría los puede ver el cliente actual '
                 'del proyecto: cámbialos desde una propuesta suya. Desde ésta se cambian los de cada caso y los que quedaron aparte.',
                 'proposal_of_another_client')
        levels = load(catalog, [proposal])
        if change['mode'] == 'point':
            if moved := _point(proposal, pk, change, items, levels):
                totals['pointed'] += moved
                pointing.append(pk)
            continue
        before = {'general': {None: levels.general}, 'category': levels.categories, 'subcategory': levels.subcategories,
                  'case': {code: entries for (_, code), entries in levels.cases.items()}}[kind].get(pk, [])
        after = arranged(change, before)
        moved = difference(before, after)
        if not any(moved.values()) and [entry['id'] for entry in before] == [entry['id'] for entry in after]:
            continue
        if kind == 'case' and pk in closed:
            requirements.append(pk)
            continue
        if kind == 'general' and not catalog.pk:
            catalog.save()
        kept = {entry['id'] for entry in after}
        gone = [entry for entry in before if kind != 'case' and entry['id'] not in kept]
        losing += _in_use(gone)
        if detail.get('category', '').startswith(cat.APART):
            apart += [{'id': entry['id'], 'label': entry['label'], 'has_password': bool(entry.get('password_encrypted'))} for entry in gone]
        store(_owner(kind, pk, catalog=catalog, versions=versions), after)
        totals.update({name: totals[name] + count for name, count in moved.items()})
        if kind == 'case':
            requirements.append(pk)
        else:
            upper.append((kind, pk))
            cat.event(catalog, actor, 'test_data', **detail, **moved)
    # Asked once for everything that this request does. Refusing it undoes the whole list.
    stages = cases.settle(proposal, data, None, cases.SAME, own_data=list(dict.fromkeys(requirements)), used=losing, apart=apart)
    if requirements:
        deliveries.follow(proposal, [])
    _log(actor, proposal, requirements, 'cambió los datos de prueba de')
    _log(actor, proposal, pointing, 'cambió qué datos usa')
    return {**totals, 'delivery': stages, 'published_cases': deliveries.readers(catalog, upper)}


def _log(actor, proposal, requirements, what):
    if requirements:
        log_proposal_change(
            proposal, 'updated', field_name='requirement_test_data',
            description=f'{actor.get_username()} {what} {", ".join(dict.fromkeys(requirements))}.',
        )


def _shown(items, levels):
    """Data of the upper levels that a client may read, by their identifier. An internal category has none."""
    found = {entry['id']: entry for entry in levels.general}
    for axis in items:
        if axis['client_visible']:
            for entries in (levels.categories.get(axis['id'], []), *(levels.subcategories.get(sub['id'], []) for sub in axis['subcategories'])):
                found.update({entry['id']: entry for entry in entries})
    return found


def _point(proposal, code, change, items, levels):
    """Set which upper data a case uses. It is not part of what the client approves, so its mark does not move."""
    ids = change.get('ids')
    if 'entries' in change or not isinstance(ids, list) or any(not isinstance(pk, str) for pk in ids) or len(set(ids)) != len(ids):
        fail('Indica en ids los datos que usa el caso, sin repetir. Una lista vacía los quita.', 'test_data_format')
    before = set(levels.pointed.get((proposal.pk, code), []))
    # Whoever chooses sends the whole list back. One that the case had and no client reads any more stays, and no other comes in.
    if set(ids) - _shown(items, levels).keys() - before:
        fail('Un caso sólo señala datos generales, de categoría o de sub-categoría que el cliente pueda ver.', 'test_data_unknown')
    Case.objects.get(proposal=proposal, code=code).pointed_data.set([int(pk) for pk in ids])
    return len(before ^ set(ids))


def _in_use(gone):
    """The data that some case points to, with its cases: it would lose them, so whoever removes them has to know."""
    used = defaultdict(list)
    for datum, code in Case.pointed_data.through.objects.filter(
        requirementdatum__in=[int(entry['id']) for entry in gone],
    ).order_by('requirementcase__position').values_list('requirementdatum_id', 'requirementcase__code'):
        used[str(datum)].append(code)
    return [{'id': entry['id'], 'label': entry['label'], 'used_by': used[entry['id']]} for entry in gone if entry['id'] in used]


def password(entries, pk):
    token = next((entry.get('password_encrypted') for entry in entries if entry['id'] == pk), None)
    if not token:
        raise NotFound('Ese dato no tiene contraseña.')
    try:
        secret = decrypt_secret(token)
    except ImproperlyConfigured:
        secret = ''
    if not secret:
        raise CipherUnavailable()
    return secret


# ── Adding the data of two levels, when a catalog or a subcategory joins another ──

def _plain(entry):
    """Comparable password. An unreadable one only equals itself."""
    token = entry.get('password_encrypted', '')
    try:
        return decrypt_secret(token) or token
    except ImproperlyConfigured:
        return token


def _facts(entry):
    """The name reads the same in capitals. A code, a link or a word to type does not."""
    return cat.normalized(entry['label']), entry['value']


def combine(target, source):
    """Add to a level what it lacks. Nothing is lost and equal data stay once.

    With several groups each one is a unit, such as an account and where it is
    used, so a group is only skipped when the target has the whole of it.
    ``twins`` says which datum of the target stands for each one that was skipped.
    """
    grouped = [defaultdict(list), defaultdict(list)]
    for groups, entries in zip(grouped, (target, source)):
        for entry in entries:
            groups[entry['group']].append(entry)
    if all(len(groups) <= 1 for groups in grouped):
        units, known = [[entry] for entry in source], [[entry] for entry in target]
    else:
        units, known = (list(groups.values()) for groups in reversed(grouped))
    offset = max((entry['group'] for entry in target), default=0)
    result, twins, by_password = list(target), {}, []
    for unit in units:
        alike = [group for group in known if sorted(map(_facts, group)) == sorted(map(_facts, unit))]
        same = next((group for group in alike if sorted(map(_plain, group)) == sorted(map(_plain, unit))), None)
        if same:
            twins.update({mine['id']: theirs['id'] for mine, theirs in zip(sorted(unit, key=_facts), sorted(same, key=_facts))})
            continue
        if alike:
            known_passwords = {_facts(entry): _plain(entry) for entry in alike[0]}
            by_password.extend(entry['label'] or '—' for entry in unit if known_passwords[_facts(entry)] != _plain(entry))
        result.extend({**entry, 'group': entry['group'] + offset} for entry in unit)
    return _ordered(result), {'moved': len(result) - len(target), 'repeated': len(twins), 'only_password_differs': by_password}, twins


def _pairs(origin, target, incoming):
    """Match every level of an incoming catalog with its place in the target."""
    source, existing = load(origin), load(target)
    axes = {axis['key']: axis for axis in cat.axes(target)}
    yield ('general', None, None), source.general, existing.general
    for axis in incoming:
        twin = axes.get(axis['key'], {'id': None, 'subcategories': []})
        yield ('category', axis['id'], None), source.categories.get(axis['id'], []), existing.categories.get(twin['id'], [])
        subs = {sub['key']: sub['id'] for sub in twin['subcategories']}
        for sub in axis['subcategories']:
            yield (('subcategory', axis['id'], sub['id']), source.subcategories.get(sub['id'], []),
                   existing.subcategories.get(subs.get(sub['key']), []))


def _summary(pairs):
    """Say what an addition does. Its digest covers both sides, so a later change voids the preview."""
    pairs = [(source, target) for source, target in pairs if source]
    if not pairs:
        return None
    reports = [combine(target, source)[1] for source, target in pairs]
    return {'moved': sum(report['moved'] for report in reports), 'repeated': sum(report['repeated'] for report in reports),
            'only_password_differs': sorted({label for report in reports for label in report['only_password_differs']}),
            'digest': cat.digest(pairs)}


def link_summary(origin, target, incoming):
    return _summary((source, existing) for _, source, existing in _pairs(origin, target, incoming))


def merge_summary(source, target):
    levels = load(source.category.catalog)
    return _summary([(levels.subcategories.get(source.pk, []), levels.subcategories.get(target.pk, []))])


def _receive(owner, existing, source, *, proposal=None):
    """Add the data of one level to another. They change owner and keep their row, so nobody loses what it points to.

    With a proposal the source stays where it is, because other phases use it: its data are copied and the cases
    of that proposal point to the copies.
    """
    result, _, twins = combine(existing, source)
    arriving, renamed = {entry['id'] for entry in source}, dict(twins)
    for position, entry in enumerate(result):
        values = {'position': position, 'group': entry['group']}
        if entry['id'] not in arriving:
            Datum.objects.filter(pk=entry['id']).exclude(**values).update(**values)
        elif proposal is None:
            free = {name: None for name in Datum.OWNERS}
            Datum.objects.filter(pk=entry['id']).update(**{**free, **owner, **values})
        else:
            copy = Datum.objects.create(**owner, **values, label=entry['label'], value=entry['value'],
                                        password_encrypted=entry.get('password_encrypted', ''))
            renamed[entry['id']] = str(copy.pk)
    _point_again(renamed, proposal)


def _point_again(renamed, proposal):
    """Whoever pointed to a datum that is now another one follows it."""
    through = Case.pointed_data.through.objects
    signs = through.filter(requirementdatum__in=[int(pk) for pk in renamed])
    if proposal is not None:
        signs = signs.filter(requirementcase__proposal=proposal)
    for sign in list(signs):
        place = {'requirementcase_id': sign.requirementcase_id, 'requirementdatum_id': int(renamed[str(sign.requirementdatum_id)])}
        through.get_or_create(**place)
        sign.delete()


def carry(origin, target, incoming, categories, subcategories, *, proposal=None):
    """Take the data of a catalog to the one of its project. With a proposal, the origin keeps its own."""
    for (kind, axis, sub), source, existing in list(_pairs(origin, target, incoming)):
        if source:
            pk = {'general': None, 'category': categories.get(axis), 'subcategory': subcategories.get(sub)}[kind]
            _receive(_owner(kind, pk, catalog=target, versions={}), existing, source, proposal=proposal)


def merge_subcategory(source, target):
    levels = load(source.category.catalog)
    if entries := levels.subcategories.get(source.pk):
        _receive({'subcategory_id': target.pk}, levels.subcategories.get(target.pk, []), entries)
        Datum.objects.filter(subcategory=source).delete()


# ── When the project goes to another client ──

def shared(project):
    """What a project keeps above its cases. The ones that a previous client left are already apart, and do not count."""
    catalog = cat.catalog_for({'project_id': project.pk})
    rows = Datum.objects.filter(_at_any_level(catalog)) if catalog.pk else Datum.objects.none()
    return rows.exclude(Q(category__key__startswith=cat.APART) | Q(subcategory__category__key__startswith=cat.APART))


def _name_of_who_leaves(project, number):
    """Whose data they were, until when, and which of them: the same client can leave twice on one day. Only the team reads it."""
    from accounts.services.proposal_client_service import build_client_display_name
    profile = getattr(project.client, 'profile', None)
    who = ' '.join(cat.NOT_IN_A_NAME.sub(' ', build_client_display_name(profile)).split())[:70].strip() if profile else ''
    return f"Cliente anterior {number}{f': {who}' if who else ''}, hasta el {today_bogota():%d/%m/%Y}"


def set_apart(project, actor):
    """Keep for the team what a project has above its cases, because its client leaves and his proposals stay with him.

    Nobody can tell it later: a datum does not say for whom it was written. Each level goes whole to a category that no
    client reads, so its groups stay together and a case that points to one of its data still does.
    """
    catalog = cat.catalog_for({'project_id': project.pk}, lock=True)
    axes, levels = cat.axes(catalog), load(catalog)
    places = [('Datos generales', levels.general)]
    for axis in axes:
        if not axis['key'].startswith(cat.APART):
            places.append((axis['name'], levels.categories.get(axis['id'])))
            places += [(f"{axis['name']}: {sub['name']}", levels.subcategories.get(sub['id'])) for sub in axis['subcategories']]
    places = [(name, entries) for name, entries in places if entries]
    if not places:
        return
    keys = {axis['key'] for axis in axes}
    number = next(number for number in count(1) if f'{cat.APART}{number}' not in keys)
    home = catalog.categories.create(
        key=f'{cat.APART}{number}', name=_name_of_who_leaves(project, number), client_visible=False, archived=True,
        order=max((axis['order'] for axis in axes), default=0) + 1)
    for order, (name, entries) in enumerate(places, 1):
        level = home.subcategories.create(key=f'nivel-{order}', name=name[:MAX_LABEL], order=order)
        _receive({'subcategory': level}, [], entries)
    cat.event(catalog, actor, 'test_data', category=home.key, added=sum(len(entries) for _, entries in places), updated=0, removed=0)
    cat.bump(catalog)


# ── Data that arrive inside a document ──

def _paired(saved, block):
    """Match the block of a case with its saved data. Same name and same value is the same datum, with its password."""
    left, result = list(saved), []
    for entry in block:
        twin = next((other for other in left if _facts(other) == _facts(entry)), None)
        if twin:
            left.remove(twin)
        result.append({**(twin or {'id': _new_id([*saved, *result])}), **entry})
    return _ordered(result), left


def _kept(proposal, codes):
    """The own data of these cases. The ones of a case that was withdrawn come back with it."""
    versions = dict(Version.objects.current().filter(case__proposal=proposal, case__code__in=codes).values_list('pk', 'case__code'))
    found = {code: [] for code in codes}
    for row in Datum.objects.filter(case_version__in=versions):
        found[versions[row.case_version_id]].append(_entry_of(row))
    return found


def changed_by(proposal, blocks):
    """The cases whose own data a document would leave in another way."""
    kept = _kept(proposal, list(blocks))
    return [code for code, block in blocks.items() if _paired(kept[code], block)[0] != kept[code]]


def missing_from(proposal, blocks):
    """Name the own data that a document would drop, so that nobody deletes them without seeing it."""
    kept = _kept(proposal, list(blocks))
    return [{'req_id': code, 'label': entry['label'], 'has_password': bool(entry.get('password_encrypted'))}
            for code, block in blocks.items() for entry in _paired(kept[code], block)[1]]


def replace_from_document(proposal, blocks, actor):
    """Save the data that a document brings as the own data of each case. Name the cases that got one they did not have."""
    levels, written, gained = load(cat.Catalog(), [proposal]), [], []
    versions = dict(_in_force([proposal]).values_list('case__code', 'pk'))
    for code, block in blocks.items():
        if long := next((entry['label'] for entry in block if len(entry['label']) > MAX_LABEL), None):
            fail(f'{code}: usa hasta {MAX_LABEL} caracteres en el nombre de un dato («{long[:40]}…»).', 'test_data_text')
        saved = own(proposal, levels, code)
        after, _ = _paired(saved, block)
        if after != saved:
            store({'case_version_id': versions[code]}, after)
            written.append(code)
            if {entry['id'] for entry in after} - {entry['id'] for entry in saved}:
                gained.append(code)
    if actor:
        _log(actor, proposal, written, 'cambió los datos de prueba de')
    return gained


def brought(codes):
    """An old document can bring back data that the team had taken away. Whoever sends it has to know."""
    return [{'rule': 'test_data_from_document', 'requirement_ids': codes,
             'message': 'El documento traía datos de prueba y quedaron guardados en estos casos. Si el equipo los había '
                        'quitado, vuelven a estar. Revisa que no haya una contraseña a la vista.'}] if codes else []


def cut_lists(markdown, config):
    """A bullet called like a field of the case ends the list of data without an error. Say which one and where."""
    cut = {case['id']: case['cut_by'] for case in grammar.cases(markdown, config) if case['cut_by']}
    if not cut:
        return []
    names = '», «'.join(dict.fromkeys(name for found in cut.values() for name in found))
    return [{'rule': 'test_data_field_name', 'requirement_ids': list(cut),
             'message': f'Nombres de campo entre los datos de prueba: «{names}». Ahí termina la lista, y lo que '
                        'sigue no se lee como dato. Cambia el nombre o sángralo bajo otro dato.'}]


# ── Notices: they inform the author and never stop a save ──

def own(proposal, levels, req_id):
    return levels.cases.get((proposal.pk, req_id), [])


def _reusable(entries):
    """Emails, links and files that a list of data mentions. Only an email reads the same in capitals."""
    found = [match for entry in entries for match in _REUSABLE.findall(f"{entry['label']} {entry['value']}")]
    return {match.lower() if '@' in match and '://' not in match else match for match in found}


def exposed(entries):
    """Only a datum named exactly like a password counts, also inside the list of another one."""
    named = [(entry['label'], entry['value']) for entry in entries]
    named += [(nested['label'], nested['value']) for _, value in named for nested in grammar.entries(value.split('\n'))]
    return any(cat.normalized(label) in PASSWORD_NAMES and _PASSWORD_WORD.fullmatch(value) for label, value in named)


def notices(proposal, items, levels, requirements, tags=None):
    """List repeated data and passwords in plain sight."""
    tags = cat.tags(items, case__proposal=proposal) if tags is None else tags
    nodes = {(axis['key'], sub['key']): (axis, sub) for axis in items for sub in axis['subcategories']}
    pairs = {req_id: [(tag['category'], tag['subcategory']) for tag in tags[req_id]] for req_id in requirements}
    homes = [(name, _reusable(entries)) for axis in items if not axis['key'].startswith(cat.APART) for name, entries in (
        (axis['name'], levels.categories.get(axis['id'], [])),
        *((f"{axis['name']} › {sub['name']}", levels.subcategories.get(sub['id'], [])) for sub in axis['subcategories']))]
    common, used = _reusable(levels.general), defaultdict(list)
    for req_id in requirements:
        above = set(common)
        for pair in pairs[req_id]:
            axis, sub = nodes[pair]
            above |= _reusable(levels.categories.get(axis['id'], [])) | _reusable(levels.subcategories.get(sub['id'], []))
        for datum in _reusable(own(proposal, levels, req_id)) - above:
            used[datum].append(req_id)
    result = []
    for datum, sharing in sorted(used.items()):
        if len(sharing) < 2:
            continue
        if home := next((name for name, data in homes if datum in data), None):
            result.append({
                'rule': 'test_data_repeated', 'datum': datum, 'requirement_ids': sharing, 'already_in': home,
                'message': f'«{datum}» está en {len(sharing)} casos y ya está guardado en {home}, que ellos no heredan. '
                           'Señálalo desde cada caso, o súbelo a un nivel que los cobije a todos.',
            })
            continue
        shared = set.intersection(*(set(pairs[req_id]) for req_id in sharing))
        axes = set.intersection(*({pair[0] for pair in pairs[req_id]} for req_id in sharing))
        place, where = {}, 'los datos generales o en la categoría que reúna esos casos'
        if len(sharing) == len(requirements):
            place, where = {'general': True}, 'los datos generales'
        elif match := next((pair for pair in nodes if pair in shared), None):
            axis, sub = nodes[match]
            place, where = {'category': match[0], 'subcategory': match[1]}, f"{axis['name']} › {sub['name']}"
        elif axis := next((axis for axis in items if axis['key'] in axes), None):
            place, where = {'category': axis['key']}, axis['name']
        result.append({
            'rule': 'test_data_repeated', 'datum': datum, 'requirement_ids': sharing, **place,
            'message': f'«{datum}» está en {len(sharing)} casos. Escríbelo una sola vez en {where}.',
        })
    in_sight = [req_id for req_id in requirements if exposed(own(proposal, levels, req_id))]
    shared_levels = [levels.general, *levels.categories.values(), *levels.subcategories.values()]
    if in_sight or any(map(exposed, shared_levels)):
        result.append({'rule': 'test_data_password', 'requirement_ids': in_sight,
                       'message': 'Parece que hay una contraseña a la vista. Guárdala en el campo password, que la cifra.'})
    return result
