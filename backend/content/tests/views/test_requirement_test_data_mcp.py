"""The MCP manages the discovery like the Panel does, and never returns a password."""
import json
from uuid import uuid4

import pytest

from accounts.models import RequirementDatum
from accounts.services import requirement_conversion as conversion
from accounts.services import requirement_outline as outline
from accounts.tests.delivery_helpers import RECORDED_AT, build_delivery_context, version
from accounts.tests.requirement_conversion_helpers import old_text
from accounts.tests.requirement_delivery_helpers import prepare, shelves
from accounts.tests.requirement_test_data_helpers import SECRET, add, case, classified, deliver, library, node, phase, places_with
from content.mcp.connectors import TOOLS_BY_SLUG
from content.models import BusinessProposal, McpActionIntent, McpCredential
from content.services import proposal_requirements_discovery as service
from content.tests.views.test_pa401_requirements_mcp import Connector
from content.views.mcp_blog import McpEndpointThrottle

pytestmark = pytest.mark.django_db
READ = 'read_requirement_discovery_outline'
WRITE = 'set_requirement_discovery_test_data'
CASES = 'set_requirement_discovery_cases'
VERSION, VERSIONS = 'create_requirement_discovery_version', 'list_requirement_discovery_versions'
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


# El asistente crea, cambia, quita y señala, y lee sólo los títulos si no pide más.
def test_assistant_manages_every_level(c):
    classified(c.admin, c.proposal)
    first = write(c, add(GENERAL, {'label': 'Sala'}), add(READER, ACCOUNT), add({'req_id': 'REQ-001'}, {'label': 'Libro'}))
    result = c.commercial.call(READ, **c.target)
    pk = result['general'][0]['id']
    last = write(c, {**GENERAL, 'mode': 'update', 'entries': [{'id': pk, 'value': 'Infantil'}]},
                 {'req_id': 'REQ-001', 'mode': 'replace', 'entries': []}, {'req_id': 'REQ-002', 'mode': 'point', 'ids': [pk]})

    full = c.commercial.call(READ, **c.target, detail='full')
    assert (first['added'], last['updated'], last['removed'], last['pointed']) == (3, 1, 7, 1)
    assert not set(outline.BODY) & result['requirements'][0].keys()
    assert full['general'][0]['value'] == 'Infantil'
    assert case(full, 'REQ-001')['test_data'] == []
    assert [entry['value'] for entry in case(full, 'REQ-002')['uses']] == ['Infantil']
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


def publication_preview(c):
    c.projects = Connector(c.api, 'projects', c.admin)
    c.proposal = shelves(c)
    c.target = {'proposal_id': c.proposal.pk}
    write(c, add(GENERAL, {'label': 'Piso'}, {'label': 'Sección'}))
    stage = prepare(c)['id']
    return c.projects.call('publish_delivery_stage', project_id=c.project.pk, expected_version=version(c),
                           stage_id=stage, request_id=uuid4().hex)


def test_sharing_is_previewed_first(c):
    preview = publication_preview(c)
    before = c.commercial.call(READ, project_id=c.project.pk, client_preview=True)

    c.projects.confirm(preview)

    impact = preview['impact']
    assert (impact['requirements'], impact['test_data'], before['count']) == (3, 6, 0)
    assert 'Publica la etapa para el cliente' in impact['summary']
    assert 'Casos: 3. Datos de prueba: 6.' in impact['summary']
    assert 'en cuanto se guarda' in impact['summary']
    assert c.commercial.call(READ, project_id=c.project.pk, client_preview=True)['count'] == 3


def test_stale_preview_does_not_share(c):
    preview = publication_preview(c)
    write(c, add(GENERAL, {'label': 'Sala'}))

    rejected = c.projects.call('confirm_action', confirmation_id=preview['confirmation_id'], rejected=True)

    assert rejected['error']['code'] == 'STALE_VERSION'
    assert c.commercial.call(READ, project_id=c.project.pk, client_preview=True)['count'] == 0


def test_showing_a_phase_keeps_the_preview_of_another(c):
    preview = publication_preview(c)
    other = library()
    phase(c.project, other, c.admin, order=2)

    deliver(other)
    c.projects.confirm(preview)

    visible = c.commercial.call(READ, project_id=c.project.pk, client_preview=True)
    assert [row['proposal_id'] for row in visible['phases']] == [c.proposal.pk, other.pk]


def test_confirming_case_data_keeps_the_preview_of_another_phase(c):
    second = library()
    phase(c.project, c.proposal, c.admin)
    phase(c.project, second, c.admin, order=2)
    deliver(c.proposal)
    deliver(second)

    def change(proposal):
        reading = c.commercial.call(READ, proposal_id=proposal.pk)
        return {'proposal_id': proposal.pk, 'if_match': reading['test_data_etag'], 'request_id': uuid4().hex,
                'changes': [add({'req_id': 'REQ-002'}, {'label': 'Piso'})]}

    first, other = change(c.proposal), change(second)
    one, two = c.commercial.call(WRITE, **first), c.commercial.call(WRITE, **other)
    assert (one['saved'], two['saved']) == (False, False)

    c.commercial.call(WRITE, **first, confirm=True, preview_hash=one['preview_hash'])
    result = c.commercial.call(WRITE, **other, confirm=True, preview_hash=two['preview_hash'])

    assert result['added'] == 1
    visible = c.commercial.call(READ, project_id=c.project.pk, client_preview=True)
    assert [row['test_data'][0]['label'] for row in visible['requirements'] if row['id'] == 'REQ-002'] == ['Piso', 'Piso']


def test_proposal_without_project_cannot_be_shared(c):
    projects = Connector(c.api, 'projects', c.admin)
    rejected = projects.call('prepare_delivery_from_discovery', project_id=c.project.pk, **c.target,
                             expected_version=version(c), request_id=uuid4().hex, rejected=True)

    assert rejected['error']['code'] == 'DISCOVERY_REQUIRED'
    assert c.commercial.call(READ, **c.target)['client_visibility']['reason'] == 'no_project'


def test_proposal_of_another_client_cannot_be_shared(c, make_client_profile):
    phase(c.project, c.proposal, c.admin)
    BusinessProposal.objects.filter(pk=c.proposal.pk).update(client=make_client_profile())

    rejected = c.commercial.call(READ, **c.target, client_preview=True, rejected=True)

    assert rejected['error']['message'] == 'La propuesta es de otro cliente: el del proyecto no la ve.'
    assert rejected['error']['details']['client_visibility']['reason'] == 'other_client'


def test_write_warns_that_changes_are_live(c):
    phase(c.project, c.proposal, c.admin)
    private = write(c, add(GENERAL, {'label': 'Sala'}))
    deliver(c.proposal)
    public = write(c, add(GENERAL, {'label': 'Piso'}))

    assert 'live_notice' not in private
    assert 'en cuanto se guarda' in public['live_notice']


def test_write_warns_that_the_data_of_the_project_are_live(c):
    second = library()
    phase(c.project, c.proposal, c.admin)
    phase(c.project, second, c.admin, order=2)
    deliver(second)

    general = write(c, add(GENERAL, {'label': 'Sala'}))
    own = write(c, add({'req_id': 'REQ-003'}, {'label': 'Piso'}))

    assert 'El cliente ya ve otra fase de este proyecto' in general['live_notice']
    assert 'live_notice' not in own


# Por proyecto se leen juntas las fases, y la vista del cliente trae sólo lo publicado.
def test_project_reading_joins_its_phases(c):
    second = library()
    phase(c.project, c.proposal, c.admin)
    phase(c.project, second, c.admin, order=2)
    deliver(second)

    team = c.commercial.call(READ, project_id=c.project.pk)
    client = c.commercial.call(READ, project_id=c.project.pk, client_preview=True, detail='full')

    assert [(row['order'], row['count']) for row in team['phases']] == [(1, 3), (2, 3)]
    assert team['phases'][0]['test_data_etag'] == c.commercial.call(READ, **c.target)['test_data_etag']
    assert client == outline.for_delivery(c.project, client=True)
    assert [row['order'] for row in client['phases']] == [2]


@pytest.mark.parametrize('arguments', [
    {}, {'proposal_id': 1, 'project_id': 1}, {'proposal_id': 'uno'}, {'proposal_id': 1, 'detail': 'all'},
    {'proposal_id': 1, 'client_preview': 'yes'}, {'proposal_id': 1, 'other': True}, {'proposal_id': 99999999},
    {'project_id': 99999999},
], ids=str)
def test_reading_rejects_an_unclear_target(c, arguments):
    assert c.commercial.call(READ, **arguments, rejected=True)['error']['message']


# Un documento que retira un caso dice antes cuál y con cuántos datos, y guarda sólo cuando se confirma eso.
def test_a_document_that_withdraws_a_case_asks_first(c):
    write(c, add({'req_id': 'REQ-003'}, ACCOUNT))
    document = service.document(c.proposal)
    arguments = {**c.target, 'schema_version': 1, 'revision': document['revision'],
                 'markdown': document['markdown'].split('### REQ-003')[0]}

    asked = c.commercial.call('update_proposal_requirements_discovery', **arguments, rejected=True)['error']
    preview = asked['details']['preview']
    c.commercial.call('update_proposal_requirements_discovery', **arguments, confirm=True, preview_hash=asked['details']['preview_hash'])

    assert asked['code'] == 'CASES_CONFIRMATION_REQUIRED'
    assert [(row['req_id'], row['test_data']) for row in preview['withdrawn']] == [('REQ-003', 1)]
    assert SECRET not in json.dumps(asked)
    assert 'REQ-003' not in service.document(c.proposal)['markdown']
    assert not RequirementDatum.objects.filter(label='Cuenta', value=ACCOUNT['value']).exists()


# ── Los casos, por campos ──

def cases(c, *changes, **extra):
    return c.commercial.call(CASES, **{**c.target, 'request_id': uuid4().hex, 'changes': list(changes), **extra})


# El asistente escribe un caso sin mandar el documento, y el documento sale solo.
def test_assistant_writes_cases_by_their_fields(c):
    classified(c.admin, c.proposal)
    receipt = cases(c, {'mode': 'add', 'title': 'Renovar un préstamo', 'after': 'REQ-001', 'categories': [READER],
                        'expected_result': 'Aparece la nueva fecha.'})
    full = c.commercial.call(READ, **c.target, detail='full')
    etag = case(full, 'REQ-002')['etag']
    changed = cases(c, {'mode': 'update', 'code': 'REQ-002', 'if_match': etag, 'title': 'Pedir un libro'})

    assert (receipt['added'], changed['changed']) == (['REQ-004'], ['REQ-002'])
    assert [row['id'] for row in full['requirements']] == ['REQ-001', 'REQ-004', 'REQ-002', 'REQ-003']
    assert '### REQ-002 — Pedir un libro' in c.commercial.call('get_proposal_requirements_discovery', **c.target)['document']['markdown']


# Retirar un caso responde qué se va sin tocar nada, y espera la confirmación exacta.
def test_withdrawing_a_case_waits_for_its_confirmation(c):
    etag = case(c.commercial.call(READ, **c.target), 'REQ-001')['etag']
    withdraw = {'mode': 'withdraw', 'code': 'REQ-001', 'if_match': etag}

    asked = cases(c, withdraw)
    done = cases(c, withdraw, confirm=True, preview_hash=asked['preview_hash'])

    assert (asked['saved'], asked['requires_confirmation'], asked['preview']['withdrawn'][0]['test_data']) == (False, True, 6)
    assert done['withdrawn'] == ['REQ-001']


def test_a_stale_case_is_not_overwritten(c):
    etag = case(c.commercial.call(READ, **c.target), 'REQ-002')['etag']
    change = {'mode': 'update', 'code': 'REQ-002', 'if_match': etag}
    cases(c, {**change, 'title': 'Pedir un libro'})

    rejected = c.commercial.call(CASES, **c.target, request_id='tarde', changes=[{**change, 'title': 'Otro'}], rejected=True)

    assert rejected['error']['code'] == 'STALE_CASE'


# La versión anterior del sistema escribió en el mismo levantamiento. Lo sabe quien lee el documento y quien escribe encima.
def test_assistant_hears_that_the_previous_version_wrote_here(c):
    conversion.restore()
    old_text(c.proposal, 'Queda en la fila.', 'Queda en la fila dos días.')

    document = c.commercial.call('get_proposal_requirements_discovery', **c.target)
    etag = case(c.commercial.call(READ, **c.target), 'REQ-001')['etag']
    receipt = cases(c, {'mode': 'update', 'code': 'REQ-001', 'if_match': etag, 'title': 'Encontrar un libro'})

    assert document['previous_version'] == ['REQ-002']
    assert (receipt['changed'], receipt['previous_version']) == (['REQ-001'], ['REQ-001', 'REQ-002'])


def test_a_receipt_only_speaks_of_the_previous_version_when_it_wrote(c):
    receipt = write(c, add(GENERAL, {'label': 'Sala'}))

    assert receipt['added'] == 1
    assert 'previous_version' not in receipt


# Lo firmado se lee igual que se firmó, y sólo el equipo llega hasta ahí.
def test_a_signed_copy_is_read_byte_by_byte(c):
    copy = c.proposal.requirement_signed_copies.create(signed_at=RECORDED_AT, schema_version=1, markdown='Texto  \r\nfirmado', revision='a' * 64)

    listed = c.commercial.call('get_proposal_requirements_discovery', **c.target)['signed_copies']
    read = c.commercial.call('get_proposal_requirements_discovery', **c.target, signed_copy=copy.pk)

    assert [row['id'] for row in listed] == [copy.pk]
    assert 'markdown' not in listed[0]
    assert read['markdown'] == 'Texto  \r\nfirmado'


# Un cliente no administra nada, aunque su credencial nombre estas herramientas.
@pytest.mark.parametrize('name', [READ, WRITE, CASES, VERSION, VERSIONS])
def test_client_credential_is_rejected(c, name):
    commercial = Connector(c.api, 'commercial', c.client, allowed_tools=[READ, WRITE, CASES, VERSION, VERSIONS])
    arguments = {READ: {}, WRITE: {'if_match': 'x', 'request_id': 'x', 'changes': [add(GENERAL, ACCOUNT)]},
                 VERSION: {'request_id': 'x', 'code': 'REQ-001', 'if_match': 'x', 'change_note': 'x'}, VERSIONS: {'code': 'REQ-001'},
                 CASES: {'request_id': 'x', 'changes': [{'mode': 'add', 'title': 'Otro'}]}}

    assert commercial.call(name, **c.target, **arguments[name], rejected=True)['error']['code'] == 'FORBIDDEN'


# Las credenciales anteriores conservan su catálogo y las demás descubren las herramientas nuevas.
@pytest.mark.parametrize('slug', ['commercial', 'proposals'])
def test_tools_are_published_with_their_risk(slug):
    published = {tool['name']: (tool['risk'], bool(tool.get('requires_confirmation'))) for tool in TOOLS_BY_SLUG[slug]}

    assert {name: published[name] for name in (READ, WRITE, CASES, VERSION, VERSIONS)} == {
        READ: ('read', False), WRITE: ('write', False), CASES: ('write', False), VERSION: ('write', False), VERSIONS: ('read', False)}
    assert 'set_requirement_discovery_visibility' not in published


def test_former_credential_keeps_its_catalog(c):
    McpCredential.objects.all().update(catalog='pre_split')

    assert not {READ, WRITE, CASES, VERSION, VERSIONS} & {tool['name'] for tool in c.commercial.rpc('tools/list', {})['tools']}


# Los datos guardados mandan también en las consultas que ya existían.
def test_known_query_shows_the_saved_data(c):
    write(c, add({'req_id': 'REQ-003'}, {'label': 'Libro', 'value': 'El jardín de al lado'}))

    rows = c.commercial.call('query_requirement_discovery', **c.target, text='jardín')['requirements']
    found = [row['id'] for row in rows]
    assert found == ['REQ-001', 'REQ-003']
    assert rows[1]['test_data'][0]['label'] == 'Libro'
    assert 'test_data' not in c.commercial.call('query_requirement_discovery', **c.target, text='REQ-002')['requirements'][0]
