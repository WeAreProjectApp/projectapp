"""Functional requirements through the staff API and the MCP connector."""

import pytest
from django.urls import reverse

from content.models import BusinessProposal, McpConnector, ProposalChangeLog, ProposalSection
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
    return response.data['result']


def _call(api_client, token, name, arguments):
    result = _rpc(api_client, token, 'tools/call', {'name': name, 'arguments': arguments})
    assert not result['isError'], result
    return result['structuredContent']


def test_recovers_exact_markdown_without_changing_approval_hash(api_client, staff, proposal):
    api_client.force_authenticate(staff)
    assert api_client.get(_endpoint(proposal)).data['document'] is None
    before = source_hash(load_proposal(proposal.pk))
    created = api_client.post(_endpoint(proposal), _document(ROLE_MARKDOWN + '\r\n' + WORKFLOW_MARKDOWN), format='json')
    assert created.status_code == 201, created.data
    original = ROLE_MARKDOWN + '\r\n' + WORKFLOW_MARKDOWN
    assert api_client.get(_endpoint(proposal)).data['document']['markdown'] == original
    exported = api_client.get(reverse('export-proposal-json', args=[proposal.pk])).data
    assert exported['requirementsDiscovery'] == created.data['document']
    assert source_hash(load_proposal(proposal.pk)) == before
    assert proposal.change_logs.get(field_name='requirements_discovery').new_value == exported['requirementsDiscovery']['revision']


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
    ({'schema_version': 2, 'markdown': ROLE_MARKDOWN}, 'schema_version'),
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
    assert read['document']['markdown'] == ROLE_MARKDOWN


def test_json_round_trip_is_atomic_on_a_stale_discovery_revision(api_client, staff, proposal):
    api_client.force_authenticate(staff)
    url = reverse('update-proposal-from-json', args=[proposal.pk])
    first = api_client.put(url, _json_payload(proposal, requirementsDiscovery=_document()), format='json')
    assert first.status_code == 200, first.data
    before = api_client.get(_endpoint(proposal)).data['document']
    assert api_client.put(url, _json_payload(proposal), format='json').status_code == 200
    assert api_client.get(_endpoint(proposal)).data['document'] == before

    stale = _json_payload(proposal, requirementsDiscovery=_document(WORKFLOW_MARKDOWN, revision='0' * 64))
    stale['title'] = 'Título de una escritura obsoleta'
    refused = api_client.put(url, stale, format='json')
    assert refused.status_code == 409, refused.data
    proposal.refresh_from_db()
    assert proposal.title != stale['title']
    assert api_client.get(_endpoint(proposal)).data['document'] == before

    accepted = _json_payload(proposal, requirementsDiscovery=_document(WORKFLOW_MARKDOWN, revision=before['revision']))
    assert api_client.put(url, accepted, format='json').status_code == 200
    after = api_client.get(_endpoint(proposal)).data['document']
    assert after['revision'] != before['revision']
    assert after['markdown'] == WORKFLOW_MARKDOWN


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
        proposal, requirementsDiscovery=_document(WORKFLOW_MARKDOWN, revision=initial_document['revision']),
    )
    adjusted['total_investment'] = '2480000.37'
    second = api_client.put(update_url, adjusted, format='json')
    assert second.status_code == 200
    assert (second.data['id'], second.data['total_investment']) == (proposal.pk, '2480000.37')
    export_before_refusals = api_client.get(export_url).data
    saved_document = export_before_refusals['requirementsDiscovery']
    assert export_before_refusals['_meta']['total_investment'] == '2480000.37'
    assert saved_document['markdown'] == WORKFLOW_MARKDOWN
    assert saved_document['revision'] != initial_document['revision']
    assert list(money_history.values_list('old_value', 'new_value')) == [('2480000.00', '2480000.37')]

    history_ids = list(proposal.change_logs.values_list('id', flat=True))
    for document, status in (
        (_document(schema_version=2), 400),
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
        update = _document(WORKFLOW_MARKDOWN, revision=visible['revision'])
        following = _call(api_client, token, 'update_proposal_requirements_discovery', {**arguments, **update})
        assert following['document_review']['changes'][0]['document'] == 'requirements_discovery'
        assert _call(api_client, token, 'get_proposal_requirements_discovery', arguments)['document']['markdown'] == WORKFLOW_MARKDOWN


def test_mcp_reviews_json_and_confirmed_section_delete(api_client, commercial_token, proposal):
    token = commercial_token
    commercial, _, requirements = _seed_mcp_documents(api_client, token, proposal)
    payload = _json_payload(proposal, requirementsDiscovery=_document(WORKFLOW_MARKDOWN, revision=requirements['revision']))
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
        **_document(WORKFLOW_MARKDOWN + '\nReferencia: ' + item_id, revision=requirements['revision']),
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
