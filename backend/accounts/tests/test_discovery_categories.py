"""Classification never changes what a discovery says."""
import re

import pytest
from django.urls import reverse
from rest_framework.exceptions import ValidationError

from accounts.services import requirement_cases as cases, requirement_categories as cat, requirement_query as query
from accounts.services.delivery_access import DeliveryConflict
from accounts.tests.requirement_category_helpers import classify, current, discovery, labels, markdown, send, setup
from content.models import ProposalDocument
from content.services import proposal_requirements_discovery as service

pytestmark = pytest.mark.django_db
TEACHER = labels(('roles', 'docente'))


@pytest.fixture
def target(admin_user):
    admin_user.is_staff = True
    value = {'proposal': discovery()}
    setup(admin_user, value)
    return value


def annotated(proposal, line):
    doc = service.document(proposal)
    return {**doc, 'schema_version': 2, 'categories_etag': cat.etag(current({'proposal': proposal})),
            'markdown': doc['markdown'].replace('**Descripción:', line + '\r\n**Descripción:', 1)}


def row_of(text, start):
    return next(number for number, row in enumerate(text.splitlines(), 1) if row.startswith(start))


def save_without(proposal, value, actor):
    """Save a document that leaves cases out, confirming exactly what the first attempt said."""
    with pytest.raises(cases.ConfirmationRequired) as asked:
        service.save(proposal, value, actor=actor)
    return service.save(proposal, {**value, 'confirm': True, 'preview_hash': asked.value.detail['preview_hash']}, actor=actor)


# La resolución normaliza el alias, y la línea de categorías no queda en el texto del caso.
@pytest.mark.parametrize('line', ['**Categorías:** Róles › Profesor', '- Categories: roles > Profesor',
                                  'Categorías:\r\n- Roles > Profesor', '| Categories | Roles › Profesor |'])
def test_markdown_alias_leaves_the_text_alone(target, admin_user, line):
    proposal = target['proposal']
    before = service.document(proposal)
    response = service.save(proposal, annotated(proposal, line), actor=admin_user)
    proposal.refresh_from_db()
    assert response['aliases'][0]['resolved'] == 'Docente'
    assert service.document(proposal) == before
    assert service.payload(proposal)['requirements'][0]['categories'] == TEACHER
    assert service.payload(proposal, include_categories=False)['document'] == before


# Una fila no válida debe abortar incluso el cambio de texto.
@pytest.mark.parametrize(('line', 'rule'), [('Roles › Rector', 'category_unknown'), ('Roles', 'category_format'),
                                              ('Roles › Docente › A', 'category_format')])
def test_invalid_marker_explains_its_line(target, admin_user, line, rule):
    proposal = target['proposal']
    before = service.document(proposal)
    value = annotated(proposal, 'Categorías: ' + line)
    value['markdown'] = value['markdown'].replace('Aparece el avance 2.', 'Otro texto.')
    with pytest.raises(service.RequirementsMarkupError) as caught:
        service.save(proposal, value, actor=admin_user)
    issue = caught.value.report['diagnostics'][0]
    assert (issue['line'], issue['rule']) == (row_of(value['markdown'], 'Categorías:'), rule)
    assert issue['example']
    assert cat.Assignment.objects.count() == 0
    assert service.document(proposal) == before


# La omisión es distinta de la eliminación explícita.
def test_text_update_preserves_tags_until_explicit_clear(target, admin_user):
    proposal = target['proposal']
    before = service.document(proposal)
    classify(admin_user, target, 'REQ-001', TEACHER)
    service.save(proposal, {**before, 'markdown': markdown().replace('Consultar', 'Revisar')}, actor=admin_user)
    assert service.document(proposal)['revision'] != before['revision']
    assert cat.Assignment.objects.count() == 1
    service.save(proposal, annotated(proposal, 'Categorías: —'), actor=admin_user)
    assert not cat.Assignment.objects.exists()
    assert list(current(target).events.order_by('-pk').values_list('action', flat=True)[:2]) == ['remove', 'add']


# Un anexo conserva la misma huella aunque se clasifique tras la firma.
def test_annex_accepts_only_independent_assignment(target, admin_user):
    proposal = target['proposal']
    ProposalDocument.objects.create(proposal=proposal, document_type='legal_annex', title='Anexo de prueba')
    before = service.document(proposal)
    with pytest.raises(ValidationError):
        service.save(proposal, {**before, 'markdown': markdown(1)}, actor=admin_user)
    classify(admin_user, target, 'REQ-009', TEACHER)
    assert service.document(proposal) == before


# Una edición concurrente no permite aplicar el lote anterior.
def test_stale_assignment_rolls_back_markdown(target, admin_user):
    proposal = target['proposal']
    before = service.document(proposal)
    value = annotated(proposal, 'Categories: Roles > Profesor')
    value['markdown'] = value['markdown'].replace('Aparece el avance 2.', 'Otro texto.')
    classify(admin_user, target, 'REQ-009', TEACHER)
    with pytest.raises(DeliveryConflict):
        service.save(proposal, value, actor=admin_user)
    assert service.document(proposal) == before


# El árbol de los 12 REQ cuenta una sola vez las pertenencias repetidas.
def test_suggestions_require_explicit_acceptance(target, admin_user):
    pending = query.read(admin_user, {'action': 'suggest'}, **target)
    assert len(pending['assignments']) == 12
    assert not cat.Assignment.objects.exists()
    send(admin_user, target, 'assign', assignments=pending['assignments'], accept_suggestions=True, confirm=True)
    classify(admin_user, target, 'REQ-009', labels(('roles', 'estudiante')), mode='add')
    roots = service.payload(target['proposal'])['category_tree']
    assert [root['count'] for root in roots[:2]] == [12, 12]
    assert cat.Assignment.objects.filter(source='derived').count() == 24
    assert [child['count'] for child in roots[0]['children']] == [6, 7]


# La unión por rol se intersecta con la selección de módulo.
def test_cross_axis_filter_returns_distinct_requirements(target, admin_user):
    values = query.read(admin_user, {'action': 'suggest'}, **target)['assignments']
    send(admin_user, target, 'assign', assignments=values, accept_suggestions=True, confirm=True)
    filters = {'group_by': 'roles', 'subcategories': labels(('roles', 'docente'), ('modulos', 'venta'))}
    result = query.read(admin_user, filters, **target)
    assert result['count'] == 3
    assert result['facets']['categories'][0]['subcategories'][1]['count'] == 6
    filters['subcategories'].extend(labels(('roles', 'estudiante')))
    assert query.read(admin_user, filters, **target)['count'] == 6


# El Panel debe poder exportar el cuerpo original incluso si proyecta etiquetas.
def test_panel_can_fetch_plain_discovery(target, admin_user, api_client):
    api_client.force_authenticate(admin_user)
    proposal = target['proposal']
    plain = service.document(proposal)
    classify(admin_user, target, 'REQ-001', TEACHER)
    url = reverse('proposal-requirements-discovery', args=[proposal.pk])
    assert 'Roles › Docente' in api_client.get(url).data['document']['markdown']
    assert api_client.get(url, {'include_categories': 'false'}).data['document'] == plain


# El recibo incluye las dos bajas del requerimiento eliminado y las del texto editado.
@pytest.mark.parametrize('mixed', [False, True])
def test_deleted_requirement_receipt(target, admin_user, mixed):
    proposal = target['proposal']
    classify(admin_user, target, 'REQ-009', TEACHER + labels(('modulos', 'encuestas')))
    if mixed:
        classify(admin_user, target, 'REQ-001', labels(('roles', 'estudiante')))
    value = annotated(proposal, 'Categorías: Roles > Profesor') if mixed else {
        **service.document(proposal), 'categories_etag': cat.etag(current(target)),
    }
    value['markdown'] = re.sub(r'## MÓDULO 9 .*?(?=## MÓDULO 10 )', '', value['markdown'], flags=re.DOTALL)
    result = save_without(proposal, value, admin_user)
    expected = {'removed': 3, 'created': 1, 'changed': 2} if mixed else {'removed': 2, 'created': 0, 'changed': 1}
    assert result['category_changes'] == expected
    events = current(target).events.filter(action='remove', detail__req_id='REQ-009')
    assert {e.detail['subcategory'] for e in events} == {'docente', 'encuestas'}
    assert not cat.Assignment.objects.filter(case__code='REQ-009').exists()
    assert 'REQ-009' not in service.document(proposal)['markdown']
    assert cat.etag(current(target)) != value['categories_etag']


# El levantamiento v1 admite el valor del rol y el módulo debajo del rótulo.
@pytest.mark.parametrize('prefix', [' ', '\n', '\n- '])
@pytest.mark.parametrize('english', [False, True])
def test_discovery_continuation_fields(target, admin_user, prefix, english):
    proposal = target['proposal']
    fields = [
        ('Módulo', 'Module', 'Venta del curso'),
        ('Descripción', 'Description', 'Mostrar curso'),
        ('Rol', 'Role', 'Profesor'),
        ('Qué puede hacer', 'What they can do', 'Consultar curso\n- Editar tarea'),
        ('Qué puede ver', 'What they can see', 'Su calendario\n+ Su perfil'),
        ('Resultado esperado', 'Expected result', 'Curso visible'),
    ]
    body = '### REQ-009 — Consultar curso\n' + ''.join(
        f'**{en if english else es}:**{prefix}{value}\n' for es, en, value in fields
    )
    assert service.validate_markdown(body, proposal)['valid']
    save_without(proposal, {**service.document(proposal), 'markdown': body}, admin_user)
    row = service.payload(proposal)['requirements'][0]
    assert row['roles'] == [{'name': 'Profesor', 'actions': 'Consultar curso\nEditar tarea',
                             'visibility': 'Su calendario\nSu perfil'}]
    assert row['module_labels'] == ['Venta del curso']
    suggested = query.read(admin_user, {'action': 'suggest'}, **target)['assignments']
    assert cat.pairs(suggested[0]['categories']) == {('roles', 'docente'), ('modulos', 'venta')}
    assert not cat.Assignment.objects.exists()
    again = service.document(proposal)
    assert service.save(proposal, again, actor=admin_user)['category_changes'] == {}
    assert service.document(proposal) == again


# El segundo encabezado no invalida al primero aunque comparta ID y tenga errores de clasificación.
@pytest.mark.parametrize('annotation', ['', 'Categorías: Roles › Rector\r\n'])
def test_duplicate_diagnostics_belong_to_the_repeated_heading(target, annotation):
    first = markdown(1)
    repeated = first.replace('**Descripción:', annotation + '**Descripción:')
    report = service.validate_markdown(first + repeated, target['proposal'])

    assert [row['valid'] for row in report['requirements']] == [True, False]
    assert (report['valid_count'], report['invalid_count']) == (1, 1)
    assert report['diagnostics'][0]['rule'] == 'duplicate_id'
    assert all(issue['line'] > len(first.splitlines()) for issue in report['diagnostics'])


# Varios diagnósticos de una fila sólo descuentan un requerimiento.
def test_multiple_category_diagnostics_count_one_heading(target):
    text = annotated(target['proposal'], 'Categorías: Roles › Rector; Roles › Decano')['markdown']
    report = service.validate_markdown(text, target['proposal'])

    assert [issue['rule'] for issue in report['diagnostics']] == ['category_unknown', 'category_unknown']
    assert [row['line'] for row in report['requirements'] if not row['valid']] == [row_of(text, '### REQ-001')]
    assert (report['valid_count'], report['invalid_count']) == (11, 1)
