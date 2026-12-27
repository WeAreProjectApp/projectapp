"""Category sidecar for cited delivery drafts. Never mutate approval payloads."""
import re
from accounts.models import DiscoveryReference, ProjectPhase, Requirement
from accounts.services import requirement_categories as cat
from accounts.services.delivery_access import fail


def discovery_source(context, item):
    from accounts.services.delivery_authoring import _capture_source
    from content.services.proposal_requirements_discovery import document
    pk = item['discovery_proposal_id']
    phase = context.project.phases.select_related('business_proposal').filter(business_proposal_id=pk).first()
    current = document(phase.business_proposal) if phase else None
    if not current or context.mode != 'guides' or item['role'] != 'reference':
        fail('Selecciona un levantamiento del proyecto como referencia de guía.', 'discovery_source')
    return _capture_source(
        context, key=f'discovery-{pk}', origin='requirements_discovery', source_id=pk,
        title=f'Levantamiento · {phase.business_proposal.title}'[:300], role='reference',
        markdown=current['markdown'], snapshot={'revision': current['revision'], 'proposal_id': pk},
        note=item['applicability_note'], version_kind='discovery_revision',
    )


def current_reference(project, commercial_phase_id, ref):
    from accounts.services.requirement_cases import codes
    from content.services.proposal_requirements_discovery import document

    if (not isinstance(ref, dict) or set(ref) != {'proposal_id', 'req_id'}
            or type(ref['proposal_id']) is not int or not isinstance(ref['req_id'], str)):
        fail('Usa proposal_id y req_id en discovery_ref.', 'discovery_ref')
    commercial = ProjectPhase.objects.filter(
        project=project, business_proposal_id=ref['proposal_id'], pk=commercial_phase_id,
    ).select_related('business_proposal').first()
    current = document(commercial.business_proposal) if commercial else None
    if not current:
        fail('Cita el levantamiento vigente de la fase comercial.', 'discovery_source')
    if ref['req_id'] not in codes(commercial.business_proposal):
        fail('El REQ indicado no pertenece al levantamiento.', 'discovery_citation')
    return {**ref, 'revision': current['revision']}


def resolve_reference(project, context, phase, requirement):
    ref = current_reference(project, phase.get('commercial_phase_id'), requirement.get('discovery_ref'))
    source = next((s for s in context.sources.all() if s.origin == 'requirements_discovery'
                   and s.source_id == str(ref['proposal_id'])), None)
    if not source or source.snapshot.get('revision') != ref['revision']:
        fail('Cita el levantamiento vigente de la fase comercial.', 'discovery_source')
    if not any(
        r['source_key'] == source.source_key and re.search(r'\b' + re.escape(ref['req_id']) + r'\b', r['quote'])
        for r in requirement['source_references']
    ):
        fail('Incluye una cita del REQ indicado.', 'discovery_citation')
    return ref


def extract(project, normalized, etag, *, apply):
    """Remove sidecar data before validating the strict v1 draft shape."""
    catalog = cat.catalog_for({'project_id': project.pk}, lock=apply)
    items = cat.axes(catalog)
    metadata = {}
    for scope in normalized['scopes']:
        for phase in scope.get('phases', []):
            for stage in phase.get('stages', []):
                for req in stage.get('requirements', []):
                    if not {'categories', 'discovery_ref'}.intersection(req):
                        continue
                    reference = req.pop('discovery_ref', None)
                    values = req.pop('categories', None)
                    if values is None and reference:
                        values = cat.tags(items, case__proposal=reference['proposal_id'])[reference['req_id']]
                    cat.validate_keys(items, cat.pairs(values))
                    metadata[id(req)] = (reference, values)
    if metadata and apply:
        cat.check(catalog, etag)
    return catalog, metadata


def attach(catalog, actor, node, metadata):
    reference, values = metadata
    if reference:
        DiscoveryReference.objects.update_or_create(requirement=node, defaults=reference)
    cat.change_tags(catalog, actor, [{
        'delivery_requirement_id': node.pk, 'mode': 'replace', 'categories': values,
    }], source='import')


def update_metadata(project, actor, node, values):
    catalog = cat.catalog_for({'project_id': project.pk}, lock=True)
    cat.check(catalog, values.get('categories_etag'))
    original_revision = catalog.revision
    if 'categories' in values:
        cat.change_tags(catalog, actor, [{
            'delivery_requirement_id': node.pk, 'mode': 'replace', 'categories': values['categories'],
        }])
    if 'discovery_ref' not in values:
        return

    requested = values['discovery_ref']
    phase = node.stage.phase
    if node.context_id:
        reference = resolve_reference(project, node.context, {'commercial_phase_id': phase.commercial_phase_id}, {
            'discovery_ref': requested,
            'source_references': node.source_references,
        })
    else:
        reference = current_reference(project, phase.commercial_phase_id, requested)
    old = DiscoveryReference.objects.filter(requirement=node).values(*reference).first()
    if old == reference:
        return
    if node.review_status == Requirement.ReviewStatus.APPROVED:
        fail('La referencia de una guía aprobada forma parte de su trazabilidad.', 'approved_frozen')
    DiscoveryReference.objects.update_or_create(requirement=node, defaults=reference)
    if not catalog.pk:
        catalog.save()
    if catalog.revision == original_revision:
        cat.bump(catalog)


def check_required(project, requirements):
    """Say which requirement lacks which mandatory category, so that nobody has to look for it."""
    from accounts.services import delivery_cases
    items = cat.axes(cat.catalog_for({'project_id': project.pk}))
    assigned = delivery_cases.tags(items, requirements)
    lacking = {axis['name']: [req.key for req in requirements if all(tag['category'] != axis['key'] for tag in assigned[req.pk])]
               for axis in items if axis['required'] and not axis['archived']}
    for req in requirements:
        keys = cat.pairs(assigned[req.pk])
        cat.validate_keys(items, keys, previous=keys)
    if any(lacking.values()):
        listed = '; '.join(f"{name} en {', '.join(keys)}" for name, keys in lacking.items() if keys)
        fail(f'Falta clasificar antes de publicar: {listed}.', 'category_required')
