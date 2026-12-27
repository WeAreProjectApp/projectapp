"""Functional requirements through the staff API and the MCP connector."""

import base64
import json
import re
from hashlib import sha256

import pytest
from django.urls import reverse

from accounts.tests.delivery_helpers import RECORDED_AT
from content.mcp.connectors import TOOLS_BY_SLUG
from content.mcp.schema_policy import schema_problems
from content.models import (
    BusinessProposal, McpConnector, McpUpload, ProposalChangeLog, ProposalSection, RequirementsDiscoveryGuideVersion,
)
from content.services.proposal_approval_service import load_proposal, source_hash

pytestmark = pytest.mark.django_db

ROLE_MARKDOWN = (
    '\r\n### REQ-001 — Consultar trámites\r\n'
    '**Descripción**\r\nEl agente consulta trámites activos.  \r\n'
    '**Rol: Agente**\r\n'
    '- **Qué puede hacer:** abrir el listado.\r\n'
    '- **Qué puede ver:** trámites propios.\r\n'
    '**Resultado esperado**\r\nSe muestran sólo los trámites asignados.\r\n'
)
WORKFLOW_MARKDOWN = """### REQ-002 — Notificar el cierre
**Descripción**
La solución registra el cierre de los trámites.
**Evento desencadenante**
El trámite pasa a cerrado.
**Workflow**
1. Verificar que todos los pasos estén completos.
2. Registrar el cierre sin interacción humana.
**Resultado esperado**
El historial indica la fecha del cierre.
"""
BOTH = ROLE_MARKDOWN + '\r\n' + WORKFLOW_MARKDOWN


@pytest.fixture
def staff(django_user_model):
    return django_user_model.objects.create_superuser(
        username='proposal-discovery-staff', email='staff@example.test', password='test',
    )


@pytest.fixture
def proposal():
    return BusinessProposal.objects.create(
        title='Consulta de trámites', client_name='Cuenta ficticia', status=BusinessProposal.Status.NEGOTIATING,
    )


@pytest.fixture
def commercial_token(staff):
    connector, _ = McpConnector.objects.get_or_create(slug='commercial', defaults={'name': 'Comercial'})
    connector.is_active = True
    connector.save(update_fields=['is_active'])
    return connector.generate_token()


def _endpoint(proposal):
    return reverse('proposal-requirements-discovery', kwargs={'proposal_id': proposal.pk})


def _document(markdown=ROLE_MARKDOWN, **details):
    return {'schema_version': 1, 'markdown': markdown, **details}


def _codes(document):
    """The cases that a written document carries, in order."""
    return re.findall(r'^### (REQ-\d+)', document['markdown'], re.MULTILINE)


def _json_payload(proposal, **sections):
    return {
        'title': proposal.title,
        'client_name': proposal.client_name,
        'sections': {'general': {'clientName': proposal.client_name}, **sections},
    }


def _rpc(api_client, token, method, params=None):
    payload = {'jsonrpc': '2.0', 'id': 1, 'method': method}
    if params is not None:
        payload['params'] = params
    response = api_client.post(f'/api/mcp/commercial/{token}/', payload, format='json')
    assert response.status_code == 200, response.data
    assert 'result' in response.data, response.data
    return response.data['result']


def _call(api_client, token, name, arguments):
    result = _rpc(api_client, token, 'tools/call', {'name': name, 'arguments': arguments})
    assert not result['isError'], result
    return result['structuredContent']


# El documento se convierte en casos y se escribe con ellos. Lo que se aprueba de la propuesta no cambia.
def test_a_document_is_written_again_from_its_cases(api_client, staff, proposal):
    api_client.force_authenticate(staff)
    assert api_client.get(_endpoint(proposal)).data['document'] is None
    before = source_hash(load_proposal(proposal.pk))
    created = api_client.post(_endpoint(proposal), _document(BOTH), format='json')
    assert created.status_code == 201, created.data
    written = api_client.get(_endpoint(proposal)).data['document']
    assert _codes(written) == ['REQ-001', 'REQ-002']
    assert '**Qué puede ver:** trámites propios.' in written['markdown']
    exported = api_client.get(reverse('export-proposal-json', args=[proposal.pk])).data
    assert exported['requirementsDiscovery'] == created.data['document'] == written
    assert source_hash(load_proposal(proposal.pk)) == before


# Guardar lo mismo que se leyó no cambia nada ni deja otra nota en el historial.
def test_saving_what_was_read_changes_nothing(api_client, staff, proposal):
    api_client.force_authenticate(staff)
    written = api_client.post(_endpoint(proposal), _document(BOTH), format='json').data['document']

    again = api_client.patch(_endpoint(proposal), written, format='json')

    assert (again.status_code, again.data['document']) == (200, written)
    assert proposal.change_logs.get(field_name='requirements_discovery').new_value == written['revision']


# Lo que un documento deja por fuera se dice antes de retirarlo, y se confirma justo eso.
def test_a_document_that_drops_a_case_asks_first(api_client, staff, proposal):
    api_client.force_authenticate(staff)
    revision = api_client.post(_endpoint(proposal), _document(BOTH), format='json').data['document']['revision']
    shorter = _document(revision=revision)

    asked = api_client.patch(_endpoint(proposal), shorter, format='json')
    kept = api_client.get(_endpoint(proposal)).data['document']
    done = api_client.patch(_endpoint(proposal), {**shorter, 'confirm': True, 'preview_hash': asked.data['preview_hash']}, format='json')

    assert (asked.status_code, asked.data['code']) == (409, 'cases_confirmation_required')
    assert [(row['req_id'], row['title']) for row in asked.data['preview']['withdrawn']] == [('REQ-002', 'Notificar el cierre')]
    assert (_codes(kept), _codes(done.data['document'])) == (['REQ-001', 'REQ-002'], ['REQ-001'])


# Un caso a medias, escrito por campos, no impide volver a enviar lo exportado. Si el documento lo toca, tiene que completarlo.
def test_an_unfinished_case_does_not_stop_a_document(api_client, staff, proposal):
    api_client.force_authenticate(staff)
    api_client.post(_endpoint(proposal), _document(), format='json')
    api_client.post(reverse('proposal-requirements-cases', args=[proposal.pk]),
                    {'request_id': 'uno', 'changes': [{'mode': 'add', 'title': 'Archivar trámites'}]}, format='json')
    exported = api_client.get(reverse('export-proposal-json', args=[proposal.pk])).data['requirementsDiscovery']
    url = reverse('update-proposal-from-json', args=[proposal.pk])

    kept = api_client.put(url, _json_payload(proposal, requirementsDiscovery=exported), format='json')
    touched = {**exported, 'markdown': exported['markdown'].replace('Archivar trámites', 'Cerrar trámites')}
    refused = api_client.patch(_endpoint(proposal), touched, format='json')

    assert kept.status_code == 200, kept.data
    assert _codes(api_client.get(_endpoint(proposal)).data['document']) == ['REQ-001', 'REQ-002']
    assert (refused.status_code, {issue['requirement_id'] for issue in refused.data['diagnostics']}) == (400, {'REQ-002'})


# El panel escribe un caso por sus campos en la misma propuesta.
def test_a_case_is_written_by_its_fields(api_client, staff, proposal):
    api_client.force_authenticate(staff)
    url = reverse('proposal-requirements-cases', args=[proposal.pk])

    created = api_client.post(url, {'request_id': 'uno', 'changes': [{'mode': 'add', 'title': 'Consultar trámites'}]}, format='json')
    refused = api_client.post(url, {'request_id': 'dos', 'changes': [{'mode': 'withdraw', 'code': 'REQ-001', 'if_match': 'otra'}]}, format='json')

    assert (created.status_code, created.data['added'], created['Cache-Control']) == (200, ['REQ-001'], 'private, no-store')
    assert (refused.status_code, refused.data['code']) == (409, 'stale_case')


def test_a_signed_copy_is_only_for_the_team(api_client, staff, proposal, django_user_model):
    copy = proposal.requirement_signed_copies.create(signed_at=RECORDED_AT, schema_version=1, markdown=ROLE_MARKDOWN, revision='a' * 64)
    url = f'{_endpoint(proposal)}?signed_copy={copy.pk}'
    api_client.force_authenticate(django_user_model.objects.create_user(username='regular-user'))
    assert api_client.get(url).status_code == 403
    api_client.force_authenticate(staff)

    assert api_client.get(url).data['markdown'] == ROLE_MARKDOWN
    assert api_client.get(f'{_endpoint(proposal)}?signed_copy=x').status_code == 404


def test_document_does_not_enter_the_public_response(api_client, staff, proposal, django_user_model):
    api_client.force_authenticate(staff)
    assert api_client.post(_endpoint(proposal), _document(), format='json').status_code == 201
    regular = django_user_model.objects.create_user(username='regular-user')
    api_client.force_authenticate(regular)
    assert api_client.get(_endpoint(proposal)).status_code == 403
    assert api_client.patch(_endpoint(proposal), _document(), format='json').status_code == 403
    api_client.force_authenticate(user=None)
    public = api_client.get(reverse('retrieve-public-proposal', args=[proposal.uuid]))
    assert public.status_code == 200
    assert 'requirements_discovery_available' not in public.data
    assert 'requirements_discovery' not in public.data
    assert 'requirementsDiscovery' not in public.data
    assert 'Consultar trámites' not in str(public.data)


@pytest.mark.parametrize(('status', 'negotiated', 'expected'), [
    ('draft', False, False), ('sent', False, False), ('viewed', False, False),
    ('negotiating', False, True), ('accepted', False, True), ('finished', False, True),
    ('rejected', False, False), ('rejected', True, True),
    ('expired', False, False), ('expired', True, True),
])
def test_tab_availability_uses_structured_status_history(api_client, staff, proposal, status, negotiated, expected):
    api_client.force_authenticate(staff)
    proposal.status = status
    proposal.save(update_fields=['status'])
    ProposalChangeLog.objects.create(
        proposal=proposal, change_type='commented', description='Negociación mencionada en un comentario.',
    )
    if negotiated:
        ProposalChangeLog.objects.create(
            proposal=proposal, change_type='status_change', field_name='status',
            old_value='negotiating', new_value=status,
        )
    assert api_client.get(_endpoint(proposal)).data['available_in_panel'] is expected


@pytest.mark.parametrize(('document', 'field'), [
    ({'schema_version': 3, 'markdown': ROLE_MARKDOWN}, 'schema_version'),
    ({'schema_version': 1, 'markdown': ROLE_MARKDOWN + ROLE_MARKDOWN}, 'markdown'),
    ({'schema_version': 1, 'markdown': '### REQ-001 — Sin descripción ni resultado'}, 'markdown'),
])
def test_rejects_incomplete_or_duplicate_requirements(api_client, staff, proposal, document, field):
    api_client.force_authenticate(staff)
    response = api_client.post(_endpoint(proposal), document, format='json')
    assert response.status_code == 400
    assert field in response.data
    assert api_client.get(_endpoint(proposal)).data['document'] is None


def test_legacy_json_can_create_and_update_without_the_optional_document(api_client, staff, proposal):
    api_client.force_authenticate(staff)
    assert 'requirementsDiscovery' not in api_client.get(reverse('export-proposal-json', args=[proposal.pk])).data
    url = reverse('update-proposal-from-json', args=[proposal.pk])
    assert api_client.put(url, _json_payload(proposal), format='json').status_code == 200
    created = api_client.post(reverse('create-proposal-from-json'), _json_payload(proposal), format='json')
    assert created.status_code == 201, created.data
    assert api_client.get(reverse('proposal-requirements-discovery', args=[created.data['id']])).data['document'] is None


def test_creates_the_document_from_json_while_the_proposal_is_a_draft(api_client, staff, proposal):
    api_client.force_authenticate(staff)
    response = api_client.post(
        reverse('create-proposal-from-json'), _json_payload(proposal, requirementsDiscovery=_document()),
        format='json',
    )
    assert response.status_code == 201, response.data
    assert response.data['status'] == 'draft'
    read = api_client.get(reverse('proposal-requirements-discovery', args=[response.data['id']])).data
    assert read['available_in_panel'] is False
    assert _codes(read['document']) == ['REQ-001']


def test_json_round_trip_is_atomic_on_a_stale_discovery_revision(api_client, staff, proposal):
    api_client.force_authenticate(staff)
    url = reverse('update-proposal-from-json', args=[proposal.pk])
    first = api_client.put(url, _json_payload(proposal, requirementsDiscovery=_document()), format='json')
    assert first.status_code == 200, first.data
    before = api_client.get(_endpoint(proposal)).data['document']
    assert api_client.put(url, _json_payload(proposal), format='json').status_code == 200
    assert api_client.get(_endpoint(proposal)).data['document'] == before

    stale = _json_payload(proposal, requirementsDiscovery=_document(BOTH, revision='0' * 64))
    stale['title'] = 'Título de una escritura obsoleta'
    refused = api_client.put(url, stale, format='json')
    assert refused.status_code == 409, refused.data
    proposal.refresh_from_db()
    assert proposal.title != stale['title']
    assert api_client.get(_endpoint(proposal)).data['document'] == before

    accepted = _json_payload(proposal, requirementsDiscovery=_document(WORKFLOW_MARKDOWN, revision=before['revision']))
    asked = api_client.put(url, accepted, format='json')
    assert (asked.status_code, asked.data['code']) == (409, 'cases_confirmation_required')
    accepted['sections']['requirementsDiscovery'].update(confirm=True, preview_hash=asked.data['preview_hash'])
    assert api_client.put(url, accepted, format='json').status_code == 200
    after = api_client.get(_endpoint(proposal)).data['document']
    assert after['revision'] != before['revision']
    assert _codes(after) == ['REQ-002']


def test_decimal_import_persists_with_the_private_discovery_revision(api_client, staff, proposal):
    api_client.force_authenticate(staff)
    proposal.total_investment = '2480000.00'
    proposal.save(update_fields=['total_investment'])
    witness = ProposalSection.objects.create(
        proposal=proposal, section_type='executive_summary', title='Alcance ficticio',
        content_json={'paragraphs': ['Alcance que debe conservarse.']},
    )
    update_url = reverse('update-proposal-from-json', args=[proposal.pk])
    export_url = reverse('export-proposal-json', args=[proposal.pk])
    money_history = proposal.change_logs.filter(field_name='total_investment')

    retained = _json_payload(proposal, requirementsDiscovery=_document())
    retained['total_investment'] = '2480000.00'
    first = api_client.put(update_url, retained, format='json')
    assert first.status_code == 200
    assert first.data['total_investment'] == '2480000.00'
    assert not money_history.exists()

    initial_document = api_client.get(export_url).data['requirementsDiscovery']
    adjusted = _json_payload(
        proposal, requirementsDiscovery=_document(BOTH, revision=initial_document['revision']),
    )
    adjusted['total_investment'] = '2480000.37'
    second = api_client.put(update_url, adjusted, format='json')
    assert second.status_code == 200
    assert (second.data['id'], second.data['total_investment']) == (proposal.pk, '2480000.37')
    export_before_refusals = api_client.get(export_url).data
    saved_document = export_before_refusals['requirementsDiscovery']
    assert export_before_refusals['_meta']['total_investment'] == '2480000.37'
    assert _codes(saved_document) == ['REQ-001', 'REQ-002']
    assert saved_document['revision'] != initial_document['revision']
    assert list(money_history.values_list('old_value', 'new_value')) == [('2480000.00', '2480000.37')]

    history_ids = list(proposal.change_logs.values_list('id', flat=True))
    for document, status in (
        (_document(schema_version=3), 400),
        (_document(revision='0' * 64), 409),
    ):
        refused = _json_payload(proposal, requirementsDiscovery=document)
        refused['total_investment'] = '2480009.99'
        assert api_client.put(update_url, refused, format='json').status_code == status
        assert api_client.get(export_url).data == export_before_refusals
        assert list(proposal.change_logs.values_list('id', flat=True)) == history_ids

    proposal.refresh_from_db()
    witness.refresh_from_db()
    assert str(proposal.total_investment) == '2480000.37'
    assert witness.content_json == {'paragraphs': ['Alcance que debe conservarse.']}


def _seed_mcp_documents(api_client, token, proposal):
    commercial = ProposalSection.objects.create(
        proposal=proposal, section_type='executive_summary', title='Alcance comercial', content_json={'paragraphs': ['Consulta de trámites.']},
    )
    technical = ProposalSection.objects.create(
        proposal=proposal, section_type='technical_document', title='Detalle técnico',
        content_json={'summary': 'Registra cambios.'},
    )
    requirements = _call(api_client, token, 'create_proposal_requirements_discovery', {
        'proposal_id': proposal.pk, **_document(),
    })['document']
    return commercial, technical, requirements


@pytest.mark.parametrize('source', ['commercial', 'technical', 'requirements_discovery'])
@pytest.mark.parametrize('synchronize', [True, False], ids=['sincroniza', 'solo-revisa'])
def test_mcp_reviews_the_two_other_documents(api_client, commercial_token, proposal, source, synchronize):
    token = commercial_token
    commercial, technical, requirements = _seed_mcp_documents(api_client, token, proposal)
    arguments = {'proposal_id': proposal.pk}
    if source == 'commercial':
        title = 'Sólo trámites autorizados' if synchronize else 'Consulta de trámites.'
        result = _call(api_client, token, 'update_proposal_settings', {**arguments, 'title': title})
    elif source == 'technical':
        summary = 'Notifica el cierre automáticamente.' if synchronize else 'Registra los cambios.'
        result = _call(api_client, token, 'update_proposal_section', {
            'section_id': technical.pk, 'content_json': {'summary': summary},
        })
    else:
        markup = ROLE_MARKDOWN.replace('trámites propios', 'trámites de su sede' if synchronize else 'los trámites propios')
        result = _call(api_client, token, 'update_proposal_requirements_discovery', {
            **arguments, **_document(markup, revision=requirements['revision']),
        })
    review = result['document_review']
    assert review['proposal_id'] == proposal.pk
    assert review['semantic_review_required'] is True
    change, = review['changes']
    assert change['document'] == source
    assert change['revision'] != change['previous_revision']
    assert change['changed_components']
    assert {row['document'] for row in change['review']} == {
        'commercial', 'technical', 'requirements_discovery',
    } - {source}
    assert all(row['present'] and row['revision'] for row in change['review'])

    visible = _call(api_client, token, 'get_proposal_requirements_discovery', arguments)['document']
    if not synchronize:
        if source != 'requirements_discovery':
            assert visible == requirements
        if source != 'technical':
            technical.refresh_from_db()
            assert technical.content_json['summary'] == 'Registra cambios.'
        return

    if source == 'requirements_discovery':
        following = _call(api_client, token, 'update_proposal_section', {
            'section_id': commercial.pk, 'content_json': {'paragraphs': ['Sólo trámites de la sede del agente.']},
        })
        assert following['document_review']['changes'][0]['document'] == 'commercial'
    else:
        update = _document(BOTH, revision=visible['revision'])
        following = _call(api_client, token, 'update_proposal_requirements_discovery', {**arguments, **update})
        assert following['document_review']['changes'][0]['document'] == 'requirements_discovery'
        assert _codes(_call(api_client, token, 'get_proposal_requirements_discovery', arguments)['document']) == ['REQ-001', 'REQ-002']


def test_mcp_reviews_json_and_confirmed_section_delete(api_client, commercial_token, proposal):
    token = commercial_token
    commercial, _, requirements = _seed_mcp_documents(api_client, token, proposal)
    payload = _json_payload(proposal, requirementsDiscovery=_document(BOTH, revision=requirements['revision']))
    payload['proposal_id'] = proposal.pk
    payload['title'] = 'Nuevo alcance comercial'
    updated = _call(api_client, token, 'update_proposal_from_json', payload)
    assert {item['document'] for item in updated['document_review']['changes']} >= {'commercial', 'requirements_discovery'}

    preview = _call(api_client, token, 'delete_proposal_section', {'section_id': commercial.pk})
    assert preview['confirmation_required'] is True
    assert 'document_review' not in preview
    assert ProposalSection.objects.filter(pk=commercial.pk).exists()
    confirmation = _call(api_client, token, 'confirm_action', {'confirmation_id': preview['confirmation_id']})
    assert not ProposalSection.objects.filter(pk=commercial.pk).exists()
    assert confirmation['result']['document_review']['changes'][0]['document'] == 'commercial'


def test_mcp_rechecks_references_after_authorized_synchronization(api_client, commercial_token, proposal):
    token = commercial_token
    _, _, requirements = _seed_mcp_documents(api_client, token, proposal)
    functional = ProposalSection.objects.create(
        proposal=proposal, section_type='functional_requirements', title='Alcance', content_json={},
    )
    item_id = 'item-views-cierre'
    result = _call(api_client, token, 'update_proposal_requirements_discovery', {
        'proposal_id': proposal.pk,
        **_document(BOTH + '\nReferencia: ' + item_id, revision=requirements['revision']),
    })
    assert result['document_review']['unresolved_commercial_items']['requirements_discovery'] == [item_id]
    synced = _call(api_client, token, 'update_proposal_section', {
        'section_id': functional.pk,
        'content_json': {'groups': [{'id': 'views', 'items': [{'id': item_id, 'name': 'Cierre'}]}]},
    })
    assert synced['document_review']['unresolved_commercial_items']['requirements_discovery'] == []


def test_mcp_read_only_credential_does_not_gain_write_access(api_client, commercial_token, proposal):
    token = commercial_token
    _seed_mcp_documents(api_client, token, proposal)
    connector = McpConnector.objects.get(slug='commercial')
    restricted = connector.credentials.create(label='Read only', allowed_tools=['get_proposal_requirements_discovery'])
    scoped_token = restricted.generate_token()
    assert _call(api_client, scoped_token, 'get_proposal_requirements_discovery', {'proposal_id': proposal.pk})['document']
    result = _rpc(api_client, scoped_token, 'tools/call', {
        'name': 'update_proposal_requirements_discovery',
        'arguments': {'proposal_id': proposal.pk, **_document(WORKFLOW_MARKDOWN, revision='0' * 64)},
    })
    assert result['isError'] is True
    assert 'FORBIDDEN' in str(result)



@pytest.fixture
def guide_token(commercial_token):
    connector = McpConnector.objects.get(slug='commercial')
    return connector.credentials.create(label='Guía MCP vigente').generate_token()


def test_existing_commercial_credential_can_use_and_confirm_the_guide(api_client, commercial_token, proposal):
    token = commercial_token
    operations = _rpc(api_client, token, 'tools/list')['tools']
    names = {tool['name'] for tool in operations}
    assert {'launch_proposal_to_platform', 'get_requirements_discovery_guide',
            'validate_requirements_discovery', 'create_proposal_requirements_discovery'} <= names
    original = _call(api_client, token, 'get_requirements_discovery_guide', {})
    assert original['template']
    result = _call(api_client, token, 'validate_requirements_discovery', {
        'proposal_id': proposal.pk, 'markdown': original['template'],
    })
    assert result['valid']
    preview = _call(api_client, token, 'update_requirements_discovery_guide', {
        'if_match': original['etag'], 'change_note': 'Prueba de la credencial existente.',
        'prompt': 'Prompt actualizado en el catálogo comercial.',
    })
    confirmation = _call(api_client, token, 'confirm_action', {'confirmation_id': preview['confirmation_id']})
    assert confirmation['result']['version'] == 2
    content, = _rpc(api_client, token, 'resources/read', {'uri': 'docs://requirements-discovery/prompt'})['contents']
    assert content['text'] == 'Prompt actualizado en el catálogo comercial.'


def test_pre_split_commercial_catalog_keeps_its_existing_scope(api_client, commercial_token):
    connector = McpConnector.objects.get(slug='commercial')
    token = connector.credentials.create(label='Catálogo congelado', catalog='pre_split').generate_token()
    actions = _rpc(api_client, token, 'tools/list')['tools']
    assert actions and 'get_requirements_discovery_guide' not in {tool['name'] for tool in actions}
    assert _rpc(api_client, token, 'initialize')['capabilities'] == {'tools': {}}


def test_discovery_writes_publish_compatible_mcp_schemas():
    names = {
        'create_proposal_requirements_discovery', 'update_proposal_requirements_discovery',
        'update_requirements_discovery_guide',
    }
    tools = {tool['name']: tool for tool in TOOLS_BY_SLUG['commercial'] if tool['name'] in names}
    assert tools.keys() == names
    for tool in tools.values():
        assert schema_problems(tool) == []
    create = tools['create_proposal_requirements_discovery']['input_schema']
    assert create['then'] == {'not': {'required': ['markdown']}}
    assert create['else'] == {'required': ['markdown']}
    edit = tools['update_requirements_discovery_guide']['input_schema']
    assert edit['then']['then'] == {'required': ['template']}


def test_guide_prompt_schema_templates_and_resources_match_the_panel(api_client, staff, guide_token, proposal):
    token = guide_token
    url = reverse('proposal-requirements-discovery-guide')
    api_client.force_authenticate(staff)
    panel = api_client.get(url)
    assert panel.status_code == 200
    spanish = _call(api_client, token, 'get_requirements_discovery_guide', {'lang': 'es'})
    assert panel.data == spanish
    assert panel['ETag'] == f'"{spanish["etag"]}"'
    assert 'private' in panel['Cache-Control']
    assert _rpc(api_client, token, 'initialize')['capabilities']['resources'] == {}
    capabilities = _call(api_client, token, 'describe_capabilities', {
        'tools': ['get_requirements_discovery_guide', 'update_requirements_discovery_guide'],
    })
    actions = {tool['name']: tool for tool in capabilities['tools']}
    update = actions['update_requirements_discovery_guide']
    assert update['risk'] == 'sensitive' and update['requires_confirmation'] is True
    assert set(update['input_schema']['required']) == {'if_match', 'change_note'}
    resources = _rpc(api_client, token, 'resources/list')['resources']
    uris = {resource['uri'] for resource in resources}
    for lang, suffix in [('es', ''), ('en', '?lang=en')]:
        guide = _call(api_client, token, 'get_requirements_discovery_guide', {'lang': lang})
        assert guide['grammar_rules']['heading_id'].startswith('REQ-NNN')
        if lang == 'en':
            assert 'at least three digits' in guide['grammar_rules']['heading_id']
        for part in ('prompt', 'schema', 'template'):
            uri = f'docs://requirements-discovery/{part}{suffix}'
            assert uri in uris and uri in {row['uri'] for row in capabilities['resources']}
            content, = _rpc(api_client, token, 'resources/read', {'uri': uri})['contents']
            actual = json.loads(content['text']) if part == 'schema' else content['text']
            assert actual == guide[part]
            assert content['_meta']['etag'] == guide['etag'] == spanish['etag']
        report = _call(api_client, token, 'validate_requirements_discovery', {
            'proposal_id': proposal.pk, 'markdown': guide['template'],
        })
        assert report['valid_count'] == 2 and report['invalid_count'] == 0
    assert not RequirementsDiscoveryGuideVersion.objects.exists()
    assert not ProposalChangeLog.objects.filter(proposal=proposal).exists()


@pytest.mark.parametrize(('document', 'uri'), [
    ('commercial', 'docs://commercial-proposal'), ('technical', 'docs://technical-detail'),
])
def test_reads_existing_editor_defaults(api_client, guide_token, document, uri):
    token = guide_token
    payload = _call(api_client, token, 'get_proposal_editor_guide', {'document': document, 'lang': 'en'})
    original = _call(api_client, token, 'get_proposal_template', {'lang': 'en'})['template']
    assert ('technicalDocument' in payload['template']) is (document == 'technical')
    assert all(original[key] == value for key, value in payload['template'].items())
    for part in ('prompt', 'template'):
        content, = _rpc(api_client, token, 'resources/read', {'uri': f'{uri}/{part}?lang=en'})['contents']
        assert content['text'] == (
            payload['prompt'] if part == 'prompt' else json.dumps(payload['template'], ensure_ascii=False, indent=2)
        )


def _rejected(client, token, tool, arguments):
    response = _rpc(client, token, 'tools/call', {'name': tool, 'arguments': arguments})
    assert response['isError'] is True, response
    return response['structuredContent']['error']


def test_guide_edit_checks_etag_at_preview_confirmation_and_restoration(api_client, staff, guide_token, proposal):
    token = guide_token
    get_guide = 'get_requirements_discovery_guide'
    update = 'update_requirements_discovery_guide'
    restore = 'restore_requirements_discovery_guide_version'
    confirm = 'confirm_action'
    original = _call(api_client, token, get_guide, {})
    modified = ROLE_MARKDOWN.replace('**Resultado esperado**', '**Resultado observable**')
    validate = {'proposal_id': proposal.pk, 'markdown': modified}
    assert not _call(api_client, token, 'validate_requirements_discovery', validate)['valid']
    schema = original['schema']
    schema['x-markdown-grammar']['labels']['expected_result'].append('Resultado observable')
    change = {
        'schema': schema, 'prompt': 'Guía sintética actualizada.', 'if_match': original['etag'],
        'change_note': 'Se admite una etiqueta equivalente de resultado.',
    }
    assert _rejected(api_client, token, update, {**change, 'if_match': 'obsoleto'})['code'] == 'STALE_VERSION'
    preview = _call(api_client, token, update, change)
    second = _call(api_client, token, update, {**change, 'prompt': 'Otra edición.'})
    assert preview['confirmation_required'] and set(preview['impact']['changed']) == {'schema', 'prompt'}
    assert not RequirementsDiscoveryGuideVersion.objects.exists()
    args = {'confirmation_id': preview['confirmation_id']}
    applied = _call(api_client, token, confirm, args)['result']
    assert applied['version'] == 2 and applied['etag'] != original['etag']
    assert _call(api_client, token, confirm, args)['replayed']
    assert _rejected(api_client, token, confirm, {'confirmation_id': second['confirmation_id']})['code'] == 'STALE_VERSION'
    assert _call(api_client, token, 'validate_requirements_discovery', validate)['valid']
    current = _call(api_client, token, get_guide, {})
    assert current['prompt'] == change['prompt']
    saved = _call(api_client, token, 'create_proposal_requirements_discovery', {
        'proposal_id': proposal.pk, **_document(modified),
    })['document']
    restore_args = {'version_id': 1, 'if_match': original['etag'], 'change_note': 'Se restaura la primera guía.'}
    assert _rejected(api_client, token, restore, restore_args)['code'] == 'STALE_VERSION'
    preview = _call(api_client, token, restore, {**restore_args, 'if_match': applied['etag']})
    rolled_back = _call(api_client, token, confirm, {'confirmation_id': preview['confirmation_id']})['result']
    assert rolled_back['version'] == 3 and rolled_back['restored_from_version_id'] == 1
    assert _call(api_client, token, get_guide, {})['prompt'] == original['prompt']
    assert _call(api_client, token, 'get_proposal_requirements_discovery', {'proposal_id': proposal.pk})['document'] == saved
    assert not _call(api_client, token, 'validate_requirements_discovery', validate)['valid']
    rows = _call(api_client, token, 'list_requirements_discovery_guide_versions', {'include_content': True})['versions']
    assert [row['version'] for row in rows] == [3, 2, 1]
    assert rows[1]['content']['prompt']['es'] == change['prompt']
    assert rows[0]['content'] == rows[2]['content']


def test_guide_permissions_follow_the_credential_and_admin_actor(api_client, guide_token, django_user_model, monkeypatch):
    connector = McpConnector.objects.get(slug='commercial')
    scope = connector.credentials.create(label='Sólo lectura de la guía', allowed_tools=[
        'get_requirements_discovery_guide', 'describe_capabilities',
    ])
    token = scope.generate_token()
    guide = _call(api_client, token, 'get_requirements_discovery_guide', {})
    resources = _rpc(api_client, token, 'resources/list')['resources']
    assert len(resources) == 6 and all('requirements-discovery' in row['uri'] for row in resources)
    response = api_client.post(f'/api/mcp/commercial/{token}/', {
        'jsonrpc': '2.0', 'id': 1, 'method': 'resources/read',
        'params': {'uri': 'docs://commercial-proposal/prompt'},
    }, format='json')
    assert response.data['error']['code'] == -32002
    args = {'if_match': guide['etag'], 'change_note': 'Edición.', 'prompt': 'Texto.'}
    assert _rejected(api_client, token, 'update_requirements_discovery_guide', args)['code'] == 'FORBIDDEN'
    member = django_user_model.objects.create_user(username='guide-member', is_staff=False)
    monkeypatch.setattr('content.mcp.proposal_requirements_guide_tools.mcp_actor', lambda: member)
    assert _rejected(api_client, guide_token, 'update_requirements_discovery_guide', args)['code'] == 'FORBIDDEN'
    assert not RequirementsDiscoveryGuideVersion.objects.exists()


def test_dry_run_accepts_the_documented_field_value_tables(api_client, guide_token, proposal):
    table = (
        '### REQ-011: Registrar una fase\n\n'
        '| Campo | Valor |\n| --- | --- |\n'
        '| Descripción | Registra la fase del trámite. |\n'
        '| Evento desencadenante | El trámite cambia de fase. |\n'
        '| Workflow | 1. Actualizar el historial.<br>2. Mostrar la fase. |\n'
        '| Resultado esperado | El historial muestra la fase actual. |\n'
    )
    report = _call(api_client, guide_token, 'validate_requirements_discovery', {
        'proposal_id': proposal.pk, 'markdown': table,
    })
    assert report['valid'] and report['valid_count'] == 1


def test_dry_run_create_and_update_share_diagnostics_for_actual_headings(api_client, guide_token, proposal):
    token = guide_token
    target = {'proposal_id': proposal.pk}
    tool = 'validate_requirements_discovery'
    guide = _call(api_client, token, 'get_requirements_discovery_guide', {})
    markdown = guide['template'].replace(
        'El equipo consulta solicitudes abiertas.', 'Consulta REQ-002 del levantamiento de la Fase 1.',
    )
    malformed = markdown + '\n### REQ-002 — Duplicado\n'
    report = _call(api_client, token, tool, {**target, 'markdown': malformed})
    issue, = report['diagnostics']
    assert report['valid_count'] == 2 and report['invalid_count'] == 1
    assert issue == {
        'requirement_id': 'REQ-002', 'line': len(malformed.splitlines()),
        'found': '### REQ-002 — Duplicado', 'rule': 'duplicate_id', 'message': 'El identificador está repetido.',
        'example': '### REQ-003 — Consultar solicitudes',
    }
    error = _rejected(api_client, token, 'create_proposal_requirements_discovery', {**target, **_document(malformed)})
    assert error['details']['diagnostics'] == report['diagnostics']
    assert not proposal.requirement_cases.exists()
    created = _call(api_client, token, 'create_proposal_requirements_discovery', {**target, **_document(markdown)})
    assert _codes(created['document']) == ['REQ-001', 'REQ-002']
    assert [change['document'] for change in created['document_review']['changes']] == ['requirements_discovery']
    error = _rejected(api_client, token, 'update_proposal_requirements_discovery', {
        **target, **_document(malformed, revision=created['document']['revision']),
    })
    assert error['details']['diagnostics'] == report['diagnostics']
    assert _call(api_client, token, 'get_proposal_requirements_discovery', target)['document'] == created['document']


@pytest.mark.parametrize(('proposal_id', 'status', 'reason'), [
    (121, 'sent', 'negotiation_required_for_panel'),
    (120, 'viewed', 'negotiation_required_for_panel'),
    (117, 'expired', 'previous_negotiation'),
])
def test_first_attempt_with_published_template_for_real_status_rules(api_client, guide_token, proposal_id, status, reason):
    token = guide_token
    proposal = BusinessProposal.objects.create(pk=proposal_id, title='Prueba de guía', client_name='Cuenta ficticia', status=status)
    if status == 'expired':
        ProposalChangeLog.objects.create(
            proposal=proposal, change_type='status_change', field_name='status',
            old_value='negotiating', new_value=status,
        )
    guide = _call(api_client, token, 'get_requirements_discovery_guide', {})
    created = _call(api_client, token, 'create_proposal_requirements_discovery', {
        'proposal_id': proposal_id, 'schema_version': guide['schema_version'], 'markdown': guide['template'],
    })
    assert created['available_in_panel'] is (status == 'expired')
    assert created['panel_availability_reason'] == reason
    assert created['document_review']['semantic_review_required'] is True


def _upload_markdown(client, token, markdown):
    payload = markdown.encode('utf-8')
    asset = _call(client, token, 'begin_upload', {
        'filename': 'fase.md', 'content_type': 'text/markdown', 'size': len(payload),
        'sha256': sha256(payload).hexdigest(),
    })['asset_id']
    step = 32768
    for index, start in enumerate(range(0, len(payload), step)):
        chunk = payload[start:start + step]
        _call(client, token, 'upload_asset_chunk', {
            'asset_id': asset, 'index': index, 'base64': base64.b64encode(chunk).decode(),
            'chunk_sha256': sha256(chunk).hexdigest(),
        })
    _call(client, token, 'complete_upload', {'asset_id': asset})
    return asset


def test_create_and_update_consume_owned_markdown_assets(api_client, guide_token, proposal, settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    token = guide_token
    target = {'proposal_id': proposal.pk, 'schema_version': 1}
    initial = _call(api_client, token, 'get_requirements_discovery_guide', {})['template']
    # The second one is longer and leaves out the last case, so it has to be confirmed.
    docs = [text + '\n' + 'a' * (n * 1024 - len(text.encode('utf-8')) - 1) for n, text in ((40, initial), (80, initial.split('### REQ-002')[0]))]
    fillers = [text.rpartition('\n')[2] for text in docs]
    first, second = [_upload_markdown(api_client, token, markdown) for markdown in docs]
    assert _rejected(api_client, token, 'create_proposal_requirements_discovery', {
        **target, 'markdown': initial, 'markdown_asset_id': first,
    })['code'] == 'VALIDATION_ERROR'
    connector = McpConnector.objects.get(slug='commercial')
    foreign = connector.credentials.create(label='Otra credencial', allowed_tools=['create_proposal_requirements_discovery'])
    assert _rejected(api_client, foreign.generate_token(), 'create_proposal_requirements_discovery', {
        **target, 'markdown_asset_id': first,
    })['code'] == 'NOT_FOUND'
    created = _call(api_client, token, 'create_proposal_requirements_discovery', {**target, 'markdown_asset_id': first})
    assert fillers[0] in created['document']['markdown']
    _rejected(api_client, token, 'update_proposal_requirements_discovery', {
        **target, 'markdown_asset_id': second, 'revision': '0' * 64,
    })
    assert McpUpload.objects.get(pk=second).status == McpUpload.STATUS_COMPLETE
    replacement = {**target, 'markdown_asset_id': second, 'revision': created['document']['revision']}
    asked = _rejected(api_client, token, 'update_proposal_requirements_discovery', replacement)
    assert [row['req_id'] for row in asked['details']['preview']['withdrawn']] == ['REQ-002']
    assert McpUpload.objects.get(pk=second).status == McpUpload.STATUS_COMPLETE
    updated = _call(api_client, token, 'update_proposal_requirements_discovery', {
        **replacement, 'confirm': True, 'preview_hash': asked['details']['preview_hash'],
    })
    assert fillers[1] in updated['document']['markdown']
    assert updated['document_review']['changes'][0]['document'] == 'requirements_discovery'
    assert set(McpUpload.objects.filter(pk__in=[first, second]).values_list('status', flat=True)) == {McpUpload.STATUS_CONSUMED}


# Una asignación de metadatos no exige revisar los documentos comerciales.
def test_mcp_reports_metadata_only(api_client, commercial_token, proposal, staff):
    from accounts.tests.requirement_category_helpers import setup, labels, markdown, with_discovery
    with_discovery(proposal, markdown(1))
    plain = {'proposal_id': proposal.pk, 'include_categories': False}
    before = _call(api_client, commercial_token, 'get_proposal_requirements_discovery', plain)['document']
    catalog = setup(staff, {'proposal': proposal})
    result = _call(api_client, commercial_token, 'set_requirement_discovery_categories', {
        'proposal_id': proposal.pk, 'if_match': catalog['categories_etag'], 'request_id': 'first-assignment',
        'assignments': [{'req_id': 'REQ-001', 'mode': 'add', 'categories': labels(('roles', 'docente'))}],
    })
    assert not result['document_review']['semantic_review_required']
    assert result['document_review']['changes'][0]['type'] == 'metadata'
    assert _call(api_client, commercial_token, 'get_proposal_requirements_discovery', plain)['document'] == before


# La misma publicación debe alimentar las dos guías con un ETag común.
def test_bilingual_guide_accepts_optional_category_pairs(api_client, commercial_token):
    from pathlib import Path
    token = commercial_token
    previous = {}
    for lang in ('es', 'en'):
        current = _call(api_client, token, 'get_requirements_discovery_guide', {'lang': lang})
        previous[lang] = current['prompt'] + '\\nVersión de referencia de la prueba.'
    fixture = _call(api_client, token, 'update_requirements_discovery_guide', {
        'if_match': current['etag'], 'change_note': 'Fixture de guía v2', 'prompt': previous,
    })
    _call(api_client, token, 'confirm_action', {'confirmation_id': fixture['confirmation_id']})
    v2 = _call(api_client, token, 'get_requirements_discovery_guide', {})
    assert v2['version'] == 2 and v2['schema_version'] == 1

    content = json.loads((Path(__file__).resolve().parents[4] / 'contracts/requirements-discovery-categories.json').read_text())
    preview = _call(api_client, token, 'update_requirements_discovery_guide', {
        'if_match': v2['etag'], 'change_note': 'Clasificación ES y EN', **content,
    })
    assert _call(api_client, token, 'get_requirements_discovery_guide', {})['etag'] == v2['etag']
    _call(api_client, token, 'confirm_action', {'confirmation_id': preview['confirmation_id']})

    uris = {r['uri'] for r in _rpc(api_client, token, 'resources/list')['resources']}
    es = _call(api_client, token, 'get_requirements_discovery_guide', {'lang': 'es'})
    assert es['etag'] != v2['etag']
    for lang, suffix, label in [('es', '', 'Categorías'), ('en', '?lang=en', 'Categories')]:
        revision = _call(api_client, token, 'get_requirements_discovery_guide', {'lang': lang})
        assert revision['version'] == 3 and revision['schema_version'] == 2 and revision['etag'] == es['etag']
        assert 'get_proposal_requirement_catalog' in revision['prompt']
        assert 'get_delivery_requirement_catalog' in revision['prompt']
        assert f'{label}:' in revision['template']
        assert label in revision['grammar']['labels']['categories']
        schema = revision['schema']['properties']
        assert schema['schema_version']['enum'] == [1, 2]
        item = schema['requirements']['items']
        assert 'categories' in item['properties'] and 'categories' not in item['required']
        for part in ('prompt', 'schema', 'template'):
            uri = f'docs://requirements-discovery/{part}{suffix}'
            assert uri in uris
            resource, = _rpc(api_client, token, 'resources/read', {'uri': uri})['contents']
            actual = json.loads(resource['text']) if part == 'schema' else resource['text']
            assert actual == revision[part] and resource['_meta']['etag'] == revision['etag']


@pytest.mark.parametrize(('total', 'suffix_heading'), [
    (39, '## FUENTES'),
    (25, '## FUENTES'),
    (37, '## VERIFICACIÓN DE LA FASE'),
    (35, '## VERIFICACIÓN DE LA FASE'),
    (12, '## MÓDULO 8 · RESUMEN'),
])
def test_compound_fields_and_req_boundary(api_client, commercial_token, proposal, total, suffix_heading):
    from accounts.tests.requirement_category_helpers import markdown, with_discovery

    source = markdown(total).replace(
        '**Qué puede hacer:** Ver avances',
        '**Módulo:** Cursos y oferta · **Prioridad:** Alta · **Alcance:** Trámites; Cursos · **Verificación:** Lista visible\r\n'
        '**Qué puede hacer:** Ver avances',
    ) + f'{suffix_heading}\r\nResumen independiente.\r\n'
    with_discovery(proposal, source)
    report = _call(api_client, commercial_token, 'validate_requirements_discovery', {
        'proposal_id': proposal.pk, 'markdown': source,
    })
    assert report['valid']
    assert report['valid_count'] == total
    result = _call(api_client, commercial_token, 'get_proposal_requirements_discovery', {
        'proposal_id': proposal.pk, 'include_categories': False,
    })
    assert result['document']['markdown'].rstrip().endswith(f'{suffix_heading}\n\nResumen independiente.')
    rows = result['requirements']
    assert len(rows) == total
    assert rows[-1]['expected_result'] == f'Aparece el avance {total}.'
    assert all(row['module_labels'] == ['Cursos y oferta'] and row['priority'] == 'Alta'
               and row['scope_refs'] == ['Trámites', 'Cursos'] and row['verification'] == 'Lista visible'
               for row in rows)
