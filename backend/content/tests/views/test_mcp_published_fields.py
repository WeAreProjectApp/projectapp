"""A Panel adapter publishes the fields that its view reads: one more is dropped in silence, one less is refused."""
from unittest.mock import patch

import pytest

from content.mcp.connectors import TOOLS_BY_SLUG
from content.mcp.schemas.additional_modules_bridge import ADDITIONAL_MODULES_BRIDGE_SCHEMAS
from content.mcp.schemas.communications_bridge import COMMUNICATIONS_BRIDGE_SCHEMAS
from content.models import (
    AdditionalModule, AdditionalModuleCategory, AdditionalModuleShareLink, EmailCopyRecipient, McpConnector,
)
from content.tests.mcp_view_inventory import inventory_tool

TOOLS = {tool['name']: tool for tools in TOOLS_BY_SLUG.values() for tool in tools}
PUBLISHED = sorted({*ADDITIONAL_MODULES_BRIDGE_SCHEMAS, *COMMUNICATIONS_BRIDGE_SCHEMAS, 'get_operations_dashboard'})
MESSAGE = 'Campo desconocido o de solo lectura.'
_RECIPIENTS = {'recipient_emails', 'cc_emails', 'recipient_email'}
# The view hands all its data to another function, and that one reads these.
READ_ELSEWHERE = {
    'list_email_history': {'has_attachments', 'attachment_type'},
    'resend_email': _RECIPIENTS,
    'send_email': _RECIPIENTS,
    'update_additional_module_category': {'slug', 'name_es', 'name_en'},
}
NOT_OFFERED = {
    'create_additional_module_category': {'is_active'},  # The view always creates it active.
    'download_email_attachment': {'inline'},  # It only tells a browser how to open the file.
}


@pytest.fixture
def call_connector(api_client, db):
    def call(slug, name, arguments):
        connector, _ = McpConnector.objects.get_or_create(slug=slug, defaults={'name': slug})
        connector.is_active = True
        connector.save(update_fields=['is_active'])
        response = api_client.post(f'/api/mcp/{slug}/{connector.generate_token()}/', {
            'jsonrpc': '2.0', 'id': 1, 'method': 'tools/call', 'params': {'name': name, 'arguments': arguments},
        }, format='json')
        return response.data['result']
    return call


@pytest.mark.parametrize('name', PUBLISHED)
def test_a_tool_publishes_exactly_what_its_view_reads(name):
    """Fails if a field is published and nobody reads it, or if the view reads one that the assistant cannot send."""
    tool = TOOLS[name]
    operation = tool['_panel_operation']
    view = inventory_tool('panel', tool, definitions={})
    read = {*view['query_reads'], *view['data_reads'], *READ_ELSEWHERE.get(name, ())}
    files = operation['asset_fields']
    published = set(tool['input_schema']['properties']) - {'if_match', *operation['path_params'], *files}

    assert view['view'] is not None
    assert published == read - NOT_OFFERED.get(name, set()) - {file['field'] for file in files.values()}


@pytest.mark.parametrize('name', [name for name in PUBLISHED if name.startswith(('create_', 'render_'))])
def test_a_tool_asks_for_what_its_view_cannot_do_without(name):
    """Fails if the assistant learns that a field was missing only from the refusal."""
    tool = TOOLS[name]
    [serializer] = inventory_tool('panel', tool, definitions={})['serializers']

    assert set(tool['input_schema']['required']) == {
        field for field, detail in serializer['fields'].items() if detail['required']
    }


def test_an_email_does_not_leave_without_the_document_it_was_for(call_connector):
    """Fails if the client gets the email without its document, because the assistant called that field another way."""
    with patch('content.services.email_delivery_service.EmailMessage.send') as sent:
        result = call_connector('communications', 'send_email', {
            'recipient_emails': ['ana@example.com'], 'subject': 'Acta', 'sections': ['Adjuntamos el acta.'],
            'attachment_document_ids': [7],
        })

    assert result['structuredContent']['error']['message'] == f'attachment_document_ids: {MESSAGE}'
    sent.assert_not_called()


@pytest.mark.parametrize('envelope', [False, True], ids=['flat', 'data'])
def test_a_copy_recipient_is_not_left_as_it_was_while_the_answer_says_it_changed(call_connector, envelope):
    """Fails if somebody keeps receiving copies after the assistant said that they were turned off."""
    recipient = EmailCopyRecipient.objects.create(email='copias@example.com')

    def update(fields):
        return call_connector('communications', 'update_email_copy_recipient', {
            'recipient_id': recipient.pk, **({'data': fields} if envelope else fields),
        })

    refused, done = update({'active': False}), update({'is_active': False})

    recipient.refresh_from_db()
    assert refused['structuredContent']['error']['details']['active'] == [MESSAGE]
    assert done['isError'] is False
    assert recipient.is_active is False


@pytest.fixture
def catalog(monkeypatch):
    monkeypatch.setattr('content.views.additional_modules.schedule_rebuild_after_publish', lambda **_: None)
    category = AdditionalModuleCategory.objects.create(slug='empty-category', name_es='Sin módulos', name_en='Empty', order=900)
    share = AdditionalModuleShareLink.objects.create(recipient_label='Ana')
    module = AdditionalModule.objects.create(
        category=AdditionalModuleCategory.objects.create(slug='used-category', name_es='Con módulos', name_en='Used', order=901),
        slug='sample-module', name_es='Módulo', name_en='Module',
    )
    return {'category_id': category.pk, 'module_id': module.pk, 'share_uuid': str(share.uuid)}


@pytest.mark.parametrize('name, target', [
    ('set_additional_module_category_status', 'category_id'),
    ('set_additional_module_status', 'module_id'),
    ('set_additional_module_share_status', 'share_uuid'),
])
def test_the_published_actions_are_the_ones_that_work(call_connector, catalog, name, target):
    """Fails if the assistant has to guess the word that takes something out of the catalog."""
    actions = TOOLS[name]['input_schema']['properties']['action']['enum']

    states = [
        call_connector('additional-modules', name, {target: catalog[target], 'action': action})
        ['structuredContent']['is_active'] for action in actions
    ]

    assert states == [False, True]
