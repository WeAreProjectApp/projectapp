"""Test data of the requirements discovery, written once and outside the contract text.

A datum belongs to the whole catalog, to a category, to a subcategory or to one
requirement, and every requirement inherits what its levels hold. A requirement
may also carry its own block in the document: whatever was saved for it prevails.
"""
import json
import re
from collections import defaultdict
from dataclasses import dataclass, field

from django.core.exceptions import ImproperlyConfigured
from django.db import transaction
from django.db.models import Q
from django.utils.crypto import get_random_string, salted_hmac
from rest_framework.exceptions import APIException, NotFound

from accounts.models import RequirementCategoryRequest as Operation, RequirementTestData as Data
from accounts.services import requirement_categories as cat
from accounts.services.credential_cipher import decrypt_secret, encrypt_secret
from accounts.services.delivery_access import DeliveryConflict, fail
from content.services import proposal_requirements_grammar as grammar
from content.services.proposal_audit import log_proposal_change
from content.services.proposal_requirements_guide import current_grammar

MAX_CHANGES, MAX_ENTRIES, MAX_LABEL, MAX_VALUE, MAX_PASSWORD = 100, 40, 120, 2000, 300
MODES = ('add', 'update', 'remove', 'replace', 'reset')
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
    """Saved data of a catalog and of the requirements of some proposals."""

    general: list = field(default_factory=list)
    categories: dict = field(default_factory=dict)
    subcategories: dict = field(default_factory=dict)
    cases: dict = field(default_factory=dict)


def _at_any_level(catalog):
    return Q(catalog=catalog) | Q(category__catalog=catalog) | Q(subcategory__category__catalog=catalog)


def load(catalog, proposals=()):
    query = Q(proposal__in=[proposal.pk for proposal in proposals])
    if catalog.pk:
        query |= _at_any_level(catalog)
    levels = Levels()
    for row in Data.objects.filter(query):
        if row.catalog_id:
            levels.general = row.entries
        elif row.category_id:
            levels.categories[row.category_id] = row.entries
        elif row.subcategory_id:
            levels.subcategories[row.subcategory_id] = row.entries
        else:
            levels.cases[row.proposal_id, row.req_id] = row.entries
    return levels


def public(entries):
    """Describe the data. A password is announced and never returned."""
    return [
        {'id': entry['id'], 'group': entry['group'], 'label': entry['label'], 'value': entry['value'],
         'has_password': bool(entry.get('password_encrypted'))}
        for entry in entries
    ]


def _cases(proposal):
    return grammar.cases(proposal.requirements_discovery.get('markdown', ''), current_grammar())


def written(proposal):
    """Data that each requirement carries in the document, including the ones without any."""
    return {case['id']: case['test_data'] for case in _cases(proposal)}


def etag(proposal, levels, in_text):
    """Fingerprint of everything a person edits here. Any change moves it."""
    saved = [
        levels.general, sorted(levels.categories.items()), sorted(levels.subcategories.items()),
        sorted((req_id, entries) for (pk, req_id), entries in levels.cases.items() if pk == proposal.pk),
    ]
    return cat.digest([proposal.pk, saved, sorted((key, data) for key, data in in_text.items() if data)])


def current_etag(proposal):
    catalog = cat.catalog_for(cat.owner(proposal))
    return etag(proposal, load(catalog, [proposal]), written(proposal))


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
    if 'password' in supplied:
        password = _text(supplied, 'password', MAX_PASSWORD)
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


def _with_own_ids(entries):
    """Data copied from the text stop depending on their place in it."""
    result = []
    for entry in entries:
        result.append({**entry, 'id': _new_id(result)})
    return result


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


def _target(change, items, requirements):
    """Resolve the single level that a change names, and how the history describes it."""
    if not isinstance(change, dict) or set(change) - TARGETS - {'mode', 'entries', 'ids'}:
        fail('Cada cambio lleva un nivel, mode y entries o ids.', 'test_data_format')
    if change.get('mode') not in MODES:
        fail('Usa add, update, remove, replace o reset.', 'test_data_format')
    named = [name for name in ('general', 'category', 'req_id') if name in change]
    if len(named) != 1 or change.get('general', True) is not True or ('subcategory' in change and named != ['category']):
        fail('Indica un solo nivel: general, category con subcategory opcional, o req_id.', 'test_data_target')
    if change['mode'] == 'reset' and named != ['req_id']:
        fail('Sólo un caso puede volver a los datos de su texto.', 'test_data_target')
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


def _store(kind, pk, entries, *, catalog, proposal):
    row = {'general': {'catalog': catalog}, 'category': {'category_id': pk}, 'subcategory': {'subcategory_id': pk},
           'case': {'proposal': proposal, 'req_id': pk}}[kind]
    if entries is None:
        Data.objects.filter(**row).delete()
    else:
        Data.objects.update_or_create(**row, defaults={'entries': entries})


def _difference(before, after):
    old, new = ({entry['id']: entry for entry in entries} for entries in (before, after))
    return {'added': len(new.keys() - old.keys()), 'removed': len(old.keys() - new.keys()),
            'updated': sum(old[pk] != new[pk] for pk in old.keys() & new.keys())}


def state(proposal, catalog):
    """What a writer needs afterwards: the new fingerprint, the notices and who sees it."""
    from accounts.services.requirement_visibility import visibility

    levels, in_text = load(catalog, [proposal]), written(proposal)
    return {'test_data_etag': etag(proposal, levels, in_text),
            'notices': notices(proposal, cat.axes(catalog), levels, in_text),
            'client_visibility': visibility(proposal)}


@transaction.atomic
def write(actor, data, proposal):
    """Change one or more levels at once. The panel and the MCP share this entry point."""
    scope = cat.owner(proposal, lock=True)
    proposal.refresh_from_db(fields=['requirements_discovery'])
    catalog = cat.catalog_for(scope, lock=True)
    if set(data) - {'if_match', 'request_id', 'changes'}:
        fail('Usa if_match, request_id y changes.', 'test_data_format')
    request_id, changes = data.get('request_id'), data.get('changes')
    if not isinstance(request_id, str) or not request_id.strip() or len(request_id) > 100:
        fail('Indica request_id.')
    if not isinstance(changes, list) or not 1 <= len(changes) <= MAX_CHANGES:
        fail(f'Indica entre 1 y {MAX_CHANGES} cambios.', 'test_data_format')
    # The receipt outlives the data: it keeps neither the values nor a digest anyone could guess from.
    fingerprint = salted_hmac('requirement-test-data', json.dumps(
        [scope, proposal.pk, data], sort_keys=True, default=str), algorithm='sha256').hexdigest()
    if previous := Operation.objects.filter(actor=actor, request_id=request_id).first():
        if previous.digest != fingerprint:
            raise DeliveryConflict()
        return {**previous.result, **state(proposal, catalog)}
    check(proposal, data.get('if_match'))
    receipt = _write_levels(actor, changes, proposal, catalog)
    Operation.objects.create(actor=actor, request_id=request_id, digest=fingerprint, result=receipt)
    return {**receipt, **state(proposal, catalog)}


def _write_levels(actor, changes, proposal, catalog):
    items, in_text = cat.axes(catalog), written(proposal)
    totals, requirements = {'added': 0, 'updated': 0, 'removed': 0}, []
    for change in changes:
        kind, pk, detail = _target(change, items, in_text)
        levels = load(catalog, [proposal])
        saved = {'general': {None: levels.general}, 'category': levels.categories, 'subcategory': levels.subcategories,
                 'case': {req_id: entries for (_, req_id), entries in levels.cases.items()}}[kind]
        text = in_text[pk] if kind == 'case' else []
        before = saved.get(pk, text)
        after = text if change['mode'] == 'reset' else _ordered(_apply(change, before))
        difference = _difference(before, after)
        if not any(difference.values()):
            continue
        if kind == 'general' and not catalog.pk:
            catalog.save()
        # An empty list for a requirement hides the block of its text. Elsewhere it is just nothing.
        kept = None if change['mode'] == 'reset' or not (after or text) else after
        _store(kind, pk, kept if kept is None or pk in saved else _with_own_ids(kept), catalog=catalog, proposal=proposal)
        totals = {name: totals[name] + count for name, count in difference.items()}
        if kind == 'case':
            requirements.append(pk)
        else:
            cat.event(catalog, actor, 'test_data', **detail, **difference)
    if requirements:
        log_proposal_change(
            proposal, 'updated', field_name='requirement_test_data',
            description=f'{actor.get_username()} cambió los datos de prueba de {", ".join(dict.fromkeys(requirements))}.',
        )
    return totals


def forget_requirements(proposal, removed, token):
    """A withdrawn requirement takes its saved data with it, once the author has seen them."""
    rows = Data.objects.filter(proposal=proposal, req_id__in=removed)
    if not (named := sorted(rows.values_list('req_id', flat=True))):
        return
    if token != current_etag(proposal):
        raise DeliveryConflict({
            'detail': f'{", ".join(named)}: al retirarlos se eliminan también sus datos de prueba guardados. '
                      'Revísalos y envía la huella test_data_etag vigente.',
            'code': 'stale_test_data',
        })
    rows.delete()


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
    result, repeated, by_password = list(target), 0, []
    for unit in units:
        twins = [group for group in known if sorted(map(_facts, group)) == sorted(map(_facts, unit))]
        if any(sorted(map(_plain, group)) == sorted(map(_plain, unit)) for group in twins):
            repeated += len(unit)
            continue
        if twins:
            known_passwords = {_facts(entry): _plain(entry) for entry in twins[0]}
            by_password.extend(entry['label'] or '—' for entry in unit if known_passwords[_facts(entry)] != _plain(entry))
        for entry in unit:
            result.append({**entry, 'id': _new_id(result), 'group': entry['group'] + offset})
    return _ordered(result), {'moved': len(result) - len(target), 'repeated': repeated, 'only_password_differs': by_password}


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


def carry(origin, target, incoming, categories, subcategories):
    """Copy the data of a catalog into the one of its project."""
    for (kind, axis, sub), source, existing in list(_pairs(origin, target, incoming)):
        if source:
            pk = {'general': None, 'category': categories.get(axis), 'subcategory': subcategories.get(sub)}[kind]
            _store(kind, pk, combine(existing, source)[0], catalog=target, proposal=None)


def discard(catalog):
    """Delete the data of a catalog that is about to be deleted.

    They go first because MySQL checks every step: Django empties the key of a
    dependent row before deleting it, and these rows always need an owner.
    """
    Data.objects.filter(_at_any_level(catalog)).delete()


def merge_subcategory(source, target):
    levels = load(source.category.catalog)
    if entries := levels.subcategories.get(source.pk):
        merged = combine(levels.subcategories.get(target.pk, []), entries)[0]
        _store('subcategory', target.pk, merged, catalog=None, proposal=None)
        _store('subcategory', source.pk, None, catalog=None, proposal=None)


# ── Notices: they inform the author and never stop a save ──

def own(proposal, levels, in_text, req_id):
    return levels.cases.get((proposal.pk, req_id), in_text.get(req_id, []))


def _reusable(entries):
    """Emails, links and files that a list of data mentions. Only an email reads the same in capitals."""
    found = [match for entry in entries for match in _REUSABLE.findall(f"{entry['label']} {entry['value']}")]
    return {match.lower() if '@' in match and '://' not in match else match for match in found}


def _exposed(entries):
    """Only a datum named exactly like a password counts, also inside the list of another one."""
    named = [(entry['label'], entry['value']) for entry in entries]
    named += [(nested['label'], nested['value']) for _, value in named for nested in grammar.entries(value.split('\n'))]
    return any(cat.normalized(label) in PASSWORD_NAMES and _PASSWORD_WORD.fullmatch(value) for label, value in named)


def notices(proposal, items, levels, in_text, tags=None):
    """List repeated data, data in two places, lists cut short and passwords in plain sight."""
    tags = cat.tags(items, proposal=proposal) if tags is None else tags
    nodes = {(axis['key'], sub['key']): (axis, sub) for axis in items for sub in axis['subcategories']}
    pairs = {req_id: [(tag['category'], tag['subcategory']) for tag in tags[req_id]] for req_id in in_text}
    homes = [(name, _reusable(entries)) for axis in items for name, entries in (
        (axis['name'], levels.categories.get(axis['id'], [])),
        *((f"{axis['name']} › {sub['name']}", levels.subcategories.get(sub['id'], [])) for sub in axis['subcategories']))]
    common, used = _reusable(levels.general), defaultdict(list)
    for req_id in in_text:
        above = set(common)
        for pair in pairs[req_id]:
            axis, sub = nodes[pair]
            above |= _reusable(levels.categories.get(axis['id'], [])) | _reusable(levels.subcategories.get(sub['id'], []))
        for datum in _reusable(own(proposal, levels, in_text, req_id)) - above:
            used[datum].append(req_id)
    result = []
    for datum, requirements in sorted(used.items()):
        if len(requirements) < 2:
            continue
        if home := next((name for name, data in homes if datum in data), None):
            result.append({
                'rule': 'test_data_repeated', 'datum': datum, 'requirement_ids': requirements, 'already_in': home,
                'message': f'«{datum}» está en {len(requirements)} casos y ya está guardado en {home}, que ellos no heredan. '
                           'Súbelo a un nivel que los cobije a todos.',
            })
            continue
        shared = set.intersection(*(set(pairs[req_id]) for req_id in requirements))
        axes = set.intersection(*({pair[0] for pair in pairs[req_id]} for req_id in requirements))
        place, where = {}, 'los datos generales o en la categoría que reúna esos casos'
        if len(requirements) == len(in_text):
            place, where = {'general': True}, 'los datos generales'
        elif match := next((pair for pair in nodes if pair in shared), None):
            axis, sub = nodes[match]
            place, where = {'category': match[0], 'subcategory': match[1]}, f"{axis['name']} › {sub['name']}"
        elif axis := next((axis for axis in items if axis['key'] in axes), None):
            place, where = {'category': axis['key']}, axis['name']
        result.append({
            'rule': 'test_data_repeated', 'datum': datum, 'requirement_ids': requirements, **place,
            'message': f'«{datum}» está en {len(requirements)} casos. Escríbelo una sola vez en {where}.',
        })
    both = [req_id for req_id, data in in_text.items() if data and (proposal.pk, req_id) in levels.cases]
    if both:
        result.append({'rule': 'test_data_saved_prevails', 'requirement_ids': both,
                       'message': 'Estos casos tienen datos en el texto y guardados aparte. Mandan los guardados.'})
    if cut := {case['id']: case['cut_by'] for case in _cases(proposal) if case['cut_by']}:
        names = '», «'.join(dict.fromkeys(name for found in cut.values() for name in found))
        result.append({'rule': 'test_data_field_name', 'requirement_ids': list(cut),
                       'message': f'Nombres de campo entre los datos de prueba: «{names}». Ahí termina la lista, y lo que '
                                  'sigue no se lee como dato. Cambia el nombre o sángralo bajo otro dato.'})
    exposed = [req_id for req_id in in_text if _exposed(own(proposal, levels, in_text, req_id))]
    shared_levels = [levels.general, *levels.categories.values(), *levels.subcategories.values()]
    if exposed or any(map(_exposed, shared_levels)):
        result.append({'rule': 'test_data_password', 'requirement_ids': exposed,
                       'message': 'Parece que hay una contraseña a la vista. Guárdala en el campo password, que la cifra.'})
    return result
