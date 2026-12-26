"""A tool of the assistant that crashes halfway leaves the data as it was, as an unhandled error does on the web."""
from unittest.mock import patch

import pytest

from accounts.services import proposal_client_service
from content.models import McpConnector, McpRequestLog
from content.services import diagnostic_service

pytestmark = pytest.mark.django_db


def test_a_tool_that_crashes_after_saving_leaves_the_data_as_it_was(api_client):
    # Bug caught: the assistant reads that the tool failed, but half of the change is already stored.
    client = proposal_client_service.get_or_create_client_for_proposal(name='Cliente Uno', email='uno@cliente.com')
    section = diagnostic_service.create_diagnostic(client=client, title='Diagnóstico').sections.first()
    stored_title = section.title
    connector, _ = McpConnector.objects.get_or_create(slug='diagnostics', defaults={'name': 'Gestor de Diagnósticos'})
    connector.is_active = True
    connector.save(update_fields=['is_active'])

    # The tool saves the section and then writes the activity log.
    with patch.object(diagnostic_service, 'log_change', side_effect=RuntimeError('activity log down')):
        response = api_client.post(f'/api/mcp/diagnostics/{connector.generate_token()}/', {
            'jsonrpc': '2.0', 'id': 1, 'method': 'tools/call',
            'params': {'name': 'update_diagnostic_section', 'arguments': {
                'diagnostic_id': section.diagnostic_id, 'section_id': section.pk, 'title': 'Título a medias',
            }},
        }, format='json')

    section.refresh_from_db()
    assert response.data['result']['structuredContent']['error']['code'] == 'INTERNAL_ERROR'
    assert section.title == stored_title
    assert McpRequestLog.objects.filter(connector=connector, ok=False).count() == 1
