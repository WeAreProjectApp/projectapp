"""One ordered reading of the requirements discovery for the Panel, Platform and MCP.

First the general data, then each category with its subcategories, and in each
of them its data and its requirements. A requirement appears whole in its first
subcategory and as a reference in the others. Every requirement and every datum
travels once: the rest of the reading are keys.
"""
from collections import defaultdict

from rest_framework.exceptions import NotFound

from accounts.services import requirement_cases as cases
from accounts.services import requirement_categories as cat
from accounts.services import requirement_test_data as test_data
from accounts.services import requirement_visibility as sharing
from accounts.services.delivery_access import fail
from content.services import discovery_document as document

BODY = ('description', 'roles', 'workflows', 'expected_result')
# What only the team reads of a case. The mark says whether the text or its data moved since somebody read it.
TEAM_TEXT = ('scope', 'verification', 'internal_notes')
INTERNAL = ('module', 'module_place', 'priority', *TEAM_TEXT, 'number', 'edition')


def _names(node):
    return {field: node[field] for field in ('key', 'name', 'name_es', 'name_en')}


UNCATEGORIZED = {'key': None, 'name': None, 'name_es': '', 'name_en': ''}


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


def _requirement(proposal, case, tags, axes, levels, origins, *, client, render):
    own, code = levels.cases.get((proposal.pk, case['code']), []), case['code']
    # An internal category is not among the origins of a client, so its data never reach him from here either.
    pointed = [pk for pk in levels.pointed.get((proposal.pk, code), []) if pk in origins]
    row = {
        'key': f'{proposal.pk}-{code}', 'id': code, 'proposal_id': proposal.pk, 'title': case['title'],
        **{field: case[field] for field in BODY},
        'categories': tags, 'test_data': render(own), 'overridden': _overridden(own, tags, axes, levels, pointed),
        'uses': [{**render([origins[pk][0]])[0], 'from': origins[pk][1]} for pk in pointed],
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
            })
    entries = levels.categories.get(axis['id'], [])
    useful = any(node['key'] is not None for node in nodes) or (entries and not client)
    if not useful:
        return None
    node = {**_names(axis), 'test_data': render(entries), 'count': len(requirements), 'subcategories': nodes}
    return node if client else {**node, 'client_visible': axis['client_visible']}


def _outline(catalog, phases, *, client, render=test_data.public):
    """``phases`` are (proposal, order) pairs that the caller has already authorized."""
    axes, proposals = cat.axes(catalog, client=client), [proposal for proposal, _ in phases]
    levels, discoveries = test_data.load(catalog, proposals), cases.load(proposals)
    tags = cat.tags(axes, group_by_proposal=True, case__proposal__in=[proposal.pk for proposal in proposals])
    origins = _origins(axes, levels)
    requirements = [
        _requirement(proposal, case, tags[proposal.pk][case['code']], axes, levels, origins, client=client, render=render)
        for proposal in proposals for case in discoveries[proposal.pk]['cases']
    ]
    dimensions = [node for axis in axes if (node := _dimension(axis, requirements, levels, client=client, render=render))]
    if requirements and not dimensions:
        # Nothing is classified yet: the reading is a single list.
        keys = [row['key'] for row in requirements]
        dimensions = [{**UNCATEGORIZED, 'test_data': [], 'count': len(keys), 'subcategories': [
            {**UNCATEGORIZED, 'test_data': [], 'count': len(keys), 'requirements': keys, 'references': []}]}]
    counts = defaultdict(int)
    for row in requirements:
        counts[row['proposal_id']] += 1
    return {
        # A case takes its module from the title above it. A new one at the end takes the last of them.
        'phases': [{'proposal_id': proposal.pk, 'title': proposal.title, 'order': order, 'count': counts[proposal.pk],
                    **({} if client else {'end_place': document.places(discoveries[proposal.pk])[None]})}
                   for proposal, order in phases],
        'count': len(requirements), 'general': render(levels.general), 'dimensions': dimensions,
        'requirements': requirements,
    }


def for_proposal(proposal, *, client_preview=False, render=test_data.public):
    """Read one proposal as the team, or exactly as its client would once it is shared."""
    catalog, phase = cat.catalog_for(cat.owner(proposal)), sharing.phase_of(proposal)
    result = _outline(catalog, [(proposal, phase.order if phase else None)], client=client_preview, render=render)
    if client_preview:
        return result
    levels = test_data.load(catalog, [proposal])
    return {
        **result, 'categories_etag': cat.etag(catalog), 'test_data_etag': test_data.etag(proposal, levels),
        'notices': test_data.notices(proposal, cat.axes(catalog), levels, [row['id'] for row in result['requirements']]),
        'text_locked': _signed(proposal),
        'previous_version': _unread(proposal, catalog),
        'client_visibility': sharing.visibility(proposal),
        'shared_catalog': bool(phase) and len(sharing.phases_of(phase.project)) > 1,
    }


def _unread(proposal, catalog):
    """What the previous version of the system wrote here and these cases do not have. Whoever edits them has to know."""
    from accounts.services import requirement_conversion as conversion
    from accounts.services import requirement_forms as forms
    t = forms.tables(ready=True)
    subjects = [forms.Discovery(t, proposal), *([forms.Levels(t, catalog)] if catalog.pk else [])]
    return [name for _, _, different in conversion.waiting(subjects) for name in different]


def _signed(proposal):
    from content.services.discovery_categories import locked
    return locked(proposal)


def for_project(project, *, client_preview=False):
    """Read every phase as the team, or the shared ones exactly as the client does."""
    if client_preview:
        return for_client(project)
    phases = sharing.phases_of(project)
    result = _outline(cat.catalog_for({'project_id': project.pk}),
                      [(phase.business_proposal, phase.order) for phase in phases], client=False)
    for row, phase in zip(result['phases'], phases):
        row.update(shared=sharing.is_shared(phase), test_data_etag=test_data.current_etag(phase.business_proposal))
    return result


def for_client(project, *, render=test_data.public):
    """The only reading that Platform serves. Not shared and not written look the same."""
    phases = sharing.shared_phases(project)
    if not phases:
        raise NotFound('El levantamiento no está disponible.')
    return _outline(cat.catalog_for({'project_id': project.pk}),
                    [(phase.business_proposal, phase.order) for phase in phases], client=True, render=render)


def every_entry(result):
    yield from result['general']
    for axis in result['dimensions']:
        yield from axis['test_data']
        for sub in axis['subcategories']:
            yield from sub['test_data']
    for row in result['requirements']:
        yield from row['test_data']
        yield from row['uses']


def reveal(data, *, proposal=None, project=None):
    """Return one password, only if the same person can see its datum in the reading."""
    if not isinstance(data, dict) or set(data) != {'id'} or not isinstance(data['id'], str):
        fail('Indica el dato con su id.', 'test_data_format')
    result = for_proposal(proposal, render=list) if proposal else for_client(project, render=list)
    return {'password': test_data.password(every_entry(result), data['id'])}
