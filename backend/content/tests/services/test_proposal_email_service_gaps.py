"""Tests targeting uncovered branches in proposal_email_service.py.

Covers: _get_notification_recipients list/fallback branches,
_check_cooldown cooldown-active path and two emails at the same time,
reminders the mail server did not take, _build_platform_context with deliverable,
send_finished_confirmation, send_magic_link_email,
send_documents_to_client (template disabled + fallback),
send_standalone_branded_email.
"""
from decimal import Decimal
from unittest.mock import patch

import pytest
from django.test import override_settings
from django.utils import timezone
from freezegun import freeze_time

from content.models import BusinessProposal, EmailLog
from content.services.proposal_email_service import ProposalEmailService
from content.tests.email_stubs import stub_email_message

pytestmark = pytest.mark.django_db

SMTP = 'content.services.email_delivery_service.EmailMessage.send'


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def proposal(db):
    return BusinessProposal.objects.create(
        title='Gap Test Proposal',
        client_name='Gap Client',
        client_email='gapclient@example.com',
        language='es',
        total_investment=Decimal('8000000'),
        currency='COP',
        status='sent',
        expires_at=timezone.now() + timezone.timedelta(days=7),
        discount_percent=10,
    )


@pytest.fixture
def no_email_proposal(db):
    return BusinessProposal.objects.create(
        title='No Email',
        client_name='No Email Client',
        client_email='',
        status='sent',
    )


# ===========================================================================
# _get_notification_recipients
# ===========================================================================

class TestGetNotificationRecipients:
    @override_settings(NOTIFICATION_EMAILS=['admin@a.com', 'ops@b.com'])
    def test_returns_list_when_setting_is_a_list(self):
        result = ProposalEmailService._get_notification_recipients()

        assert 'admin@a.com' in result
        assert 'ops@b.com' in result

    @override_settings(NOTIFICATION_EMAILS=None, NOTIFICATION_EMAIL=None)
    def test_returns_fallback_email_when_no_setting_configured(self):
        result = ProposalEmailService._get_notification_recipients()

        assert result == ['team@projectapp.co']


# ===========================================================================
# _check_cooldown
# ===========================================================================

class TestCheckCooldown:
    @freeze_time('2026-03-01 12:00:00')
    def test_returns_false_when_within_cooldown_period(self, proposal):
        # Set last_automated_email_at to 1 hour ago (within 24-hour cooldown)
        proposal.last_automated_email_at = timezone.now() - timezone.timedelta(hours=1)
        proposal.save()

        result = ProposalEmailService._check_cooldown(proposal)

        assert result is False

    @freeze_time('2026-03-01 12:00:00')
    def test_returns_true_and_updates_timestamp_when_cooldown_passed(self, proposal):
        # Set last_automated_email_at to 25 hours ago (outside cooldown)
        proposal.last_automated_email_at = timezone.now() - timezone.timedelta(hours=25)
        proposal.save()

        result = ProposalEmailService._check_cooldown(proposal)

        assert result is True
        proposal.refresh_from_db()
        assert proposal.last_automated_email_at == timezone.now()

    @pytest.mark.parametrize('email', [
        'send_reminder', 'send_urgency_email',
        'send_abandonment_followup', 'send_investment_interest_followup',
    ])
    def test_two_automated_emails_of_the_same_reading_deliver_one(self, email, proposal, mailoutbox):
        # Bug caught: two tasks read the proposal before either of them sends, and the client gets both emails.
        overtaken = BusinessProposal.objects.get(pk=proposal.pk)
        first_left = ProposalEmailService.send_reminder(proposal)

        second_left = getattr(ProposalEmailService, email)(overtaken)

        assert (first_left, second_left) == (True, False)
        assert len(mailoutbox) == 1


# ===========================================================================
# Reminders — only what the mail server took counts as sent
# ===========================================================================

class TestReminderDelivery:
    @pytest.mark.parametrize(('email', 'date'), [
        ('send_reminder', 'reminder_sent_at'),
        ('send_urgency_email', 'urgency_email_sent_at'),
    ])
    @freeze_time('2026-03-01 12:00:00')
    def test_a_reminder_the_server_did_not_take_can_be_tried_again(self, email, date, proposal, mailoutbox):
        # Bug caught: it stays as sent, in the proposal and in the history, and the client never gets it.
        send = getattr(ProposalEmailService, email)
        previous = timezone.now() - timezone.timedelta(days=3)
        proposal.last_automated_email_at = previous
        proposal.save(update_fields=['last_automated_email_at'])

        with patch(SMTP, return_value=0):
            taken = send(proposal)

        proposal.refresh_from_db()
        history = EmailLog.objects.get()
        assert taken is False
        assert (getattr(proposal, date), proposal.last_automated_email_at) == (None, previous)
        assert (history.status, history.error_message) == ('failed', 'El backend de correo no aceptó el envío.')
        assert 'Gap Client' in history.subject
        assert send(proposal) is True
        assert len(mailoutbox) == 1

    def test_a_reminder_that_left_never_counts_as_failed(self, proposal, mailoutbox):
        # Bug caught: its date is not saved, the history says that it failed, and a retry sends the client a second one.
        save = BusinessProposal.save

        def save_without_the_date(row, *args, **kwargs):
            if 'reminder_sent_at' in (kwargs.get('update_fields') or ()):
                raise RuntimeError('date not saved')
            return save(row, *args, **kwargs)

        with patch.object(BusinessProposal, 'save', save_without_the_date):
            left = ProposalEmailService.send_reminder(proposal)

        assert left is True
        assert EmailLog.objects.get().status == 'sent'
        assert len(mailoutbox) == 1

    def test_a_reminder_without_an_answer_keeps_its_turn(self, proposal, mailoutbox):
        # Bug caught: only the answer was lost, the next try does not wait, and the client gets the reminder twice.
        with patch(SMTP, side_effect=TimeoutError('no answer')):
            ProposalEmailService.send_reminder(proposal)

        sent_again = ProposalEmailService.send_reminder(BusinessProposal.objects.get(pk=proposal.pk))

        assert sent_again is False
        assert mailoutbox == []


# ===========================================================================
# _build_platform_context — deliverable present
# ===========================================================================

class TestBuildPlatformContextWithDeliverable:
    def test_includes_project_name_and_deliverable_title_when_deliverable_set(
        self, proposal, admin_user,
    ):
        from accounts.models import Deliverable, Project, UserProfile
        from django.contrib.auth import get_user_model
        from django.core.files.base import ContentFile

        User = get_user_model()
        client = User.objects.create_user(
            username='platclient@x.com', email='platclient@x.com', password='pass1!',
        )
        UserProfile.objects.create(user=client, role=UserProfile.ROLE_CLIENT, is_onboarded=True)
        project = Project.objects.create(
            name='Platform Project', client=client, status=Project.STATUS_ACTIVE,
        )
        d = Deliverable.objects.create(
            project=project, title='API Module',
            category=Deliverable.CATEGORY_DOCUMENTS,
            file=ContentFile(b'pdf', name='api.pdf'),
            uploaded_by=admin_user,
        )
        proposal.deliverable = d
        proposal.save()

        ctx = ProposalEmailService._build_platform_context(proposal)

        assert ctx['project_name'] == 'Platform Project'
        assert ctx['deliverable_title'] == 'API Module'


@pytest.fixture
def admin_user(db):
    from accounts.models import UserProfile
    from django.contrib.auth import get_user_model
    User = get_user_model()
    u = User.objects.create_user(
        username='admin@gaps.com', email='admin@gaps.com', password='adminpass1!',
    )
    UserProfile.objects.create(user=u, role=UserProfile.ROLE_ADMIN, is_onboarded=True)
    return u


# ===========================================================================
# send_finished_confirmation
# ===========================================================================

class TestSendFinishedConfirmation:
    @patch('content.services.proposal_email_service.EmailMultiAlternatives')
    @patch('content.services.proposal_email_service.render_to_string', return_value='html')
    def test_sends_finished_email_successfully(self, mock_render, mock_email_cls, proposal):
        mock_email = stub_email_message()
        mock_email_cls.return_value = mock_email

        result = ProposalEmailService.send_finished_confirmation(proposal)

        assert result is True
        mock_email.send.assert_called_once()

    def test_returns_false_when_no_client_email(self, no_email_proposal):
        result = ProposalEmailService.send_finished_confirmation(no_email_proposal)

        assert result is False

    @patch('content.services.proposal_email_service.render_to_string', side_effect=Exception('render fail'))
    def test_returns_false_on_exception(self, mock_render, proposal):
        result = ProposalEmailService.send_finished_confirmation(proposal)

        assert result is False


# ===========================================================================
# send_magic_link_email
# ===========================================================================

class TestSendMagicLinkEmail:
    def test_returns_false_when_proposals_list_is_empty(self):
        result = ProposalEmailService.send_magic_link_email('user@x.com', [])

        assert result is False

    def test_sends_magic_link_with_one_proposal(self, proposal, mailoutbox):
        result = ProposalEmailService.send_magic_link_email(
            'user@x.com', [proposal],
        )

        assert result is True
        assert len(mailoutbox) == 1
        assert mailoutbox[0].to == ['user@x.com']
        assert proposal.title in mailoutbox[0].body

    def test_sends_magic_link_with_multiple_proposals(self, proposal, db, mailoutbox):
        second = BusinessProposal.objects.create(
            title='Second Proposal',
            client_name='Gap Client',
            client_email='gapclient@example.com',
            status='sent',
        )
        result = ProposalEmailService.send_magic_link_email(
            'user@x.com', [proposal, second],
        )

        assert result is True
        assert len(mailoutbox) == 1
        assert mailoutbox[0].to == ['user@x.com']
        assert proposal.title in mailoutbox[0].body
        assert second.title in mailoutbox[0].body

    @patch('content.services.proposal_email_service.EmailMultiAlternatives.send', side_effect=Exception('smtp error'))
    def test_returns_false_on_send_exception(self, mock_send, proposal):
        result = ProposalEmailService.send_magic_link_email('user@x.com', [proposal])

        assert result is False
        mock_send.assert_called_once()


# ===========================================================================
# send_documents_to_client — template disabled + fallback content
# ===========================================================================

class TestSendDocumentsToClient:
    def test_returns_false_when_no_client_email(self, no_email_proposal):
        result = ProposalEmailService.send_documents_to_client(
            no_email_proposal, attachments=[],
        )

        assert result is False

    @patch('content.services.proposal_email_service.ProposalEmailService._is_template_active', return_value=False)
    def test_returns_false_when_template_disabled(self, mock_active, proposal):
        result = ProposalEmailService.send_documents_to_client(
            proposal, attachments=[],
        )

        assert result is False

    @patch('content.services.proposal_email_service.EmailMultiAlternatives')
    @patch('content.services.proposal_email_service.render_to_string', return_value='html')
    def test_uses_fallback_content_when_fields_missing(
        self, mock_render, mock_email_cls, proposal,
    ):
        mock_email = stub_email_message()
        mock_email_cls.return_value = mock_email

        # Call with no subject, greeting, body, or footer — triggers fallback
        result = ProposalEmailService.send_documents_to_client(
            proposal,
            attachments=[],
            subject=None,
            greeting=None,
            body=None,
            footer=None,
        )

        assert result is True
        assert mock_render.call_count == 2
        mock_email_cls.assert_called_once()
        mock_email.send.assert_called_once_with()

    @patch('content.services.proposal_email_service.EmailMultiAlternatives')
    @patch('content.services.proposal_email_service.render_to_string', return_value='html')
    def test_uses_provided_content_when_all_fields_given(
        self, mock_render, mock_email_cls, proposal,
    ):
        mock_email = stub_email_message()
        mock_email_cls.return_value = mock_email

        result = ProposalEmailService.send_documents_to_client(
            proposal,
            attachments=[],
            subject='Custom Subject',
            greeting='Hi Client',
            body='Here are your docs.',
            footer='Thanks!',
        )

        assert result is True
        assert mock_render.call_count == 2
        mock_email_cls.assert_called_once()
        mock_email.send.assert_called_once_with()


# ===========================================================================
# send_standalone_branded_email
# ===========================================================================

class TestSendStandaloneBrandedEmail:
    @patch('content.services.proposal_email_service.EmailMultiAlternatives')
    @patch('content.services.proposal_email_service.render_to_string', return_value='html')
    def test_sends_standalone_branded_email(self, mock_render, mock_email_cls):
        mock_email = stub_email_message()
        mock_email_cls.return_value = mock_email

        result = ProposalEmailService.send_standalone_branded_email(
            recipient_email='recipient@x.com',
            subject='Test Subject',
            greeting='Hello there',
            sections=[{'heading': 'Section', 'content': 'Body text.'}],
            footer='Footer text',
        )

        assert result is True
        assert mock_render.call_count == 2
        mock_email_cls.assert_called_once()
        mock_email.send.assert_called_once_with()


# ===========================================================================
# _check_cooldown return False in automated email functions
# ===========================================================================

class TestCheckCooldownReturnInEmailFunctions:
    @patch('content.services.proposal_email_service.ProposalEmailService._check_cooldown', return_value=False)
    def test_reminder_returns_false_when_cooldown_active(self, mock_cooldown, proposal):
        result = ProposalEmailService.send_reminder(proposal)

        assert result is False

    @patch('content.services.proposal_email_service.ProposalEmailService._check_cooldown', return_value=False)
    def test_urgency_returns_false_when_cooldown_active(self, mock_cooldown, proposal):
        result = ProposalEmailService.send_urgency_email(proposal)

        assert result is False

    @patch('content.services.proposal_email_service.ProposalEmailService._check_cooldown', return_value=False)
    def test_abandonment_followup_returns_false_when_cooldown_active(self, mock_cooldown, proposal):
        """send_abandonment_followup returns False when cooldown is active (line 1076)."""
        result = ProposalEmailService.send_abandonment_followup(proposal)

        assert result is False

    @patch('content.services.proposal_email_service.ProposalEmailService._check_cooldown', return_value=False)
    def test_investment_interest_followup_returns_false_when_cooldown_active(self, mock_cooldown, proposal):
        """send_investment_interest_followup returns False when cooldown is active (line 1152)."""
        result = ProposalEmailService.send_investment_interest_followup(proposal)

        assert result is False


# ===========================================================================
# send_finished_confirmation — template disabled
# ===========================================================================

class TestSendFinishedConfirmationTemplateDisabled:
    @patch('content.services.proposal_email_service.ProposalEmailService._is_template_active', return_value=False)
    def test_returns_false_when_template_disabled(self, mock_active, proposal):
        """send_finished_confirmation returns False when template is disabled (lines 673-674)."""
        result = ProposalEmailService.send_finished_confirmation(proposal)

        assert result is False
