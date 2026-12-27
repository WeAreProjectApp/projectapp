"""Catalog transfer is a precondition of a commercial link, never a side effect of reading."""
from django.db import transaction
from django.db.models import Q
from accounts.models import Project, ProjectPhase
from accounts.services import requirement_cases as cases
from accounts.services import requirement_categories as cat
from accounts.services import requirement_test_data as test_data
from accounts.services import requirement_visibility as sharing
from accounts.services.delivery_access import DeliveryConflict, fail, require_admin


def _origin(proposal, source, context, lock):
    scope = {'proposal_id': proposal.pk}
    if source:
        scope = {'project_id': source.pk}
    elif context:
        scope = {'retention_context_id': context.pk}
    return cat.catalog_for(scope, lock=lock)


def _labels(proposal):
    """Every label of a proposal, also the ones that outlived their case. A catalog cannot leave while one points to it."""
    return cat.Assignment.objects.filter(Q(case__proposal=proposal) | Q(case=None, proposal=proposal))


def _refuse_waiting(proposal, origin):
    """The catalog that joins another one leaves. Whatever the previous version wrote in it would leave with it."""
    from accounts.services import requirement_conversion as conversion, requirement_forms as forms
    t = forms.tables(ready=True)
    if any(conversion.waiting([forms.Discovery(t, proposal), forms.Levels(t, origin)])):
        fail('La versión anterior del sistema escribió en este levantamiento y falta elegir qué se queda. '
             'Avisa a quien administra el servidor antes de vincularlo.', 'previous_version_waiting')


def preview(proposal, project=None, *, source=None, context=None, lock=False):
    origin = _origin(proposal, source, context, lock)
    if not origin.pk or (source is not None and source == project):
        return None
    target = cat.catalog_for({'project_id': project.pk if project else None}, lock=lock) if project else cat.Catalog()
    incoming, existing = cat.axes(origin), cat.axes(target)
    if source or context:
        used = set(_labels(proposal).values_list('subcategory_id', flat=True))
        incoming = [{**a, 'subcategories': [s for s in a['subcategories'] if s['id'] in used]} for a in incoming]
        incoming = [a for a in incoming if a['subcategories']]
        if not incoming and not (cases.exists(proposal) and test_data.load(origin).general):
            return None
    lookup = {a['key']: a for a in existing}
    collisions = []
    for axis in incoming:
        if axis['key'] not in lookup:
            continue
        match = lookup[axis['key']]
        collisions.append({'key': axis['key'], 'incoming': axis['name'], 'existing': match['name'],
                           'subcategories': sorted({s['key'] for s in axis['subcategories']} &
                                                   {s['key'] for s in match['subcategories']})})
    result = {'proposal_id': proposal.pk, 'project_id': project.pk if project else None,
              'source_etag': cat.etag(origin), 'target_etag': cat.etag(target),
              'incoming': incoming, 'existing': existing, 'collisions': collisions, 'strategy': 'keep_target'}
    if data := test_data.link_summary(origin, target, incoming):
        result.update(test_data=data, client_reads_target=bool(project) and sharing.is_readable(project))
    return {**result, 'preview_hash': cat.digest(result), 'requires_confirmation': True}


def verify(proposal, project, confirmation, *, source=None, context=None):
    report = preview(proposal, project, source=source, context=context, lock=True)
    if not report and not confirmation:
        return
    if not isinstance(confirmation, dict) or confirmation.get('confirm') is not True:
        error = DeliveryConflict({'detail': 'Revisa y confirma la fusión del catálogo.', 'code': 'category_merge_required'})
        error.detail['category_merge'] = report
        raise error
    if not report or any(confirmation.get(k) != report[k] for k in ('source_etag', 'target_etag', 'preview_hash', 'strategy')):
        raise DeliveryConflict({'detail': 'Actualiza la vista previa de categorías.', 'code': 'stale_category_merge'})
    return report


@transaction.atomic
def link(proposal, project, confirmation, actor, *, source=None, context=None, new_project=False):
    if not confirmation and not cat.Catalog.objects.filter(proposal=proposal).exists() and not source and not context:
        return
    if actor is None:
        fail('Falta autorización para fusionar.')
    require_admin(actor)
    Project.objects.select_for_update().get(pk=project.pk)
    cat.BusinessProposal.objects.select_for_update().get(pk=proposal.pk)
    report = verify(proposal, None if new_project else project, confirmation, source=source, context=context)
    if not report:
        return
    if ProjectPhase.objects.filter(business_proposal=proposal, project__isnull=False).exclude(
        project=source or project,
    ).exists():
        fail('La propuesta ya está en otro proyecto.')
    target = cat.catalog_for({'project_id': project.pk}, lock=True)
    if new_project and target.pk:
        raise DeliveryConflict()
    if not target.pk:
        target.save()
    origin = _origin(proposal, source, context, True)
    _refuse_waiting(proposal, origin)
    mapping, axes = {}, {}
    for incoming in report['incoming']:
        axis, _ = target.categories.get_or_create(key=incoming['key'], defaults={k: incoming[k] for k in cat.AXIS})
        axes[incoming['id']] = axis.pk
        if not incoming['client_visible'] and axis.client_visible:
            fail('Revisa la visibilidad de la categoría interna antes de vincular.', 'internal_collision')
        for sub in incoming['subcategories']:
            dest, _ = axis.subcategories.get_or_create(key=sub['key'], defaults={k: sub[k] for k in cat.ENTRY})
            mapping[sub['id']] = dest.pk
    items = cat.axes(target)
    for tags in cat.tags(report['incoming'], case__proposal=proposal).values():
        cat.validate_keys(items, cat.pairs(tags), previous=cat.pairs(tags))
    for assignment in _labels(proposal).filter(subcategory_id__in=mapping).select_related('case'):
        cat.event(origin, actor, 'remove', **cat.named(assignment), subcategory_id=assignment.subcategory_id)
        assignment.subcategory_id = mapping[assignment.subcategory_id]
        assignment.save(update_fields=['subcategory'])
        cat.event(target, actor, 'add', **cat.named(assignment), subcategory_id=assignment.subcategory_id)
    # Another phase of that project may still use its data, so the proposal takes a copy of them.
    test_data.carry(origin, target, report['incoming'], axes, mapping, proposal=proposal if source or context else None)
    if source:
        cat.bump(origin)
    elif not context:
        origin.events.update(catalog=target)
        origin.delete()
    cat.event(target, actor, 'link', proposal_id=proposal.pk, preview_hash=report['preview_hash'])
    cat.bump(target)
