"""Delivery regressions for the automatic proposal reminders."""
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from smtplib import SMTPException
from threading import Barrier, Event, local
from unittest.mock import patch

import pytest
from django.core.mail.backends.locmem import EmailBackend as LocmemEmailBackend
from django.db import connections
from django.utils import timezone
from freezegun import freeze_time

from content.models import BusinessProposal, ClientEmailCopyRecipient, EmailDeliverySnapshot, EmailLog
from content.services.diagnostic_privacy import email_diagnostic_message
from content.services.email_delivery_service import EmailDeliveryGateway
from content.services.proposal_email_service import ProposalEmailService
from content.tasks import send_proposal_reminder, send_urgency_reminder


@pytest.fixture
def proposal():
    return BusinessProposal.objects.create(
        title='Proposal reminder delivery',
        client_name='Test client',
        client_email='client@example.com',
        status='sent',
    )


def _run_overlapping_reminders(task, proposal_id, monkeypatch):
    both_loaded = Barrier(2, timeout=20)
    first_at_gateway = Event()
    second_finished = Event()
    worker = local()
    template_active = ProposalEmailService._is_template_active
    send = EmailDeliveryGateway.send

    def check_template(template_key):
        active = template_active(template_key)
        both_loaded.wait()
        # Both task instances have loaded the proposal. Let the second
        # attempt reserve while the first has yet to send or mark success.
        if worker.is_second:
            assert first_at_gateway.wait(20), 'First reminder did not reach the gateway'
        return active

    def send_after_second_attempt(*args, **kwargs):
        if not worker.is_second:
            first_at_gateway.set()
            assert second_finished.wait(20), 'Second reminder did not finish'
        return send(*args, **kwargs)

    def run_task(is_second):
        worker.is_second = is_second
        try:
            task.call_local(proposal_id)
        finally:
            connections.close_all()
            if is_second:
                second_finished.set()

    monkeypatch.setattr(ProposalEmailService, '_is_template_active', staticmethod(check_template))
    monkeypatch.setattr(EmailDeliveryGateway, 'send', staticmethod(send_after_second_attempt))
    with ThreadPoolExecutor(max_workers=2) as executor:
        first = executor.submit(run_task, False)
        second = executor.submit(run_task, True)
        first.result(timeout=45)
        second.result(timeout=45)


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize(
    ('task', 'template_key', 'sent_at_field'),
    [
        pytest.param(send_proposal_reminder, 'proposal_reminder', 'reminder_sent_at', id='ordinary'),
        pytest.param(
            send_urgency_reminder, 'proposal_urgency_no_discount', 'urgency_email_sent_at',
            id='urgent',
        ),
    ],
)
@freeze_time('2026-11-01T15:00:00Z')
def test_overlapping_tasks_send_one_proposal_reminder(
    task, template_key, sent_at_field, proposal, mailoutbox, monkeypatch,
):
    copy_email = 'audit@example.com'
    ClientEmailCopyRecipient.objects.create(email=copy_email)

    _run_overlapping_reminders(task, proposal.pk, monkeypatch)

    assert [message.to for message in mailoutbox if message.to] == [[proposal.client_email]]
    assert [message.bcc for message in mailoutbox if message.bcc] == [[copy_email]]
    primary = EmailLog.objects.get(proposal=proposal, delivery_role=EmailLog.DeliveryRole.PRIMARY)
    copy = EmailLog.objects.get(delivery_role=EmailLog.DeliveryRole.COPY)
    snapshot = EmailDeliverySnapshot.objects.get(template_key=template_key)
    assert (primary.recipient, primary.status) == (proposal.client_email, EmailLog.Status.SENT)
    assert (copy.recipient, copy.delivery_id) == (copy_email, snapshot.delivery_id)
    assert primary.delivery_id == snapshot.delivery_id
    proposal.refresh_from_db()
    assert getattr(proposal, sent_at_field) == proposal.last_automated_email_at == timezone.now()

@pytest.mark.django_db
@pytest.mark.parametrize(
    ('send', 'sent_at_field'),
    [
        pytest.param(ProposalEmailService.send_reminder, 'reminder_sent_at', id='ordinary'),
        pytest.param(ProposalEmailService.send_urgency_email, 'urgency_email_sent_at', id='urgent'),
    ],
)
@freeze_time('2026-11-02T15:00:00Z')
def test_stale_reminder_skips_after_persisted_delivery(send, sent_at_field, proposal, mailoutbox):
    sent_at = timezone.now() - timedelta(hours=25)
    BusinessProposal.objects.filter(pk=proposal.pk).update(
        last_automated_email_at=sent_at,
        **{sent_at_field: sent_at},
    )

    assert send(proposal) is False
    assert not mailoutbox
    proposal.refresh_from_db()
    assert proposal.last_automated_email_at == sent_at


@pytest.mark.django_db
def test_automatic_reminders_share_the_proposal_cooldown(proposal, mailoutbox):
    with freeze_time('2026-11-01T15:00:00Z') as clock:
        send_proposal_reminder.call_local(proposal.pk)
        clock.tick(timedelta(hours=24) - timedelta(microseconds=1))
        send_urgency_reminder.call_local(proposal.pk)
        assert len(mailoutbox) == 1

        clock.tick(timedelta(microseconds=1))
        send_urgency_reminder.call_local(proposal.pk)

    assert len(mailoutbox) == 2


@pytest.mark.django_db
def test_different_proposals_reserve_reminders_independently(proposal, mailoutbox):
    other = BusinessProposal.objects.create(
        title='Another proposal reminder delivery',
        client_name='Another test client',
        client_email='other@example.com',
        status='sent',
    )

    send_proposal_reminder.call_local(proposal.pk)
    send_proposal_reminder.call_local(other.pk)

    assert [message.to for message in mailoutbox] == [[proposal.client_email], [other.client_email]]


@pytest.mark.django_db
@pytest.mark.parametrize(
    ('task', 'sent_at_field'),
    [
        pytest.param(send_proposal_reminder, 'reminder_sent_at', id='ordinary'),
        pytest.param(send_urgency_reminder, 'urgency_email_sent_at', id='urgent'),
    ],
)
@freeze_time('2026-11-01T15:00:00Z')
def test_transport_failure_reserves_the_cooldown(task, sent_at_field, proposal):
    with patch.object(LocmemEmailBackend, 'send_messages', side_effect=SMTPException('Test failure')) as send:
        task.call_local(proposal.pk)
        task.call_local(proposal.pk)

    send.assert_called_once()
    failure = EmailLog.objects.get(proposal=proposal, delivery_role=EmailLog.DeliveryRole.PRIMARY)
    assert failure.status == EmailLog.Status.FAILED
    proposal.refresh_from_db()
    assert getattr(proposal, sent_at_field) is None
    assert proposal.last_automated_email_at == timezone.now()


@pytest.mark.django_db
@freeze_time('2026-11-01T15:00:00Z')
def test_manual_discount_send_bypasses_an_active_reservation(proposal, mailoutbox):
    last_sent_at = timezone.now() - timedelta(hours=1)
    proposal.discount_percent = 15
    proposal.last_automated_email_at = last_sent_at
    proposal.urgency_email_sent_at = last_sent_at
    proposal.save(update_fields=['discount_percent', 'last_automated_email_at', 'urgency_email_sent_at'])

    assert ProposalEmailService.send_urgency_email(proposal, force=True) is True
    assert [message.to for message in mailoutbox] == [[proposal.client_email]]
    proposal.refresh_from_db()
    assert proposal.last_automated_email_at == last_sent_at


@pytest.mark.django_db
@pytest.mark.parametrize(
    ('task', 'template_key', 'sent_at_field'),
    [
        pytest.param(send_proposal_reminder, 'proposal_reminder', 'reminder_sent_at', id='ordinary'),
        pytest.param(
            send_urgency_reminder, 'proposal_urgency_no_discount', 'urgency_email_sent_at',
            id='urgent',
        ),
    ],
)
@freeze_time('2026-11-01T15:00:00Z')
def test_rejected_reminder_keeps_one_failed_delivery(
    task, template_key, sent_at_field, proposal, mailoutbox,
):
    ClientEmailCopyRecipient.objects.create(email='audit@example.com')

    with patch.object(LocmemEmailBackend, 'send_messages', return_value=0) as transport:
        task.call_local(proposal.pk)

    transport.assert_called_once()
    assert not mailoutbox
    primary = EmailLog.objects.get(
        template_key=template_key, recipient=proposal.client_email,
        delivery_role=EmailLog.DeliveryRole.PRIMARY,
    )
    assert (primary.status, primary.error_message) == (
        EmailLog.Status.FAILED, email_diagnostic_message('email_backend_rejected'),
    )
    assert primary.proposal_id == proposal.pk
    snapshot = EmailDeliverySnapshot.objects.get(template_key=template_key)
    assert (primary.snapshot_id, primary.delivery_id) == (snapshot.pk, snapshot.delivery_id)
    assert not EmailLog.objects.filter(template_key=template_key, delivery_role=EmailLog.DeliveryRole.COPY).exists()
    proposal.refresh_from_db()
    assert (getattr(proposal, sent_at_field), proposal.last_automated_email_at) == (None, timezone.now())


@pytest.mark.django_db
@pytest.mark.parametrize(
    ('task', 'sent_at_field'),
    [
        pytest.param(send_proposal_reminder, 'reminder_sent_at', id='ordinary'),
        pytest.param(send_urgency_reminder, 'urgency_email_sent_at', id='urgent'),
    ],
)
def test_rejected_reminder_can_retry_at_cooldown_boundary(task, sent_at_field, proposal, mailoutbox):
    """Only the attempt at the boundary reaches the transport after rejection."""
    copy_email = 'audit@example.com'
    ClientEmailCopyRecipient.objects.create(email=copy_email)
    with freeze_time('2026-11-01T15:00:00Z') as clock:
        with patch.object(LocmemEmailBackend, 'send_messages', return_value=0):
            task.call_local(proposal.pk)
        clock.tick(timedelta(hours=24) - timedelta(microseconds=1))
        task.call_local(proposal.pk)
        assert not mailoutbox

        clock.tick(timedelta(microseconds=1))
        retry_at = timezone.now()
        task.call_local(proposal.pk)
        task.call_local(proposal.pk)

    assert [message.to for message in mailoutbox if message.to] == [[proposal.client_email]]
    assert [message.bcc for message in mailoutbox if message.bcc] == [[copy_email]]
    failed, accepted = EmailLog.objects.filter(
        proposal=proposal, delivery_role=EmailLog.DeliveryRole.PRIMARY,
    ).order_by('pk')
    assert (failed.status, accepted.status) == (EmailLog.Status.FAILED, EmailLog.Status.SENT)
    assert failed.delivery_id != accepted.delivery_id
    copy = EmailLog.objects.get(delivery_role=EmailLog.DeliveryRole.COPY)
    assert (copy.recipient, copy.delivery_id) == (copy_email, accepted.delivery_id)
    proposal.refresh_from_db()
    assert getattr(proposal, sent_at_field) == proposal.last_automated_email_at == retry_at
