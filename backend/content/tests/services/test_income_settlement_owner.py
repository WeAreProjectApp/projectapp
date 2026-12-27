"""A client or a project assigned after a payment never locks that payment."""
from datetime import date
from decimal import Decimal
from unittest.mock import patch

import pytest
from django.contrib.auth import get_user_model

from accounts.models import Project, UserProfile
from content.models import AccountingChangeLog, IncomeRecord
from content.services import accounting_service
from content.services.income_settlement_operation_service import (
    SettlementConflict, reverse_settlement, settle_incomes, update_settlement,
)

pytestmark = pytest.mark.django_db
INCOME = AccountingChangeLog.EntityType.INCOME


@pytest.fixture(autouse=True)
def mute_transport():
    with patch.object(accounting_service, '_notify'):
        yield


def client_profile(name):
    user = get_user_model().objects.create_user(username=name, email=f'{name}@example.test', password='pass12345')
    return UserProfile.objects.create(user=user, role=UserProfile.ROLE_CLIENT)


def expected_income(**overrides):
    return IncomeRecord.objects.create(**{
        'concept': 'Cobro sin cliente', 'kind': 'expected', 'ledger': 'company', 'period_date': date(2026, 10, 1),
        'total_amount': Decimal('100.00'), 'gustavo_amount': Decimal('50.00'), 'carlos_amount': Decimal('50.00'),
        **overrides,
    })


def payment(income, amount='60.00', **overrides):
    return {
        'income_ids': [income.pk], 'total_amount': Decimal(amount), 'period_date': date(2026, 10, 19),
        'destination': 'pocket', 'notes': '', **overrides,
    }


def rescheduled_balance(income):
    return [{
        'income_id': income.pk, 'concept': 'Saldo', 'amount': Decimal('40.00'), 'period_date': date(2026, 11, 1),
    }]


def test_a_payment_can_be_reversed_after_its_income_gets_a_client(superuser):
    """Falla si completar el cliente de un ingreso deja su pago sin poder revertirse."""
    profile = client_profile('titular')
    income = expected_income()
    original = settle_incomes(payment(income), superuser)
    accounting_service.bulk_assign_client(INCOME, [income.pk], profile, superuser)

    operation = reverse_settlement(original['settlement_id'], superuser)

    income.refresh_from_db()
    assert operation.status == 'reversed'
    assert income.client_id == profile.pk
    assert not IncomeRecord.objects.filter(kind='liquid').exists()


def test_a_corrected_payment_takes_the_project_assigned_later(superuser):
    """Falla si corregir un pago se rechaza, o si pierde el proyecto que se le asignó después."""
    profile = client_profile('titular')
    project = Project.objects.create(name='Proyecto asignado después', client=profile.user)
    income = expected_income(client=profile)
    original = settle_incomes(payment(income), superuser)
    accounting_service.bulk_assign_project(INCOME, [income.pk], project, superuser)

    corrected = update_settlement(original['settlement_id'], payment(income, '70.00'), superuser, revision=1)

    liquid = corrected['liquid']
    assert (liquid.total_amount, liquid.client_id, liquid.project_id) == (Decimal('70.00'), profile.pk, project.pk)


@pytest.mark.parametrize(('amount', 'reschedules'), [('60.00', True), ('130.00', False)], ids=['balance', 'credit'])
def test_the_rest_of_the_payment_can_get_the_same_client(superuser, amount, reschedules):
    """Falla si darle el cliente también al saldo reprogramado, o al saldo a favor, impide revertir el pago."""
    profile = client_profile('titular')
    income = expected_income()
    extra = {'expected_incomes': rescheduled_balance(income)} if reschedules else {}
    original = settle_incomes(payment(income, amount, **extra), superuser)
    accounting_service.bulk_assign_client(
        INCOME, list(IncomeRecord.objects.values_list('pk', flat=True)), profile, superuser,
    )

    reverse_settlement(original['settlement_id'], superuser)

    income.refresh_from_db()
    assert list(IncomeRecord.objects.all()) == [income]
    assert income.total_amount == Decimal('100.00')


def test_a_balance_moved_to_another_client_is_not_swept_away(superuser):
    """Falla si revertir un pago borra un saldo que el equipo ya le pasó a otro cliente."""
    income = expected_income(client=client_profile('titular'))
    original = settle_incomes(payment(income, expected_incomes=rescheduled_balance(income)), superuser)
    balance = original['expected_incomes'][0]
    accounting_service.bulk_assign_client(INCOME, [balance.pk], client_profile('otro'), superuser)

    with pytest.raises(SettlementConflict, match='cambió después de liquidar'):
        reverse_settlement(original['settlement_id'], superuser)

    assert IncomeRecord.objects.filter(pk=balance.pk).exists()


def test_a_changed_amount_still_locks_a_payment_that_got_its_client_later(superuser):
    """Falla si aceptar el cliente nuevo también deja pasar un valor cambiado a mano."""
    income = expected_income()
    original = settle_incomes(payment(income), superuser)
    accounting_service.bulk_assign_client(INCOME, [income.pk], client_profile('titular'), superuser)
    IncomeRecord.objects.filter(pk=original['liquid'].pk).update(total_amount=Decimal('61.00'))

    with pytest.raises(SettlementConflict, match='cambió después de liquidar'):
        reverse_settlement(original['settlement_id'], superuser)

    assert IncomeRecord.objects.get(kind='liquid').total_amount == Decimal('61.00')
