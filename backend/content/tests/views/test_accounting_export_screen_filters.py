"""The export keeps the filters that the panel used to apply only on screen."""
import csv
from datetime import date
from decimal import Decimal
from io import StringIO

import pytest
from django.urls import reverse

from content.models import ExpenseRecord, HostingRecord

pytestmark = pytest.mark.django_db


def exported(client, column, **params):
    """The values of one column of the exported file, in any order."""
    response = client.get(reverse('export-accounting-records'), params)
    assert response.status_code == 200
    rows = csv.DictReader(StringIO(response.content.decode('utf-8-sig')))
    return sorted(row[column] for row in rows)


@pytest.mark.parametrize(('nature', 'concepts'), [
    ('operational', ['Licencia']),
    ('deduction', ['Comisión']),
    ('operational,deduction', ['Comisión', 'Licencia']),
])
def test_expenses_are_exported_by_nature(super_client, make_expense, nature, concepts):
    # Bug caught: the panel shows only operational spending and the file adds the deductions to it.
    make_expense(concept='Licencia')
    make_expense(concept='Comisión', deduction_type=ExpenseRecord.DeductionType.BANK_FEE)

    assert exported(super_client, 'Concepto', section='expense', nature=nature) == concepts


@pytest.mark.parametrize(('muted', 'concepts'), [('true', ['Silenciado']), ('false', ['Con aviso'])])
def test_incomes_are_exported_by_their_notices(super_client, make_income, muted, concepts):
    # Bug caught: the panel shows the muted incomes and the file brings all of them.
    make_income(concept='Con aviso')
    make_income(concept='Silenciado', reminders_muted=True)

    assert exported(super_client, 'Concepto', section='income', reminders_muted=muted) == concepts


@pytest.mark.parametrize(('bounds', 'clients'), [
    ({'valid_to_from': '2026-06-01'}, ['Julio', 'Junio']),
    ({'valid_to_until': '2026-06-30'}, ['Junio', 'Mayo']),
    ({'valid_to_from': '2026-06-01', 'valid_to_until': '2026-06-30'}, ['Junio']),
])
def test_hostings_are_exported_by_their_expiry(super_client, bounds, clients):
    # Bug caught: the panel shows what expires in June and the file brings every hosting.
    for client, valid_to in (
        ('Mayo', date(2026, 5, 31)), ('Junio', date(2026, 6, 30)), ('Julio', date(2026, 7, 1)), ('Sin fecha', None),
    ):
        HostingRecord.objects.create(client_name=client, monthly_value=Decimal('100.00'), valid_to=valid_to)

    assert exported(super_client, 'Cliente', section='hosting', **bounds) == clients


def test_a_date_that_is_not_one_is_rejected(super_client):
    # Bug caught: a mistyped date is ignored and the file brings every hosting as if it were the answer.
    response = super_client.get(reverse('export-accounting-records'), {'section': 'hosting', 'valid_to_from': 'ayer'})

    assert response.status_code == 400
