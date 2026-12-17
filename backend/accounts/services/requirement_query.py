"""One authorized projection and faceting engine for the Panel, Platform and MCP."""
from collections import Counter, defaultdict

from accounts.models import DiscoveryReference, Requirement
from accounts.services import requirement_categories as cat
from accounts.services.delivery_access import fail, is_admin
from content.services import proposal_requirements_grammar as grammar
from content.services.proposal_requirements_guide import current_grammar


def rows_for(catalog, actor, *, proposal=None, project=None, client_preview=False):
    client = not proposal and not is_admin(actor)
    items = cat.axes(catalog, client=client or client_preview)
    if proposal:
        rows = grammar.interpreted(proposal.requirements_discovery.get('markdown', ''), current_grammar())
        tags = cat.tags(items, proposal=proposal)
        for row in rows:
            row.pop('annotations')
            row.update(key=row['id'], categories=tags[row['id']], phase_id=proposal.pk, phase=proposal.title,
                       stage_id=proposal.pk, stage='Levantamiento', review_status='pending')
        return items, rows
    from accounts.services.delivery_workflow import overview
    visible = overview(project.pk, actor)
    rows = []
    for scope in visible['scopes']:
        for phase in scope['phases']:
            for stage in phase['stages']:
                for req in stage['requirements']:
                    row = {k: req[k] for k in ('id', 'key', 'title', 'description', 'guide', 'review_status', 'version')}
                    row.update(phase_id=phase['id'], phase=phase['title'], stage_id=stage['id'], stage=stage['title'],
                               publication_id=stage['publication_id'], expected_result=req['guide'].get('expected_result', ''))
                    if not client:
                        row['role_labels'] = [req['guide'].get('role', '')]
                    rows.append(row)
    ids = [r['id'] for r in rows]
    tags = cat.tags(items, delivery_requirement_id__in=ids)
    refs = {r.pop('requirement_id'): r for r in DiscoveryReference.objects.filter(
        requirement_id__in=ids,
    ).values('requirement_id', 'proposal_id', 'req_id', 'revision')} if not client else {}
    for row in rows:
        row['categories'] = tags[row['id']]
        if row['id'] in refs:
            row['discovery_ref'] = refs[row['id']]
    return items, rows


def progress(rows):
    return {'count': len(rows), 'progress': dict(Counter(r['review_status'] for r in rows))}


def tree(items, rows, group_by=None, page=None):
    """Disjoint root counts, multi-membership leaves and phase groups."""
    nodes = []
    for axis in items:
        if group_by and axis['key'] != group_by:
            continue
        groups = defaultdict(list)
        for row in rows:
            keys = [t['subcategory'] for t in row['categories'] if t['category'] == axis['key']]
            for key in keys or [None]:
                groups[key].append(row)
        children = []
        for sub in [*axis['subcategories'], {'key': None, 'name': 'Sin categoría'}]:
            members = groups[sub['key']]
            if not members:
                continue
            phases = defaultdict(list)
            for member in members:
                phases[member['phase_id']].append(member)
            children.append({'key': sub['key'], 'name': sub['name'], **progress(members), 'phases': [
                {'id': pk, 'name': group[0]['phase'], **progress(group),
                 'requirements': [r['id'] for r in group if page is None or r['id'] in page]}
                for pk, group in phases.items()
            ]})
        nodes.append({'key': axis['key'], 'name': axis['name'], **progress(rows), 'children': children})
    return nodes


def stages(rows, page):
    groups = defaultdict(list)
    for row in rows:
        groups[row['stage_id']].append(row)
    return [{'key': pk, 'name': group[0]['stage'], 'phase_id': group[0]['phase_id'], 'phase': group[0]['phase'],
             **progress(group), 'requirements': [r['id'] for r in group if r['id'] in page]}
            for pk, group in groups.items()]


def _number(value, maximum):
    if type(value) is not int or not 1 <= value <= maximum:
        fail('Usa un número de página y tamaño válidos.')
    return value


def _search_values(row):
    for key in ('key', 'title', 'description', 'expected_result'):
        yield row.get(key, '')
    guide = row.get('guide', {})
    for key in ('role', 'environment', 'preparation', 'access', 'data', 'allowed_actions',
                'failure_signals', 'blocked_actions', 'blocked_result', 'dependencies',
                'steps', 'blocked_steps'):
        value = guide.get(key)
        if isinstance(value, list):
            yield from value
        elif value:
            yield value


def query(items, rows, filters):
    group = filters.get('group_by') or 'stage'
    if not isinstance(group, str) or any(type(filters[k]) is not int for k in ('phase_id', 'stage_id') if k in filters):
        fail('Revisa el eje y los identificadores de fase y etapa.')
    if not isinstance(filters.get('text', ''), str) or not isinstance(filters.get('uncategorized', False), bool):
        fail('Revisa los filtros de texto y clasificación.')
    stage_mode = group == 'stage'
    group = group.removeprefix('category:')
    page, size = _number(filters.get('page', 1), 1000000), _number(filters.get('page_size', 50), 100)
    text = cat.normalized(filters.get('text', ''))
    selected = defaultdict(set)
    facets = defaultdict(set)
    for pair in cat.pairs(filters.get('subcategories', [])):
        selected['category', pair[0]].add(('option', *pair))
    statuses = filters.get('status', [])
    if not isinstance(statuses, list) or any(s not in Requirement.ReviewStatus.values for s in statuses):
        fail('Usa estados de validación conocidos.')
    for key in ('phase_id', 'stage_id'):
        if filters.get(key):
            selected[key].add(filters[key])
    selected['status'].update(statuses)
    base = set()
    for row in rows:
        pk = row['id']
        if text and not any(text in cat.normalized(value) for value in _search_values(row)):
            continue
        base.add(pk)
        facets[row['review_status']].add(pk)
        for key in ('phase_id', 'stage_id'):
            facets[key, row[key]].add(pk)
        for pair in cat.pairs(row['categories']):
            facets['option', *pair].add(pk)
        if not row['categories'] or (not stage_mode and all(t['category'] != group for t in row['categories'])):
            facets[None].add(pk)
    if not stage_mode and not any(a['key'] == group for a in items):
        base.clear()
    if filters.get('uncategorized'):
        selected['empty'].add(None)
    for field in ('phase_id', 'stage_id'):
        if field in selected:
            selected[field] = {(field, value) for value in selected[field]}

    def matching(skip=None):
        found = base.copy()
        for key, values in selected.items():
            if values and key != skip:
                found.intersection_update(set().union(*(facets[v] for v in values)))
        return found

    def count(key, option, single=False):
        choices = {option} if single else selected.get(key, set()) | {option}
        return len(matching(key) & set().union(*(facets[v] for v in choices)))

    matched = matching()
    result = [r for r in rows if r['id'] in matched]
    batch = result[(page - 1) * size:page * size]
    ids = {r['id'] for r in batch}
    options = []
    for axis in items:
        subs = [{'key': s['key'], 'name': s['name'], 'archived': s['archived'],
                 'count': count(('category', axis['key']), ('option', axis['key'], s['key']))} for s in axis['subcategories']
                if not s['archived'] or facets['option', axis['key'], s['key']]]
        if not axis['archived'] or any(facets['option', axis['key'], s['key']] for s in subs):
            options.append({'key': axis['key'], 'name': axis['name'], 'subcategories': subs})
    dimensions = {
        field: [{'id': pk, 'name': name, 'count': count(field, (field, pk), True)}
                for pk, name in dict((r[field], r[field[:-3]]) for r in rows).items()]
        for field in ('phase_id', 'stage_id')
    }
    return {**progress(result), 'page': page, 'page_size': size, 'requirements': batch,
            'tree': stages(result, ids) if stage_mode else tree(items, result, group, ids),
            'facets': {**dimensions, 'categories': options, 'uncategorized': count('empty', None),
                       'status': {s: count('status', s) for s in Requirement.ReviewStatus.values}}}


def read(actor, filters, *, proposal=None, project=None):
    catalog = cat.catalog_for(cat.owner(proposal, project))
    admin = bool(proposal) or is_admin(actor)
    action = filters.get('action', 'query')
    if action == 'catalog' and admin:
        data = cat.brief(catalog)
        if catalog.pk:
            data['history'] = list(catalog.events.order_by('-pk').values(
                'id', 'action', 'detail', 'author_id', 'created_at',
            )[:100])
        return data
    items, rows = rows_for(catalog, actor, proposal=proposal, project=project,
                           client_preview=filters.get('client_preview') is True)
    if action == 'suggest' and admin:
        return {'categories_etag': cat.etag(catalog), 'assignments': cat.suggestions(items, rows, bool(proposal))}
    if action != 'query':
        fail('Consulta no disponible.')
    return query(items, rows, filters)
