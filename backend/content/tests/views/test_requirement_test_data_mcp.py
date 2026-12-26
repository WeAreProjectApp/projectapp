"""The MCP manages the discovery like the Panel does, and never returns a password."""
import json
from uuid import uuid4

import pytest

from accounts.models import RequirementTestData
from accounts.services import requirement_outline as outline
from accounts.tests.delivery_helpers import build_delivery_context
from accounts.tests.requirement_test_data_helpers import SECRET, add, case, classified, library, node, phase, places_with, share
from content.mcp.connectors import TOOLS_BY_SLUG
from content.models import BusinessProposal, McpActionIntent, McpCredential
from content.services import proposal_requirements_discovery as service
from content.tests.views.test_pa401_requirements_mcp import Connector
from content.views.mcp_blog import McpEndpointThrottle

pytestmark = pytest.mark.django_db
READ = 'read_requirement_discovery_outline'
WRITE = 'set_requirement_discovery_test_data'
SHOW = 'set_requirement_discovery_visibility'
GENERAL, READER = {'general': True}, {'category': 'roles', 'subcategory': 'lector'}
ACCOUNT = {'label': 'Cuenta', 'value': '`ana@example.test`', 'password': SECRET}


@pytest.fixture
def c(api_client, monkeypatch):
    monkeypatch.setattr(McpEndpointThrottle, 'THROTTLE_RATES', {'mcp': '240/min'})
    context = build_delivery_context()
    context.admin.is_staff = True
    context.admin.save(update_fields=['is_staff'])
    context.api = api_client
    context.commercial = Connector(api_client, 'commercial', context.admin)
    context.proposal = library()
    context.target = {'proposal_id': context.proposal.pk}
    return context


def write(c, *changes, **extra):
    current = c.commercial.call(READ, **c.target)
    return c.commercial.call(WRITE, **{**c.target, 'if_match': current['test_data_etag'], 'request_id': uuid4().hex,
                                       'changes': list(changes), **extra})


# El asistente crea, cambia, quita y recupera, y lee sólo los títulos si no pide más.
def test_assistant_manages_every_level(c):
    classified(c.admin, c.proposal)
    first = write(c, add(GENERAL, {'label': 'Sala'}), add(READER, ACCOUNT), add({'req_id': 'REQ-001'}, {'label': 'Libro'}))
    result = c.commercial.call(READ, **c.target)
    pk = result['general'][0]['id']
    last = write(c, {**GENERAL, 'mode': 'update', 'entries': [{'id': pk, 'value': 'Infantil'}]},
                 {'req_id': 'REQ-001', 'mode': 'reset'})

    full = c.commercial.call(READ, **c.target, detail='full')
    assert (first['added'], last['updated']) == (3, 1)
    assert not set(outline.BODY) & result['requirements'][0].keys()
    assert full['general'][0]['value'] == 'Infantil'
    assert case(full, 'REQ-001')['test_data_source'] == 'text'
    assert case(full, 'REQ-002')['workflows'][0]['steps'] == ['Se comprueba el préstamo.', 'Se guarda su lugar.']


# Ninguna respuesta trae la contraseña, y ningún registro del servidor la conserva.
def test_password_never_returns_through_the_connector(c):
    classified(c.admin, c.proposal)
    receipt = write(c, add(READER, ACCOUNT))
    result = c.commercial.call(READ, **c.target, detail='full')

    assert node(result, 'roles', 'lector')['test_data'][0]['has_password'] is True
    assert SECRET not in json.dumps([receipt, result])
    assert places_with(SECRET) == []
    assert not McpActionIntent.objects.exists()


# Mostrar el levantamiento pide confirmación y dice qué verá el cliente.
def test_sharing_is_previewed_first(c):
    phase(c.project, c.proposal, c.admin)
    preview = c.commercial.call(SHOW, **c.target, shared=True)
    before = c.commercial.call(READ, **c.target)['client_visibility']['shared']
    confirmed = c.commercial.confirm(preview)

    impact = preview['impact']
    assert (impact['requirements'], impact['test_data'], before) == (3, 6, False)
    assert 'Cliente verá en Plataforma el levantamiento' in impact['summary']
    assert 'Casos: 3. Datos de prueba: 6.' in impact['summary']
    assert 'en cuanto se guarda' in impact['summary']
    assert confirmed['shared'] is True


# Si el contenido cambió desde la previa, la confirmación no vale.
def test_stale_preview_does_not_share(c):
    phase(c.project, c.proposal, c.admin)
    preview = c.commercial.call(SHOW, **c.target, shared=True)
    write(c, add(GENERAL, {'label': 'Sala'}))

    rejected = c.commercial.call('confirm_action', confirmation_id=preview['confirmation_id'], rejected=True)

    assert rejected['error']['code'] == 'STALE_VERSION'
    assert c.commercial.call(READ, **c.target)['client_visibility']['shared'] is False


# Mostrar una fase no vence la previa de otra: se revisan las 2 juntas y se confirman las 2.
def test_showing_a_phase_keeps_the_preview_of_another(c):
    second = library()
    phase(c.project, c.proposal, c.admin)
    phase(c.project, second, c.admin, order=2)
    first = c.commercial.call(SHOW, **c.target, shared=True)
    other = c.commercial.call(SHOW, proposal_id=second.pk, shared=True)

    c.commercial.confirm(first)

    assert c.commercial.confirm(other)['shared'] is True


def test_proposal_without_project_cannot_be_shared(c):
    rejected = c.commercial.call(SHOW, **c.target, shared=True, rejected=True)

    assert rejected['error']['details']['client_visibility']['reason'] == 'no_project'


# Si la propuesta es de otro cliente, el asistente lo dice en vez de pedir un proyecto que ya tiene.
def test_proposal_of_another_client_cannot_be_shared(c, make_client_profile):
    phase(c.project, c.proposal, c.admin)
    BusinessProposal.objects.filter(pk=c.proposal.pk).update(client=make_client_profile())

    rejected = c.commercial.call(SHOW, **c.target, shared=True, rejected=True)

    assert rejected['error']['message'] == 'La propuesta es de otro cliente: el del proyecto no la ve.'
    assert rejected['error']['details']['client_visibility']['reason'] == 'other_client'


# Con el levantamiento a la vista, la respuesta recuerda que el cambio ya lo ve el cliente.
def test_write_warns_that_changes_are_live(c):
    private = write(c, add(GENERAL, {'label': 'Sala'}))
    phase(c.project, c.proposal, c.admin)
    share(c.admin, c.proposal)
    public = write(c, add(GENERAL, {'label': 'Piso'}))

    assert 'live_notice' not in private
    assert 'en cuanto se guarda' in public['live_notice']


# Con otra fase a la vista, lo general se ve aunque esta propuesta siga privada. Lo de un caso, no.
def test_write_warns_that_the_data_of_the_project_are_live(c):
    second = library()
    phase(c.project, c.proposal, c.admin)
    phase(c.project, second, c.admin, order=2)
    share(c.admin, second)

    general = write(c, add(GENERAL, {'label': 'Sala'}))
    own = write(c, add({'req_id': 'REQ-003'}, {'label': 'Piso'}))

    assert 'El cliente ya ve otra fase de este proyecto' in general['live_notice']
    assert 'live_notice' not in own


# Por proyecto se leen juntas las fases, y la vista del cliente trae sólo las que se le muestran.
def test_project_reading_joins_its_phases(c):
    second = library()
    phase(c.project, c.proposal, c.admin)
    phase(c.project, second, c.admin, order=2)
    share(c.admin, second)

    team = c.commercial.call(READ, project_id=c.project.pk)
    client = c.commercial.call(READ, project_id=c.project.pk, client_preview=True, detail='full')

    assert [(row['order'], row['shared'], row['count']) for row in team['phases']] == [(1, False, 3), (2, True, 3)]
    assert team['phases'][0]['test_data_etag'] == c.commercial.call(READ, **c.target)['test_data_etag']
    assert client == outline.for_client(c.project)


@pytest.mark.parametrize('arguments', [
    {}, {'proposal_id': 1, 'project_id': 1}, {'proposal_id': 'uno'}, {'proposal_id': 1, 'detail': 'all'},
    {'proposal_id': 1, 'client_preview': 'yes'}, {'proposal_id': 1, 'other': True}, {'proposal_id': 99999999},
    {'project_id': 99999999},
], ids=str)
def test_reading_rejects_an_unclear_target(c, arguments):
    assert c.commercial.call(READ, **arguments, rejected=True)['error']['message']


# Retirar un caso con datos guardados pide su huella también por el conector.
def test_withdrawing_a_requirement_asks_for_its_fingerprint(c):
    write(c, add({'req_id': 'REQ-003'}, ACCOUNT))
    document = service.document(c.proposal)
    arguments = {**c.target, 'schema_version': 1, 'revision': document['revision'],
                 'markdown': document['markdown'].split('### REQ-003')[0]}

    rejected = c.commercial.call('update_proposal_requirements_discovery', **arguments, rejected=True)
    token = c.commercial.call(READ, **c.target)['test_data_etag']
    c.commercial.call('update_proposal_requirements_discovery', **arguments, test_data_etag=token)

    assert rejected['error']['code'] == 'STALE_TEST_DATA'
    assert not RequirementTestData.objects.exists()


# Un cliente no administra nada, aunque su credencial nombre estas herramientas.
@pytest.mark.parametrize('name', [READ, WRITE, SHOW])
def test_client_credential_is_rejected(c, name):
    commercial = Connector(c.api, 'commercial', c.client, allowed_tools=[READ, WRITE, SHOW])
    arguments = {READ: {}, WRITE: {'if_match': 'x', 'request_id': 'x', 'changes': [add(GENERAL, ACCOUNT)]}, SHOW: {'shared': False}}

    assert commercial.call(name, **c.target, **arguments[name], rejected=True)['error']['code'] == 'FORBIDDEN'


# Las credenciales anteriores conservan su catálogo y las demás descubren las herramientas nuevas.
@pytest.mark.parametrize('slug', ['commercial', 'proposals'])
def test_tools_are_published_with_their_risk(slug):
    published = {tool['name']: (tool['risk'], bool(tool.get('requires_confirmation'))) for tool in TOOLS_BY_SLUG[slug]}

    assert {name: published[name] for name in (READ, WRITE, SHOW)} == {
        READ: ('read', False), WRITE: ('write', False), SHOW: ('sensitive', True)}


def test_former_credential_keeps_its_catalog(c):
    McpCredential.objects.all().update(catalog='pre_split')

    assert not {READ, WRITE, SHOW} & {tool['name'] for tool in c.commercial.rpc('tools/list', {})['tools']}


# Los datos guardados mandan también en las consultas que ya existían.
def test_known_query_shows_the_saved_data(c):
    write(c, add({'req_id': 'REQ-003'}, {'label': 'Libro', 'value': 'El jardín de al lado'}))

    rows = c.commercial.call('query_requirement_discovery', **c.target, text='jardín')['requirements']
    found = [row['id'] for row in rows]
    assert found == ['REQ-001', 'REQ-003']
    assert rows[1]['test_data'][0]['label'] == 'Libro'
    assert 'test_data' not in c.commercial.call('query_requirement_discovery', **c.target, text='REQ-002')['requirements'][0]
