"""Catalog ownership, optimistic writes and immutable assignment history."""
from collections import defaultdict
from hashlib import sha256
import json
import re
import unicodedata

from django.core.exceptions import ValidationError as ModelError
from django.db import transaction
from django.utils.text import slugify
from rest_framework.exceptions import ValidationError

from accounts.models import (
    Project, ProjectPhase, Requirement, RequirementAssignment as Assignment,
    RequirementCatalog as Catalog, RequirementCategory as Category,
    RequirementCategoryRequest as Operation, RequirementSubcategory as Subcategory,
)
from accounts.services.delivery_access import DeliveryConflict, fail
from content.models import BusinessProposal

DEFAULT_AXES = ('Roles', 'Módulos', 'Funcionalidades', 'Integraciones', 'Componentes', 'Vistas')
DERIVATIONS = {'roles': 'role_labels', 'modulos': 'module_labels'}
ENTRY = ('key', 'name', 'name_es', 'name_en', 'description', 'aliases', 'order', 'archived')
AXIS = (*ENTRY, 'selection', 'required', 'client_visible', 'derive_from')
# The key of the categories that keep what a project had when its client changed. Only the team ever reads them, and the
# screens know them by this beginning too (utils/requirementOutline.js).
APART = 'cliente-anterior-'
# They separate one category from another where a document names them.
NOT_IN_A_NAME = re.compile(r'[;›<>|\r\n]')


def normalized(value):
    return ' '.join(''.join(
        c for c in unicodedata.normalize('NFKD', str(value).casefold()) if not unicodedata.combining(c)
    ).split())


def digest(data):
    return sha256(json.dumps(data, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def projects_of(proposal_id):
    return set(ProjectPhase.objects.filter(
        business_proposal=proposal_id, project__isnull=False,
    ).values_list('project_id', flat=True))


def take_turn(proposal_id):
    """Lock the project of a proposal and then the proposal, or return None when it does not exist.

    Linking, approving and reassigning a proposal also take the project first. Two writers that took
    them in different orders would wait for each other.
    """
    projects = projects_of(proposal_id)
    list(Project.objects.select_for_update().filter(pk__in=projects).order_by('pk'))
    proposal = BusinessProposal.objects.select_for_update().filter(pk=proposal_id).first()
    if projects_of(proposal_id) != projects:
        raise DeliveryConflict('La propuesta acaba de cambiar de proyecto. Vuelve a intentarlo.')
    return proposal


def owner(proposal=None, project=None, *, lock=False):
    if proposal:
        if lock:
            take_turn(proposal.pk)
        projects = projects_of(proposal.pk)
        if len(projects) > 1:
            fail('La propuesta pertenece a varios proyectos. Revisa la vinculación.', 'ambiguous_project')
        if not projects:
            # An archived commercial phase retains its project catalog. A
            # proposal must not create a second catalog on top of its tags.
            retained = Assignment.objects.filter(
                case__proposal=proposal, subcategory__category__catalog__retention_context__isnull=False,
            ).values_list('subcategory__category__catalog_id', flat=True).first()
            if retained:
                if lock:
                    fail('Reasigna la propuesta antes de cambiar el catálogo conservado.', 'retained_catalog')
                return {'pk': retained}
            return {'proposal_id': proposal.pk}
        project_id = projects.pop()
    else:
        project_id = project.pk
    if lock and not proposal:
        Project.objects.select_for_update().get(pk=project_id)
    return {'project_id': project_id}


def catalog_for(scope, *, lock=False):
    qs = Catalog.objects.select_for_update() if lock else Catalog.objects
    return qs.filter(**scope).first() or Catalog(**scope)


def etag(catalog):
    return digest([catalog.project_id, catalog.proposal_id, catalog.pk, catalog.revision])


def check(catalog, token):
    if not token or token != etag(catalog):
        raise DeliveryConflict({'detail': 'Actualiza el catálogo antes de guardar.', 'code': 'stale_categories'})


def bump(catalog):
    catalog.revision += 1
    catalog.save(update_fields=['revision'])


def entry(item, fields):
    return {'id': item.pk, **{field: getattr(item, field) for field in fields}}


def axes(catalog, *, client=False):
    if not catalog.pk:
        return []
    qs = catalog.categories.prefetch_related('subcategories')
    if client:
        qs = qs.filter(client_visible=True)
    return [{**entry(axis, AXIS), 'subcategories': [entry(s, ENTRY) for s in axis.subcategories.all()]}
            for axis in qs]


def option_map(items):
    return {(axis['key'], sub['key']): sub for axis in items for sub in axis['subcategories']}


def named(assignment):
    """How the history names whoever has a label. A label can outlive its case: then only its old code is left."""
    case = assignment.case
    return {'proposal_id': case.proposal_id if case else assignment.proposal_id, 'req_id': case.code if case else assignment.req_id,
            'delivery_requirement_id': assignment.delivery_requirement_id}


def in_use(**filters):
    """The labels of cases and guides that exist. One that outlived its case classifies nothing."""
    return Assignment.objects.filter(**filters).exclude(case=None, delivery_requirement=None)


def brief(catalog):
    items = axes(catalog)
    counts = defaultdict(set)
    if catalog.pk:
        for sid, case_id, did in in_use(subcategory__category__catalog=catalog).values_list(
            'subcategory_id', 'case_id', 'delivery_requirement_id',
        ):
            counts[sid].add((case_id, did))
    for axis in items:
        unique = set()
        for sub in axis['subcategories']:
            unique.update(counts[sub['id']])
            sub['count'] = len(counts[sub['id']])
        axis['count'] = len(unique)
    return {'project_id': catalog.project_id, 'proposal_id': catalog.proposal_id,
            'categories_etag': etag(catalog), 'categories': items, 'templates': {'default': list(DEFAULT_AXES)}}


def event(catalog, actor, action, **detail):
    catalog.events.create(author=actor, action=action, detail=detail)


def pairs(values):
    if not isinstance(values, list) or any(
        not isinstance(x, dict) or set(x) != {'category', 'subcategory'}
        or not all(isinstance(v, str) and v for v in x.values()) for x in values
    ):
        fail('Usa pares de claves category y subcategory.', 'category_format')
    return {(x['category'], x['subcategory']) for x in values}


def as_pairs(keys):
    return [{'category': a, 'subcategory': b} for a, b in sorted(keys)]


def validate_keys(items, keys, *, previous=(), complete=False):
    available = option_map(items)
    if unknown := keys - available.keys():
        raise ValidationError({'code': 'unknown_category', 'unknown': as_pairs(unknown)})
    for axis in items:
        selected = [k for k in keys if k[0] == axis['key']]
        if any(k not in previous and (axis['archived'] or available[k]['archived']) for k in selected):
            fail('La opción está archivada.', 'category_archived')
        if axis['selection'] == 'single' and len(selected) > 1:
            fail('Elige una sola subcategoría.', 'category_single')
        if complete and axis['required'] and not axis['archived'] and not selected:
            fail(f"Completa {axis['name']}.", 'category_required')


def tags(items, *, group_by_proposal=False, **filters):
    result = defaultdict(lambda: defaultdict(list)) if group_by_proposal else defaultdict(list)
    visible = {s['id']: (a, b) for (a, b), s in option_map(items).items()}
    if visible:
        for proposal_id, did, code, sid in Assignment.objects.filter(
            subcategory_id__in=visible, **filters,
        ).order_by('subcategory__category__order', 'subcategory__order', 'subcategory_id').values_list(
            'case__proposal_id', 'delivery_requirement_id', 'case__code', 'subcategory_id',
        ):
            a, b = visible[sid]
            target = result[proposal_id] if group_by_proposal else result
            target[did or code].append({'category': a, 'subcategory': b})
    return result


def change_tags(catalog, actor, assignments, *, proposal=None, source='manual', complete=False):
    from accounts.services.requirement_cases import codes
    if not isinstance(assignments, list) or not assignments:
        fail('Envía asignaciones por requerimiento.')
    discovery = proposal is not None
    field = 'req_id' if discovery else 'delivery_requirement_id'
    ids = [a.get(field) if isinstance(a, dict) else None for a in assignments]
    if any(type(pk) is not (str if discovery else int) for pk in ids) or len(set(ids)) != len(ids):
        fail('Revisa los identificadores de los requerimientos.')
    if discovery:
        allowed = codes(proposal)
        scope = {'case__proposal': proposal}
    else:
        allowed = set(Requirement.objects.filter(
            pk__in=ids, stage__phase__scope__contract__project_id=catalog.project_id, case__isnull=True,
        ).values_list('pk', flat=True))
        if joined := list(Requirement.objects.filter(pk__in=ids, case__isnull=False).values_list('key', flat=True)[:5]):
            fail(f"{', '.join(joined)}: es un caso del levantamiento. Clasifícalo allá, con set_requirement_discovery_categories.",
                 'comes_from_discovery')
        scope = {'delivery_requirement_id__in': ids}
    if set(ids).difference(allowed):
        fail('Requerimiento ajeno al catálogo.', 'category_target')
    items = axes(catalog)
    options = option_map(items)
    current = tags(items, **scope)
    counts = {'created': 0, 'removed': 0, 'changed': 0}
    for assignment, pk in zip(assignments, ids):
        old = pairs(current[pk])
        supplied = pairs(assignment.get('categories'))
        mode = assignment.get('mode')
        if mode not in ('add', 'remove', 'replace') or set(assignment) != {field, 'categories', 'mode'}:
            fail('Usa add, remove o replace.')
        if mode == 'remove' and supplied - options.keys():
            fail('Subcategoría desconocida.', 'unknown_category')
        new = {'add': old | supplied, 'remove': old - supplied, 'replace': supplied}[mode]
        validate_keys(items, new, previous=old, complete=complete)
        target = {'case_id': allowed[pk]} if discovery else {field: pk}
        named = {'proposal_id': proposal.pk, 'req_id': pk} if discovery else target
        counts['changed'] += int(old != new)
        for key in sorted(old ^ new):
            sid = options[key]['id']
            if key in new:
                Assignment.objects.create(**target, subcategory_id=sid, author=actor, source=source)
                counts['created'] += 1
            else:
                Assignment.objects.filter(**target, subcategory_id=sid).delete()
                counts['removed'] += 1
            event(catalog, actor, 'add' if key in new else 'remove', **named,
                  subcategory_id=sid, category=key[0], subcategory=key[1], source=source)
    if counts['changed']:
        bump(catalog)
    return counts


def _entry(catalog, data):
    is_sub = 'category' in data
    if not isinstance(data.get('key'), str) or is_sub and not isinstance(data['category'], str):
        fail('Usa claves de texto.')
    fields = ENTRY if is_sub else AXIS
    if set(data) - set(fields) - {'category'} or not re.fullmatch('[a-z0-9][a-z0-9_-]{0,79}', str(data.get('key', ''))):
        fail('Usa una clave estable en minúsculas y campos conocidos.')
    manager = catalog.categories
    if is_sub:
        parent = manager.filter(key=data['category'], archived=False).first()
        if not parent:
            fail('Categoría inexistente o archivada.')
        manager = parent.subcategories
    item = manager.filter(key=data['key']).first()
    if not item:
        item = Subcategory(category=parent) if is_sub else Category(catalog=catalog)
    before = entry(item, fields)
    for field in fields:
        if field in data:
            value = data[field]
            if type(value) is not type(getattr(item, field)):
                fail(f'Valor no válido para {field}.')
            setattr(item, field, value)
    if not item.name:
        item.name = item.name_es or item.name_en
    labels = [item.name, *(name for name in (item.name_es, item.name_en) if name), *item.aliases]
    if any(not isinstance(v, str) or not v.strip() or len(v) > 120 or NOT_IN_A_NAME.search(v) for v in labels):
        fail('Revisa el nombre y los alias.')
    if not is_sub and item.client_visible and item.key.startswith(APART):
        fail('Esta categoría guarda los datos de un cliente anterior, y sólo la ve el equipo. Para mostrar uno, escríbelo en su nivel.',
             'previous_client_data')
    if not is_sub and item.pk and item.selection == 'single':
        from django.db.models import Count
        if in_use(subcategory__category=item).values(
            'case_id', 'delivery_requirement_id',
        ).annotate(n=Count('pk')).filter(n__gt=1).exists():
            fail('Reasigna primero los requerimientos con varias opciones.')
    try:
        item.full_clean()
    except ModelError as exc:
        raise ValidationError(exc.message_dict) from exc
    if before == entry(item, fields):
        return False
    item.save()
    return True


def _archive_preview(catalog, entries):
    archived = []
    for entry_data in entries:
        key = entry_data.get('key')
        parent_key = entry_data.get('category')
        if entry_data.get('archived') is not True or not isinstance(key, str):
            continue
        if parent_key is None:
            count = in_use(
                subcategory__category__catalog=catalog, subcategory__category__key=key,
                subcategory__category__archived=False,
            ).count()
        elif isinstance(parent_key, str):
            count = in_use(
                subcategory__category__catalog=catalog, subcategory__category__key=parent_key,
                subcategory__key=key, subcategory__archived=False,
            ).count()
        else:
            continue
        if count:
            archived.append({'category': parent_key, 'key': key, 'assignments': count})
    if archived:
        return {'archive': archived, 'categories_etag': etag(catalog)}
    return None


def merge_options(catalog, actor, data):
    axis = catalog.categories.filter(key=data.get('category'), archived=False).first()
    if not axis or data.get('from') == data.get('into'):
        fail('Elige dos subcategorías distintas de la misma categoría.')
    src = axis.subcategories.filter(key=data.get('from'), archived=False).first()
    dst = axis.subcategories.filter(key=data.get('into'), archived=False).first()
    if not src or not dst:
        fail('Selecciona dos subcategorías activas.')
    from accounts.services import requirement_test_data as test_data
    from accounts.services.delivery_cases import readership
    audience = readership(catalog)
    source = audience['subcategory', src.pk]
    preview = {'from': entry(src, ENTRY), 'into': entry(dst, ENTRY),
               'assignments': in_use(subcategory=src).count(), 'categories_etag': etag(catalog),
               **({'published_cases': len(source)} if source else {})}
    if moving := test_data.merge_summary(src, dst):
        preview.update(test_data=moving, client_reads_target=bool(source or audience['subcategory', dst.pk]))
    if data.get('confirm') is not True:
        return {'requires_confirmation': True, 'preview': preview, 'preview_hash': digest(preview)}
    if data.get('preview_hash') != digest(preview):
        raise DeliveryConflict()
    for item in src.assignments.select_related('case'):
        target = {'case_id': item.case_id, 'delivery_requirement_id': item.delivery_requirement_id}
        if not any(target.values()):
            # It has no case any more, and its code is all that it says.
            target = {'proposal_id': item.proposal_id, 'req_id': item.req_id}
        if not dst.assignments.filter(**target).exists():
            dst.assignments.create(**target, source='manual', author=actor)
            event(catalog, actor, 'add', subcategory_id=dst.pk, **named(item))
        event(catalog, actor, 'remove', subcategory_id=src.pk, **named(item))
        item.delete()
    test_data.merge_subcategory(src, dst)
    src.archived = True
    src.save(update_fields=['archived'])
    return None


def confirmed_suggestions(items, rows, assignments, discovery):
    field = 'req_id' if discovery else 'delivery_requirement_id'
    valid = {r[field]: pairs(r['categories']) for r in suggestions(items, rows, discovery)}
    if not isinstance(assignments, list) or any(
        not isinstance(a, dict) or a.get('mode') != 'add'
        or not pairs(a.get('categories')) <= valid.get(a.get(field), set()) for a in assignments
    ):
        fail('Consulta de nuevo las sugerencias.', 'invalid_suggestion')


def matches(items, value):
    token = normalized(value)
    if not token:
        return []
    return [item for item in items if token in {
        normalized(label) for label in (
            item['name'], item['key'], item.get('name_es'), item.get('name_en'), *item['aliases'],
        ) if label
    }]


def suggestions(items, rows, discovery=True):
    result = []
    for row in rows:
        keys = set()
        for axis in items:
            field = axis['derive_from']
            if not field or axis['archived']:
                continue
            for label in row.get(field, []):
                found = matches(axis['subcategories'], label)
                if len(found) == 1 and not found[0]['archived']:
                    keys.add((axis['key'], found[0]['key']))
        if new := keys - pairs(row['categories']):
            result.append({'req_id' if discovery else 'delivery_requirement_id': row['id'],
                           'mode': 'add', 'categories': as_pairs(new)})
    return result


@transaction.atomic
def write(actor, data, *, proposal=None, project=None, require_workspace_version=True):
    """REST and MCP resolve permissions before entering this transaction."""
    scope = owner(proposal, project, lock=True)
    catalog = catalog_for(scope, lock=True)
    request_id = data.get('request_id')
    if not isinstance(request_id, str) or not request_id.strip() or len(request_id) > 100:
        fail('Indica request_id.')
    fingerprint = digest([scope, proposal.pk if proposal else None, data])
    previous = Operation.objects.filter(actor=actor, request_id=request_id).first()
    if previous:
        if previous.digest != fingerprint:
            raise DeliveryConflict()
        return previous.result
    check(catalog, data.get('if_match'))
    if project and (require_workspace_version or 'expected_version' in data):
        from accounts.services.delivery_workflow import _workspace_version
        if data.get('expected_version') != _workspace_version(project):
            raise DeliveryConflict()
    action = data.get('action')
    if action == 'merge':
        if not catalog.pk:
            fail('El catálogo está vacío.')
        if preview := merge_options(catalog, actor, data):
            return preview
    elif action == 'seed':
        # General test data can exist before the first category, and so can what a previous client left apart.
        if data.get('template') != 'default' or (catalog.pk and catalog.categories.exclude(key__startswith=APART).exists()):
            fail('Elige la plantilla predeterminada para un catálogo nuevo.')
        if data.get('confirm') is not True:
            return {'requires_confirmation': True, 'preview': list(DEFAULT_AXES)}
        if not catalog.pk:
            catalog.save()
        for index, name in enumerate(DEFAULT_AXES):
            key = slugify(name)
            catalog.categories.create(name=name, key=key, order=index, derive_from=DERIVATIONS.get(key, ''))
    elif action == 'upsert':
        entries = data.get('entries')
        if not isinstance(entries, list) or not entries or not all(isinstance(x, dict) for x in entries):
            fail('Indica las entradas del catálogo.')
        archive_preview = _archive_preview(catalog, entries) if catalog.pk else None
        if archive_preview:
            if data.get('confirm') is not True:
                return {
                    'requires_confirmation': True, 'preview': archive_preview,
                    'preview_hash': digest(archive_preview),
                }
            if data.get('preview_hash') != digest(archive_preview):
                raise DeliveryConflict('Revisa la vista previa de archivo actualizada.')
        if not catalog.pk:
            catalog.save()
        changes = [_entry(catalog, item) for item in entries]
        if not any(changes):
            result = brief(catalog)
            Operation.objects.create(actor=actor, request_id=request_id, digest=fingerprint, result=result)
            return result
    elif action == 'assign':
        assignments = data.get('assignments')
        source = 'manual'
        if data.get('accept_suggestions'):
            if data.get('confirm') is not True:
                fail('Confirma las sugerencias.')
            from accounts.services.requirement_query import rows_for
            rows = rows_for(catalog, actor, proposal=proposal, project=project)[1]
            confirmed_suggestions(axes(catalog), rows, assignments, bool(proposal))
            source = 'derived'
        counts = change_tags(catalog, actor, assignments, proposal=proposal, source=source,
                             complete=data.get('complete') is True)
    else:
        fail('Operación desconocida.')
    if action != 'assign':
        event(catalog, actor, action, request_id=request_id, entries=data.get('entries', []))
        bump(catalog)
    result = brief(catalog)
    if action == 'assign':
        result['changes'] = counts
    Operation.objects.create(actor=actor, request_id=request_id, digest=fingerprint, result=result)
    return result


def record_removals(project, actor, kind, node):
    """Retain a removal record even when a parent draft is deleted."""
    path = {
        'contracts': 'stage__phase__scope__contract', 'amendments': 'stage__phase__scope__amendment',
        'scopes': 'stage__phase__scope', 'phases': 'stage__phase', 'stages': 'stage', 'requirements': 'pk',
    }[kind]
    catalog = catalog_for({'project_id': project.pk}, lock=True)
    if not catalog.pk:
        return
    targets = Requirement.objects.filter(**{path: node if kind != 'requirements' else node.pk})
    changes = list(Assignment.objects.filter(delivery_requirement__in=targets))
    for item in changes:
        event(catalog, actor, 'remove', delivery_requirement_id=item.delivery_requirement_id,
              source=item.source, subcategory_id=item.subcategory_id)
    if changes:
        bump(catalog)
