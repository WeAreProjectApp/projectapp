"""Test data survive every way a proposal or a subcategory moves."""
from uuid import uuid4

import pytest

from rest_framework.exceptions import ValidationError

from accounts.models import Project, ProjectPhase, Requirement, RequirementAssignment, RequirementDatum, RequirementSubcategory
from accounts.services import requirement_categories as cat
from accounts.services import requirement_outline as outline
from accounts.services.delivery_access import DeliveryConflict
from accounts.services.requirement_catalog_link import link, preview
from accounts.tests.delivery_helpers import build_delivery_context
from accounts.tests.requirement_category_helpers import send
from accounts.tests.requirement_conversion_helpers import entry, label, old_data
from accounts.tests.requirement_test_data_helpers import (
    SECRET, add, case, classified, deliver, library, node, phase, reading, roles, write,
)

from content.services.proposal_requirements_discovery import document

pytestmark = pytest.mark.django_db
GENERAL, ROLES = {'general': True}, {'category': 'roles'}
READER, LIBRARIAN = {**ROLES, 'subcategory': 'lector'}, {**ROLES, 'subcategory': 'bibliotecario'}
ADDRESS = {'label': 'Dirección', 'value': 'https://biblioteca.example.test'}
ACCOUNT = {'label': 'Cuenta', 'value': '`ana@example.test`', 'password': SECRET}
PLACE = {'label': 'Dónde', 'value': 'Catálogo'}


@pytest.fixture
def c():
    context = build_delivery_context()
    context.admin.is_staff = context.admin.is_superuser = True
    context.admin.save(update_fields=['is_staff', 'is_superuser'])
    context.target = {'project': context.project}
    return context


@pytest.fixture
def proposal(c):
    """An accepted proposal, still outside a project, with data at every level."""
    value = classified(c.admin, library(status='accepted'))
    write(c.admin, value, add(GENERAL, ADDRESS), add(ROLES, PLACE), add(READER, ACCOUNT), add({'req_id': 'REQ-003'}, PLACE))
    return value


def values(entries):
    return [entry['value'] for entry in entries]


def confirmed(report):
    return {**report, 'confirm': True}


def join(c, proposal, project=None):
    """Link a proposal and create its commercial phase."""
    project = project or c.project
    link(proposal, project, confirmed(preview(proposal, project)), c.admin)
    return phase(project, proposal, c.admin, order=project.phases.count() + 1)


def reassign(c, proposal, project):
    from content.services.proposal_project_reassignment import preview_reassignment, reassign_proposal
    move = preview_reassignment(proposal.pk, project.pk)
    return reassign_proposal(proposal.pk, {
        'target_project_id': project.pk, 'reason': 'Corregir el proyecto', 'request_id': uuid4().hex,
        'expected_impact_hash': move['impact_hash'], 'category_merge': confirmed(move['category_merge']),
    }, actor=c.admin)


# Al pasar al proyecto, cada dato llega a su nivel con su contraseña, también en la base de producción,
# que revisa cada paso del borrado del catálogo de la propuesta.
@pytest.mark.usefixtures('non_deferring_constraints')
@pytest.mark.parametrize('new_project', [False, True])
def test_linking_keeps_every_level(c, proposal, new_project):
    report = preview(proposal, None if new_project else c.project)
    link(proposal, c.project, confirmed(report), c.admin, new_project=new_project)
    phase(c.project, proposal, c.admin)

    result = reading(proposal)
    account = node(result, 'roles', 'lector')['test_data'][0]
    assert (report['test_data']['moved'], report['test_data']['repeated']) == (3, 0)
    assert (values(result['general']), values(node(result, 'roles')['test_data'])) == ([ADDRESS['value']], ['Catálogo'])
    assert values(case(result, 'REQ-003')['test_data']) == ['Catálogo']
    assert outline.reveal({'id': account['id']}, c.admin, proposal=proposal) == {'password': SECRET}


# Lo igual queda una vez, y la previa avisa de lo que sólo cambia en la contraseña.
def test_linking_joins_both_sides(c, proposal):
    roles(c.admin, c.target)
    first = library()
    phase(c.project, first, c.admin)
    write(c.admin, first, add(GENERAL, ADDRESS), add(READER, {**ACCOUNT, 'password': 'Otra-1'}, {'label': 'Sala'}))

    report = preview(proposal, c.project)
    link(proposal, c.project, confirmed(report), c.admin)
    phase(c.project, proposal, c.admin, order=2)

    result = reading(proposal)
    assert (report['test_data']['moved'], report['test_data']['repeated']) == (2, 1)
    assert report['test_data']['only_password_differs'] == ['Cuenta']
    assert SECRET not in str(report)
    assert values(result['general']) == [ADDRESS['value']]
    assert values(node(result, 'roles', 'lector')['test_data']) == [ACCOUNT['value'], '', ACCOUNT['value']]


# Dos valores que sólo cambian en una mayúscula o en una tilde son dos datos: quedan ambos y la previa lo dice.
@pytest.mark.parametrize(('here', 'arriving'), [
    ('GRUPO-A', 'grupo-a'), ('Término', 'termino'),
    ('https://biblioteca.example.test/Sala', 'https://biblioteca.example.test/sala'),
], ids=['capitals', 'accent', 'link'])
def test_linking_keeps_values_that_only_look_alike(c, here, arriving):
    first, second = library(), library(status='accepted')
    phase(c.project, first, c.admin)
    write(c.admin, first, add(GENERAL, {'label': 'Código', 'value': here}))
    write(c.admin, second, add(GENERAL, {'label': 'Código', 'value': arriving}))

    report = preview(second, c.project)
    link(second, c.project, confirmed(report), c.admin)

    assert (report['test_data']['moved'], report['test_data']['repeated']) == (1, 0)
    assert values(reading(first)['general']) == [here, arriving]


# Un grupo se conserva entero: su «Dónde» no se pierde porque otro sea igual.
def test_linking_keeps_groups_whole(c):
    roles(c.admin, c.target)
    first, second = library(), classified(c.admin, library(status='accepted'))
    phase(c.project, first, c.admin)
    write(c.admin, first, add(READER, {'label': 'Cuenta', 'value': 'leo'}, PLACE))
    write(c.admin, second, add(READER, {**ACCOUNT, 'group': 1}, {**PLACE, 'group': 1}, {'label': 'Sala', 'group': 2}))

    join(c, second)

    entries = node(reading(second), 'roles', 'lector')['test_data']
    assert [(entry['group'], entry['label']) for entry in entries] == [
        (1, 'Cuenta'), (1, 'Dónde'), (2, 'Cuenta'), (2, 'Dónde'), (3, 'Sala')]


# La confirmación vale sólo para los datos que se revisaron, de cualquiera de los dos lados.
@pytest.mark.parametrize('side', ['origin', 'destination'])
def test_linking_rejects_data_changed_after_the_preview(c, proposal, side):
    first = library()
    phase(c.project, first, c.admin)
    write(c.admin, first, add(GENERAL, PLACE))
    report = preview(proposal, c.project)
    write(c.admin, {'origin': proposal, 'destination': first}[side], add(GENERAL, {'label': 'Sala'}))

    with pytest.raises(DeliveryConflict):
        link(proposal, c.project, confirmed(report), c.admin)
    assert len(reading(proposal)['general']) == {'origin': 2, 'destination': 1}[side]


# El tope de un nivel nunca frena una aceptación.
def test_linking_ignores_the_level_limit(c):
    first, second = library(), library(status='accepted')
    phase(c.project, first, c.admin)
    write(c.admin, first, add(GENERAL, *({'label': f'Libro {n}'} for n in range(40))))
    write(c.admin, second, add(GENERAL, *({'label': f'Sala {n}'} for n in range(40))))

    join(c, second)

    assert len(reading(second)['general']) == 80


# La previa dice si el cliente ya lee el catálogo que va a recibir los datos.
def test_link_preview_tells_who_reads_the_target(c, proposal):
    first = library()
    phase(c.project, first, c.admin)
    before = preview(proposal, c.project)['client_reads_target']
    deliver(first)

    assert (before, preview(proposal, c.project)['client_reads_target']) == (False, True)


# Un catálogo sin datos conserva la previa que ya se conocía.
def test_link_preview_without_data_is_unchanged(c):
    report = preview(classified(c.admin, library()), c.project)

    assert not {'test_data', 'client_reads_target'} & report.keys()


# Al corregir el proyecto se copia lo que la propuesta usa y el origen conserva lo suyo.
def test_reassignment_copies_what_the_proposal_uses(c, proposal):
    join(c, proposal)
    send(c.admin, c.target, 'upsert', entries=[{'key': 'visitante', 'category': 'roles', 'name': 'Visitante'}])
    write(c.admin, proposal, add({**ROLES, 'subcategory': 'visitante'}, PLACE))
    other = Project.objects.create(name='Otra biblioteca', client=c.client)

    reassign(c, proposal, other)

    result = reading(proposal)
    assert (values(result['general']), values(node(result, 'roles')['test_data'])) == ([ADDRESS['value']], ['Catálogo'])
    assert values(node(result, 'roles', 'lector')['test_data']) == [ACCOUNT['value']]
    assert [sub['key'] for sub in node(result, 'roles')['subcategories']] == ['lector', 'bibliotecario']
    assert RequirementDatum.objects.filter(catalog__project=c.project).exists()


# Un cliente que ya lee la entrega la conserva: su propuesta no pasa a otro proyecto.
def test_a_delivered_proposal_does_not_change_project(c, proposal):
    join(c, proposal)
    deliver(proposal)
    other = Project.objects.create(name='Otra biblioteca', client=c.client)

    with pytest.raises((ValidationError, DeliveryConflict)):
        reassign(c, proposal, other)

    assert ProjectPhase.objects.get(business_proposal=proposal).project == c.project


# Tras eliminar el proyecto los datos que compartía se conservan sin mostrarse, y vuelven al reasignar. Los de cada caso siguen con él.
def test_retained_project_returns_its_data(c, proposal):
    from content.services.project_force_deletion import force_delete_project, forced_deletion_preview
    from content.services.project_retention_service import retained_record_payload
    source = Project.objects.create(name='Origen', client=c.client)
    join(c, proposal, source)
    impact = forced_deletion_preview(source, actor=c.admin)

    force_delete_project(source.pk, actor=c.admin, confirmation='DELETE', impact_token=impact['impact_token'], delete_keys=[])
    kept = [str(retained_record_payload(row)) for row in RequirementDatum.objects.filter(case_version=None)]
    reassign(c, proposal, c.project)

    assert len(kept) == 3
    assert 'example.test' not in ''.join(kept)
    assert values(node(reading(proposal), 'roles', 'lector')['test_data']) == [ACCOUNT['value']]
    assert values(case(reading(proposal), 'REQ-003')['test_data']) == ['Catálogo']


# Lo entregado se conserva aparte, con su texto y sus categorías. El levantamiento queda entero, y sus casos otra vez por entregar.
def test_a_deleted_project_leaves_its_cases(c, proposal):
    from content.services.project_force_deletion import force_delete_project, forced_deletion_preview
    join(c, proposal)
    deliver(proposal)
    impact = forced_deletion_preview(c.project, actor=c.admin)

    force_delete_project(c.project.pk, actor=c.admin, confirmation='DELETE', impact_token=impact['impact_token'], delete_keys=[])

    assert [row['delivery'] for row in reading(proposal)['requirements']] == [None, None, None]
    kept = Requirement.objects.get(stage__phase__scope__contract__project=None, key='REQ-001')
    assert (kept.title, kept.review_status) == ('Buscar un libro', 'in_review')
    assert sorted(kept.requirementassignment_set.values_list('subcategory__key', flat=True)) == ['lector', 'soporte']


# Fusionar sub-categorías suma sus datos a la que queda y lo dice antes.
def test_subcategory_merge_moves_its_data(c, proposal):
    target = {'proposal': proposal}
    write(c.admin, proposal, add(LIBRARIAN, ACCOUNT, PLACE))
    fields = {'category': 'roles', 'from': 'bibliotecario', 'into': 'lector'}

    report = send(c.admin, target, 'merge', **fields)
    send(c.admin, target, 'merge', **fields, confirm=True, preview_hash=report['preview_hash'])

    moved = report['preview']['test_data']
    assert (moved['moved'], moved['repeated'], moved['only_password_differs']) == (1, 1, [])
    assert values(node(reading(proposal), 'roles', 'lector')['test_data']) == [ACCOUNT['value'], 'Catálogo']
    assert not RequirementDatum.objects.filter(subcategory__key='bibliotecario').exists()


# La previa de una fusión dice si el cliente ya lee los datos que va a recibir. Los de una categoría interna, nunca.
@pytest.mark.parametrize(('shared', 'visible', 'reads'), [(False, True, False), (True, True, True), (True, False, False)])
def test_subcategory_merge_tells_who_reads_the_target(c, proposal, shared, visible, reads):
    join(c, proposal)
    write(c.admin, proposal, add(LIBRARIAN, ACCOUNT))
    send(c.admin, c.target, 'upsert', entries=[{'key': 'roles', 'client_visible': visible}])
    deliver(proposal)
    c.contract.client_visible = shared
    c.contract.save(update_fields=['client_visible'])

    report = send(c.admin, c.target, 'merge', **{'category': 'roles', 'from': 'bibliotecario', 'into': 'lector'})

    assert report['preview']['client_reads_target'] is reads


def test_subcategory_merge_rejects_changed_data(c, proposal):
    target = {'proposal': proposal}
    write(c.admin, proposal, add(LIBRARIAN, PLACE))
    fields = {'category': 'roles', 'from': 'bibliotecario', 'into': 'lector'}
    report = send(c.admin, target, 'merge', **fields)
    write(c.admin, proposal, add(READER, {'label': 'Sala'}))

    with pytest.raises(DeliveryConflict):
        send(c.admin, target, 'merge', **fields, confirm=True, preview_hash=report['preview_hash'])


# Renombrar y archivar una sub-categoría conserva sus datos.
def test_renamed_level_keeps_its_data(c, proposal):
    target = {'proposal': proposal}
    entries = [{'key': 'lector', 'category': 'roles', 'name': 'Persona lectora', 'archived': True}]
    report = send(c.admin, target, 'upsert', entries=entries)

    send(c.admin, target, 'upsert', entries=entries, confirm=True, preview_hash=report['preview_hash'])

    level = node(reading(proposal), 'roles', 'lector')
    assert (level['name'], values(level['test_data'])) == ('Persona lectora', [ACCOUNT['value']])


# Reclasificar un caso no mueve ni copia ningún dato.
def test_reclassified_requirement_changes_only_what_it_inherits(c, proposal):
    from accounts.tests.requirement_category_helpers import classify, labels
    stored = list(RequirementDatum.objects.order_by('pk').values())
    text = document(proposal)

    classify(c.admin, {'proposal': proposal}, 'REQ-003', labels(('roles', 'lector')))

    assert list(RequirementDatum.objects.order_by('pk').values()) == stored
    assert document(proposal) == text


# Una copia de la propuesta nace sin levantamiento y sin datos.
def test_duplicate_starts_empty(c, proposal):
    from content.services.proposal_service import duplicate_proposal
    copy = duplicate_proposal(proposal)

    assert document(copy) is None
    assert not copy.requirement_sections.exists()


# Al fusionar dos clientes, el que queda sigue leyendo lo que ya se había entregado.
def test_client_merge_keeps_what_was_delivered(c, proposal):
    from content.tests.data_integrity_merge_factories import client_pair, make_client_project, run_client_merge
    survivor, duplicate = client_pair()
    project = make_client_project(duplicate)
    join(c, proposal, project)

    run_client_merge(c.admin, survivor, duplicate)

    project.refresh_from_db()
    assert project.client == survivor.user
    assert values(reading(proposal)['general']) == [ADDRESS['value']]


# ── Una etiqueta que dura más que su caso ──

def subcategory(key):
    return RequirementSubcategory.objects.get(key=key)


# El caso ya no está, pero su etiqueta sigue anotada. Vincular la propuesta la lleva consigo en vez de fallar.
def test_a_label_without_its_case_does_not_stop_the_link(c, proposal):
    label(proposal, 'REQ-077', subcategory('lector'))

    join(c, proposal)

    row = RequirementAssignment.objects.get(req_id='REQ-077')
    assert (row.subcategory.key, row.subcategory.category.catalog.project) == ('lector', c.project)


@pytest.mark.parametrize('already', [False, True], ids=['moves', 'was already there'])
def test_a_label_without_its_case_does_not_stop_a_merge(c, proposal, already):
    label(proposal, 'REQ-077', subcategory('lector'))
    if already:
        label(proposal, 'REQ-077', subcategory('bibliotecario'))
    fields = {'category': 'roles', 'from': 'lector', 'into': 'bibliotecario'}

    report = send(c.admin, {'proposal': proposal}, 'merge', **fields)
    send(c.admin, {'proposal': proposal}, 'merge', **fields, confirm=True, preview_hash=report['preview_hash'])

    assert list(RequirementAssignment.objects.filter(req_id='REQ-077').values_list('subcategory__key', flat=True)) == ['bibliotecario']


# No clasifica nada, así que tampoco cuenta.
def test_a_label_without_its_case_is_not_counted(proposal):
    label(proposal, 'REQ-077', subcategory('lector'))

    axis = next(axis for axis in cat.brief(cat.catalog_for(cat.owner(proposal)))['categories'] if axis['key'] == 'roles')
    assert [(sub['key'], sub['count']) for sub in axis['subcategories']] == [('lector', 2), ('bibliotecario', 2)]


# Lo que escribió la versión anterior en su catálogo se iría con él. Antes de vincular, alguien elige.
def test_a_proposal_that_waits_for_a_decision_is_not_linked(c, proposal):
    old_data(entry('Cuenta', 'Leo Paz'), subcategory=subcategory('lector'))

    with pytest.raises(ValidationError) as refused:
        join(c, proposal)

    assert refused.value.detail['code'] == 'previous_version_waiting'
    assert cat.catalog_for({'proposal_id': proposal.pk}).pk
