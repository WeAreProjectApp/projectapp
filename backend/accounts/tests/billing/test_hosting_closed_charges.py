"""A charge closed without money never hides the rest of the hosting calendar."""
from datetime import date, timedelta
from decimal import Decimal

import pytest
from django.utils import timezone

from accounts.models import Project
from accounts.tests.billing.hosting_payment_fixtures import billing, from_hosting, payment_inputs
from content.models import DocumentState, HostingIncomePeriod, HostingReceiptAllocation, IncomeRecord
from content.services.hosting_periods import AMBIGUOUS, PeriodConflict, claim_window, current_summary
from content.services.project_state_service import apply_transition, preview_transition


pytestmark = pytest.mark.django_db


def prepare_next_charge(billing):
    client, record, _ = billing
    url = f'/api/accounting/hostings/{record.pk}/next-income/'
    review = client.get(url)
    assert review.status_code == 200, review.data
    created = client.post(url, {'version': review.data['version']}, format='json')
    assert created.status_code == 201, created.data
    return IncomeRecord.objects.get(pk=created.data['existing_income_id'])


def close(income, kind='cancelled'):
    IncomeRecord.objects.filter(pk=income.pk).update(kind=kind)


def second_charge(record, original):
    return IncomeRecord.objects.create(
        project=record.project, client=record.client, kind=IncomeRecord.Kind.EXPECTED,
        origin=IncomeRecord.Origin.HOSTING, concept='Cobro que lo reemplaza',
        period_start=original.period_start, period_end=original.period_end,
        period_date=original.period_date, period_cadence='quarterly', total_amount=original.total_amount,
    )


def test_suspending_the_project_keeps_its_overdue_hosting_payable(billing, admin_user):
    """Falla si suspender el proyecto impide registrar el pago que ya se debía."""
    _, record, _ = billing
    next_charge = prepare_next_charge(billing)
    # Suspending cancels what is still to come: move its collection date ahead of the real clock.
    IncomeRecord.objects.filter(pk=next_charge.pk).update(period_date=timezone.localdate() + timedelta(days=30))
    project = Project.objects.get(pk=record.project_id)
    suspended = DocumentState.objects.get(catalog='projects', system_key='suspended')
    review = preview_transition(project, suspended)
    apply_transition(project, suspended, actor=admin_user, impact_token=review['impact_token'])
    cycle, _ = payment_inputs(billing, '233280.00')

    paid = from_hosting(billing, cycle)

    next_charge.refresh_from_db()
    assert next_charge.kind == IncomeRecord.Kind.CANCELLED
    assert paid.status_code == 201, paid.data
    assert current_summary(record.project_id)['state'] == 'paid'


@pytest.mark.parametrize('closed_as', ['cancelled', 'lost'])
def test_a_closed_next_charge_can_be_prepared_again(billing, closed_as):
    """Falla si un cobro cancelado o perdido deja sin próximo ingreso a un hosting activo."""
    first = prepare_next_charge(billing)
    close(first, closed_as)

    second = prepare_next_charge(billing)

    first.refresh_from_db()
    assert second.pk != first.pk
    assert (second.period_start, second.period_end) == (first.period_start, first.period_end)
    assert HostingIncomePeriod.objects.get().income_id == second.pk
    assert first.kind == closed_as


def test_a_payment_links_the_charge_that_replaced_a_closed_one(billing):
    """Falla si el cobro cancelado conserva el período y frena el pago del que lo reemplaza."""
    client, record, original = billing
    HostingIncomePeriod.objects.create(
        hosting=record.project.billing_hosting, income=original,
        start=original.period_start, end=original.period_end,
    )
    close(original)
    replacement = second_charge(record, original)
    cycle, _ = payment_inputs((client, record, replacement), '233280.00')

    paid = from_hosting((client, record, replacement), cycle)

    assert paid.status_code == 201, paid.data
    assert HostingReceiptAllocation.objects.get().period.income_id == replacement.pk
    assert HostingIncomePeriod.objects.count() == 1


def test_a_closed_charge_that_received_money_still_asks_for_review(billing):
    """Falla si un cobro cancelado con un abono desaparece de la conciliación junto con esa plata."""
    _, record, _ = billing
    closed = prepare_next_charge(billing)
    IncomeRecord.objects.create(
        project=record.project, client=record.client, kind=IncomeRecord.Kind.LIQUID,
        origin=IncomeRecord.Origin.HOSTING, concept='Abono de un período cerrado',
        expected_income=closed, period_date=date(2026, 7, 2), total_amount=Decimal('50000.00'),
        destination=IncomeRecord.Destination.POCKET,
    )
    close(closed)

    summary = current_summary(record.project_id)

    assert summary['state'] == 'blocked'
    assert summary['blocker'] == 'El esperado vinculado cambió de servicio, estado o fechas. Revisa la conciliación.'


def test_an_open_charge_never_gives_its_window_up(billing):
    """Falla si un segundo cobro le quita el período a uno que todavía se debe."""
    _, record, _ = billing
    open_charge = prepare_next_charge(billing)
    other = second_charge(record, open_charge)

    with pytest.raises(PeriodConflict, match=AMBIGUOUS):
        claim_window(record.project.billing_hosting.pk, other, open_charge.period_start, open_charge.period_end)

    assert HostingIncomePeriod.objects.get().income_id == open_charge.pk
