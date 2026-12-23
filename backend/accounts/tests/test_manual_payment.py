"""Tests for the manual payment registration endpoint."""
from datetime import date
from unittest.mock import Mock

import pytest
from django.contrib.auth import get_user_model
from freezegun import freeze_time
from rest_framework.test import APIClient

from accounts.models import (
    HostingSubscription,
    Payment,
    PaymentHistory,
    Project,
    UserProfile,
)
from accounts.services.project_phases import add_phase
from accounts.services.tokens import get_tokens_for_user
from accounts.tasks import auto_charge_due_subscriptions
from accounts.views import _handle_payment_approved

User = get_user_model()
pytestmark = pytest.mark.django_db


@pytest.fixture
def admin_user(db):
    u = User.objects.create_user(
        username='admin@example.com', email='admin@example.com', password='x',
    )
    UserProfile.objects.create(user=u, role='admin', is_onboarded=True, profile_completed=True)
    return u


@pytest.fixture
def client_user(db):
    user = User.objects.create_user(
        username='client@example.com', email='client@example.com', password='x',
    )
    UserProfile.objects.create(user=user, role=UserProfile.ROLE_CLIENT, is_onboarded=True)
    return user


@pytest.fixture
def project(client_user):
    return Project.objects.create(name='Test project', client=client_user)


@pytest.fixture
def authed_client(admin_user):
    tokens = get_tokens_for_user(admin_user)
    c = APIClient()
    c.credentials(HTTP_AUTHORIZATION=f'Bearer {tokens["access"]}')
    return c


MANUAL_URL = '/api/accounts/projects/{}/payments/manual/'


def test_register_manual_creates_subscription_and_payment(authed_client, project):
    resp = authed_client.post(
        MANUAL_URL.format(project.id),
        {
            'frequency': 'semiannual',
            'amount': '1200000',
            'billing_period_start': '2026-03-01',
            'description': 'Transferencia Bancolombia',
        },
        format='json',
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data['status'] == 'paid'
    assert data['amount'] == '1200000.00'
    assert data['billing_period_start'] == '2026-03-01'
    assert data['billing_period_end'] == '2026-08-31'

    sub = HostingSubscription.objects.get(project=project)
    assert sub.status == HostingSubscription.STATUS_ACTIVE
    assert sub.plan == HostingSubscription.PLAN_SEMIANNUAL
    assert str(sub.next_billing_date) == '2026-09-01'


def test_register_manual_payment_creates_history_with_manual_source(authed_client, project):
    authed_client.post(
        MANUAL_URL.format(project.id),
        {'frequency': 'quarterly', 'amount': '200000', 'billing_period_start': '2026-04-01'},
        format='json',
    )
    payment = Payment.objects.get(subscription__project=project)
    history = PaymentHistory.objects.get(payment=payment)
    assert history.source == PaymentHistory.SOURCE_MANUAL
    assert history.to_status == Payment.STATUS_PAID


def test_register_manual_quarterly_period_end(authed_client, project):
    resp = authed_client.post(
        MANUAL_URL.format(project.id),
        {'frequency': 'quarterly', 'amount': '600000', 'billing_period_start': '2026-01-01'},
        format='json',
    )
    assert resp.status_code == 201
    assert resp.json()['billing_period_end'] == '2026-03-31'


def test_register_manual_on_existing_subscription_extends_next_billing(authed_client, project):
    sub = HostingSubscription.objects.create(
        project=project,
        plan=HostingSubscription.PLAN_MONTHLY,
        base_monthly_amount=200000,
        discount_percent=0,
        effective_monthly_amount=200000,
        billing_amount=200000,
        status=HostingSubscription.STATUS_ACTIVE,
        start_date='2026-03-01',
        next_billing_date='2026-04-01',
    )
    authed_client.post(
        MANUAL_URL.format(project.id),
        {'frequency': 'semiannual', 'amount': '1200000', 'billing_period_start': '2026-04-01'},
        format='json',
    )
    sub.refresh_from_db()
    assert str(sub.next_billing_date) == '2026-10-01'


def test_register_manual_rejects_non_admin(project, client_user):
    tokens = get_tokens_for_user(client_user)
    c = APIClient()
    c.credentials(HTTP_AUTHORIZATION=f'Bearer {tokens["access"]}')
    resp = c.post(
        MANUAL_URL.format(project.id),
        {'frequency': 'monthly', 'amount': '200000', 'billing_period_start': '2026-04-01'},
        format='json',
    )
    assert resp.status_code == 403


def test_register_manual_rejects_missing_fields(authed_client, project):
    resp = authed_client.post(
        MANUAL_URL.format(project.id),
        {'frequency': 'quarterly'},
        format='json',
    )
    assert resp.status_code == 400


def test_register_manual_rejects_invalid_frequency(authed_client, project):
    resp = authed_client.post(
        MANUAL_URL.format(project.id),
        {'frequency': 'weekly', 'amount': '100000', 'billing_period_start': '2026-04-01'},
        format='json',
    )
    assert resp.status_code == 400


@pytest.fixture
def admin_client(admin_user):
    """Authenticate without a dated token, so a test can move the clock."""
    client = APIClient()
    client.force_authenticate(admin_user)
    return client


@pytest.fixture
def open_charge(project):
    """An active quarterly subscription with a stored card and its April charge still open."""
    subscription = HostingSubscription.objects.create(
        project=project, plan=HostingSubscription.PLAN_QUARTERLY,
        base_monthly_amount=200000, discount_percent=0, effective_monthly_amount=200000,
        billing_amount=600000, status=HostingSubscription.STATUS_ACTIVE,
        start_date=date(2026, 1, 1), next_billing_date=date(2026, 4, 1),
        wompi_payment_source_id='3891',
    )
    return Payment.objects.create(
        subscription=subscription, amount=600000, due_date=date(2026, 4, 1),
        billing_period_start=date(2026, 4, 1), billing_period_end=date(2026, 6, 30),
    )


def register(client, charge, *, start='2026-04-01', frequency='quarterly'):
    return client.post(
        MANUAL_URL.format(charge.subscription.project_id),
        {'frequency': frequency, 'amount': '600000', 'billing_period_start': start},
        format='json',
    )


def next_charge(charge):
    """Return the only charge of the subscription that is waiting to be paid."""
    return Payment.objects.get(
        subscription_id=charge.subscription_id, status=Payment.STATUS_PENDING, is_archived=False,
    )


@pytest.mark.parametrize('open_status', ['pending', 'overdue', 'failed', 'processing'])
def test_manual_payment_settles_the_open_charge_of_its_period(admin_client, open_charge, open_status):
    """Fails if the charge of a period paid by hand stays open or the renewal stops there."""
    Payment.objects.filter(pk=open_charge.pk).update(status=open_status)

    response = register(admin_client, open_charge)

    assert response.status_code == 201
    open_charge.refresh_from_db()
    assert open_charge.status == Payment.STATUS_VOIDED
    assert open_charge.is_archived is True
    change = open_charge.history.get(to_status=Payment.STATUS_VOIDED)
    assert change.source == PaymentHistory.SOURCE_MANUAL
    assert change.metadata == {'settled_by_payment_id': response.json()['id']}
    upcoming = next_charge(open_charge)
    assert upcoming.billing_period_start == date(2026, 7, 1)
    assert upcoming.billing_period_end == date(2026, 9, 30)
    assert upcoming.amount == 600000
    assert open_charge.subscription.next_billing_date == date(2026, 7, 1)


def test_daily_charge_skips_a_period_paid_by_hand(admin_client, open_charge, monkeypatch):
    """Fails if the stored card is charged for a period already registered as paid."""
    provider = Mock()
    monkeypatch.setattr('accounts.services.wompi.charge_with_payment_source', provider)
    register(admin_client, open_charge)

    with freeze_time('2026-04-10 12:00:00'):
        result = auto_charge_due_subscriptions.call_local()

    assert result == {'charged': 0, 'failed': 0}
    provider.assert_not_called()


def test_manual_payment_activates_a_subscription_waiting_for_its_first_charge(admin_client, open_charge):
    """Fails if a first charge paid by hand leaves the subscription pending or without renewal."""
    HostingSubscription.objects.filter(pk=open_charge.subscription_id).update(
        status=HostingSubscription.STATUS_PENDING, next_billing_date=date(2026, 7, 1),
    )

    register(admin_client, open_charge)

    subscription = HostingSubscription.objects.get(pk=open_charge.subscription_id)
    assert subscription.status == HostingSubscription.STATUS_ACTIVE
    assert subscription.next_billing_date == date(2026, 7, 1)
    assert next_charge(open_charge).billing_period_start == date(2026, 7, 1)


def test_billing_resumes_right_after_a_shorter_manual_payment(admin_client, open_charge):
    """Fails if the months a short manual payment leaves uncovered are never billed."""
    HostingSubscription.objects.filter(pk=open_charge.subscription_id).update(
        plan=HostingSubscription.PLAN_SEMIANNUAL,
        status=HostingSubscription.STATUS_PENDING, next_billing_date=date(2026, 10, 1),
    )
    Payment.objects.filter(pk=open_charge.pk).update(
        billing_period_end=date(2026, 9, 30), amount=1200000,
    )

    register(admin_client, open_charge, frequency='quarterly')

    upcoming = next_charge(open_charge)
    assert upcoming.billing_period_start == date(2026, 7, 1)
    assert upcoming.billing_period_end == date(2026, 12, 31)


def test_manual_payment_keeps_a_later_period_already_paid(admin_client, open_charge):
    """Fails if settling an earlier charge bills again a later period paid in advance."""
    register(admin_client, open_charge, start='2026-07-01')

    register(admin_client, open_charge)

    assert next_charge(open_charge).billing_period_start == date(2026, 10, 1)


def test_card_approval_keeps_a_later_period_paid_by_hand(admin_client, open_charge):
    """Fails if approving an earlier charge bills again a later period paid in advance."""
    register(admin_client, open_charge, start='2026-07-01')
    open_charge.wompi_transaction_id = 'april-attempt'

    _handle_payment_approved(open_charge)

    assert open_charge.status == Payment.STATUS_PAID
    assert open_charge.subscription.next_billing_date == date(2026, 10, 1)
    assert next_charge(open_charge).billing_period_start == date(2026, 10, 1)


def test_manual_payment_does_not_duplicate_a_failed_next_charge(admin_client, open_charge):
    """Fails if the next period is billed twice because its charge had been declined."""
    failed = Payment.objects.create(
        subscription=open_charge.subscription, amount=600000, status=Payment.STATUS_FAILED,
        billing_period_start=date(2026, 7, 1), billing_period_end=date(2026, 9, 30),
        due_date=date(2026, 7, 1),
    )

    register(admin_client, open_charge)

    july = Payment.objects.filter(
        subscription_id=open_charge.subscription_id, billing_period_start=date(2026, 7, 1),
    )
    assert [(charge.pk, charge.status) for charge in july] == [(failed.pk, Payment.STATUS_FAILED)]


def test_manual_payment_keeps_the_debt_of_an_earlier_period(admin_client, open_charge):
    """Fails if paying one period by hand closes the charge of another one."""
    earlier = Payment.objects.create(
        subscription=open_charge.subscription, amount=600000, status=Payment.STATUS_OVERDUE,
        billing_period_start=date(2026, 1, 1), billing_period_end=date(2026, 3, 31),
        due_date=date(2026, 1, 1),
    )

    register(admin_client, open_charge)

    earlier.refresh_from_db()
    assert earlier.status == Payment.STATUS_OVERDUE
    assert earlier.is_archived is False


def test_prorated_charge_does_not_bill_again_a_period_paid_by_hand(admin_client, open_charge):
    """Fails if an unpaid prorated charge stops the renewal or reopens the period when it is paid."""
    prorated = Payment.objects.create(
        subscription=open_charge.subscription, amount=50000, due_date=date(2026, 3, 10),
        billing_period_start=date(2026, 3, 10), billing_period_end=date(2026, 3, 31),
        wompi_transaction_id='prorated-attempt',
    )
    register(admin_client, open_charge)

    _handle_payment_approved(prorated)

    assert prorated.status == Payment.STATUS_PAID
    assert next_charge(open_charge).billing_period_start == date(2026, 7, 1)


@pytest.fixture
def prorated_charge(open_charge):
    """The charge of a phase that joined in March, inside a semester already paid."""
    HostingSubscription.objects.filter(pk=open_charge.subscription_id).update(
        plan=HostingSubscription.PLAN_SEMIANNUAL, billing_amount=1200000,
        next_billing_date=date(2026, 7, 1),
    )
    Payment.objects.filter(pk=open_charge.pk).update(
        status=Payment.STATUS_PAID, amount=1200000, due_date=date(2026, 1, 1),
        billing_period_start=date(2026, 1, 1), billing_period_end=date(2026, 6, 30),
    )
    return Payment.objects.create(
        subscription=open_charge.subscription, amount=600000, due_date=date(2026, 3, 1),
        billing_period_start=date(2026, 3, 1), billing_period_end=date(2026, 6, 30),
    )


@pytest.mark.parametrize('frequency', ['quarterly', 'semiannual'])
def test_settling_a_prorated_charge_by_hand_keeps_the_renewal_date(
    admin_client, prorated_charge, frequency,
):
    """Fails if paying a prorated charge by hand moves the renewal of the whole project."""
    response = register(admin_client, prorated_charge, start='2026-03-01', frequency=frequency)

    assert response.status_code == 201
    assert response.json()['billing_period_end'] == '2026-06-30'
    prorated_charge.refresh_from_db()
    assert prorated_charge.status == Payment.STATUS_VOIDED
    assert prorated_charge.subscription.next_billing_date == date(2026, 7, 1)
    upcoming = next_charge(prorated_charge)
    assert (upcoming.billing_period_start, upcoming.amount) == (date(2026, 7, 1), 1200000)


def test_prorated_charge_is_not_settled_for_less_than_its_amount(admin_client, prorated_charge):
    """Fails if a shorter payment writes off what a prorated charge still owes."""
    Payment.objects.filter(pk=prorated_charge.pk).update(amount=600001)

    response = register(admin_client, prorated_charge, start='2026-03-01')

    assert response.status_code == 409
    assert response.json()['code'] == 'amount_below_open_charges'
    prorated_charge.refresh_from_db()
    assert prorated_charge.status == Payment.STATUS_PENDING


def test_settling_a_prorated_charge_reactivates_the_subscription_it_suspended(
    admin_client, prorated_charge,
):
    """Fails if a subscription stays suspended after its only debt is paid by hand."""
    HostingSubscription.objects.filter(pk=prorated_charge.subscription_id).update(
        status=HostingSubscription.STATUS_SUSPENDED,
    )
    Payment.objects.filter(pk=prorated_charge.pk).update(status=Payment.STATUS_FAILED)

    register(admin_client, prorated_charge, start='2026-03-01')

    prorated_charge.subscription.refresh_from_db()
    assert prorated_charge.subscription.status == HostingSubscription.STATUS_ACTIVE
    assert next_charge(prorated_charge).billing_period_start == date(2026, 7, 1)


@pytest.mark.parametrize('charge_updates,start,code', [
    ({'status': 'processing', 'wompi_transaction_id': 'in-flight'}, '2026-04-01', 'payment_in_flight'),
    ({}, '2026-04-05', 'open_charge_period_mismatch'),
    (
        {'billing_period_start': date(2026, 5, 1), 'billing_period_end': date(2026, 7, 31)},
        '2026-04-01', 'open_charge_period_mismatch',
    ),
    ({'amount': 600001}, '2026-04-01', 'amount_below_open_charges'),
], ids=[
    'charge-in-flight', 'start-inside-the-open-charge', 'end-inside-the-open-charge',
    'amount-below-the-open-charge',
])
def test_manual_payment_is_refused_when_it_cannot_settle_the_open_charge(
    admin_client, open_charge, charge_updates, start, code,
):
    """Fails if a manual payment is saved next to an open charge that it does not settle."""
    Payment.objects.filter(pk=open_charge.pk).update(**charge_updates)
    before = list(Payment.objects.values()), list(HostingSubscription.objects.values())

    response = register(admin_client, open_charge, start=start)

    assert response.status_code == 409
    assert response.json()['code'] == code
    assert (list(Payment.objects.values()), list(HostingSubscription.objects.values())) == before


def test_manual_payment_does_not_renew_a_cancelled_subscription(admin_client, open_charge):
    """Fails if settling the last charge of a cancelled subscription starts billing it again."""
    HostingSubscription.objects.filter(pk=open_charge.subscription_id).update(
        status=HostingSubscription.STATUS_CANCELLED, next_billing_date=None,
    )

    register(admin_client, open_charge)

    open_charge.refresh_from_db()
    assert open_charge.status == Payment.STATUS_VOIDED
    assert open_charge.subscription.status == HostingSubscription.STATUS_CANCELLED
    assert open_charge.subscription.next_billing_date is None
    assert not Payment.objects.filter(status=Payment.STATUS_PENDING).exists()
