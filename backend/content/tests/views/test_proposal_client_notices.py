"""What a client does on a proposal is saved first and emailed about afterwards.

EntityHistoryMiddleware holds these requests in one transaction, so the tests
commit for real. Huey is immediate here: what a request queues runs as soon as
the request has committed.
"""
from unittest.mock import patch

import pytest
from django.db import connection
from django.urls import reverse

from content import tasks
from content.models import BusinessProposal, ProposalChangeLog, ProposalShareLink
from content.services.email_delivery_service import EmailDeliveryGateway

REJECTION = {'action': 'rejected', 'reason': 'Elegimos otra opción'}
NEGOTIATION = {'action': 'negotiating', 'comment': 'Menos módulos'}
COMMENT = {'comment': 'Tengo una duda antes de decidir'}
SHARE = {'name': 'Bob', 'email': 'bob@co.test'}


def _post(api_client, door, proposal, payload):
    url = reverse(door, kwargs={'proposal_uuid': proposal.uuid})
    return api_client.post(url, payload, format='json')


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize('door, payload, emails', [
    ('respond-to-proposal', REJECTION, 2),
    ('respond-to-proposal', NEGOTIATION, 3),
    ('comment-on-proposal', COMMENT, 1),
    ('create-share-link', SHARE, 1),
])
def test_emails_go_out_with_no_transaction_open(
    door, payload, emails, api_client, sent_proposal, monkeypatch,
):
    """Fails if a slow mail server can undo what the client did."""
    open_transactions = []
    monkeypatch.setattr(
        EmailDeliveryGateway, 'send',
        lambda *args, **kwargs: open_transactions.append(connection.in_atomic_block),
    )

    response = _post(api_client, door, sent_proposal, payload)

    assert response.status_code in (200, 201)
    assert open_transactions == [False] * emails


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize('door, payload, task, saved', [
    ('respond-to-proposal', NEGOTIATION, 'send_proposal_response_emails',
     lambda: BusinessProposal.objects.filter(status='negotiating')),
    ('comment-on-proposal', COMMENT, 'send_proposal_comment_email',
     lambda: ProposalChangeLog.objects.filter(change_type='commented')),
    ('create-share-link', SHARE, 'send_proposal_share_email',
     lambda: ProposalShareLink.objects.filter(shared_by_name='Bob')),
])
def test_client_is_answered_when_the_queue_is_down(
    door, payload, task, saved, api_client, sent_proposal, caplog,
):
    """Fails if a queue that does not answer costs the client what they did."""
    with patch(f'content.tasks.{task}', side_effect=ConnectionError('queue down')) as queued:
        response = _post(api_client, door, sent_proposal, payload)

    assert response.status_code in (200, 201)
    assert saved().count() == 1
    assert f'Could not queue the emails of proposal {sent_proposal.pk}' in caplog.text
    queued.assert_called_once()


@pytest.mark.django_db
@pytest.mark.parametrize('task, args', [
    (tasks.send_proposal_response_emails, ('rejected',)),
    (tasks.send_proposal_comment_email, ('Tengo una duda',)),
    (tasks.send_proposal_share_email, ()),
])
def test_notice_about_something_deleted_sends_nothing(task, args, mailoutbox):
    """Fails if a proposal deleted before its notice goes out breaks the task."""
    task.call_local(999_999, *args)

    assert mailoutbox == []
