"""A charge closed without money never hides the rest of the hosting calendar."""
from datetime import date, timedelta
from decimal import Decimal

import pytest
from django.utils import timezone

from accounts.models import Project, ProjectHostingAccountingSource
from accounts.services.hosting_context import reconcile_hosting
from accounts.tests.billing.hosting_payment_fixtures import billing, from_hosting, payment_inputs
from content.models import (
    DocumentState, HostingIncomePeriod, HostingReceiptAllocation, HostingRecord, IncomeRecord,
)
from content.services import hosting_periods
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


SECOND_QUARTER = date(2026, 4, 1), date(2026, 6, 30)


def manual_charge(record, dates, kind='expected'):
    return IncomeRecord.objects.create(
        project=record.project, client=record.client, kind=kind, origin=IncomeRecord.Origin.HOSTING,
        concept='Cobro hecho a mano', period_start=dates[0], period_end=dates[1], period_date=dates[0],
        period_cadence='quarterly', total_amount=record.payment_per_cycle,
    )


@pytest.fixture
def manual_hosting(api_client, admin_user, hosting_record, monkeypatch):
    """A hosting without a subscription, halfway through its third quarter and with only the first one paid."""
    monkeypatch.setattr(hosting_periods, 'today_bogota', lambda: date(2026, 8, 15))
    admin_user.is_superuser = True
    admin_user.save(update_fields=['is_superuser'])
    api_client.force_authenticate(admin_user)
    reconcile_hosting(hosting_record.project_id, admin_user, {
        'expected_version': 0, 'reason': 'Servicio sin suscripción digital.',
        'hosting_record_ids': [hosting_record.pk], 'operational_record_id': hosting_record.pk,
    })
    paid = manual_charge(hosting_record, (date(2026, 1, 1), date(2026, 3, 31)))
    HostingIncomePeriod.objects.create(
        hosting=hosting_record.project.billing_hosting, income=paid, start=paid.period_start, end=paid.period_end,
    )
    IncomeRecord.objects.create(
        project=paid.project, client=paid.client, kind=IncomeRecord.Kind.LIQUID, origin=IncomeRecord.Origin.HOSTING,
        concept='Pago del primer trimestre', expected_income=paid, period_date=date(2026, 1, 5),
        total_amount=paid.total_amount, destination=IncomeRecord.Destination.POCKET,
    )
    return api_client, hosting_record, paid


def next_plan(billing):
    client, record, _ = billing
    plan = client.get(f'/api/accounting/hostings/{record.pk}/next-income/')
    assert plan.status_code == 200, plan.data
    return plan.data


def lose_the_prepared_charge(billing):
    close(prepare_next_charge(billing), 'lost')


def lose_a_charge_made_by_hand(billing):
    manual_charge(billing[1], SECOND_QUARTER, kind='lost')


@pytest.mark.parametrize('lose', [lose_the_prepared_charge, lose_a_charge_made_by_hand])
def test_a_lost_quarter_gives_way_to_the_next_one(manual_hosting, lose):
    """Falla si «Próximo ingreso» vuelve a ofrecer un trimestre que ya se dio por perdido."""
    lose(manual_hosting)

    following = prepare_next_charge(manual_hosting)

    assert (following.period_start, following.period_end) == (date(2026, 7, 1), date(2026, 9, 30))
    assert next_plan(manual_hosting)['existing_income_id'] == following.pk


def test_two_lost_quarters_in_a_row_are_left_behind(manual_hosting):
    """Falla si sólo se saltea el primero de varios trimestres perdidos."""
    lose_the_prepared_charge(manual_hosting)
    lose_the_prepared_charge(manual_hosting)

    fields = next_plan(manual_hosting)['fields']

    assert (fields['period_start'], fields['period_end']) == (date(2026, 10, 1), date(2026, 12, 31))


@pytest.mark.parametrize(('closed_as', 'today'), [('cancelled', date(2026, 8, 15)), ('lost', date(2026, 3, 15))])
def test_a_quarter_that_can_still_be_charged_is_offered_again(manual_hosting, monkeypatch, closed_as, today):
    """Falla si se saltea un trimestre cancelado al suspender, o uno que todavía no empezó."""
    monkeypatch.setattr(hosting_periods, 'today_bogota', lambda: today)
    close(prepare_next_charge(manual_hosting), closed_as)

    fields = next_plan(manual_hosting)['fields']

    assert (fields['period_start'], fields['period_end']) == SECOND_QUARTER


def test_a_lost_difference_never_hides_what_is_still_owed(manual_hosting):
    """Falla si dar por perdida una parte del trimestre saltea el cobro que todavía se debe."""
    owed = prepare_next_charge(manual_hosting)
    manual_charge(manual_hosting[1], SECOND_QUARTER, kind='lost')

    assert next_plan(manual_hosting)['existing_income_id'] == owed.pk


def test_a_lost_charge_is_not_taken_for_another_service_of_the_project(manual_hosting):
    """Falla si, con dos servicios en el proyecto, uno saltea su trimestre por lo que se perdió en el otro."""
    _, record, _ = manual_hosting
    other = HostingRecord.objects.create(
        project=record.project, client=record.client, client_name='Titular', monthly_value=Decimal('50000'),
        payment_per_cycle=Decimal('150000'), valid_from=date(2026, 1, 1),
    )
    ProjectHostingAccountingSource.objects.create(hosting=record.project.billing_hosting, hosting_record=other)
    lose_a_charge_made_by_hand(manual_hosting)

    fields = next_plan(manual_hosting)['fields']

    assert (fields['period_start'], fields['period_end']) == SECOND_QUARTER
