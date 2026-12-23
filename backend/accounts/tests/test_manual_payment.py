"""Tests for the manual payment registration endpoint."""
from datetime import date, timedelta
from unittest.mock import Mock

import pytest
from django.contrib.auth import get_user_model
from freezegun import freeze_time
from rest_framework.test import APIClient

from accounts.models import (
    HostingSubscription,
    Notification,
    Payment,
    PaymentHistory,
    Project,
    UserProfile,
)
from accounts.services.project_phases import add_phase
from accounts.services.tokens import get_tokens_for_user
from accounts.tasks import auto_charge_due_subscriptions
from accounts.tests.billing.test_hosting_subscription_lifecycle import enact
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


def register(
    client, charge, *, start='2026-04-01', frequency='quarterly', amount='600000', on='2026-04-01',
):
    """Register a manual payment on a given day: whether a period is overdue depends on it."""
    with freeze_time(f'{on} 12:00:00'):
        return client.post(
            MANUAL_URL.format(charge.subscription.project_id),
            {'frequency': frequency, 'amount': amount, 'billing_period_start': start},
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


@pytest.mark.parametrize('period_end,amount,frequency', [
    (date(2026, 6, 30), '600000', 'nine_month'),
    (date(2026, 9, 30), '1200000', 'quarterly'),
], ids=['longer-length', 'shorter-length'])
def test_charge_paid_for_its_amount_keeps_its_own_period(
    admin_client, open_charge, period_end, amount, frequency,
):
    """Fails if a wrong length gives months away or bills again part of a charge paid in full."""
    Payment.objects.filter(pk=open_charge.pk).update(billing_period_end=period_end, amount=amount)

    response = register(admin_client, open_charge, frequency=frequency, amount=amount)

    assert response.json()['billing_period_end'] == period_end.isoformat()
    assert next_charge(open_charge).billing_period_start == period_end + timedelta(days=1)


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
def earlier_debt(admin_client, open_charge):
    """An open semester, from April, followed by a quarter that was paid in advance."""
    Payment.objects.filter(pk=open_charge.pk).update(
        billing_period_end=date(2026, 9, 30), amount=1200000,
    )
    register(admin_client, open_charge, start='2026-10-01')
    return open_charge


def test_earlier_debt_is_not_written_off_by_a_shorter_payment(admin_client, earlier_debt):
    """Fails if a payment for part of an earlier charge erases the rest, which nothing bills later."""
    response = register(admin_client, earlier_debt)

    assert response.status_code == 409
    assert response.json()['code'] == 'open_charge_amount_mismatch'
    earlier_debt.refresh_from_db()
    assert earlier_debt.status == Payment.STATUS_PENDING


def test_earlier_debt_is_settled_for_its_whole_period(admin_client, earlier_debt):
    """Fails if settling an earlier charge moves the date back over a period already paid."""
    response = register(admin_client, earlier_debt, amount='1200000')

    assert response.json()['billing_period_end'] == '2026-09-30'
    earlier_debt.refresh_from_db()
    assert earlier_debt.status == Payment.STATUS_VOIDED
    assert next_charge(earlier_debt).billing_period_start == date(2027, 1, 1)


@pytest.fixture
def renewal_across_the_date(open_charge):
    """The open April renewal, with April already inside a period registered before."""
    HostingSubscription.objects.filter(pk=open_charge.subscription_id).update(
        next_billing_date=date(2026, 5, 1),
    )
    Payment.objects.create(
        subscription=open_charge.subscription, amount=50000, due_date=date(2026, 2, 1),
        billing_period_start=date(2026, 2, 1), billing_period_end=date(2026, 4, 30),
        status=Payment.STATUS_PAID,
    )
    return open_charge


@pytest.mark.parametrize('frequency,amount,resumes_on', [
    ('quarterly', '600000', date(2026, 7, 1)), ('semiannual', '1100000', date(2026, 10, 1)),
])
def test_renewal_that_starts_inside_a_paid_period_is_not_billed_again(
    admin_client, renewal_across_the_date, frequency, amount, resumes_on,
):
    """Fails if a renewal settled by hand leaves the date inside its own period."""
    response = register(admin_client, renewal_across_the_date, frequency=frequency, amount=amount)

    assert response.status_code == 201
    assert next_charge(renewal_across_the_date).billing_period_start == resumes_on


def test_approving_an_earlier_charge_does_not_repeat_the_open_renewal(renewal_across_the_date):
    """Fails if an open renewal that reaches past the date is billed a second time."""
    prorated = Payment.objects.create(
        subscription=renewal_across_the_date.subscription, amount=50000, due_date=date(2026, 2, 1),
        billing_period_start=date(2026, 2, 1), billing_period_end=date(2026, 3, 31),
        wompi_transaction_id='prorated-attempt',
    )

    _handle_payment_approved(prorated)

    assert prorated.status == Payment.STATUS_PAID
    assert next_charge(renewal_across_the_date).pk == renewal_across_the_date.pk


def test_overlapping_open_charges_are_registered_one_by_one(admin_client, open_charge):
    """Fails if the debt a paused subscription kept cannot be paid apart from its new cycle."""
    HostingSubscription.objects.filter(pk=open_charge.subscription_id).update(
        next_billing_date=date(2026, 5, 1),
    )
    resumed = Payment.objects.create(
        subscription=open_charge.subscription, amount=600000, due_date=date(2026, 5, 1),
        billing_period_start=date(2026, 5, 1), billing_period_end=date(2026, 7, 31),
    )

    response = register(admin_client, open_charge)

    assert response.status_code == 201
    assert next_charge(open_charge).pk == resumed.pk


@pytest.mark.parametrize('action', ['pause', 'cancel'])
def test_partial_payment_is_refused_when_the_subscription_does_not_renew(
    admin_client, admin_user, open_charge, action,
):
    """Fails if a shorter payment writes off months that a stopped subscription never bills."""
    Payment.objects.filter(pk=open_charge.pk).update(
        billing_period_end=date(2026, 9, 30), amount=1200000,
    )
    enact(open_charge.subscription, admin_user, action)

    response = register(admin_client, open_charge)

    assert response.status_code == 409
    assert response.json()['code'] == 'open_charge_amount_mismatch'
    open_charge.refresh_from_db()
    assert open_charge.status == Payment.STATUS_PENDING


@pytest.fixture
def prorated_charge(open_charge):
    """The charge of a phase that joined in March: its semester is paid and the renewal is open."""
    HostingSubscription.objects.filter(pk=open_charge.subscription_id).update(
        plan=HostingSubscription.PLAN_SEMIANNUAL, billing_amount=1200000,
        next_billing_date=date(2026, 7, 1),
    )
    Payment.objects.filter(pk=open_charge.pk).update(
        status=Payment.STATUS_PAID, amount=1200000, due_date=date(2026, 1, 1),
        billing_period_start=date(2026, 1, 1), billing_period_end=date(2026, 6, 30),
    )
    Payment.objects.create(
        subscription=open_charge.subscription, amount=1200000, due_date=date(2026, 7, 1),
        billing_period_start=date(2026, 7, 1), billing_period_end=date(2026, 12, 31),
    )
    return Payment.objects.create(
        subscription=open_charge.subscription, amount=600000, due_date=date(2026, 3, 1),
        billing_period_start=date(2026, 3, 1), billing_period_end=date(2026, 6, 30),
    )


@pytest.mark.parametrize('frequency', ['quarterly', 'semiannual', 'nine_month'])
@pytest.mark.parametrize('joined', ['2026-03-01', '2026-05-01'])
def test_settling_a_prorated_charge_by_hand_keeps_the_renewal(
    admin_client, prorated_charge, joined, frequency,
):
    """Fails if paying a prorated charge by hand moves or settles the renewal of the whole project."""
    Payment.objects.filter(pk=prorated_charge.pk).update(billing_period_start=joined)

    response = register(admin_client, prorated_charge, start=joined, frequency=frequency)

    assert response.status_code == 201
    assert response.json()['billing_period_end'] == '2026-06-30'
    prorated_charge.refresh_from_db()
    assert prorated_charge.status == Payment.STATUS_VOIDED
    assert prorated_charge.subscription.next_billing_date == date(2026, 7, 1)
    upcoming = next_charge(prorated_charge)
    assert (upcoming.billing_period_start, upcoming.amount) == (date(2026, 7, 1), 1200000)


@pytest.mark.parametrize('joined,frequency', [
    ('2026-05-01', 'quarterly'), ('2026-03-01', 'semiannual'),
])
def test_prorated_charge_and_renewal_paid_together_keep_their_periods(
    admin_client, prorated_charge, joined, frequency,
):
    """Fails if the length chosen for both charges gives a month away or bills it twice."""
    Payment.objects.filter(pk=prorated_charge.pk).update(billing_period_start=joined)

    response = register(
        admin_client, prorated_charge, start=joined, frequency=frequency, amount='1800000',
    )

    paid = response.json()
    assert (paid['billing_period_start'], paid['billing_period_end']) == (joined, '2026-12-31')
    upcoming = next_charge(prorated_charge)
    assert upcoming.billing_period_start == date(2027, 1, 1)
    assert upcoming.billing_period_end == date(2027, 6, 30)


@pytest.mark.parametrize('amount,frequency,owed', [
    ('599999', 'quarterly', '600.000'),
    ('600001', 'quarterly', '600.000'),
    ('1200000', 'semiannual', "1'800.000"),
], ids=['below-the-charge', 'above-the-charge', 'below-both-charges'])
def test_prorated_charge_is_settled_only_for_its_exact_amount(
    admin_client, prorated_charge, amount, frequency, owed,
):
    """Fails if an amount that matches no open charge is saved, or if the notice hides what is owed."""
    before = list(Payment.objects.values()), list(HostingSubscription.objects.values())

    response = register(
        admin_client, prorated_charge, start='2026-03-01', frequency=frequency, amount=amount,
    )

    assert response.status_code == 409
    assert response.json()['code'] == 'open_charge_amount_mismatch'
    assert f'suman ${owed} COP' in response.json()['detail']
    assert (list(Payment.objects.values()), list(HostingSubscription.objects.values())) == before


def approve_stored_card(payment, payment_source_id, reference, signature):
    """Answer like the provider when it approves a stored card."""
    return {
        'id': f'card-{payment.pk}', 'status': 'APPROVED', 'currency': 'COP',
        'amount_in_cents': int(payment.amount * 100), 'reference': reference,
    }


@pytest.mark.parametrize('amount,charged', [('600000', 1), ('1800000', 0)], ids=[
    'prorated-charge', 'prorated-charge-and-renewal',
])
def test_daily_charge_bills_only_what_was_not_paid_by_hand(
    admin_client, prorated_charge, monkeypatch, amount, charged,
):
    """Fails if the stored card pays again a prorated charge or a renewal registered by hand."""
    monkeypatch.setattr('accounts.services.wompi.charge_with_payment_source', approve_stored_card)
    register(
        admin_client, prorated_charge, start='2026-03-01', frequency='semiannual', amount=amount,
    )

    with freeze_time('2026-07-10 12:00:00'):
        result = auto_charge_due_subscriptions.call_local()

    assert result == {'charged': charged, 'failed': 0}
    assert next_charge(prorated_charge).billing_period_start == date(2027, 1, 1)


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


def suspend_for(charge):
    """Leave the subscription as the daily task does when a charge is declined 3 times."""
    HostingSubscription.objects.filter(pk=charge.subscription_id).update(
        status=HostingSubscription.STATUS_SUSPENDED,
    )
    Payment.objects.filter(pk=charge.pk).update(status=Payment.STATUS_FAILED, charge_attempts=3)


def test_periods_overdue_during_a_suspension_are_never_charged(admin_client, open_charge, monkeypatch):
    """Fails if paying the old debt by hand makes the stored card pay the periods that followed."""
    provider = Mock()
    monkeypatch.setattr('accounts.services.wompi.charge_with_payment_source', provider)
    suspend_for(open_charge)

    register(admin_client, open_charge, on='2027-02-15')

    with freeze_time('2027-02-16 12:00:00'):
        result = auto_charge_due_subscriptions.call_local()
    assert result == {'charged': 0, 'failed': 0}
    provider.assert_not_called()
    assert next_charge(open_charge).billing_period_start == date(2027, 4, 1)
    subscription = HostingSubscription.objects.get(pk=open_charge.subscription_id)
    assert subscription.status == HostingSubscription.STATUS_ACTIVE
    assert subscription.next_billing_date == date(2027, 4, 1)


def test_team_is_told_which_periods_were_not_charged(
    admin_client, admin_user, open_charge, django_capture_on_commit_callbacks,
):
    """Fails if the periods left to the team go by without anybody knowing."""
    suspend_for(open_charge)

    with django_capture_on_commit_callbacks(execute=True):
        register(admin_client, open_charge, on='2027-02-15')

    notice = Notification.objects.get(user=admin_user)
    assert '2026-07-01 al 2027-03-31' in notice.message
    assert "suman $1'800.000 COP" in notice.message
    assert 'El próximo cobro es el 2027-04-01' in notice.message


def tried_renewal(charge, status, attempts):
    """Return the July renewal that is open next to the charge, after some declined attempts."""
    renewal = Payment.objects.get(
        subscription_id=charge.subscription_id, billing_period_start=date(2026, 7, 1),
    )
    Payment.objects.filter(pk=renewal.pk).update(status=status, charge_attempts=attempts)
    return renewal


@pytest.mark.parametrize('renewal_status,attempts', [('pending', 0), ('failed', 2)])
def test_open_renewal_overdue_during_a_suspension_is_not_charged(
    admin_client, prorated_charge, renewal_status, attempts,
):
    """Fails if a renewal that the suspension left with attempts to go waits for the stored card."""
    suspend_for(prorated_charge)
    renewal = tried_renewal(prorated_charge, renewal_status, attempts)

    register(admin_client, prorated_charge, start='2026-03-01', on='2026-09-15')

    renewal.refresh_from_db()
    assert (renewal.status, renewal.is_archived) == (Payment.STATUS_VOIDED, True)
    assert next_charge(prorated_charge).billing_period_start == date(2027, 1, 1)


@pytest.mark.parametrize('subscription_status,attempts', [('active', 1), ('suspended', 3)])
def test_renewal_being_collected_or_out_of_attempts_stays_open(
    admin_client, prorated_charge, subscription_status, attempts,
):
    """Fails if paying another charge by hand voids a renewal that somebody still has to settle."""
    HostingSubscription.objects.filter(pk=prorated_charge.subscription_id).update(
        status=subscription_status,
    )
    renewal = tried_renewal(prorated_charge, 'failed', attempts)

    register(admin_client, prorated_charge, start='2026-03-01', on='2026-07-04')

    renewal.refresh_from_db()
    assert (renewal.status, renewal.is_archived) == (Payment.STATUS_FAILED, False)
    prorated_charge.subscription.refresh_from_db()
    assert prorated_charge.subscription.next_billing_date == date(2026, 7, 1)


def test_old_periods_registered_in_any_order_leave_nothing_overdue(admin_client, open_charge):
    """Fails if registering a later period first brings the daily charges back."""
    suspend_for(open_charge)
    register(admin_client, open_charge, start='2026-07-01', on='2027-02-15')

    register(admin_client, open_charge, on='2027-02-15')

    assert next_charge(open_charge).billing_period_start == date(2027, 4, 1)


def test_client_without_a_stored_card_still_owes_the_overdue_period(admin_client, open_charge):
    """Fails if a client who pays late by transfer stops owing the period that followed."""
    HostingSubscription.objects.filter(pk=open_charge.subscription_id).update(
        wompi_payment_source_id='',
    )

    register(admin_client, open_charge, on='2026-08-10')

    assert next_charge(open_charge).billing_period_start == date(2026, 7, 1)


@pytest.mark.parametrize('charge_updates,start,code', [
    ({'status': 'processing', 'wompi_transaction_id': 'in-flight'}, '2026-04-01', 'payment_in_flight'),
    ({}, '2026-04-05', 'open_charge_period_mismatch'),
    (
        {'billing_period_start': date(2026, 5, 1), 'billing_period_end': date(2026, 7, 31)},
        '2026-04-01', 'open_charge_period_mismatch',
    ),
    ({'amount': 600001}, '2026-04-01', 'open_charge_amount_mismatch'),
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
