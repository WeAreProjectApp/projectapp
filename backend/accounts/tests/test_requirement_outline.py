"""The ordered reading: what the team sees, what the client gets and who is left out."""
import json

import pytest
from django.contrib.auth.models import User
from django.urls import reverse
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from accounts.models import Project, RequirementCategoryEvent, RequirementDatum, UserProfile
from accounts.services import delivery_cases as deliveries
from accounts.services import requirement_outline as outline
from accounts.tests.delivery_helpers import build_delivery_context
from accounts.tests.requirement_category_helpers import classify, labels, send
from accounts.tests.requirement_test_data_helpers import (
    LIBRARIAN, READER, SECRET, add, case, classified, deliver, library, node, phase, reading, roles, write,
)
from content.models import BusinessProposal, ProposalChangeLog

pytestmark = pytest.mark.django_db
GENERAL, READERS = {'general': True}, {'category': 'roles', 'subcategory': 'lector'}
INTERNAL = {'category': 'equipo', 'subcategory': 'soporte'}
ACCOUNT = {'label': 'Cuenta', 'value': '`ana@example.test`', 'password': SECRET}


@pytest.fixture
def c():
    """A project with one classified phase, still private."""
    context = build_delivery_context()
    context.proposal = library()
    context.commercial_phase = phase(context.project, context.proposal, context.admin)
    target = {'project': context.project}
    roles(context.admin, target)
    context.target = {'proposal': context.proposal}
    classify(context.admin, context.target, 'REQ-001', READER + labels(('equipo', 'soporte')))
    classify(context.admin, context.target, 'REQ-002', READER + LIBRARIAN)
    return context


def api(actor, **claims):
    """A Platform session of one person."""
    client = APIClient()
    token = RefreshToken.for_user(actor).access_token
    for name, value in claims.items():
        token[name] = value
    client.credentials(HTTP_AUTHORIZATION=f'Bearer {token}')
    return client


def other_client():
    user = User.objects.create_user('other-reader', 'other@example.test', 'test-password')
    UserProfile.objects.create(user=user, role='client', is_onboarded=True, email_verified=True)
    return user


def discovery_url(c):
    return reverse('delivery-discovery', args=[c.project.pk])


# Cada caso sale entero en su primera sub-categoría y como referencia en las demás.
def test_requirement_is_whole_only_once(c):
    result = reading(c.proposal)
    reader, librarian, pending = node(result, 'roles')['subcategories']
    key = f'{c.proposal.pk}-'

    assert (reader['requirements'], reader['references']) == ([key + 'REQ-001', key + 'REQ-002'], [])
    assert (librarian['requirements'], librarian['references'], librarian['count']) == ([], [key + 'REQ-002'], 1)
    assert (pending['key'], pending['requirements']) == (None, [key + 'REQ-003'])
    assert (node(result, 'roles')['count'], result['count'], len(result['requirements'])) == (3, 3, 3)


# Un dato heredado no se copia en el caso, sólo se señala el que tiene otro más cerca.
def test_inherited_data_travel_once(c):
    write(c.admin, c.proposal, add(GENERAL, ACCOUNT, {'label': 'Dirección', 'value': 'https://biblioteca.example.test'}),
          add(READERS, {'label': 'cuenta', 'value': '`leo@example.test`'}))

    result = reading(c.proposal)
    general = [entry['id'] for entry in result['general']]
    reader = node(result, 'roles', 'lector')['test_data'][0]['id']
    assert json.dumps(result).count('leo@example.test') == 1 + 1  # The one of the readers and the own of REQ-001.
    assert case(result, 'REQ-001')['overridden'] == [reader, general[0]]
    assert case(result, 'REQ-002')['overridden'] == [general[0]]
    assert case(result, 'REQ-003')['overridden'] == []


# Una sub-categoría con datos y sin casos se ve en el panel, y el cliente no la recibe.
def test_level_without_requirements_is_only_for_the_team(c):
    send(c.admin, {'project': c.project}, 'upsert', entries=[{'key': 'nadie', 'category': 'roles', 'name': 'Nadie'}])
    write(c.admin, c.proposal, add({'category': 'roles', 'subcategory': 'nadie'}, ACCOUNT))

    assert node(reading(c.proposal), 'roles', 'nadie')['count'] == 0
    assert 'Nadie' not in json.dumps(reading(c.proposal, client_preview=True))


# Sin clasificar, el levantamiento es una sola lista.
def test_unclassified_discovery_is_one_list():
    result = reading(library())
    dimension, = result['dimensions']

    assert (dimension['key'], dimension['subcategories'][0]['count']) == (None, 3)


# Nada se lee hasta que se publica, y se ve igual que si no existiera.
def test_client_reads_nothing_before_a_delivery(c):
    empty = Project.objects.create(name='Sin levantamiento', client=c.client)
    private = api(c.client).get(discovery_url(c))
    missing = api(c.client).get(reverse('delivery-discovery', args=[empty.pk]))

    assert (private.status_code, missing.status_code) == (200, 200)
    assert private.json() == missing.json() == {'phases': [], 'count': 0, 'general': [], 'dimensions': [], 'requirements': []}


# El cliente recibe sólo lo elegido, y nada de la categoría interna.
def test_client_receives_only_the_chosen_fields(c):
    write(c.admin, c.proposal, add(INTERNAL, {'label': 'Nota interna', 'value': 'Sólo para el equipo'}))
    deliver(c.proposal)

    response = api(c.client).get(discovery_url(c))
    body = response.json()
    assert response['Cache-Control'] == 'private, no-store'
    assert set(body) == {'phases', 'count', 'general', 'dimensions', 'requirements'}
    assert set(body['requirements'][0]) == {
        'key', 'id', 'proposal_id', 'title', 'description', 'roles', 'workflows', 'expected_result',
        'categories', 'test_data', 'overridden', 'uses', 'delivery'}
    assert set(body['requirements'][0]['delivery']) == {
        'requirement_id', 'stage_id', 'stage', 'status', 'version', 'edition', 'answer', 'changed'}
    assert [axis['key'] for axis in body['dimensions']] == ['roles']
    assert 'equipo' not in json.dumps(body).lower()


# Un dato interno tampoco se nota porque otro lleve su nombre.
def test_internal_override_is_not_revealed(c):
    write(c.admin, c.proposal, add(GENERAL, ACCOUNT), add(INTERNAL, ACCOUNT))
    deliver(c.proposal)

    row = case(api(c.client).get(discovery_url(c)).json(), 'REQ-002')
    assert row['overridden'] == []


def without_places(body):
    return {**body, 'requirements': [{name: value for name, value in row.items() if name != 'delivery'} for row in body['requirements']]}


# La previa del panel es lo que leerá el cliente cuando todo esté publicado. Sólo le falta el lugar de cada caso.
def test_client_preview_matches_platform(c):
    before = reading(c.proposal, client_preview=True)
    deliver(c.proposal)

    assert without_places(api(c.client).get(discovery_url(c)).json()) == without_places(before)


# En la plataforma el equipo lee los mismos casos, y además lo suyo.
def test_team_reads_more_than_the_client_in_platform(c):
    deliver(c.proposal)

    team, client = (api(actor).get(discovery_url(c)).json()['requirements'][0] for actor in (c.admin, c.client))
    assert team['key'] == client['key']
    assert {'internal_notes', 'module', 'etag'} <= set(team) - set(client)


# Otro cliente no llega ni al levantamiento ni a una contraseña, aunque estén a la vista de su dueño.
def test_other_client_is_told_nothing(c):
    write(c.admin, c.proposal, add(GENERAL, ACCOUNT))
    deliver(c.proposal)
    stranger = api(other_client())
    data = {'id': reading(c.proposal)['general'][0]['id']}

    assert stranger.get(discovery_url(c)).status_code == 404
    assert stranger.post(reverse('delivery-discovery-password', args=[c.project.pk]), data).status_code == 404
    assert APIClient().get(discovery_url(c)).status_code == 401


# El caso tiene un solo texto. La página se abre en el idioma en que está escrito, así que cada fase lo dice, a los dos.
def test_each_phase_says_the_language_of_its_cases(c):
    second = library()
    phase(c.project, second, c.admin, order=2)
    BusinessProposal.objects.filter(pk=second.pk).update(language='en')
    deliver(c.proposal)
    deliver(second)

    read = [api(actor).get(discovery_url(c)).json()['phases'] for actor in (c.client, c.admin)]

    assert [[(row['proposal_id'], row['language']) for row in phases] for phases in read] == [[(c.proposal.pk, 'es'), (second.pk, 'en')]] * 2


# Una fase que no se ha entregado no se nota.
def test_undelivered_phase_stays_out(c):
    second = library()
    phase(c.project, second, c.admin, order=2)
    write(c.admin, second, add({'req_id': 'REQ-003'}, {'label': 'Privado', 'value': 'segunda-fase'}))
    deliver(c.proposal)

    body = api(c.client).get(discovery_url(c)).json()
    assert [(row['proposal_id'], row['order']) for row in body['phases']] == [(c.proposal.pk, 1)]
    assert 'segunda-fase' not in json.dumps(body)


# Lo general y lo de cada categoría es del proyecto: con otra fase a la vista, la que sigue privada lo dice.
def test_private_phase_tells_that_the_project_is_read(c):
    second = library()
    phase(c.project, second, c.admin, order=2)
    before = reading(second)['client_visibility']
    deliver(c.proposal)
    after = reading(second)['client_visibility']
    c.contract.client_visible = False
    c.contract.save(update_fields=['client_visible'])
    hidden = reading(second)['client_visibility']

    assert [state['client_reads_project'] for state in (before, after, hidden)] == [False, True, False]
    assert after['published'] == []
    assert {'category': 'roles', 'subcategory': 'lector', 'count': 2} in after['levels']


# Una contraseña nunca viaja con la lectura: se pide aparte y con la cuenta propia.
def test_client_reveals_a_visible_password(c):
    write(c.admin, c.proposal, add(READERS, ACCOUNT))
    deliver(c.proposal)
    body = api(c.client).get(discovery_url(c)).json()
    url = reverse('delivery-discovery-password', args=[c.project.pk])
    data = {'id': node(body, 'roles', 'lector')['test_data'][0]['id']}

    revealed = api(c.client).post(url, data, format='json')

    assert SECRET not in json.dumps(body)
    assert (revealed.json(), revealed['Cache-Control']) == ({'password': SECRET}, 'private, no-store')
    assert api(c.client, impersonated_by=c.admin.pk).post(url, data, format='json').status_code == 403


# Queda escrito quién vio una contraseña y de qué nivel era, nunca cuál es.
def test_revealed_password_records_who_saw_it(c):
    write(c.admin, c.proposal, add(READERS, ACCOUNT), add({'req_id': 'REQ-003'}, ACCOUNT))
    deliver(c.proposal)
    body = api(c.client).get(discovery_url(c)).json()
    url = reverse('delivery-discovery-password', args=[c.project.pk])

    api(c.client).post(url, {'id': node(body, 'roles', 'lector')['test_data'][0]['id']}, format='json')
    api(c.client).post(url, {'id': case(body, 'REQ-003')['test_data'][0]['id']}, format='json')

    event, entry = RequirementCategoryEvent.objects.latest('pk'), ProposalChangeLog.objects.latest('pk')
    assert (event.action, event.author, event.detail) == ('password', c.client, {**READERS, 'person': 'delivery-client'})
    assert (entry.proposal, entry.actor_type) == (c.proposal, 'client')
    assert entry.description == 'delivery-client vio la contraseña de un dato de prueba de REQ-003.'


# Una contraseña de una categoría interna no existe para el cliente.
def test_internal_password_is_not_found(c):
    write(c.admin, c.proposal, add(INTERNAL, ACCOUNT))
    deliver(c.proposal)
    pk = node(reading(c.proposal), 'equipo', 'soporte')['test_data'][0]['id']

    with pytest.raises(NotFound):
        outline.reveal({'id': pk}, c.client, project=c.project)
    assert outline.reveal({'id': pk}, c.admin, proposal=c.proposal) == {'password': SECRET}


@pytest.mark.parametrize('data', [{}, {'id': 5}, {'id': 'x', 'extra': 1}, []], ids=str)
def test_reveal_requires_one_identifier(c, data):
    with pytest.raises(ValidationError):
        outline.reveal(data, c.admin, proposal=c.proposal)


def test_proposal_of_the_previous_client_cannot_be_shown(c):
    receiver = other_client()
    Project.objects.filter(pk=c.project.pk).update(client=receiver)

    with pytest.raises(ValidationError):
        deliver(c.proposal)

    assert reading(c.proposal)['client_visibility']['reason'] == 'other_client'
    assert api(receiver).get(discovery_url(c)).json() == {'phases': [], 'count': 0, 'general': [], 'dimensions': [], 'requirements': []}


def test_saved_permission_does_not_open_the_proposal_of_another_client(c):
    write(c.admin, c.proposal, add(GENERAL, ACCOUNT))
    deliver(c.proposal)
    pk = reading(c.proposal)['general'][0]['id']
    BusinessProposal.objects.filter(pk=c.proposal.pk).update(client=other_client().profile)

    assert not deliveries.is_readable(c.project)
    assert deliveries.waiting(c.project.pk) == 0
    assert api(c.client).get(discovery_url(c)).json() == {'phases': [], 'count': 0, 'general': [], 'dimensions': [], 'requirements': []}
    assert api(c.client).post(reverse('delivery-discovery-password', args=[c.project.pk]), {'id': pk}).status_code == 404


def test_sharing_reads_the_client_of_the_proposal_again(c):
    BusinessProposal.objects.filter(pk=c.proposal.pk).update(client=other_client().profile)

    with pytest.raises(ValidationError):
        deliver(c.proposal)
    with pytest.raises(ValidationError) as rejected:
        reading(c.proposal, client_preview=True)
    assert rejected.value.detail['code'] == 'other_client'


def test_hiding_clears_a_permission_that_no_longer_applies(c):
    deliver(c.proposal)
    BusinessProposal.objects.filter(pk=c.proposal.pk).update(client=other_client().profile)

    c.contract.client_visible = False
    c.contract.save(update_fields=['client_visible'])
    BusinessProposal.objects.filter(pk=c.proposal.pk).update(client=c.client.profile)

    assert not deliveries.is_readable(c.project)
    assert api(c.client).get(discovery_url(c)).json()['count'] == 0


def test_proposal_without_a_linked_client_can_be_shown(c):
    BusinessProposal.objects.filter(pk=c.proposal.pk).update(client=None)

    deliver(c.proposal)

    response = api(c.client).get(discovery_url(c))
    assert (response.status_code, response.json()['count']) == (200, 3)


# Las rutas del panel son sólo del equipo.
@pytest.mark.parametrize('name', ['outline', 'test-data', 'test-data-password', 'versions'])
def test_panel_routes_reject_a_client(c, name):
    client = APIClient()
    client.force_authenticate(c.client)
    url = reverse(f'proposal-requirements-{name}', args=[c.proposal.pk])

    assert client.get(url).status_code == 403
    assert client.post(url, {}, format='json').status_code == 403


# El panel escribe y lee con las mismas funciones, y su vista del cliente dice lo mismo que la plataforma.
def test_panel_routes_complete_the_cycle(c):
    c.admin.is_staff = True
    c.admin.save(update_fields=['is_staff'])
    panel = APIClient()
    panel.force_authenticate(c.admin)
    routes = {name: reverse(f'proposal-requirements-{name}', args=[c.proposal.pk])
              for name in ('outline', 'test-data', 'test-data-password')}

    before = panel.get(routes['outline']).json()
    saved = panel.post(routes['test-data'], {'request_id': 'panel-1', 'changes': [add(GENERAL, ACCOUNT)]}, format='json',
                       HTTP_IF_MATCH=f'"{before["test_data_etag"]}"')
    pk = panel.get(routes['outline']).json()['general'][0]['id']
    secret = panel.post(routes['test-data-password'], {'id': pk}, format='json')
    deliver(c.proposal)

    assert (saved.status_code, saved['Cache-Control']) == (200, 'private, no-store')
    assert secret.json() == {'password': SECRET}
    assert RequirementCategoryEvent.objects.latest('pk').detail == {**GENERAL, 'person': 'delivery-admin'}
    assert without_places(panel.get(routes['outline'], {'view': 'client'}).json()) == without_places(api(c.client).get(discovery_url(c)).json())


# Los datos se van con su propuesta.
def test_deleted_proposal_takes_its_data(admin_user):
    proposal = classified(admin_user, library())
    write(admin_user, proposal, add(GENERAL, ACCOUNT), add(READERS, ACCOUNT), add({'req_id': 'REQ-003'}, ACCOUNT))

    proposal.delete()

    assert not RequirementDatum.objects.exists()
