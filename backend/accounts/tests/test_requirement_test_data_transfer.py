"""Test data survive every way a proposal or a subcategory moves."""
from uuid import uuid4

import pytest

from accounts.models import Project, ProjectPhase, RequirementTestData
from accounts.services import requirement_outline as outline
from accounts.services import requirement_visibility as sharing
from accounts.services.delivery_access import DeliveryConflict
from accounts.services.requirement_catalog_link import link, preview
from accounts.tests.delivery_helpers import build_delivery_context
from accounts.tests.requirement_category_helpers import send
from accounts.tests.requirement_test_data_helpers import (
    SECRET, add, case, classified, library, node, phase, reading, roles, share, write,
)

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
@pytest.mark.parametrize('shared', [False, True])
def test_link_preview_tells_who_reads_the_target(c, proposal, shared):
    first = library()
    phase(c.project, first, c.admin)
    sharing.set_visibility(c.admin, {'shared': shared}, first)

    assert preview(proposal, c.project)['client_reads_target'] is shared


# Un catálogo sin datos conserva la previa que ya se conocía.
def test_link_preview_without_data_is_unchanged(c):
    report = preview(classified(c.admin, library()), c.project)

    assert not {'test_data', 'client_reads_target'} & report.keys()


# Al corregir el proyecto se copia lo que la propuesta usa, el origen conserva lo suyo y nada queda a la vista.
def test_reassignment_copies_what_the_proposal_uses(c, proposal):
    join(c, proposal)
    send(c.admin, c.target, 'upsert', entries=[{'key': 'visitante', 'category': 'roles', 'name': 'Visitante'}])
    write(c.admin, proposal, add({**ROLES, 'subcategory': 'visitante'}, PLACE))
    share(c.admin, proposal)
    other = Project.objects.create(name='Otra biblioteca', client=c.client)

    reassign(c, proposal, other)

    result = reading(proposal)
    assert (values(result['general']), values(node(result, 'roles')['test_data'])) == ([ADDRESS['value']], ['Catálogo'])
    assert values(node(result, 'roles', 'lector')['test_data']) == [ACCOUNT['value']]
    assert [sub['key'] for sub in node(result, 'roles')['subcategories']] == ['lector', 'bibliotecario']
    assert RequirementTestData.objects.filter(catalog__project=c.project).exists()
    assert not sharing.is_readable(other)


# Volver al proyecto anterior no enciende otra vez la vista del cliente.
def test_returning_to_a_project_stays_private(c, proposal):
    join(c, proposal)
    share(c.admin, proposal)
    other = Project.objects.create(name='Otra biblioteca', client=c.client)

    reassign(c, proposal, other)
    reassign(c, proposal, c.project)

    assert ProjectPhase.objects.get(business_proposal=proposal).discovery_share is None
    assert values(reading(proposal)['general']) == [ADDRESS['value']]


# Tras eliminar el proyecto los datos se conservan sin mostrarse, y vuelven al reasignar.
def test_retained_project_returns_its_data(c, proposal):
    from content.services.project_force_deletion import force_delete_project, forced_deletion_preview
    from content.services.project_retention_service import retained_record_payload
    source = Project.objects.create(name='Origen', client=c.client)
    join(c, proposal, source)
    share(c.admin, proposal)
    impact = forced_deletion_preview(source, actor=c.admin)

    force_delete_project(source.pk, actor=c.admin, confirmation='DELETE', impact_token=impact['impact_token'], delete_keys=[])
    kept = [str(retained_record_payload(row)) for row in RequirementTestData.objects.all()]
    reassign(c, proposal, c.project)

    assert len(kept) == 4
    assert 'example.test' not in ''.join(kept)
    assert values(node(reading(proposal), 'roles', 'lector')['test_data']) == [ACCOUNT['value']]
    assert ProjectPhase.objects.get(business_proposal=proposal).discovery_share is None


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
    assert not RequirementTestData.objects.filter(subcategory__key='bibliotecario').exists()


# La previa de una fusión dice si el cliente ya lee los datos que va a recibir. Los de una categoría interna, nunca.
@pytest.mark.parametrize(('shared', 'visible', 'reads'), [(False, True, False), (True, True, True), (True, False, False)])
def test_subcategory_merge_tells_who_reads_the_target(c, proposal, shared, visible, reads):
    join(c, proposal)
    write(c.admin, proposal, add(LIBRARIAN, ACCOUNT))
    send(c.admin, c.target, 'upsert', entries=[{'key': 'roles', 'client_visible': visible}])
    sharing.set_visibility(c.admin, {'shared': shared}, proposal)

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
    stored = list(RequirementTestData.objects.order_by('pk').values())
    text = proposal.requirements_discovery

    classify(c.admin, {'proposal': proposal}, 'REQ-003', labels(('roles', 'lector')))

    proposal.refresh_from_db()
    assert list(RequirementTestData.objects.order_by('pk').values()) == stored
    assert proposal.requirements_discovery == text


# Una copia de la propuesta nace sin levantamiento y sin datos.
def test_duplicate_starts_empty(c, proposal):
    from content.services.proposal_service import duplicate_proposal
    copy = duplicate_proposal(proposal)

    assert not copy.requirements_discovery
    assert not RequirementTestData.objects.filter(proposal=copy).exists()


# Al fusionar dos clientes los datos siguen a su proyecto y hay que volver a mostrarlo.
def test_client_merge_keeps_data_private(c, proposal):
    from content.tests.data_integrity_merge_factories import client_pair, make_client_project, run_client_merge
    survivor, duplicate = client_pair()
    project = make_client_project(duplicate)
    join(c, proposal, project)
    share(c.admin, proposal)

    run_client_merge(c.admin, survivor, duplicate)

    project.refresh_from_db()
    assert project.client == survivor.user
    assert values(reading(proposal)['general']) == [ADDRESS['value']]
    assert ProjectPhase.objects.get(business_proposal=proposal).discovery_share is None
