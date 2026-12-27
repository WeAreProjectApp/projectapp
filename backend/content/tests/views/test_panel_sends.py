"""What the panel sends to a client is saved before it leaves, and its history still says who sent it."""
from unittest.mock import patch
from uuid import UUID

import pytest
from accounts.services.proposal_client_service import get_or_create_client_for_proposal
from django.core.files.base import ContentFile
from django.db import OperationalError, connection, transaction
from django.http import HttpResponse
from django.urls import reverse

from content.models import (
    BusinessProposal,
    DiagnosticAttachment,
    DiagnosticChangeLog,
    Document,
    EmailLog,
    EntityHistory,
    ProposalChangeLog,
)
from content.services import diagnostic_service
from content.services.entity_history import EntityHistoryMiddleware
from content.services.proposal_service import ProposalService
from content.services.proposal_snapshot_service import finalize_proposal_snapshots

pytestmark = pytest.mark.django_db

PDF = 'content.services.proposal_pdf_service.ProposalPdfService.generate'
WRITTEN = {'recipient_emails': ['ana@acme.co'], 'subject': 'Avance', 'sections': ['Primer bloque del correo.']}

SENDS = [
    ('send-proposal', [1]),
    ('resend-proposal', [1]),
    ('send-multi-proposal', [1]),
    ('update-proposal-status', [1]),
    ('bulk-action', []),
    ('send-documents-to-client', [1]),
    ('send-discount-offer', [1]),
    ('send-branded-email', [1]),
    ('send-proposal-email', [1]),
    ('formalization-send', [1, UUID(int=1)]),
    ('send-initial-diagnostic', [1]),
    ('send-final-diagnostic', [1]),
    ('send-diagnostic-attachments', [1]),
    ('send-diagnostic-email', [1]),
    ('send-standalone-email', []),
    ('retry-standalone-email', [1]),
    ('resend-standalone-email', [1]),
    ('retry-client-email', [1, 1]),
    ('resend-collection-account', [1]),
    ('retry-accounting-email-log', [1]),
]


@pytest.fixture
def proposal(db):
    return BusinessProposal.objects.create(
        title='Portal', client_name='Acme', client_email='ana@acme.co',
        email_intro='Esta propuesta ordena la atención de Acme.',
    )


@pytest.fixture
def acme(db):
    return get_or_create_client_for_proposal(name='Ana Ruiz', email='ana@acme.co', phone='', company='Acme')


@pytest.fixture
def pair(acme):
    """Two proposals of one client, so that they can also leave together."""
    return [
        BusinessProposal.objects.create(
            title=title, client=acme, client_name='Acme', client_email='ana@acme.co',
            email_intro='Esta propuesta ordena la atención de Acme.',
        ).pk
        for title in ('Portal', 'App')
    ]


@pytest.fixture
def diagnostic(acme):
    """A draft with everything it needs to be sent."""
    draft = diagnostic_service.create_diagnostic(client=acme, title='Diagnóstico Acme')
    draft.investment_amount = 1_000_000
    draft.radiography = {'stack': 'Django'}
    draft.save(update_fields=['investment_amount', 'radiography'])
    return draft


def annex_of(diagnostic):
    return DiagnosticAttachment.objects.create(
        diagnostic=diagnostic, title='Anexo', document_type='other', file=ContentFile(b'%PDF annex', name='anexo.pdf'),
    )


def open_transactions():
    """How many are open inside the one that the test itself keeps."""
    return len(connection.savepoint_ids)


@pytest.mark.parametrize(('route', 'args'), SENDS, ids=[route for route, _ in SENDS])
def test_a_send_shares_no_transaction_with_the_request(rf, route, args):
    # Bug caught: a failure after the email undoes what was saved, and the client gets it again.
    outside, inside = open_transactions(), []

    def view(_request):
        inside.append(open_transactions())
        return HttpResponse()

    EntityHistoryMiddleware(view)(rf.post(reverse(route, args=args)))

    assert inside == [outside]


@patch.object(ProposalService, '_schedule_email_tasks')
@patch(PDF, return_value=b'%PDF proposal')
def test_a_failure_after_the_email_keeps_the_proposal_sent(_pdf, _reminders, admin_client, proposal, mailoutbox):
    # Bug caught: the proposal goes back to draft with its email already delivered, and the seller sends it again.
    with (
        patch('content.views.proposal._proposal_admin_response', side_effect=RuntimeError('broken after the email')),
        pytest.raises(RuntimeError),
    ):
        admin_client.post(reverse('send-proposal', args=[proposal.pk]), format='json')

    proposal.refresh_from_db()
    assert proposal.status == 'sent'
    assert Document.objects.filter(source_proposal=proposal, source_version=1).exists()
    assert EmailLog.objects.filter(proposal=proposal, template_key='proposal_sent_client', status='sent').exists()
    assert ['ana@acme.co'] in [message.to for message in mailoutbox]


@pytest.mark.parametrize(('method', 'route', 'by_id', 'body', 'action'), [
    ('patch', 'update-proposal-status', True, {'status': 'negotiating'}, 'updated'),
    ('post', 'bulk-action', False, {'action': 'expire'}, 'updated'),
    ('post', 'bulk-action', False, {'action': 'delete'}, 'deleted'),
])
def test_the_history_still_says_who_changed_it(admin_client, admin_user, proposal, method, route, by_id, body, action):
    # Bug caught: saved outside the transaction of the request, the change is signed by «Sistema».
    url = reverse(route, args=[proposal.pk] if by_id else [])

    response = getattr(admin_client, method)(url, {'ids': [proposal.pk], **body}, format='json')

    revision = EntityHistory.objects.get(entity_type='proposal', object_id=proposal.pk).entries.first()
    assert response.status_code == 200
    assert (revision.action, revision.actor_label, revision.source) == (action, admin_user.username, 'http')


@patch.object(ProposalService, '_schedule_email_tasks')
@patch(PDF, return_value=b'%PDF proposal')
def test_a_send_from_the_status_selector_is_signed_by_who_moved_it(
    _pdf, _reminders, admin_client, admin_user, proposal,
):
    # Bug caught: the history opens with «Último cambio · Sistema» right after a seller sent it.
    url = reverse('update-proposal-status', args=[proposal.pk])

    response = admin_client.patch(url, {'status': 'sent'}, format='json')

    newest = EntityHistory.objects.get(entity_type='proposal', object_id=proposal.pk).entries.first()
    assert response.status_code == 200
    assert (newest.action, newest.actor_label) == ('sent_version', admin_user.username)


def test_a_diagnostic_whose_status_cannot_be_logged_stays_in_draft(admin_client, diagnostic, mailoutbox):
    # Bug caught: it stays as sent without its email, and the button no longer lets the seller send it.
    with (
        patch.object(DiagnosticChangeLog.objects, 'create', side_effect=RuntimeError('not logged')),
        pytest.raises(RuntimeError),
    ):
        admin_client.post(reverse('send-initial-diagnostic', args=[diagnostic.pk]), format='json')

    diagnostic.refresh_from_db()
    assert diagnostic.status == 'draft'
    assert mailoutbox == []


@pytest.mark.parametrize('broken', [
    'content.services.proposal_snapshot_service._save_delivery',
    'content.models.ProposalChangeLog.objects.create',
], ids=['archived-pdf', 'activity'])
@pytest.mark.parametrize(('method', 'route', 'body_for'), [
    ('post', 'send-proposal', lambda _ids: {}),
    ('post', 'resend-proposal', lambda _ids: {}),
    ('patch', 'update-proposal-status', lambda _ids: {'status': 'sent'}),
    ('post', 'send-multi-proposal', lambda ids: {'proposal_ids': ids}),
], ids=['send', 'resend', 'status', 'joint'])
@patch.object(ProposalService, '_schedule_email_tasks')
@patch(PDF, return_value=b'%PDF proposal')
def test_a_proposal_that_left_is_never_reported_as_failed(
    _pdf, _reminders, admin_client, pair, mailoutbox, method, route, body_for, broken,
):
    # Bug caught: the seller reads «No se pudo enviar», sends it again, and the client gets two.
    with patch(broken, side_effect=RuntimeError('broken after the email')):
        response = getattr(admin_client, method)(reverse(route, args=[pair[0]]), body_for(pair), format='json')

    assert response.status_code == 200
    assert response.data['email_delivery']['ok'] is True
    assert [message.to for message in mailoutbox] == [['ana@acme.co']]


@pytest.mark.parametrize(('route', 'owner', 'activity', 'body_for'), [
    ('send-proposal-email', 'proposal', ProposalChangeLog, lambda _owner: WRITTEN),
    ('send-diagnostic-email', 'diagnostic', DiagnosticChangeLog, lambda _owner: WRITTEN),
    ('send-diagnostic-attachments', 'diagnostic', DiagnosticChangeLog,
     lambda owner: {'attachment_ids': [annex_of(owner).pk]}),
], ids=['proposal-email', 'diagnostic-email', 'diagnostic-attachments'])
def test_a_written_email_that_left_is_never_reported_as_failed(
    request, admin_client, mailoutbox, route, owner, activity, body_for,
):
    # Bug caught: only its activity is missing, the seller reads «Intenta de nuevo», and the client gets two.
    sender = request.getfixturevalue(owner)
    url, body = reverse(route, args=[sender.pk]), body_for(sender)

    with patch.object(activity.objects, 'create', side_effect=RuntimeError('broken after the email')):
        response = admin_client.post(url, body, format='json')

    assert response.status_code == 200
    assert [message.to for message in mailoutbox] == [['ana@acme.co']]


def test_a_connection_lost_right_after_the_email_is_only_logged():
    # Bug caught: not even a transaction opens, so the error reaches the seller, or it leaves no trace.
    with (
        patch('content.services.after_email.logger') as log,
        patch.object(transaction.Atomic, '__enter__', side_effect=OperationalError('server has gone away')),
    ):
        finalize_proposal_snapshots([], {'ok': True})

    assert log.exception.call_args.args[-1] == 'archived PDF of proposals []'
