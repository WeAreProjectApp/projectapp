"""Password recovery gives any address the same answer, and leaves the email to the worker."""
from datetime import UTC, datetime

import pytest
from django.contrib.auth import get_user_model
from django.core import mail
from django.db import connection
from django.test.utils import CaptureQueriesContext
from freezegun import freeze_time
from rest_framework_simplejwt.tokens import AccessToken

from accounts import tasks_access
from accounts.models import UserProfile, VerificationCode
from accounts.services.access import revoke
from accounts.tests.test_password_reset import (
    locmem_mailer as locmem_mailer,  # noqa: PLC0414
)

User = get_user_model()
pytestmark = pytest.mark.django_db

REQUEST_URL = '/api/accounts/password-reset/request/'
VERIFY_URL = '/api/accounts/password-reset/verify-code/'
ACTIVE, UNKNOWN, DISABLED, WITHOUT_PROFILE = ADDRESSES = (
    'active@example.com', 'nobody@example.com', 'closed@example.com', 'orphan@example.com',
)


@pytest.fixture
def account():
    """The only one of the four addresses that can recover its password."""
    active, disabled, _ = (
        User.objects.create_user(username=email, email=email, password='OldPass123!')
        for email in (ACTIVE, DISABLED, WITHOUT_PROFILE)
    )
    for user in (active, disabled):
        UserProfile.objects.create(user=user, role=UserProfile.ROLE_CLIENT, is_onboarded=True)
    User.objects.filter(pk=disabled.pk).update(is_active=False)
    return active


def ask(client, email):
    response = client.post(REQUEST_URL, {'email': email}, format='json')
    assert response.status_code == 200
    return response.json()['reset_request_token']


def send_code(client, token, code='no-one'):
    response = client.post(VERIFY_URL, {'reset_request_token': token, 'code': code}, format='json')
    return response.status_code, response.json()


def queries_of(action, *args):
    with CaptureQueriesContext(connection) as captured:
        action(*args)
    return len(captured)


def test_any_address_gets_the_same_token(api_client, account):
    """Fails if a claim, its length, or whether it repeats, depends on the account."""
    with freeze_time('2026-12-24 10:00:00'):
        pairs = [(ask(api_client, email), ask(api_client, email)) for email in ADDRESSES]
    claims = [[AccessToken(token, verify=False).payload for token in pair] for pair in pairs]
    repeated = [{name for name in first if first[name] == second[name]} for first, second in claims]

    assert len({len(token) for pair in pairs for token in pair}) == 1
    assert len({tuple(payload) for pair in claims for payload in pair}) == 1
    assert repeated == [{'token_type', 'exp', 'iat', 'purpose', 'email'}] * 4
    assert [first['email'] for first, _ in claims] == list(ADDRESSES)


def test_a_request_does_the_same_work_for_any_address(api_client, account, monkeypatch):
    """Fails if the answer waits for something, such as the email, that only an account has."""
    queued = []
    monkeypatch.setattr(tasks_access, 'deliver_password_reset_code', queued.append, raising=False)

    queries = [queries_of(ask, api_client, email) for email in ADDRESSES]

    assert len(set(queries)) == 1
    assert queued == [account.pk, None, None, None]
    assert (len(mail.outbox), VerificationCode.objects.count()) == (0, 0)


def test_a_wrong_code_gets_one_answer_for_any_address(api_client, account):
    """Fails if the attempts that are left, or their end, tell an account apart."""
    tokens = [ask(api_client, email) for email in ADDRESSES]

    answers = [send_code(api_client, token) for token in tokens for _ in range(6)]

    assert answers == [(400, {'detail': 'invalid_code'})] * 24
    assert VerificationCode.objects.get(user=account).attempts == 5


def test_a_code_is_checked_with_the_same_work_for_any_address(api_client, account):
    """Fails if an address without account takes a shorter path."""
    tokens = [ask(api_client, email) for email in ADDRESSES]

    queries = [queries_of(send_code, api_client, token) for token in tokens]

    assert len(set(queries)) == 1


@pytest.mark.parametrize('change', [
    {'expires_at': datetime(2026, 1, 1, tzinfo=UTC)}, {'attempts': 5}, {'is_used': True},
], ids=['expired', 'out-of-attempts', 'used'])
def test_the_right_code_gets_that_answer_once_it_stops_working(api_client, account, change):
    """Fails if the answer explains what happened to the code."""
    token = ask(api_client, ACTIVE)
    otp = VerificationCode.objects.get(user=account)
    VerificationCode.objects.filter(pk=otp.pk).update(**change)

    assert send_code(api_client, token, otp.code) == (400, {'detail': 'invalid_code'})


def test_a_request_is_void_once_the_access_of_its_account_changes(api_client, account):
    """Fails if the token of a request outlives the access it was made with."""
    before = ask(api_client, ACTIVE)
    revoke(account)
    after = ask(api_client, ACTIVE)
    code = VerificationCode.objects.get(user=account).code

    assert send_code(api_client, before, code) == (400, {'detail': 'invalid_code'})
    assert send_code(api_client, after, code)[0] == 200


def test_the_worker_only_writes_to_an_account_that_can_use_the_code(account):
    """Fails if a request without account, or one disabled since then, gets an email."""
    deliver = tasks_access.deliver_password_reset_code.call_local
    User.objects.filter(pk=account.pk).update(is_active=False)
    deliver(None)
    deliver(account.pk)
    codes_while_disabled = VerificationCode.objects.count()
    User.objects.filter(pk=account.pk).update(is_active=True)
    deliver(account.pk)

    assert codes_while_disabled == 0
    assert [message.to for message in mail.outbox] == [[ACTIVE]]
