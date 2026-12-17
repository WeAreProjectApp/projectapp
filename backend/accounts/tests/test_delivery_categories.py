"""Client access, publication and evidence across classification views."""
import json
from hashlib import sha256

import pytest
from django.urls import reverse
from rest_framework.exceptions import NotFound, ValidationError

from accounts.models import DeliveryPublication, ProjectPhase, RequirementReview
from accounts.services import delivery_workflow as delivery, requirement_categories as cat, requirement_query
from accounts.services.delivery_access import DeliveryConflict
from accounts.services.requirement_catalog_link import link, preview
from accounts.tests.delivery_helpers import build_delivery_context, decisions, publish, version
from accounts.tests.requirement_category_helpers import classify, current, discovery, labels, send, setup
from content.mcp.connectors import TOOLS_BY_SLUG
from content.mcp.context import McpExecutionContext, use_mcp_context
from content.models import McpConnector, McpCredential

pytestmark = pytest.mark.django_db
TEACHER = labels(('roles', 'docente'))


@pytest.fixture
def ctx():
    c = build_delivery_context()
    c.first.key = 'REQ-009'
    c.first.description = 'Consultar el curso asignado'
    c.first.save()
    c.target = {'project': c.project}
    setup(c.admin, c.target)
    return c


def state(c):
    c.first.refresh_from_db()
    payload = json.dumps(DeliveryPublication.objects.get().payload, sort_keys=True)
    review = RequirementReview.objects.values('id', 'requirement_version', 'decision', 'content_snapshot').get()
    return version(c), c.first.version, review, sha256(payload.encode()).hexdigest()


def read(c, **data):
    return requirement_query.read(c.client, data, project=c.project)


def mcp(c, **filters):
    connector, _ = McpConnector.objects.get_or_create(slug='projects', defaults={'name': 'Projects', 'is_active': True})
    connector.is_active = True
    connector.save()
    credential, _ = McpCredential.objects.get_or_create(connector=connector, actor=c.client, defaults={'allowed_tools': ['query_delivery_requirements']})
    tool = next(t for t in TOOLS_BY_SLUG['projects'] if t['name'] == 'query_delivery_requirements')
    with use_mcp_context(McpExecutionContext(connector, credential, 'read', c.client)):
        return tool['handler']({'project_id': c.project.pk, **filters})


# La decisión usa la etapa publicada, sin crear versiones al reclasificar.
def test_approved_requirement_retains_evidence(ctx):
    classify(ctx.admin, ctx.target, ctx.first.pk, TEACHER)
    publish(ctx)
    result = read(ctx, group_by='roles', subcategories=TEACHER, text='curso')
    row = result['requirements'][0]
    assert (row['key'], row['expected_result']) == ('REQ-009', ctx.first.guide['expected_result'])
    delivery.review_stage(ctx.project.pk, ctx.client, row['stage_id'], decisions(ctx, (ctx.first, 'approved')))
    before = state(ctx)
    classify(ctx.admin, ctx.target, ctx.first.pk, [], 'replace')
    assert state(ctx) == before
    assert read(ctx, status=['approved'])['count'] == 1


# Ninguna señal, ni siquiera «Sin categoría», puede revelar una etiqueta interna.
def test_private_axis_does_not_change_client_counts(ctx):
    publish(ctx)
    send(ctx.admin, ctx.target, 'upsert', entries=[{'key': 'roles', 'client_visible': False}])
    before = read(ctx, uncategorized=True)
    classify(ctx.admin, ctx.target, ctx.first.pk, TEACHER)
    assert read(ctx, uncategorized=True) == before
    assert 'docente' not in json.dumps(mcp(ctx)).lower()
    assert mcp(ctx, subcategories=TEACHER)['count'] == 0


# El cliente recibe la misma vista por HTTP y por su credencial MCP.
def test_client_tree_matches_bound_connector(ctx, api_client):
    publish(ctx)
    classify(ctx.admin, ctx.target, ctx.first.pk, TEACHER)
    from accounts.services.tokens import get_tokens_for_user
    api_client.credentials(HTTP_AUTHORIZATION='Bearer ' + get_tokens_for_user(ctx.client)['access'])
    url = reverse('delivery-categories', args=[ctx.project.pk])
    data = {'group_by': 'roles', 'page_size': 1}
    response = api_client.post(url, data, format='json')
    assert response.status_code == 200, response.content
    assert response.json() == mcp(ctx, **data)


# El permiso de lectura queda limitado al dueño y a la última publicación.
def test_client_cannot_query_unpublished_guides(ctx, admin_user):
    assert read(ctx)['count'] == 0
    with pytest.raises(NotFound):
        requirement_query.read(ctx.client, {}, project=type(ctx.project).objects.create(name='Otra cuenta', client=admin_user))


# La asignación masiva es atómica incluso con un error en el último elemento.
def test_bad_key_rolls_back_prior_item(ctx):
    with pytest.raises(ValidationError):
        send(ctx.admin, ctx.target, 'assign', assignments=[
            {'delivery_requirement_id': ctx.first.pk, 'mode': 'add', 'categories': TEACHER},
            {'delivery_requirement_id': ctx.second.pk, 'mode': 'add', 'categories': labels(('roles', 'rector'))},
        ])
    assert not cat.Assignment.objects.exists()


# Una publicación debe respetar ejes obligatorios sin imponerlos al borrador.
def test_required_axis_blocks_incomplete_publication(ctx):
    send(ctx.admin, ctx.target, 'upsert', entries=[{'key': 'roles', 'required': True}])
    with pytest.raises(ValidationError, match='Roles'):
        publish(ctx)
    assert not DeliveryPublication.objects.exists()


# La repetición exacta devuelve el mismo recibo sin duplicar eventos.
def test_request_replay_is_idempotent(ctx):
    token = cat.etag(current(ctx.target))
    extra = {'request_id': 'replay', 'if_match': token}
    original = classify(ctx.admin, ctx.target, ctx.first.pk, TEACHER, **extra)
    assert classify(ctx.admin, ctx.target, ctx.first.pk, TEACHER, **extra) == original
    with pytest.raises(DeliveryConflict):
        classify(ctx.admin, ctx.target, ctx.second.pk, TEACHER, **extra)
    assert current(ctx.target).events.filter(action='add').count() == 1


# Una fusión mueve sólo las asignaciones necesarias tras la confirmación.
def test_subcategory_merge_archives_origin(ctx):
    classify(ctx.admin, ctx.target, ctx.first.pk, TEACHER)
    data = {'category': 'roles', 'from': 'docente', 'into': 'estudiante'}
    before = send(ctx.admin, ctx.target, 'merge', **data)
    assert before['preview']['assignments'] == 1
    result = send(ctx.admin, ctx.target, 'merge', **data, confirm=True, preview_hash=before['preview_hash'])
    assert result['categories'][0]['subcategories'][0]['archived']
    assert cat.Assignment.objects.get().subcategory.key == 'estudiante'
    with pytest.raises(ValidationError):
        classify(ctx.admin, ctx.target, ctx.second.pk, TEACHER)


# La fusión compara las dos huellas, incluso si el cambio sólo fue de nombre.
@pytest.mark.parametrize('side', ['origin', 'destination'])
def test_link_rejects_stale_catalog(ctx, side):
    proposal = discovery()
    target = {'proposal': proposal}
    setup(ctx.admin, target)
    report = preview(proposal, ctx.project)
    send(ctx.admin, target if side == 'origin' else ctx.target, 'upsert', entries=[{'key': 'roles', 'name': 'Perfiles'}])
    with pytest.raises(DeliveryConflict):
        link(proposal, ctx.project, {**report, 'confirm': True}, ctx.admin)
    assert current(target).proposal_id == proposal.pk


# Una colisión mantiene los identificadores existentes del proyecto.
def test_link_preserves_target_subcategory(ctx):
    proposal = discovery()
    target = {'proposal': proposal}
    setup(ctx.admin, target)
    classify(ctx.admin, target, 'REQ-009', TEACHER)
    report = preview(proposal, ctx.project)
    with pytest.raises(DeliveryConflict):
        link(proposal, ctx.project, None, ctx.admin)
    link(proposal, ctx.project, {**report, 'confirm': True}, ctx.admin)
    ProjectPhase.objects.create(project=ctx.project, business_proposal=proposal, order=1)
    assert current(target) == current(ctx.target)
    assert cat.Assignment.objects.get().subcategory.category.catalog == current(ctx.target)


# Una regla de destino incompatible revierte también las altas previas de la fusión.
def test_link_rolls_back_incompatible_selection(ctx):
    proposal = discovery()
    target = {'proposal': proposal}
    setup(ctx.admin, target)
    classify(ctx.admin, target, 'REQ-009', TEACHER + labels(('roles', 'estudiante')))
    send(ctx.admin, target, 'upsert', entries=[{'key': 'extra', 'name': 'Otro'}])
    send(ctx.admin, ctx.target, 'upsert', entries=[{'key': 'roles', 'selection': 'single'}])
    with pytest.raises(ValidationError):
        link(proposal, ctx.project, {**preview(proposal, ctx.project), 'confirm': True}, ctx.admin)
    assert not current(ctx.target).categories.filter(key='extra').exists()
    assert cat.Assignment.objects.filter(subcategory__category__catalog=current(target)).count() == 2


# Una clave de usuario nunca puede unirse por OR con el estado de validación.
@pytest.mark.parametrize('key', ['status', 'phase_id', 'stage_id', 'empty'])
def test_custom_axis_stays_independent_of_standard_facets(ctx, key):
    send(ctx.admin, ctx.target, 'upsert', entries=[
        {'key': key, 'name': 'Nivel'}, {'key': 'urgente', 'category': key, 'name': 'Urgente'},
    ])
    values = labels((key, 'urgente'))
    classify(ctx.admin, ctx.target, ctx.first.pk, values)
    publish(ctx)
    delivery.review_stage(ctx.project.pk, ctx.client, ctx.stage.pk, decisions(ctx, (ctx.first, 'approved')))
    result = read(ctx, group_by=key, subcategories=values, status=['in_review'],
                  phase_id=ctx.phase.pk, stage_id=ctx.stage.pk)
    assert result['count'] == 0
    assert result['facets']['status']['approved'] == 1
    assert result['facets']['status']['in_review'] == 0
    assert read(ctx, subcategories=values, status=['approved'])['count'] == 1


# La búsqueda no presenta nombres de propiedades JSON como resultados del cliente.
def test_search_ignores_guide_keys(ctx):
    publish(ctx)
    assert read(ctx, text='failure_signals')['count'] == 0
    assert mcp(ctx, text='failure')['count'] == 0


# Sólo los valores de los campos visibles, incluidos los pasos, producen coincidencias.
@pytest.mark.parametrize('term', ['REQ-009', 'Guardar registro', 'curso asignado', 'cédula',
                                  'Intentar publicar', 'acceso inválido', 'resultado exitoso'])
def test_visible_guide_search(ctx, term):
    ctx.first.guide = {**ctx.first.guide, 'steps': ['Ingresar cédula'], 'blocked_steps': ['Intentar publicar'],
                       'failure_signals': 'Acceso inválido', 'expected_result': 'Resultado exitoso'}
    ctx.first.save()
    publish(ctx)
    result = read(ctx, text=term)
    assert [item['key'] for item in result['requirements']] == ['REQ-009']
