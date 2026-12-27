"""A Panel adapter publishes the fields that its view reads: one more is dropped in silence, one less is refused."""
import csv
from copy import deepcopy
from datetime import date
from io import StringIO
from unittest.mock import patch

import pytest

from content.mcp.connectors import TOOLS_BY_SLUG
from content.mcp.schemas.accounting_billing_bridge import ACCOUNTING_BILLING_BRIDGE_SCHEMAS
from content.mcp.schemas.accounting_cards_bridge import ACCOUNTING_CARDS_BRIDGE_SCHEMAS
from content.mcp.schemas.accounting_ledger_bridge import ACCOUNTING_LEDGER_BRIDGE_SCHEMAS
from content.mcp.schemas.additional_modules_bridge import ADDITIONAL_MODULES_BRIDGE_SCHEMAS
from content.mcp.schemas.clients_bridge import CLIENTS_BRIDGE_SCHEMAS
from content.mcp.schemas.communications_bridge import COMMUNICATIONS_BRIDGE_SCHEMAS
from content.mcp.schemas.content_bridge import CONTENT_BRIDGE_SCHEMAS
from content.mcp.schemas.diagnostics_bridge import DIAGNOSTICS_BRIDGE_SCHEMAS
from content.mcp.schemas.hour_packages_bridge import HOUR_PACKAGES_BRIDGE_SCHEMAS
from content.mcp.schemas.partnership_bridge import PARTNERSHIP_BRIDGE_SCHEMAS
from content.mcp.schemas.proposals_bridge import PROPOSALS_BRIDGE_SCHEMAS
from content.models import (
    AdditionalModule, AdditionalModuleCategory, AdditionalModuleShareLink, BusinessProposal, CreditCard,
    CreditCardStatement, DiagnosticDefaultConfig, EmailCopyRecipient, EmailLog, FinancingAgreement, HostingRecord,
    HourPackageSettings, Linktree, McpActionIntent, McpConnector, McpUpload, ProposalDefaultConfig, ProposalSection, QRCard,
    RecurringPayment, WebAppDiagnostic,
)
from content.serializers.accounting import CreditCardCreateUpdateSerializer
from content.serializers.accounting_statement import CreditCardTransactionWriteSerializer
from content.serializers.diagnostic import ConfidentialityParamsSerializer, DiagnosticDefaultConfigSerializer
from content.serializers.financing import FinancingAgreementWriteSerializer
from content.serializers.linktree import LinktreeButtonWriteSerializer
from content.serializers.proposal import ProposalDefaultConfigSerializer
from content.services.accounting_export_service import EXPORT_SECTIONS
from content.services.accounting_history_service import (
    CHANGES_FILTER_KEYS, SENDS_FILTER_KEYS, change_log_queryset, email_log_queryset,
)
from content.services.proposal_email_service import DEFAULT_METHOD_PHASES
from content.services.proposal_service import DEFAULT_SECTIONS, DEFAULT_SECTIONS_EN
from content.tests.mcp_view_inventory import inventory_tool
from content.views.accounting import _ENTITIES, _apply_filters, base_queryset
from content.views.accounting_export import _HISTORY_SECTIONS
from content.views.proposal_project_reassignment import _hosting_options


class _Asked(dict):
    """A request without filters that remembers every one that it is asked for."""

    def __init__(self):
        super().__init__()
        self.names = set()

    def get(self, name, default=None):
        self.names.add(name)
        return default


def _asked_by(read):
    asked = _Asked()
    read(asked)
    return asked.names


def _filters_of(kind):
    """The accounting lists share one function, which reads other filters for each kind of record."""
    config = _ENTITIES[kind]
    return _asked_by(lambda params: _apply_filters(base_queryset(config), params, config))


TOOLS = {tool['name']: tool for tools in TOOLS_BY_SLUG.values() for tool in tools}
PUBLISHED = sorted({
    *ACCOUNTING_BILLING_BRIDGE_SCHEMAS, *ACCOUNTING_CARDS_BRIDGE_SCHEMAS, *ACCOUNTING_LEDGER_BRIDGE_SCHEMAS,
    *ADDITIONAL_MODULES_BRIDGE_SCHEMAS, *CLIENTS_BRIDGE_SCHEMAS, *COMMUNICATIONS_BRIDGE_SCHEMAS,
    *CONTENT_BRIDGE_SCHEMAS, *DIAGNOSTICS_BRIDGE_SCHEMAS, *HOUR_PACKAGES_BRIDGE_SCHEMAS, *PARTNERSHIP_BRIDGE_SCHEMAS,
    *PROPOSALS_BRIDGE_SCHEMAS, 'get_operations_dashboard',
})
MESSAGE = 'Campo desconocido o de solo lectura.'
_CARD = CreditCardCreateUpdateSerializer().fields
_RECIPIENTS = {'recipient_emails', 'cc_emails', 'recipient_email'}


def _written_by(serializer):
    return {name for name, field in serializer().fields.items() if not field.read_only}


def _refused_without(serializer):
    """What a serializer that also edits asks for by hand, and only to create."""
    empty = serializer(data={})
    empty.is_valid()
    return set(empty.errors)


# The view hands all its data to another function, and that one reads these.
READ_ELSEWHERE = {
    'create_credit_card': set(_CARD),
    'export_accounting_records': set().union(
        _asked_by(change_log_queryset), _asked_by(email_log_queryset), *map(_filters_of, _ENTITIES),
    ),
    'list_accounting_change_logs': {*_asked_by(change_log_queryset), 'page'},
    'list_accounting_email_logs': {*_asked_by(email_log_queryset), 'page'},
    'list_client_emails': {'page'},
    'list_credit_cards': _filters_of('credit_card'),
    'list_email_history': {'has_attachments', 'attachment_type'},
    # Read in a loop over pairs, which the inventory of the view does not follow.
    'list_partnership_agreements': {'status', 'modality'},
    'list_proposal_activity': {'page_size', 'cursor'},
    'preview_proposal_project_reassignment': _asked_by(_hosting_options),
    'resend_email': _RECIPIENTS,
    'send_diagnostic_email': {*_RECIPIENTS, 'doc_refs'},
    'send_email': _RECIPIENTS,
    'update_additional_module_category': {'slug', 'name_es', 'name_en'},
    'update_credit_card': set(_CARD),
    'update_diagnostic_defaults': _written_by(DiagnosticDefaultConfigSerializer),
    'update_proposal_defaults': {*_written_by(ProposalDefaultConfigSerializer), 'base_updated_at'},
}
# What a view refuses to go without, when it is not in a serializer of its own.
ASKED_ELSEWHERE = {
    'create_credit_card': {name for name, field in _CARD.items() if field.required},
    'create_diagnostic_activity': {'description'},
    'create_partnership_agreement': _refused_without(FinancingAgreementWriteSerializer),
    'create_statement_transaction_batch': {'transactions'},
    'render_financing_program_pdf': set(),
    # Only a separate closing has to say which contract, and then the view explains it.
    'render_proposal_contract_pdf': set(),
    'render_proposal_draft_contract_pdf': set(),
}
NOT_OFFERED = {
    'create_additional_module_category': {'is_active'},  # The view always creates it active.
    'create_merchant_alias': {'notes'},  # The view takes them and does not save them.
    # It only tells a browser how to open the file.
    'download_collection_account_pdf': {'inline'},
    'download_email_attachment': {'inline'},
    # The file of a cover goes through upload_portfolio_cover.
    'create_portfolio_work': {'cover_image'},
    'update_portfolio_work': {'cover_image'},
    # The language goes where its values go: in the query to read them, and beside them to change them.
    'get_diagnostic_defaults': {'language'},
    'get_proposal_defaults': {'language'},
    'update_diagnostic_defaults': {'lang'},
    'update_proposal_defaults': {'lang'},
    # One view for every action of an agreement: these belong to transition_partnership_agreement.
    'upload_partnership_signed_pdf': {'completion_note', 'cancellation_reason'},
}


def _asked_by_the_view(name):
    if name in ASKED_ELSEWHERE:
        return ASKED_ELSEWHERE[name]
    view = inventory_tool('panel', TOOLS[name], definitions={})
    if not view['query_reads'] and not view['data_reads']:
        return set()
    [serializer] = view['serializers']
    return {field for field, detail in serializer['fields'].items() if detail['required']}


@pytest.fixture
def call_connector(api_client, db):
    def call(slug, name, arguments):
        connector, _ = McpConnector.objects.get_or_create(slug=slug, defaults={'name': slug})
        connector.is_active = True
        connector.save(update_fields=['is_active'])
        token = connector.generate_token()
        # A first credential gets the older catalog, where accounting does not have most of these tools.
        connector.credentials.filter(label='Default').update(catalog='canonical')
        response = api_client.post(f'/api/mcp/{slug}/{token}/', {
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
    path = set(tool['_panel_operation']['path_params'])

    assert set(tool['input_schema']['required']) - path == _asked_by_the_view(name)


@pytest.mark.parametrize('name', [name for name in PUBLISHED if name.startswith('upload_')])
def test_an_upload_asks_for_the_file_that_its_view_reads(name):
    """Fails if the file can be left out, and the refusal names it as the Panel does and not as the assistant sends it."""
    tool = TOOLS[name]
    files = inventory_tool('panel', tool, definitions={})['files_reads']

    carriers = {
        argument for argument, file in tool['_panel_operation']['asset_fields'].items() if file['field'] in files
    }

    assert carriers
    assert carriers <= set(tool['input_schema']['required'])


@pytest.mark.parametrize('name', [name for name in PUBLISHED if name.startswith('bulk_assign_')])
def test_a_bulk_assignment_asks_for_everything_that_its_view_reads(name):
    """Fails if the new client or project can be left out: the view takes that for none, and unlinks every record."""
    [serializer] = inventory_tool('panel', TOOLS[name], definitions={})['serializers']

    assert set(TOOLS[name]['input_schema']['required']) == set(serializer['fields'])


@pytest.mark.parametrize('name, field, serializer', [
    ('create_statement_transaction_batch', 'transactions', CreditCardTransactionWriteSerializer),
    ('update_diagnostic_confidentiality', 'confidentiality_params', ConfidentialityParamsSerializer),
    ('update_linktree', 'buttons', LinktreeButtonWriteSerializer),
])
def test_an_object_inside_takes_what_its_serializer_writes(name, field, serializer):
    """Fails if the Panel starts to save one more field inside, and the assistant is refused when it sends it."""
    published = TOOLS[name]['input_schema']['properties'][field]

    assert set(published.get('items', published)['properties']) == _written_by(serializer)


def test_a_count_takes_the_filters_of_both_histories():
    """Fails if the Panel counts by one more filter, and the assistant is refused when it sends it."""
    tab = TOOLS['get_accounting_history_counts']['input_schema']['properties']['tabs']['items']['properties']

    assert set(tab['filters']['properties']) == SENDS_FILTER_KEYS | CHANGES_FILTER_KEYS


def test_an_export_offers_every_section_that_it_can_write():
    """Fails if a section that is offered ends in an internal error, or if a new one cannot be asked for."""
    offered = TOOLS['export_accounting_records']['input_schema']['properties']['section']['enum']

    assert set(offered) == {*_ENTITIES, *_HISTORY_SECTIONS} & set(EXPORT_SECTIONS)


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


def test_a_code_is_not_ready_without_the_address_it_was_for(call_connector):
    """Fails if a code is printed that leads nowhere, because the assistant called its address another way."""
    refused = call_connector('content', 'create_qr_card', {'name': 'Feria', 'url': 'https://example.com/feria'})

    assert refused['structuredContent']['error']['message'] == f'url: {MESSAGE}'
    assert not QRCard.objects.filter(name='Feria').exists()


def test_a_printed_code_changes_where_it_leads(call_connector):
    """Fails if the id of a card, which is not a number, is refused before its Panel view sees it."""
    card = QRCard.objects.create(name='Feria')

    done = call_connector('content', 'update_qr_card', {
        'card_id': str(card.pk), 'destination_url': 'https://example.com/feria',
    })

    card.refresh_from_db()
    assert done['isError'] is False
    assert card.destination_url == 'https://example.com/feria'


@pytest.mark.parametrize('slug, name, target', [
    ('content', 'update_qr_card', 'card_id'),
    ('content', 'get_linktree', 'linktree_id'),
    ('additional-modules', 'update_additional_module_share', 'share_uuid'),
])
def test_an_id_with_a_typo_is_named(call_connector, slug, name, target):
    """Fails if the answer is an internal error, and nobody knows what to correct."""
    refused = call_connector(slug, name, {target: '0b1c-4d'})

    assert refused['structuredContent']['error']['message'] == f'{target} debe ser un UUID válido.'


@pytest.mark.parametrize('envelope', [False, True], ids=['flat', 'data'])
def test_a_button_is_not_saved_without_the_address_it_was_for(call_connector, envelope):
    """Fails if the page shows a button as pending while the assistant says that it already leads somewhere."""
    tree = Linktree.objects.create(handle='ana-ruiz', name='Ana')
    tree.buttons.create(label='Sitio', tier='primary', href='https://example.com')
    fields = {'buttons': [{'label': 'Catálogo', 'tier': 'primary', 'url': 'https://example.com/catalogo'}]}

    refused = call_connector('content', 'update_linktree', {
        'linktree_id': str(tree.pk), **({'data': fields} if envelope else fields),
    })

    assert refused['structuredContent']['error']['message'] == f'buttons.0.url: {MESSAGE}'
    assert list(tree.buttons.values_list('label', 'href')) == [('Sitio', 'https://example.com')]


def test_a_portfolio_page_does_not_lose_a_part_of_its_text(call_connector, published_portfolio_work):
    """Fails if a part of the page disappears, because the assistant called it another way."""
    content = deepcopy(published_portfolio_work.content_json_es)
    content['results']['points'] = content['results'].pop('highlights')

    refused = call_connector('content', 'update_portfolio_work', {
        'work_id': published_portfolio_work.pk, 'content_json_es': content,
    })

    published_portfolio_work.refresh_from_db()
    assert refused['structuredContent']['error']['message'] == f'content_json_es.results.points: {MESSAGE}'
    assert published_portfolio_work.content_json_es['results']['highlights'] == ['R1']


def test_the_portfolio_template_is_accepted_as_it_comes(call_connector):
    """Fails if the assistant fills in the template that it was given and one of its fields is refused."""
    template = call_connector('content', 'get_portfolio_template', {})['structuredContent']

    created = call_connector('content', 'create_portfolio_from_json', template)

    assert created['isError'] is False
    assert created['structuredContent']['content_json_es'] == template['content_json_es']


def test_a_retired_card_is_told_apart(call_connector):
    """Fails if a filter is published with a value that its view does not understand, and every card comes back."""
    CreditCard.objects.create(name='Visa en uso', credit_limit=1000)
    CreditCard.objects.create(name='Visa retirada', credit_limit=1000, is_active=False)

    listed = call_connector('accounting', 'list_credit_cards', {'is_active': False, 'q': 'visa'})

    assert [card['name'] for card in listed['structuredContent']['results']] == ['Visa retirada']


def test_a_refund_is_not_added_to_the_purchases(call_connector):
    """Fails if a refund counts as one more purchase, because the assistant marked it another way."""
    statement = CreditCardStatement.objects.create(card_name='Visa', period_date=date(2026, 9, 1), purchases_total=0)

    refused = call_connector('accounting', 'create_statement_transaction_batch', {
        'record_id': statement.pk,
        'transactions': [{
            'transaction_date': '2026-09-10', 'raw_description': 'TIENDA', 'amount': -1000, 'is_refund': True,
        }],
    })

    assert refused['structuredContent']['error']['message'] == f'transactions.0.is_refund: {MESSAGE}'
    assert not statement.transactions.exists()


@pytest.mark.parametrize('envelope', [False, True], ids=['flat', 'data'])
@pytest.mark.parametrize('wrong, message', [
    (['client_id'], f'client_id: {MESSAGE}'), ([], 'client es obligatorio.'),
], ids=['renamed', 'missing'])
def test_a_bulk_assignment_is_not_offered_without_its_client(call_connector, make_client_profile, wrong, message, envelope):
    """Fails if somebody confirms a new client for their hostings, and all of them are left without one."""
    owner = make_client_profile()
    hosting = HostingRecord.objects.create(client=owner, client_name='Ana', monthly_value=1000)
    fields = {'hosting_ids': [hosting.pk], **dict.fromkeys(wrong, owner.pk)}

    refused = call_connector('accounting', 'bulk_assign_hosting_client', {'data': fields} if envelope else fields)

    assert refused['structuredContent']['error']['message'] == message
    assert not McpActionIntent.objects.exists()


@pytest.mark.parametrize('envelope', [False, True], ids=['flat', 'data'])
def test_a_bulk_assignment_still_removes_the_client(call_connector, make_client_profile, envelope):
    """Fails if null is refused as if the client were missing, or if somebody confirms it without seeing it."""
    hosting = HostingRecord.objects.create(client=make_client_profile(), client_name='Ana', monthly_value=1000)
    fields = {'hosting_ids': [hosting.pk], 'client': None}

    offered = call_connector('accounting', 'bulk_assign_hosting_client', {'data': fields} if envelope else fields)
    done = call_connector('accounting', 'confirm_action', {
        'confirmation_id': offered['structuredContent']['confirmation_id'],
    })

    hosting.refresh_from_db()
    assert offered['structuredContent']['impact']['resources'] == fields
    assert done['isError'] is False
    assert hosting.client is None


def test_a_filter_takes_several_values(call_connector):
    """Fails if a list reaches its view as one value that nobody has, and the emails that failed look like none."""
    EmailLog.objects.bulk_create([
        EmailLog(template_key='accounting_change', recipient='ana@example.com', status=status)
        for status in ('sent', 'failed', 'bounced')
    ])

    listed = call_connector('accounting', 'list_accounting_email_logs', {'status': ['failed', 'bounced']})

    assert {row['status'] for row in listed['structuredContent']['results']} == {'failed', 'bounced'}


def test_an_export_has_only_the_client_that_it_was_for(call_connector, make_client_profile, make_income, settings, tmp_path):
    """Fails if a file goes out with the incomes of every client, because the assistant called that filter another way."""
    settings.MEDIA_ROOT = tmp_path
    owner = make_client_profile()
    make_income(client=owner, concept='Sitio de Ana')
    make_income(client=make_client_profile(), concept='Sitio de Luis')
    wanted = {'section': 'income', 'kind': ['expected', 'lost']}

    refused = call_connector('accounting', 'export_accounting_records', {**wanted, 'client_id': owner.pk})
    call_connector('accounting', 'export_accounting_records', {**wanted, 'client': str(owner.pk)})

    [exported] = McpUpload.objects.all()
    rows = csv.DictReader(StringIO(exported.file.read().decode('utf-8-sig')))
    assert refused['structuredContent']['error']['message'] == f'client_id: {MESSAGE}'
    assert [row['Concepto'] for row in rows] == ['Sitio de Ana']


def test_a_count_is_not_given_without_the_filter_that_it_was_for(call_connector):
    """Fails if every email sent is counted as failed, because the assistant called that filter another way."""
    EmailLog.objects.create(template_key='accounting_change', recipient='ana@example.com', status='sent')

    def count(filters):
        return call_connector('accounting', 'get_accounting_history_counts', {
            'scope': 'sends', 'tabs': [{'id': 'fallidos', 'filters': filters}],
        })['structuredContent']

    refused, counted = count({'state': ['failed']}), count({'status': ['failed']})

    assert refused['error']['message'] == f'tabs.0.filters.state: {MESSAGE}'
    assert counted['counts'] == {'fallidos': 0}


def test_a_recurring_payment_keeps_its_place(call_connector):
    """Fails if a payment jumps to the top of its category, because the assistant called its new place another way."""
    payment = RecurringPayment.objects.create(name='Servidor', price=1000, order=3)

    refused = call_connector('accounting', 'reorder_recurring_payments', {'items': [{'id': payment.pk, 'position': 5}]})

    payment.refresh_from_db()
    assert refused['structuredContent']['error']['message'] == f'items.0.position: {MESSAGE}'
    assert payment.order == 3


@pytest.mark.parametrize('name, fields, message', [
    ('reset_diagnostic_defaults', {'lang': 'en'}, f'lang: {MESSAGE}'),
    ('reset_diagnostic_defaults', {}, 'language es obligatorio.'),
    ('update_diagnostic_defaults', {'default_duration_label': '4 weeks'}, 'language es obligatorio.'),
    ('reset_proposal_defaults', {'lang': 'en'}, f'lang: {MESSAGE}'),
    ('reset_proposal_defaults', {}, 'language es obligatorio.'),
    ('update_proposal_defaults', {'expiration_days': 10}, 'language es obligatorio.'),
    ('update_proposal_defaults', {'data': {'expiration_days': 10}}, 'language es obligatorio.'),
], ids=[
    'diagnostic-renamed', 'diagnostic-missing-to-reset', 'diagnostic-missing-to-update',
    'proposal-renamed', 'proposal-missing-to-reset', 'proposal-missing-to-update', 'proposal-missing-to-update-data',
])
def test_the_texts_of_the_other_language_are_not_lost(call_connector, name, fields, message):
    """Fails if the Spanish texts are deleted or replaced by an order that was about the English ones."""
    DiagnosticDefaultConfig.objects.create(language='es', default_duration_label='4 semanas')
    ProposalDefaultConfig.objects.create(language='es', expiration_days=30)

    refused = call_connector('commercial', name, fields)

    assert refused['structuredContent']['error']['message'] == message
    assert DiagnosticDefaultConfig.objects.get(language='es').default_duration_label == '4 semanas'
    assert ProposalDefaultConfig.objects.get(language='es').expiration_days == 30
    assert not McpActionIntent.objects.exists()


@pytest.mark.parametrize('slug, name, fields', [
    ('commercial', 'reset_diagnostic_defaults', {'language': 'en'}),
    ('commercial', 'reset_proposal_defaults', {'language': 'en'}),
    ('offerings', 'restore_default_hour_packages', {'nationality': 'USA'}),
    ('programs', 'publish_partnership_policy', {
        'minimum_project_value_cop': 10000000, 'maximum_project_value_cop': 50000000, 'financing_months': 10,
        'maximum_financed_percent': 40, 'late_hosting_increase_percent': 2, 'installment_due_day_start': 1,
        'installment_due_day_end': 5,
    }),
], ids=['diagnostic-texts', 'proposal-texts', 'packages', 'policy'])
def test_who_confirms_sees_what_is_about_to_change(call_connector, slug, name, fields):
    """Fails if somebody confirms without knowing which texts or packages are deleted, or which conditions are published."""
    offered = call_connector(slug, name, fields)

    assert offered['structuredContent']['impact']['resources'] == fields


@pytest.mark.parametrize('envelope', [False, True], ids=['flat', 'data'])
def test_an_agreement_does_not_have_a_blank_where_its_client_goes(call_connector, make_client_profile, envelope):
    """Fails if the agreement is printed without the name of the client, because the assistant called it another way."""
    diagnostic = WebAppDiagnostic.objects.create(client=make_client_profile(), title='Diagnóstico')
    fields = {'confidentiality_params': {'client_name': 'Ana Ruiz', 'contractor_nit': '900123456'}}

    refused = call_connector('commercial', 'update_diagnostic_confidentiality', {
        'diagnostic_id': diagnostic.pk, **({'data': fields} if envelope else fields),
    })

    diagnostic.refresh_from_db()
    assert refused['structuredContent']['error']['message'] == f'confidentiality_params.client_name: {MESSAGE}'
    assert diagnostic.confidentiality_params == {}


@pytest.mark.parametrize('envelope', [False, True], ids=['flat', 'data'])
def test_a_proposal_that_was_closed_does_not_open_again(call_connector, sent_proposal, envelope):
    """Fails if the client can open a proposal again because the assistant asked to close it when it already was."""
    BusinessProposal.objects.filter(pk=sent_proposal.pk).update(is_active=False)
    fields = {'is_active': False}

    refused = call_connector('commercial', 'toggle_proposal_active', {
        'proposal_id': sent_proposal.pk, **({'data': fields} if envelope else fields),
    })

    sent_proposal.refresh_from_db()
    assert refused['structuredContent']['error']['message'] == f'is_active: {MESSAGE}'
    assert sent_proposal.is_active is False


def test_a_language_is_not_answered_with_the_texts_of_another(call_connector):
    """Fails if the Spanish texts are saved over the English ones, because the assistant got them when it asked for English."""
    refused = call_connector('commercial', 'get_proposal_defaults', {'language': 'en'})

    assert refused['structuredContent']['error']['message'] == f'language: {MESSAGE}'


@pytest.mark.parametrize('envelope', [False, True], ids=['flat', 'data'])
def test_a_default_section_does_not_stop_the_proposals_created_by_hand(call_connector, envelope):
    """Fails if the Panel cannot create a proposal any more, because a default section was saved with a key that none has."""
    fields = {'language': 'es', 'sections_json': [
        {'section_type': 'greeting', 'title': 'Saludo', 'order': 0, 'content_json': {}, 'visibility': 'both'},
    ]}

    refused = call_connector('commercial', 'update_proposal_defaults', {'data': fields} if envelope else fields)

    assert refused['structuredContent']['error']['message'] == f'sections_json.0.visibility: {MESSAGE}'
    assert not ProposalDefaultConfig.objects.exists()


def test_a_default_section_takes_what_a_new_proposal_saves():
    """Fails if an original section cannot be sent back as it came, or if a key is offered that a new proposal cannot save."""
    sections = TOOLS['update_proposal_defaults']['input_schema']['properties']['sections_json']
    offered = set(sections['items']['properties'])

    assert {key for section in (*DEFAULT_SECTIONS, *DEFAULT_SECTIONS_EN) for key in section} <= offered
    assert offered <= {field.name for field in ProposalSection._meta.get_fields()}


def test_an_email_is_not_shown_with_a_phase_without_its_name(call_connector, sent_proposal):
    """Fails if somebody approves an email that has a blank where the name of a phase goes."""
    refused = call_connector('commercial', 'preview_proposal_email', {
        'proposal_id': sent_proposal.pk, 'email_method_phases': [{'number': '01', 'name': 'Diagnóstico'}],
    })

    assert refused['structuredContent']['error']['message'] == f'email_method_phases.0.name: {MESSAGE}'


def test_a_phase_takes_everything_that_the_email_shows():
    """Fails if the email shows one more thing of a phase, and the assistant is refused when it sends it."""
    phases = TOOLS['preview_proposal_email']['input_schema']['properties']['email_method_phases']

    assert set(phases['items']['properties']) == set(DEFAULT_METHOD_PHASES[0])


@pytest.mark.parametrize('envelope', [False, True], ids=['flat', 'data'])
def test_a_price_is_not_left_as_it_was_while_the_answer_says_it_changed(call_connector, envelope):
    """Fails if the packages keep their price after the assistant said that it was changed."""
    HourPackageSettings.objects.update_or_create(pk=1, defaults={'xs_price_cop': 50000})
    fields = {'xs_price': 60000}

    refused = call_connector('offerings', 'update_hour_package_settings', {'data': fields} if envelope else fields)

    assert refused['structuredContent']['error']['message'] == f'xs_price: {MESSAGE}'
    assert HourPackageSettings.load().xs_price_cop == 50000


def test_an_agreement_does_not_start_to_be_paid_on_another_date(call_connector):
    """Fails if the first payment falls next month, because the assistant called its date another way."""
    refused = call_connector('programs', 'create_partnership_agreement', {'first_payment_date': '2026-11-03'})

    assert refused['structuredContent']['error']['message'] == f'first_payment_date: {MESSAGE}'
    assert not FinancingAgreement.objects.exists()
