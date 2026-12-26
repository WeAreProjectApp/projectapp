"""One ordered reading of the requirements discovery for the Panel, Platform and MCP.

First the general data, then each category with its subcategories, and in each
of them its data and its requirements. A requirement appears whole in its first
subcategory and as a reference in the others. Every requirement and every datum
travels once: the rest of the reading are keys.
"""
from collections import defaultdict

from django.db import transaction
from rest_framework.exceptions import NotFound

from accounts.services import requirement_categories as cat
from accounts.services import requirement_test_data as test_data
from accounts.services import requirement_visibility as sharing
from accounts.services.delivery_access import fail
from content.models import BusinessProposal
from content.services import proposal_requirements_grammar as grammar
from content.services.proposal_audit import log_proposal_change
from content.services.proposal_requirements_guide import current_grammar

BODY = ('description', 'roles', 'workflows', 'expected_result')


def _names(node):
    return {field: node[field] for field in ('key', 'name', 'name_es', 'name_en')}


UNCATEGORIZED = {'key': None, 'name': None, 'name_es': '', 'name_en': ''}


def _overridden(own, tags, axes, levels):
    """Upper data whose name a closer level also uses. They stay in sight, with a note."""
    named = {axis['key']: (axis['id'], {sub['key']: sub['id'] for sub in axis['subcategories']}) for axis in axes}
    subs = [entry for tag in tags
            for entry in levels.subcategories.get(named[tag['category']][1][tag['subcategory']], [])]
    parents = [entry for key in dict.fromkeys(tag['category'] for tag in tags)
               for entry in levels.categories.get(named[key][0], [])]
    names, result = {cat.normalized(entry['label']) for entry in own}, []
    for entries in (subs, parents, levels.general):
        labels = {entry['id']: cat.normalized(entry['label']) for entry in entries}
        result.extend(pk for pk, label in labels.items() if label and label in names)
        names.update(labels.values())
    return result


def _requirement(proposal, case, tags, axes, levels, *, client, render):
    saved = levels.cases.get((proposal.pk, case['id']))
    own = case['test_data'] if saved is None else saved
    row = {
        'key': f"{proposal.pk}-{case['id']}", 'id': case['id'], 'proposal_id': proposal.pk, 'title': case['title'],
        **{field: case[field] for field in BODY},
        'categories': tags, 'test_data': render(own), 'overridden': _overridden(own, tags, axes, levels),
    }
    if not client:
        row['test_data_source'] = 'saved' if saved is not None else 'text' if own else None
        if saved is not None and case['test_data']:
            row['test_data_in_text'] = render(case['test_data'])
    return row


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
    levels, config = test_data.load(catalog, proposals), current_grammar()
    tags = cat.tags(axes, group_by_proposal=True, proposal_id__in=[proposal.pk for proposal in proposals])
    requirements = [
        _requirement(proposal, case, tags[proposal.pk][case['id']], axes, levels, client=client, render=render)
        for proposal in proposals
        for case in grammar.cases(proposal.requirements_discovery.get('markdown', ''), config)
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
        'phases': [{'proposal_id': proposal.pk, 'title': proposal.title, 'order': order, 'count': counts[proposal.pk]}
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
    levels, in_text = test_data.load(catalog, [proposal]), test_data.written(proposal)
    return {
        **result, 'categories_etag': cat.etag(catalog), 'test_data_etag': test_data.etag(proposal, levels, in_text),
        'notices': test_data.notices(proposal, cat.axes(catalog), levels, in_text),
        'client_visibility': sharing.visibility(proposal),
        # General data and the ones of a category belong to the project: any phase that is shown opens them.
        'client_reads_project': bool(phase) and sharing.is_readable(phase.project),
        'shared_catalog': bool(phase) and len(sharing.phases_of(phase.project)) > 1,
    }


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


def _levels(result):
    """Every level of a reading with its data."""
    yield {'general': True}, result['general']
    for axis in result['dimensions']:
        yield {'category': axis['key']}, axis['test_data']
        for sub in axis['subcategories']:
            yield {'category': axis['key'], 'subcategory': sub['key']}, sub['test_data']
    for row in result['requirements']:
        yield {'proposal_id': row['proposal_id'], 'req_id': row['id']}, row['test_data']


def every_entry(result):
    for _, entries in _levels(result):
        yield from entries


@transaction.atomic
def reveal(data, actor, *, proposal=None, project=None):
    """Return one password, only if the same person can see its datum in the reading, and record who saw it."""
    if not isinstance(data, dict) or set(data) != {'id'} or not isinstance(data['id'], str):
        fail('Indica el dato con su id.', 'test_data_format')
    result = for_proposal(proposal, render=list) if proposal else for_client(project, render=list)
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
