"""One ordered reading of the requirements discovery for the Panel, Platform and MCP.

First the general data, then each category with its subcategories, and in each
of them its data and its requirements. A requirement appears whole in its first
subcategory and as a reference in the others. Every requirement and every datum
travels once: the rest of the reading are keys. Each requirement says where it is
in the deliveries, and a client only reads the ones that were published to him.
"""
from collections import defaultdict

from django.db import transaction

from accounts.services import delivery_cases as deliveries
from accounts.services import requirement_cases as cases
from accounts.services import requirement_categories as cat
from accounts.services import requirement_test_data as test_data
from accounts.services.delivery_access import fail, is_admin
from accounts.services.project_phases import list_phases_of_own_client
from accounts.services.requirement_conversion import unread
from content.models import BusinessProposal
from content.services import discovery_document as document
from content.services.proposal_audit import log_proposal_change

BODY = ('description', 'roles', 'workflows', 'expected_result')
# What only the team reads of a case. The mark says whether the text or its data moved since somebody read it.
TEAM_TEXT = ('scope', 'verification', 'internal_notes')
INTERNAL = ('module', 'module_place', 'priority', *TEAM_TEXT, 'number', 'edition')


def _names(node):
    return {field: node[field] for field in ('key', 'name', 'name_es', 'name_en')}


UNCATEGORIZED = {'key': None, 'name': None, 'name_es': '', 'name_en': ''}


def _is_apart(axis):
    return axis['key'].startswith(cat.APART)


def _overridden(own, tags, axes, levels, pointed):
    """Upper data whose name a closer level also uses. They stay in sight, with a note."""
    named = {axis['key']: (axis['id'], {sub['key']: sub['id'] for sub in axis['subcategories']}) for axis in axes}
    subs = [entry for tag in tags
            for entry in levels.subcategories.get(named[tag['category']][1][tag['subcategory']], [])]
    parents = [entry for key in dict.fromkeys(tag['category'] for tag in tags)
               for entry in levels.categories.get(named[key][0], [])]
    names, result = {cat.normalized(entry['label']) for entry in own}, []
    for entries in (subs, parents, levels.general):
        # Whatever a case points to is meant for it, even if a closer level has another one with that name.
        labels = {entry['id']: cat.normalized(entry['label']) for entry in entries if entry['id'] not in pointed}
        result.extend(pk for pk, label in labels.items() if label and label in names)
        names.update(labels.values())
    return result


def _origins(axes, levels):
    """Every upper datum in this reading, with the level that keeps it."""
    found = {entry['id']: (entry, {'category': None, 'subcategory': None}) for entry in levels.general}
    for axis in axes:
        found.update({entry['id']: (entry, {'category': axis['key'], 'subcategory': None, **_named(axis)})
                      for entry in levels.categories.get(axis['id'], [])})
        for sub in axis['subcategories']:
            found.update({entry['id']: (entry, {'category': axis['key'], 'subcategory': sub['key'], **_named(sub)})
                          for entry in levels.subcategories.get(sub['id'], [])})
    return found


def _named(node):
    return {field: node[field] for field in ('name', 'name_es', 'name_en')}


def _requirement(proposal, case, tags, axes, levels, origins, place, *, client, render):
    own, code = levels.cases.get((proposal.pk, case['code']), []), case['code']
    # An internal category is not among the origins of a client, so its data never reach him from here either.
    pointed = [pk for pk in levels.pointed.get((proposal.pk, code), []) if pk in origins]
    row = {
        'key': f'{proposal.pk}-{code}', 'id': code, 'proposal_id': proposal.pk, 'title': case['title'],
        **{field: case[field] for field in BODY},
        'categories': tags, 'test_data': render(own), 'overridden': _overridden(own, tags, axes, levels, pointed),
        'uses': [{**render([origins[pk][0]])[0], 'from': origins[pk][1]} for pk in pointed],
        # Empty: no delivery has it yet.
        'delivery': place,
    }
    return row if client else {**row, **{field: case[field] for field in INTERNAL}, 'etag': cases.etag(case), 'missing': cases.missing(case)}


def _dimension(axis, requirements, levels, *, client, render):
    """Group the requirements by one category. None when it has nothing to show."""
    members = defaultdict(list)
    for row in requirements:
        for key in [tag['subcategory'] for tag in row['categories'] if tag['category'] == axis['key']] or [None]:
            members[key].append(row['key'])
    placed, nodes = set(), []
    for sub in [*axis['subcategories'], UNCATEGORIZED]:
        keys, entries = members[sub['key']], levels.subcategories.get(sub.get('id'), [])
        whole = [key for key in keys if key not in placed]
        placed.update(whole)
        if keys or (entries and not client):
            nodes.append({
                **_names(sub), 'test_data': render(entries), 'count': len(keys), 'requirements': whole,
                'references': [key for key in keys if key not in whole],
                # Nothing new can be classified there.
                **({} if client else {'archived': sub.get('archived', False)}),
            })
    entries = levels.categories.get(axis['id'], [])
    useful = any(node['key'] is not None for node in nodes) or (entries and not client)
    if not useful:
        return None
    node = {**_names(axis), 'test_data': render(entries), 'count': len(requirements), 'subcategories': nodes}
    return node if client else {**node, 'client_visible': axis['client_visible'], 'archived': axis['archived']}


def _outline(catalog, phases, *, client, render=test_data.public, places=None, delivered=False):
    """``phases`` are (proposal, order) pairs that the caller has already authorized.

    ``places`` says where each case is in the deliveries. With ``delivered``, whatever is not there is left out.
    """
    # What a previous client left apart goes last, wherever the catalog keeps it.
    axes = sorted(cat.axes(catalog, client=client), key=_is_apart)
    proposals = [proposal for proposal, _ in phases]
    levels, discoveries = test_data.load(catalog, proposals), cases.load(proposals)
    tags = cat.tags(axes, group_by_proposal=True, case__proposal__in=[proposal.pk for proposal in proposals])
    origins = _origins(axes, levels)
    requirements = [
        _requirement(proposal, case, tags[proposal.pk][case['code']], axes, levels, origins,
                     (places or {}).get((proposal.pk, case['code'])), client=client, render=render)
        for proposal in proposals for case in discoveries[proposal.pk]['cases']
        if not delivered or (proposal.pk, case['code']) in places
    ]
    dimensions = [node for axis in axes if (node := _dimension(axis, requirements, levels, client=client, render=render))]
    if requirements and all(map(_is_apart, dimensions)):
        # Nothing is classified yet: the reading starts with a single list.
        keys = [row['key'] for row in requirements]
        dimensions.insert(0, {**UNCATEGORIZED, 'test_data': [], 'count': len(keys), 'subcategories': [
            {**UNCATEGORIZED, 'test_data': [], 'count': len(keys), 'requirements': keys, 'references': []}]})
    counts = defaultdict(int)
    for row in requirements:
        counts[row['proposal_id']] += 1
    return {
        # A case takes its module from the title above it. A new one at the end takes the last of them.
        # Its cases have one text, in this language.
        'phases': [{'proposal_id': proposal.pk, 'title': proposal.title, 'language': proposal.language, 'order': order,
                    'count': counts[proposal.pk],
                    **({} if client else {'end_place': document.places(discoveries[proposal.pk])[None]})}
                   for proposal, order in phases],
        'count': len(requirements), 'general': render(levels.general), 'dimensions': dimensions,
        'requirements': requirements,
    }


OTHER_CLIENT = 'La propuesta es de otro cliente: el del proyecto no la ve.'


def _visibility(proposal, phase, catalog, reason):
    visible = cat.axes(catalog, client=True)
    audience = deliveries.readership(catalog, visible=visible)
    levels = []
    for axis in visible:
        levels.append({'category': axis['key'], 'count': len(audience['category', axis['id']])})
        for sub in axis['subcategories']:
            levels.append({'category': axis['key'], 'subcategory': sub['key'],
                           'count': len(audience['subcategory', sub['id']])})
    total = len(audience['general', None])
    return {
        'reason': reason, 'client_reads_project': bool(total), 'general': total, 'levels': levels,
        'published': sorted(audience['proposal', proposal.pk]) if phase and not reason else [],
    }


def for_proposal(proposal, *, client_preview=False, render=test_data.public):
    """Read one proposal as the team, or as its client would with everything published."""
    catalog, phase = cat.catalog_for(cat.owner(proposal)), cases.phase_of(proposal)
    reason = None if phase else 'no_project'
    if phase and not list_phases_of_own_client(phase.project).filter(pk=phase.pk).exists():
        if client_preview:
            fail(OTHER_CLIENT, 'other_client')
        reason = 'other_client'
    result = _outline(catalog, [(proposal, phase.order if phase else None)], client=client_preview, render=render,
                      places={} if client_preview else deliveries.of_proposals([proposal]))
    if client_preview:
        return result
    levels = test_data.load(catalog, [proposal])
    return {
        **result, 'categories_etag': cat.etag(catalog), 'test_data_etag': test_data.etag(proposal, levels),
        'notices': test_data.notices(proposal, cat.axes(catalog), levels, [row['id'] for row in result['requirements']]),
        'text_locked': _signed(proposal),
        'client_visibility': _visibility(proposal, phase, catalog, reason),
        'previous_version': unread(proposal, catalog),
        'project': {'id': phase.project_id, 'name': phase.project.name} if phase else None,
        'shared_catalog': bool(phase) and len(cases.phases_of(phase.project)) > 1,
    }


def _signed(proposal):
    from content.services.discovery_categories import locked
    return locked(proposal)


def for_project(project, *, client_preview=False):
    """Read every phase as the team, or what was published exactly as the client does."""
    if client_preview:
        return for_delivery(project, client=True)
    phases = cases.phases_of(project)
    proposals = [phase.business_proposal for phase in phases]
    result = _outline(cat.catalog_for({'project_id': project.pk}), [(phase.business_proposal, phase.order) for phase in phases],
                      client=False, places=deliveries.of_proposals(proposals, project=project))
    for row, proposal in zip(result['phases'], proposals):
        row.update(test_data_etag=test_data.current_etag(proposal))
    return result


def for_delivery(project, *, client, render=test_data.public, stage=None):
    """What Platform shows: to the client, the cases that were published to him; to the team, every one in a delivery.

    A phase without any of them is not there at all, and neither is the data that only its groups hold. Nothing
    published and nothing written look the same. ``stage`` reads what a client will find once it is published.
    """
    phases = cases.phases_of(project, client=client)
    places = deliveries.of_proposals([phase.business_proposal for phase in phases], project=project, client=client, stage=stage)
    shown = [(phase.business_proposal, phase.order) for phase in phases
             if any(proposal == phase.business_proposal_id for proposal, _ in places)]
    if not shown:
        return {'phases': [], 'count': 0, 'general': [], 'dimensions': [], 'requirements': []}
    return _outline(cat.catalog_for({'project_id': project.pk}), shown, client=client, render=render, places=places, delivered=True)


def for_actor(project, actor):
    return for_delivery(project, client=not is_admin(actor))


def _levels(result):
    """Every level of a reading with its data."""
    yield {'general': True}, result['general']
    for axis in result['dimensions']:
        yield {'category': axis['key']}, axis['test_data']
        for sub in axis['subcategories']:
            yield {'category': axis['key'], 'subcategory': sub['key']}, sub['test_data']
    for row in result['requirements']:
        yield {'proposal_id': row['proposal_id'], 'req_id': row['id']}, row['test_data']
        for entry in row['uses']:
            origin = entry['from']
            level = {'category': origin['category']} if origin['category'] else {'general': True}
            if origin['subcategory']:
                level['subcategory'] = origin['subcategory']
            yield level, [entry]


def every_entry(result):
    for _, entries in _levels(result):
        yield from entries


@transaction.atomic
def reveal(data, actor, *, proposal=None, project=None):
    """Return one password, only if the same person can see its datum in the reading, and record who saw it."""
    if not isinstance(data, dict) or set(data) != {'id'} or not isinstance(data['id'], str):
        fail('Indica el dato con su id.', 'test_data_format')
    result = for_proposal(proposal, render=list) if proposal else for_delivery(project, client=not is_admin(actor), render=list)
    password = test_data.password(every_entry(result), data['id'])
    level = next(level for level, entries in _levels(result) if any(entry['id'] == data['id'] for entry in entries))
    if 'req_id' in level:
        log_proposal_change(
            proposal or BusinessProposal.objects.get(pk=level['proposal_id']), 'updated', field_name='requirement_test_data',
            actor_type='client' if project and project.client_id == actor.pk else 'seller',
            description=f'{actor.get_username()} vio la contraseña de un dato de prueba de {level["req_id"]}.',
        )
    else:
        scope = cat.owner(proposal) if proposal else {'project_id': project.pk}
        cat.event(cat.catalog_for(scope), actor, 'password', person=actor.get_username(), **level)
    return {'password': password}
