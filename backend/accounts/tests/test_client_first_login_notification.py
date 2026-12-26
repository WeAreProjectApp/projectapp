"""Tests for the first-login client-flow notification.

`send_client_first_login_notification` fires from verify_view on a client's
initial onboarding. It notifies project admins in-app and emails the team,
best-effort (never raises). The email_validated / document_signed events are
covered in test_client_documents.py; this closes the first_login gap.
"""
from unittest.mock import patch

import pytest

from accounts.models import Notification, VerificationCode
from accounts.services.client_flow_notifications import (
    send_client_first_login_notification,
)
from accounts.services.tokens import get_verification_token_for_user

pytestmark = pytest.mark.django_db


def test_first_login_is_notified_once_it_is_saved(
    api_client, client_user, django_capture_on_commit_callbacks,
):
    """Fails if the team is not told, or is told before the login is saved."""
    client_user.profile.is_onboarded = False
    client_user.profile.save(update_fields=['is_onboarded'])
    code = VerificationCode.create_for_user(client_user)
    token = get_verification_token_for_user(client_user)

    with patch('accounts.tasks.notify_team_client_first_login_task') as task:
        with django_capture_on_commit_callbacks(execute=True):
            response = api_client.post(
                '/api/accounts/verify/',
                {'code': code.code, 'new_password': 'NewPassword123!'},
                HTTP_AUTHORIZATION=f'Bearer {token}',
            )
            task.assert_not_called()

    assert response.status_code == 200
    task.assert_called_once_with(client_user.id)


def test_first_login_notifies_admins_and_emails_team(
    client_user, admin_user, project, mailoutbox,
):
    send_client_first_login_notification(client_user.id)

    assert Notification.objects.filter(
        user=admin_user, type=Notification.TYPE_GENERAL,
    ).exists()
    assert len(mailoutbox) == 1  # team milestone email


def test_first_login_returns_false_for_unknown_user(mailoutbox):
    result = send_client_first_login_notification(999999)

    assert result is False
    assert len(mailoutbox) == 0
