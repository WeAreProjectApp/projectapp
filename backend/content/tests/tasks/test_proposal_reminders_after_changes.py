"""Reminders and follow-ups check what happened to the proposal after they were scheduled."""
from datetime import timedelta
from unittest.mock import patch

import pytest
from django.utils import timezone

from content import tasks
from content.models import BusinessProposal
from content.services.proposal_service import ProposalService

pytestmark = pytest.mark.django_db

EMAILS = 'content.services.proposal_email_service.ProposalEmailService'


def proposal_with(status, **fields):
    return BusinessProposal.objects.create(
        title='Portal', client_name='Ana', client_email='ana@example.com', status=status, **fields,
    )


@pytest.mark.parametrize(('status', 'emails'), [
    ('rejected', 1), ('expired', 1),
    ('sent', 0), ('viewed', 0), ('negotiating', 0), ('accepted', 0), ('finished', 0),
])
@patch(f'{EMAILS}.send_scheduled_followup')
def test_the_followup_stops_when_the_client_is_already_back(send, status, emails):
    # Bug caught: a client who already signed is asked whether it is a good time to resume the project.
    # The answer of a client pauses the automations, so every real follow-up runs with them paused.
    proposal = proposal_with(status, followup_scheduled_at=timezone.now(), automations_paused=True)

    tasks.send_scheduled_followup.call_local(proposal.id)

    assert send.call_count == emails


@pytest.mark.parametrize(('task', 'email'), [
    ('send_proposal_reminder', 'send_reminder'),
    ('send_urgency_reminder', 'send_urgency_email'),
])
def test_a_resend_leaves_only_its_own_reminder(task, email):
    # Bug caught: days after a resend, the client gets the reminder counted from the first send.
    proposal = proposal_with('sent', sent_at=timezone.now(), expires_at=timezone.now() + timedelta(days=60))
    with patch(f'content.tasks.{task}.schedule') as schedule:
        ProposalService._schedule_email_tasks(proposal)
        proposal.sent_at += timedelta(days=8)
        proposal.save(update_fields=['sent_at'])
        ProposalService._schedule_email_tasks(proposal)
    of_the_first_send, of_the_resend = [call.kwargs['args'] for call in schedule.call_args_list]

    with patch(f'{EMAILS}.{email}') as send:
        getattr(tasks, task).call_local(*of_the_first_send)
        emails_of_the_first_send = send.call_count
        getattr(tasks, task).call_local(*of_the_resend)

    assert emails_of_the_first_send == 0
    assert send.call_count == 1


@pytest.mark.parametrize(('task', 'email', 'status'), [
    ('send_proposal_reminder', 'send_reminder', 'sent'),
    ('send_urgency_reminder', 'send_urgency_email', 'sent'),
    ('send_rejection_reengagement', 'send_rejection_reengagement', 'rejected'),
    ('send_scheduled_followup', 'send_scheduled_followup', 'rejected'),
])
def test_a_deactivated_proposal_sends_nothing(task, email, status):
    # Bug caught: the client gets an email whose link does not open any more.
    proposal = proposal_with(status, is_active=False, followup_scheduled_at=timezone.now())

    with patch(f'{EMAILS}.{email}') as send:
        getattr(tasks, task).call_local(proposal.id)

    assert send.call_count == 0
