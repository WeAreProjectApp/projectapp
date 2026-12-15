"""Tests for discount sends, configured client copies and automations."""
from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch

import pytest
from django.core.mail.backends.locmem import EmailBackend as LocmemEmailBackend
from django.urls import reverse
from django.utils import timezone
from freezegun import freeze_time

from content.models import BusinessProposal, ClientEmailCopyRecipient, EmailLog
from content.services.diagnostic_privacy import email_diagnostic_message
from content.services.proposal_email_service import ProposalEmailService

pytestmark = pytest.mark.django_db


def _proposal(**kwargs):
    defaults = dict(
        title='Discount Proposal',
        client_name='Ana Cliente',
        client_email='ana@test.com',
        language='es',
        total_investment=Decimal('5000000'),
        currency='COP',
        status='sent',
        expires_at=timezone.now() + timezone.timedelta(days=10),
        discount_percent=15,
    )
    defaults.update(kwargs)
    return BusinessProposal.objects.create(**defaults)


class TestSendDiscountOfferEndpoint:
    def _url(self, proposal):
        return reverse('send-discount-offer', kwargs={'proposal_id': proposal.id})

    @patch(
        'content.services.proposal_email_service.ProposalEmailService.send_urgency_email',
        return_value=True,
    )
    def test_success_calls_service_with_force(self, mock_send, admin_client):
        proposal = _proposal()
        resp = admin_client.post(self._url(proposal), format='json')

        assert resp.status_code == 200
        mock_send.assert_called_once()
        _, kwargs = mock_send.call_args
        assert kwargs.get('force') is True

    def test_400_when_no_discount(self, admin_client):
        proposal = _proposal(discount_percent=0)
        resp = admin_client.post(self._url(proposal), format='json')

        assert resp.status_code == 400
        assert 'descuento' in resp.json()['error'].lower()

    def test_400_when_no_client_email(self, admin_client):
        proposal = _proposal(client_email='')
        resp = admin_client.post(self._url(proposal), format='json')

        assert resp.status_code == 400

    def test_requires_admin(self, api_client):
        proposal = _proposal()
        resp = api_client.post(self._url(proposal), format='json')

        assert resp.status_code in (401, 403)

    @freeze_time('2026-11-01T15:00:00Z')
    def test_transport_acceptance_allows_manual_offer_during_cooldown(self, admin_client, mailoutbox):
        last_sent_at = timezone.now() - timedelta(hours=1)
        proposal = _proposal(last_automated_email_at=last_sent_at)
        copy_email = 'audit@example.com'
        ClientEmailCopyRecipient.objects.create(email=copy_email)

        response = admin_client.post(self._url(proposal), format='json')

        assert response.status_code == 200
        assert [message.to for message in mailoutbox if message.to] == [[proposal.client_email]]
        assert [message.bcc for message in mailoutbox if message.bcc] == [[copy_email]]
        primary = EmailLog.objects.get(proposal=proposal, delivery_role=EmailLog.DeliveryRole.PRIMARY)
        copy = EmailLog.objects.get(proposal=proposal, delivery_role=EmailLog.DeliveryRole.COPY)
        assert copy.delivery_id == primary.delivery_id
        proposal.refresh_from_db()
        assert proposal.urgency_email_sent_at == timezone.now()
        assert proposal.last_automated_email_at == last_sent_at

    @freeze_time('2026-11-01T15:00:00Z')
    def test_transport_rejection_returns_the_manual_offer_error(self, admin_client, mailoutbox):
        last_sent_at = timezone.now() - timedelta(hours=1)
        proposal = _proposal(
            last_automated_email_at=last_sent_at, urgency_email_sent_at=last_sent_at,
        )
        with patch.object(LocmemEmailBackend, 'send_messages', return_value=0):
            response = admin_client.post(self._url(proposal), format='json')

        assert response.status_code == 500
        assert response.json()['error'] == 'Error al enviar el correo. Intenta de nuevo.'
        assert not mailoutbox
        primary = EmailLog.objects.get(proposal=proposal, delivery_role=EmailLog.DeliveryRole.PRIMARY)
        assert (primary.status, primary.error_message) == (
            EmailLog.Status.FAILED, email_diagnostic_message('email_backend_rejected'),
        )
        proposal.refresh_from_db()
        assert proposal.urgency_email_sent_at == proposal.last_automated_email_at == last_sent_at



class TestClientEmailCopy:
    def test_reminder_sends_configured_hidden_copy(self, mailoutbox):
        ClientEmailCopyRecipient.objects.create(email='audit@projectapp.co')
        proposal = _proposal(discount_percent=0)  # plain reminder, no discount

        ProposalEmailService.send_reminder(proposal)

        assert len(mailoutbox) == 2
        copy_message = mailoutbox[1]
        assert copy_message.to == []
        assert copy_message.bcc == ['audit@projectapp.co']

    def test_reminder_history_links_copy_to_primary_delivery(self, mailoutbox):
        ClientEmailCopyRecipient.objects.create(email='audit@projectapp.co')
        proposal = _proposal(discount_percent=0)

        ProposalEmailService.send_reminder(proposal)

        primary = EmailLog.objects.get(
            delivery_role=EmailLog.DeliveryRole.PRIMARY,
        )
        copy_log = EmailLog.objects.get(
            delivery_role=EmailLog.DeliveryRole.COPY,
        )

        assert copy_log.delivery_id == primary.delivery_id
        assert copy_log.recipient == 'audit@projectapp.co'


class TestAutomationsDefault:
    def test_new_proposal_has_automations_enabled(self):
        proposal = BusinessProposal.objects.create(title='Fresh', client_name='X')
        assert proposal.automations_paused is False
