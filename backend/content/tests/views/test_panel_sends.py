"""What the panel sends to a client is saved before it leaves, and its history still says who sent it."""
from unittest.mock import patch
from uuid import UUID

import pytest
from django.db import connection
from django.http import HttpResponse
from django.urls import reverse

from content.models import BusinessProposal, Document, EmailLog, EntityHistory
from content.services.entity_history import EntityHistoryMiddleware
from content.services.proposal_service import ProposalService

pytestmark = pytest.mark.django_db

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
@patch('content.services.proposal_pdf_service.ProposalPdfService.generate', return_value=b'%PDF proposal')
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
