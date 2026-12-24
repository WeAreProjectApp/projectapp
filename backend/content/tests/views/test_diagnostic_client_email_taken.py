"""Updating the client from a diagnostic with an email that another user has: nothing is saved, and it says why."""
import pytest

from accounts.services import proposal_client_service
from content.models import McpConnector
from content.services import diagnostic_service
from content.tests.mcp_confirmation_helpers import call_confirmed

pytestmark = pytest.mark.django_db

TAKEN_EMAIL = 'dos@cliente.com'
CHANGES = {'title': 'Título nuevo', 'client_email': TAKEN_EMAIL, 'propagate_client_updates': True}


def _client(name, email):
    return proposal_client_service.get_or_create_client_for_proposal(name=name, email=email)


@pytest.fixture
def diagnostic_to_edit(db):
    _client('Cliente Dos', TAKEN_EMAIL)
    return diagnostic_service.create_diagnostic(
        client=_client('Cliente Uno', 'uno@cliente.com'), language='es', title='Título de antes', created_by=None,
    )


def test_the_panel_names_the_taken_email_and_saves_nothing(admin_client, diagnostic_to_edit):
    response = admin_client.patch(f'/api/diagnostics/{diagnostic_to_edit.id}/update/', data=CHANGES, format='json')

    assert response.status_code == 400
    assert response.json()['code'] == 'client_email_taken'
    assert TAKEN_EMAIL in response.json()['error']
    assert response.json()['hint'].startswith('No se guardó ningún cambio.')
    diagnostic_to_edit.refresh_from_db()
    assert diagnostic_to_edit.title == 'Título de antes'
    assert diagnostic_to_edit.client_email == 'uno@cliente.com'


def test_the_panel_keeps_the_taken_email_in_the_diagnostic_alone(admin_client, diagnostic_to_edit):
    response = admin_client.patch(
        f'/api/diagnostics/{diagnostic_to_edit.id}/update/',
        data={**CHANGES, 'propagate_client_updates': False}, format='json',
    )

    assert response.status_code == 200
    diagnostic_to_edit.refresh_from_db()
    assert diagnostic_to_edit.client_email == TAKEN_EMAIL
    assert diagnostic_to_edit.client.user.email == 'uno@cliente.com'


def _rpc(method, params):
    return {'jsonrpc': '2.0', 'id': 1, 'method': method, 'params': params}


def test_the_assistant_names_the_taken_email_and_saves_nothing(api_client, diagnostic_to_edit):
    connector, _ = McpConnector.objects.get_or_create(slug='diagnostics', defaults={'name': 'Gestor de Diagnósticos'})
    connector.is_active = True
    connector.save(update_fields=['is_active'])

    # Refused at once, or after the confirmation if the tool asks for one.
    response = call_confirmed(
        api_client, f'/api/mcp/diagnostics/{connector.generate_token()}/', _rpc,
        'update_diagnostic', {'diagnostic_id': diagnostic_to_edit.id, **CHANGES},
    )

    error = response.data['result']['structuredContent']['error']
    assert error['code'] == 'VALIDATION_ERROR'
    assert TAKEN_EMAIL in error['message']
    assert 'No se guardó ningún cambio.' in error['message']
    diagnostic_to_edit.refresh_from_db()
    assert diagnostic_to_edit.title == 'Título de antes'
    assert diagnostic_to_edit.client_email == 'uno@cliente.com'
