"""What a connector emails is saved before it leaves, and one confirmation never sends it twice."""
from datetime import date
from decimal import Decimal
from unittest.mock import patch

import pytest
from accounts.models import Project, UserProfile
from django.contrib.auth import get_user_model
from django.db import connection

from content.mcp.connectors import (
    LEGACY_TOOLS_BY_SLUG,
    PRE_SPLIT_TOOLS_BY_SLUG,
    TOOLS_BY_SLUG,
)
from content.models import (
    Document,
    DocumentType,
    EmailLog,
    EntityRevision,
    IncomeRecord,
    IssuerProfile,
    McpConnector,
)
from content.services import accounting_service
from content.services.collection_account_email_service import TEMPLATE_KEY

User = get_user_model()
SMTP = 'content.services.email_delivery_service.EmailMessage.send'


@pytest.fixture(autouse=True)
def _mute_team_notices():
    with patch.object(accounting_service, '_notify'):
        yield


@pytest.fixture
def income(db):
    """An expected income that has not been billed yet."""
    # A transactional test may start without the rows that migrations create.
    DocumentType.objects.get_or_create(code='collection_account', defaults={'name': 'Cuenta de cobro'})
    if not IssuerProfile.objects.exists():
        IssuerProfile.objects.create(name='ProjectApp')
    user = User.objects.create_user(
        username='ana@acme.co', email='ana@acme.co', first_name='Ana', last_name='Ruiz',
    )
    client, _ = UserProfile.objects.update_or_create(user=user, defaults={'role': UserProfile.ROLE_CLIENT})
    return IncomeRecord.objects.create(
        concept='Portal Acme - Inicio 40%', kind=IncomeRecord.Kind.EXPECTED, period_date=date(2026, 7, 1),
        total_amount=Decimal('1000000.00'), gustavo_amount=Decimal('500000.00'), carlos_amount=Decimal('500000.00'),
        client=client, project=Project.objects.create(name='Portal Acme', client=user),
    )


@pytest.fixture
def call(api_client, db):
    """Call a tool through the public address of the accounting connector."""
    connector, _ = McpConnector.objects.get_or_create(slug='accounting', defaults={'name': 'Contabilidad'})
    connector.is_active = True
    connector.save(update_fields=['is_active'])
    token = connector.generate_token()
    # A new token starts on the previous catalogue, which has no collection accounts.
    connector.credentials.filter(label='Default').update(catalog='canonical')
    url = f'/api/mcp/accounting/{token}/'

    def _call(name, arguments):
        response = api_client.post(url, {
            'jsonrpc': '2.0', 'id': 1, 'method': 'tools/call',
            'params': {'name': name, 'arguments': arguments},
        }, format='json')
        return response.data['result']['structuredContent']

    return _call


def confirmation_of(call, name, arguments):
    return {'confirmation_id': call(name, arguments)['confirmation_id']}


def billing(income):
    return {
        'client_profile_id': income.client_id, 'income_record_id': income.pk, 'document_pending': True,
        'items': [{'quantity': '1', 'unit_price': '1000000'}],
    }


@pytest.mark.django_db(transaction=True)
def test_the_account_is_already_saved_when_its_email_leaves(call, income):
    # Bug caught: the email goes out first, and a later failure undoes the account the client received.
    observed = {}

    def transport_boundary(*args, **kwargs):
        observed['inside_transaction'] = connection.in_atomic_block
        observed['issued'] = Document.objects.filter(income_record=income, commercial_status='issued').exists()
        return 1

    with patch(SMTP, side_effect=transport_boundary):
        confirmed = call('confirm_action', confirmation_of(call, 'create_collection_account', billing(income)))

    account = Document.objects.get(income_record=income)
    revisions = EntityRevision.objects.filter(history__entity_type='document', history__object_id=account.pk)
    assert observed == {'inside_transaction': False, 'issued': True}
    assert confirmed['result']['document']['id'] == account.pk
    assert confirmed['result']['email_sent'] is True
    assert set(revisions.values_list('source', flat=True)) == {'mcp:accounting'}


@pytest.mark.django_db(transaction=True)
def test_a_failure_after_the_email_keeps_the_account_and_never_sends_it_twice(call, income, mailoutbox):
    # Bug caught: the account disappears and the same confirmation sends another one.
    confirmation = confirmation_of(call, 'create_collection_account', billing(income))

    with patch(
        'content.views.collection_accounts_panel.CollectionAccountPanelDetailSerializer',
        side_effect=RuntimeError('broken after the email'),
    ):
        failed = call('confirm_action', confirmation)
    repeated = call('confirm_action', confirmation)

    assert failed['error']['code'] == 'INTERNAL_ERROR'
    assert repeated['replayed'] is True
    assert repeated['result']['status'] == 'unknown'
    assert repeated['result']['income_record_id'] == income.pk
    assert Document.objects.filter(income_record=income, commercial_status='issued').count() == 1
    assert len(mailoutbox) == 1


@pytest.mark.django_db(transaction=True)
def test_a_resend_that_fails_stays_on_record(call, income):
    # Bug caught: the failed attempt is undone with the rejection and nobody sees it in Emails.
    call('confirm_action', confirmation_of(call, 'create_collection_account', billing(income)))
    account = Document.objects.get(income_record=income)

    with patch(SMTP, side_effect=ConnectionError('mail server down')):
        rejected = call('confirm_action', confirmation_of(call, 'resend_collection_account', {'doc_id': account.pk}))

    assert 'No se pudo enviar el correo' in rejected['error']['message']
    attempts = EmailLog.objects.filter(template_key=TEMPLATE_KEY).order_by('pk')
    assert list(attempts.values_list('status', flat=True)) == [EmailLog.Status.SENT, EmailLog.Status.FAILED]


@pytest.mark.django_db(transaction=True)
def test_a_failed_email_is_not_retried_twice_with_one_confirmation(call, income, mailoutbox):
    # Bug caught: a failure after the retry undoes its record, and the same confirmation sends it again.
    with patch(SMTP, side_effect=ConnectionError('mail server down')):
        call('confirm_action', confirmation_of(call, 'create_collection_account', billing(income)))
    failed_log = EmailLog.objects.get(template_key=TEMPLATE_KEY, status=EmailLog.Status.FAILED)
    confirmation = confirmation_of(call, 'retry_accounting_email', {'log_id': failed_log.pk})

    with patch('content.views.accounting.EmailLogSerializer', side_effect=RuntimeError('broken after the email')):
        call('confirm_action', confirmation)
    repeated = call('confirm_action', confirmation)

    assert repeated['result']['status'] == 'unknown'
    assert EmailLog.objects.filter(retry_of=failed_log, status=EmailLog.Status.SENT).count() == 1
    assert len(mailoutbox) == 1


@pytest.mark.parametrize('name', [
    'send_hosting_collection_account', 'create_collection_account', 'resend_collection_account',
    'retry_accounting_email', 'retry_client_email', 'resend_email',
    'send_proposal', 'resend_proposal', 'update_proposal_status',
    'send_initial', 'send_final', 'send_diagnostic_email', 'send_diagnostic_attachments',
    'send_multi_proposal', 'bulk_action_proposals', 'send_proposal_documents', 'send_proposal_discount_offer',
    'send_email', 'send_branded_email', 'send_custom_proposal_email',
])
def test_every_catalogue_sends_outside_the_transaction(name):
    # Bug caught: a catalogue that rebuilds the tool loses the mark and sends inside the transaction again.
    published = [
        tool for catalogue in (TOOLS_BY_SLUG, LEGACY_TOOLS_BY_SLUG, PRE_SPLIT_TOOLS_BY_SLUG)
        for tools in catalogue.values() for tool in tools if tool['name'] == name
    ]

    assert published
    assert all(tool.get('durable_execution') for tool in published)
