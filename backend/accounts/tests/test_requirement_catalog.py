"""Validation rules for category maintenance and commercial linkage."""
import pytest
from rest_framework.exceptions import ValidationError, PermissionDenied

from accounts.models import Deliverable
from accounts.services import requirement_categories as cat, delivery_workflow, requirement_query
from accounts.services.delivery_access import DeliveryConflict
from accounts.services.project_phases import add_phase
from accounts.services.requirement_catalog_link import preview
from accounts.tests.delivery_helpers import build_delivery_context, publish, version
from accounts.tests.requirement_category_helpers import classify, current, discovery, labels, send, setup
from content.services import proposal_requirements_discovery as service

pytestmark = pytest.mark.django_db


@pytest.fixture
def c():
    context = build_delivery_context()
    context.target = {'project': context.project}
    context.proposal = discovery()
    return context


def linked_proposal(c):
    d = Deliverable.objects.create(project=c.project, title='Contrato comercial', uploaded_by=c.admin,
                                   category=Deliverable.CATEGORY_DOCUMENTS)
    c.proposal.deliverable = d
    c.proposal.client = c.client.profile
    c.proposal.status = 'accepted'
    c.proposal.save()
    setup(c.admin, {'proposal': c.proposal})
    return preview(c.proposal, c.project)


# La vista previa de fase carece de efectos y la confirmación respeta sus precondiciones.
def test_commercial_phase_requires_reviewed_strategy(c):
    report = linked_proposal(c)
    with pytest.raises(DeliveryConflict):
        add_phase(c.project, c.proposal, actor=c.admin, category_merge={**report, 'strategy': 'overwrite', 'confirm': True})
    assert c.project.phases.count() == 0
    add_phase(c.project, c.proposal, actor=c.admin, category_merge={**report, 'confirm': True})
    assert c.project.phases.count() == 1
    assert current(c.target).categories.count() == 6


# Un cliente no puede confirmar el traslado del catálogo.
def test_phase_rejects_unauthorized_merge(c):
    report = linked_proposal(c)
    with pytest.raises(PermissionDenied):
        add_phase(c.project, c.proposal, actor=c.client, category_merge={**report, 'confirm': True})
    assert c.project.phases.count() == 0


# Un contrato firmado mantiene los bytes y la revisión sin impedir las asignaciones.
def test_signature_freezes_discovery_body(c):
    c.document.source_proposal = c.proposal
    c.document.save(update_fields=['source_proposal'])
    target = {'proposal': c.proposal}
    setup(c.admin, target)
    original = service.document(c.proposal)
    with pytest.raises(ValidationError, match='firmado'):
        service.save(c.proposal, {**original, 'markdown': original['markdown'] + '\n'}, actor=c.admin)
    classify(c.admin, target, 'REQ-009', labels(('roles', 'docente')))
    assert service.document(c.proposal) == original


# Al archivar se conservan los nombres visibles y al restaurar vuelve la opción.
def test_archived_subcategory_retains_existing_membership(c):
    setup(c.admin, c.target)
    classify(c.admin, c.target, c.first.pk, labels(('roles', 'docente')))
    data = {'category': 'roles', 'key': 'docente', 'name': 'Tutor'}
    send(c.admin, c.target, 'upsert', entries=[{**data, 'archived': True}])
    publish(c)
    before = requirement_query.read(c.client, {'group_by': 'roles'}, **c.target)
    assert before['tree'][0]['children'][0]['name'] == 'Tutor'
    send(c.admin, c.target, 'upsert', entries=[{**data, 'archived': False}])
    updated = classify(c.admin, c.target, c.second.pk, labels(('roles', 'docente')))
    assert updated['categories'][0]['count'] == 2


# La eliminación del borrador también registra la baja de su etiqueta.
def test_draft_removal_records_history(c):
    setup(c.admin, c.target)
    classify(c.admin, c.target, c.first.pk, labels(('roles', 'docente')))
    delivery_workflow.mutate_node(c.project.pk, c.admin, 'requirements', {'expected_version': version(c)},
                                  node_id=c.first.pk, delete=True)
    assert current(c.target).events.get(action='remove').detail['delivery_requirement_id'] == c.first.pk


# La plantilla no debe afectar al proyecto sin una acción de confirmación.
def test_seed_preview_leaves_database_empty(c):
    report = send(c.admin, c.target, 'seed', template='default')
    assert report['preview'] == ['Roles', 'Módulos', 'Funcionalidades', 'Integraciones', 'Componentes', 'Vistas']
    assert cat.Catalog.objects.count() == 0


# Cada error de configuración debe revertir el lote completo.
@pytest.mark.parametrize('entry', [
    {'key': 'a', 'name': 'Prueba › Nombre'}, {'key': 'b', 'name': 'Test', 'aliases': [12]},
    {'key': 'c', 'name': 'Test', 'selection': 'many'}, {'key': 'd', 'name': 'Test', 'derive_from': 'auto'},
    {'key': 'e', 'name': 'Test', 'required': 1}, {'key': 'f', 'name': 'Test', 'category': 'missing'},
    {'key': 'g', 'name': 'Test', 'unexpected': True}, {'key': 9, 'name': 'Test'},
])
def test_invalid_entries_leave_no_partial_catalog(c, entry):
    with pytest.raises(ValidationError):
        send(c.admin, c.target, 'upsert', entries=[{'key': 'valid', 'name': 'Válido'}, entry])
    assert cat.Category.objects.count() == 0


# La sugerencia por guía se propone sin escribir hasta que se confirma.
def test_platform_suggests_role_alias(c):
    setup(c.admin, c.target)
    c.first.guide = {**c.first.guide, 'role': 'Profesor'}
    c.first.save()
    response = requirement_query.read(c.admin, {'action': 'suggest'}, **c.target)
    assert response['assignments'][0]['categories'] == labels(('roles', 'docente'))
    send(c.admin, c.target, 'assign', assignments=response['assignments'], accept_suggestions=True, confirm=True)
    assert cat.Assignment.objects.get().source == 'derived'


# El cliente con permisos antiguos de Django sigue limitado a lo publicado.
def test_retained_staff_flags_cannot_expose_internal_categories(c):
    from accounts.tests.test_delivery_categories import mcp
    c.client.is_staff = True
    c.client.is_superuser = True
    c.client.save()
    setup(c.admin, c.target)
    send(c.admin, c.target, 'upsert', entries=[{'key': 'roles', 'client_visible': False}])
    result = mcp(c)
    assert result['count'] == 0
    assert 'roles' not in {o['key'] for o in result['facets']['categories']}


# Al conservar una fase, las asignaciones siguen disponibles con sus autores hasta la reasignación.
def test_catalog_retained_for_commercial_reassignment(c):
    from accounts.models import Project, ProjectPhase
    from content.services.project_force_deletion import forced_deletion_preview, force_delete_project
    from content.services.proposal_project_reassignment import preview_reassignment, reassign_proposal
    source = Project.objects.create(name='Origen', client=c.client)
    linked_proposal(c)
    c.proposal.deliverable.project = source
    c.proposal.deliverable.save()
    report = preview(c.proposal, source)
    add_phase(source, c.proposal, actor=c.admin, category_merge={**report, 'confirm': True})
    target = {'proposal': c.proposal}
    classify(c.admin, target, 'REQ-009', labels(('roles', 'docente')))
    c.admin.is_staff = c.admin.is_superuser = True
    impact = forced_deletion_preview(source, actor=c.admin)
    assert not impact['blockers']
    force_delete_project(source.pk, actor=c.admin, confirmation='DELETE', impact_token=impact['impact_token'], delete_keys=[])
    archived = current(target)
    assert archived.retention_context_id and not archived.project_id
    assert archived.events.filter(action='add', author=c.admin).exists()
    with pytest.raises(ValidationError):
        classify(c.admin, target, 'REQ-009', [])
    move = preview_reassignment(c.proposal.pk, c.project.pk)
    merge = move['category_merge']
    assert merge['requires_confirmation'] and not move['blockers']
    reassign_proposal(c.proposal.pk, {
        'target_project_id': c.project.pk, 'reason': 'Trasladar la fase', 'request_id': 'retained-classification',
        'expected_impact_hash': move['impact_hash'], 'category_merge': {**merge, 'confirm': True},
    }, actor=c.admin)
    assert ProjectPhase.objects.get(business_proposal=c.proposal).project_id == c.project.pk
    item = cat.Assignment.objects.get(proposal=c.proposal, req_id='REQ-009')
    assert (item.subcategory.category.catalog_id, item.author_id) == (current(c.target).pk, c.admin.pk)
