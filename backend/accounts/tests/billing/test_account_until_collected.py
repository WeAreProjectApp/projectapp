"""A collection account stays issued until everything it charges is collected."""
from datetime import date
from decimal import Decimal
from itertools import count
from uuid import uuid4

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from freezegun import freeze_time

from accounts.services.billing_locks import lock_billing_rows
from accounts.tests.billing.hosting_payment_fixtures import billing, from_incomes, payment_inputs
from content.models import (
    AccountingChangeLog, Document, ExpenseRecord, IncomeCompletionNotice, IncomeRecord,
    PocketMovement, ProjectRetentionContext,
)
from content.serializers.accounting import IncomeRecordCreateUpdateSerializer, IncomeRecordSerializer
from content.services import accounting_service
from content.services.accounting_abono_service import update_income_abono
from content.services.accounting_settlement_service import income_payment_status
from content.services.collection_account_create_service import create_income_collection_account
from content.services.document_type_utils import get_collection_account_document_type
from content.services.hosting_periods import current_summary
from content.services.income_settlement_operation_service import (
    reverse_settlement, settle_incomes, update_settlement,
)
from content.services.panel_dashboard_service import build_panel_dashboard

pytestmark = pytest.mark.django_db

ISSUED = Document.CommercialStatus.ISSUED
PAID = Document.CommercialStatus.PAID
INCOME = AccountingChangeLog.EntityType.INCOME
INCOMES_URL = '/api/accounting/incomes/'


def expected_income(client, amount='1000000.00', concept='Entrega'):
    total = Decimal(amount)
    return IncomeRecord.objects.create(
        concept=concept, kind=IncomeRecord.Kind.EXPECTED, period_date=date(2026, 10, 1),
        total_amount=total, gustavo_amount=total / 2, carlos_amount=total / 2, client=client,
    )


def issue_account(income, *, status=ISSUED, total=None, due_date=None):
    """An account like the ones issued before they remembered what their income was for."""
    return Document.objects.create(
        title=f'Cuenta de {income.concept}', document_type=get_collection_account_document_type(),
        commercial_status=status, income_record=income, client_user=income.client.user,
        total=income.total_amount if total is None else Decimal(total), due_date=due_date,
    )


def issue_from_the_panel(income, user, amount):
    """The account as it is issued now, with its number and its archived PDF."""
    return create_income_collection_account({
        'client_profile_id': income.client_id, 'income_record_id': income.pk,
        'items': [{'description': income.concept, 'quantity': Decimal('1'), 'unit_price': Decimal(amount)}],
    }, acting_user=user)


def withholding(amount):
    return {'type': ExpenseRecord.DeductionType.WITHHOLDING, 'amount': Decimal(amount), 'detail': ''}


def payment(income, received, *moved, **overrides):
    """One payment of this income; each amount in ``moved`` goes to its own date."""
    return {
        'income_ids': [income.pk], 'total_amount': Decimal(received),
        'period_date': date(2026, 10, 15), 'destination': IncomeRecord.Destination.PARTNERS, 'notes': '',
        'expected_incomes': [{
            'income_id': income.pk, 'concept': f'Saldo {number}', 'period_date': date(2026, 11, number),
            'amount': Decimal(amount),
        } for number, amount in enumerate(moved, start=1)],
        **overrides,
    }


def pay(income, user, received, *moved, **overrides):
    return settle_incomes(payment(income, received, *moved, **overrides), user)


def pay_each(income, user, *amounts):
    return [pay(income, user, amount) for amount in amounts]


def move_rest(income, user, received, moved):
    """Pay part of the income and return the balance left on another date."""
    return pay(income, user, received, moved)['expected_incomes'][0]


def move_the_rest_again(income, user, times):
    """Pay 100.000 and move all the rest, that many times. Returns the last balance."""
    for _ in range(times):
        income = move_rest(income, user, '100000.00', income.total_amount - Decimal('100000.00'))
    return income


def collected_rest(client, user, concept):
    """A balance that came in on its other date, charged by the account of its first income."""
    income = expected_income(client, concept=concept)
    issue_account(income)
    rest = move_rest(income, user, '600000.00', '400000.00')
    pay(rest, user, '400000.00')
    return rest


def balances_in_a_circle(client):
    """Two incomes that say they were moved out of each other, as no screen can leave them."""
    first, second = expected_income(client), expected_income(client)
    IncomeRecord.objects.filter(pk=first.pk).update(source_ref=f'income:{second.pk}:settlement')
    IncomeRecord.objects.filter(pk=second.pk).update(source_ref=f'income:{first.pk}:settlement')
    return first, second


def failing_after(limit):
    """Turn a read that never ends into a failure, instead of a test that hangs."""
    done = count(1)

    def run(execute, sql, params, many, context):
        assert next(done) <= limit, f'More than {limit} queries: something is going in circles.'
        return execute(sql, params, many, context)

    return connection.execute_wrapper(run)


def move_to(income, user, received, *agreed):
    """Pay part of the income and leave each of the other amounts on the date agreed for it."""
    return pay(income, user, received, expected_incomes=[{
        'income_id': income.pk, 'concept': f'Saldo {number}', 'period_date': day, 'amount': Decimal(amount),
    } for number, (amount, day) in enumerate(agreed, start=1)])['expected_incomes']


def waiting_account(client, user, concept):
    """A past-due account whose rest was agreed for a date still to come."""
    income = expected_income(client, concept=concept)
    account = issue_account(income, due_date=date(2026, 10, 10))
    move_to(income, user, '600000.00', ('400000.00', date(2026, 11, 20)))
    return account


def portal_says_overdue(api_client, user, account, day):
    """What the portal answers that day for this account, in the list and in its detail."""
    api_client.force_authenticate(user)
    with freeze_time(f'{day} 12:00'):
        rows = api_client.get('/api/accounts/collection-accounts/').data
        detail = api_client.get(f'/api/accounts/collection-accounts/{account.pk}/').data
    return {row['id']: row['is_overdue'] for row in rows}[account.pk], detail['is_overdue']


def queries_to_list(api_client, url):
    with freeze_time('2026-11-10 12:00'), CaptureQueriesContext(connection) as captured:
        assert api_client.get(url).status_code == 200
    return len(captured)


def linked_payment(balance, user, amount):
    """The same money, registered as an income of its own instead of settling."""
    serializer = IncomeRecordCreateUpdateSerializer(data={
        'concept': 'Consignación', 'kind': IncomeRecord.Kind.LIQUID, 'period_date': '2026-11-20',
        'destination': IncomeRecord.Destination.PARTNERS, 'total_amount': amount,
        'client': balance.client_id, 'expected_income': balance.pk,
        'origin': IncomeRecord.Origin.DEVELOPMENT,
    })
    serializer.is_valid(raise_exception=True)
    return accounting_service.create_record(INCOME, serializer, user, notify=False)


def status_of(account):
    account.refresh_from_db()
    return account.commercial_status


@pytest.fixture
def operator(admin_user):
    """A real Panel administrator for the payment writes."""
    admin_user.is_superuser = True
    admin_user.save(update_fields=['is_superuser'])
    return admin_user


@pytest.fixture
def income(client_user):
    return expected_income(client_user.profile)


@pytest.fixture
def issued_account(income):
    """The client already holds an account for the whole income."""
    return issue_account(income)


@pytest.fixture
def late_account(income):
    """An account for the whole income whose own date already passed."""
    return issue_account(income, due_date=date(2026, 10, 10))


@pytest.fixture
def account_paid_too_early(operator, income, issued_account):
    """An account from before this rule: paid, with part of it still pending on another date."""
    split = pay(income, operator, '600000.00', '400000.00')
    Document.objects.filter(pk=issued_account.pk).update(commercial_status=PAID)
    return issued_account, split


def test_moving_the_rest_to_another_date_keeps_the_account_issued(
    api_client, client_user, operator, income, issued_account,
):
    """Falla si pasar el resto a otra fecha le muestra al cliente la cuenta entera como pagada."""
    pay(income, operator, '600000.00', '400000.00')

    api_client.force_authenticate(client_user)
    shown = api_client.get(f'/api/accounts/collection-accounts/{issued_account.pk}/')

    income.refresh_from_db()
    assert shown.status_code == 200, shown.data
    assert shown.data['commercial_status'] == 'issued'
    assert (income.total_amount, income_payment_status(income)) == (Decimal('600000.00'), 'paid')


def test_the_payment_of_the_rest_completes_the_account(operator, income, issued_account):
    """Falla si la cuenta se cierra antes del último pago, o no se entera porque entró sobre el ingreso nuevo."""
    rest = move_rest(income, operator, '600000.00', '400000.00')
    waiting = status_of(issued_account)

    pay(rest, operator, '400000.00')

    assert waiting == ISSUED
    assert status_of(issued_account) == PAID
    assert issued_account.updated_by_id == operator.pk


def test_the_account_waits_for_the_last_of_several_splits(operator, income, issued_account):
    """Falla si volver a partir el resto da la cuenta por pagada antes del último pago."""
    first = move_rest(income, operator, '600000.00', '400000.00')
    second = move_rest(first, operator, '100000.00', '300000.00')
    last = move_rest(second, operator, '100000.00', '200000.00')
    waiting = status_of(issued_account)

    pay(last, operator, '200000.00')

    assert waiting == ISSUED
    assert status_of(issued_account) == PAID


def test_the_account_waits_however_many_times_the_rest_moves(operator, client_user):
    """Falla si, con muchas fechas nuevas seguidas, la cuenta se da por pagada y todavía falta plata."""
    income = expected_income(client_user.profile, '1300000.00')
    account = issue_account(income)
    last = move_the_rest_again(income, operator, 12)
    waiting = status_of(account)

    pay(last, operator, '100000.00')

    assert (last.total_amount, waiting) == (Decimal('100000.00'), ISSUED)
    assert status_of(account) == PAID


def test_every_instalment_of_one_split_has_to_come_in(operator, income, issued_account):
    """Falla si cobrar una de dos cuotas alcanza para dar la cuenta por pagada."""
    first, second = pay(income, operator, '500000.00', '250000.00', '250000.00')['expected_incomes']
    pay(first, operator, '250000.00')
    waiting = status_of(issued_account)

    pay(second, operator, '250000.00')

    assert waiting == ISSUED
    assert status_of(issued_account) == PAID


def test_moving_everything_without_a_payment_keeps_the_account_issued(operator, income, issued_account):
    """Falla si pasar todo el valor a otra fecha, sin recibir nada, da la cuenta por pagada."""
    rest = move_rest(income, operator, '0.00', '1000000.00')
    waiting = status_of(issued_account)

    pay(rest, operator, '1000000.00')

    assert waiting == ISSUED
    assert status_of(issued_account) == PAID


def test_undoing_the_last_payment_reopens_the_account(operator, income, issued_account):
    """Falla si deshacer el pago del resto deja pagada una cuenta a la que le vuelve a faltar plata."""
    rest = move_rest(income, operator, '600000.00', '400000.00')
    last = pay(rest, operator, '400000.00')
    paid = status_of(issued_account)

    reverse_settlement(last['settlement_id'], operator)

    assert paid == PAID
    assert status_of(issued_account) == ISSUED


def test_correcting_the_last_payment_reopens_the_account_until_its_new_rest(
    operator, income, issued_account,
):
    """Falla si corregir el último pago por menos no devuelve la cuenta a emitida."""
    rest = move_rest(income, operator, '600000.00', '400000.00')
    last = pay(rest, operator, '400000.00')

    corrected = update_settlement(
        last['settlement_id'], payment(rest, '300000.00', '100000.00'), operator,
    )
    reopened = status_of(issued_account)
    pay(corrected['expected_incomes'][0], operator, '100000.00')

    assert reopened == ISSUED
    assert status_of(issued_account) == PAID


def test_deleting_a_payment_registered_as_its_own_income_reopens_the_account(
    operator, income, issued_account,
):
    """Falla si el pago que se carga como un ingreso suelto no cuenta, o si borrarlo no se nota."""
    rest = move_rest(income, operator, '600000.00', '400000.00')
    liquid = linked_payment(rest, operator, '400000.00')
    paid = status_of(issued_account)

    accounting_service.delete_record(INCOME, liquid, operator)

    assert paid == PAID
    assert status_of(issued_account) == ISSUED


def test_reducing_a_payment_registered_as_its_own_income_reopens_the_account(
    operator, income, issued_account,
):
    """Falla si editar el valor de un pago suelto deja pagada una cuenta incompleta."""
    rest = move_rest(income, operator, '600000.00', '400000.00')
    liquid = linked_payment(rest, operator, '400000.00')
    serializer = IncomeRecordCreateUpdateSerializer(liquid, data={
        'total_amount': '300000.00', 'gustavo_amount': '150000.00', 'carlos_amount': '150000.00',
    }, partial=True)
    serializer.is_valid(raise_exception=True)

    accounting_service.update_record(INCOME, liquid, serializer, operator, notify=False)

    assert status_of(issued_account) == ISSUED


def test_correcting_a_historical_transfer_reopens_the_account(operator, income, issued_account):
    """Falla si corregir un abono anterior a las liquidaciones no revisa la cuenta de origen."""
    rest = move_rest(income, operator, '600000.00', '400000.00')
    movement = PocketMovement.objects.create(
        concept='Abono', movement_date=date(2026, 11, 20),
        direction=PocketMovement.Direction.IN, amount=Decimal('400000.00'),
    )
    IncomeRecord.objects.create(
        concept='Saldo 1', kind=IncomeRecord.Kind.LIQUID, period_date=date(2026, 11, 20),
        destination=IncomeRecord.Destination.POCKET, total_amount=Decimal('400000.00'),
        client=rest.client, expected_income=rest, pocket_movement=movement,
    )
    Document.objects.filter(pk=issued_account.pk).update(commercial_status=PAID)

    update_income_abono(movement.pk, {
        'allocations': [{'income_id': rest.pk, 'amount': Decimal('300000.00')}],
        'total_amount': Decimal('300000.00'), 'period_date': date(2026, 11, 20), 'notes': '',
    }, operator)

    assert status_of(issued_account) == ISSUED


def test_deleting_the_rest_does_not_pay_the_account(operator, income, issued_account):
    """Falla si borrar el saldo hace figurar como pagada una cuenta que no se cobró entera."""
    rest = move_rest(income, operator, '600000.00', '400000.00')
    # Balances from before settlements were one operation can be deleted alone.
    IncomeRecord.objects.filter(pk=rest.pk).update(settlement=None)
    rest_id = rest.pk
    rest.refresh_from_db()

    accounting_service.delete_record(INCOME, rest, operator)

    assert not IncomeRecord.objects.filter(pk=rest_id).exists()
    assert status_of(issued_account) == ISSUED


def test_a_lost_rest_leaves_closing_the_account_to_the_team(
    api_client, operator, income, issued_account,
):
    """Falla si dar el resto por perdido cobra la cuenta sola, o deja al equipo sin cómo cerrarla."""
    rest = move_rest(income, operator, '600000.00', '400000.00')
    IncomeRecord.objects.filter(pk=rest.pk).update(kind=IncomeRecord.Kind.LOST)
    before = status_of(issued_account)
    api_client.force_authenticate(operator)

    response = api_client.post(f'/api/accounting/collection-accounts/{issued_account.pk}/mark-paid/')

    assert before == ISSUED
    assert response.status_code == 200, response.data
    assert status_of(issued_account) == PAID


def test_the_rest_of_a_deleted_project_can_still_be_paid(operator, income, issued_account):
    """Falla si ese pago se rechaza porque la cuenta que se conservó es de sólo lectura."""
    rest = move_rest(income, operator, '600000.00', '400000.00')
    kept = ProjectRetentionContext.objects.create(
        client=income.client.user, original_project_id=9001, project_name='Portal anterior',
        created_by=operator,
    )
    IncomeRecord.objects.filter(pk__in=[income.pk, rest.pk]).update(retention_context=kept)
    Document.objects.filter(pk=issued_account.pk).update(retention_context=kept)

    pay(rest, operator, '400000.00')

    assert income_payment_status(rest) == 'paid'
    assert status_of(issued_account) == ISSUED


@pytest.mark.parametrize(('received', 'deductions'), [
    ('1000000.00', []),
    ('960000.00', [withholding('40000.00')]),
], ids=['one-payment', 'with-a-withholding'])
def test_a_complete_payment_still_pays_the_account(
    operator, income, issued_account, received, deductions,
):
    """Falla si un pago completo, o con retención que completa el total, deja de cerrar la cuenta."""
    pay(income, operator, received, deductions=deductions)

    assert status_of(issued_account) == PAID


def test_a_withholding_does_not_replace_the_money_on_another_date(operator, income, issued_account):
    """Falla si una retención en cualquiera de los 2 pagos da por cobrado lo que falta."""
    rest = pay(
        income, operator, '560000.00', '400000.00', deductions=[withholding('40000.00')],
    )['expected_incomes'][0]
    waiting = status_of(issued_account)

    pay(rest, operator, '390000.00', deductions=[withholding('10000.00')])

    assert waiting == ISSUED
    assert status_of(issued_account) == PAID


def test_marking_by_hand_waits_for_the_money_on_another_date(
    api_client, operator, income, issued_account,
):
    """Falla si el panel deja marcar pagada a mano una cuenta con una parte pendiente en otra fecha."""
    pay(income, operator, '600000.00', '400000.00')
    api_client.force_authenticate(operator)

    response = api_client.post(f'/api/accounting/collection-accounts/{issued_account.pk}/mark-paid/')

    assert response.status_code == 409
    assert 'se pasó a otra fecha' in response.data['error']
    assert status_of(issued_account) == ISSUED


def test_a_hosting_account_waits_for_the_rest_of_its_period(billing):
    """Falla si la cuenta de un hosting pagado por partes no espera el saldo que cambió de fecha."""
    client, record, income = billing
    period = current_summary(record.project_id)
    issued = client.post(f'/api/accounting/hostings/{record.pk}/send-collection-account/', {
        'period_version': period['version'], 'hosting_payment_id': period['hosting_payment_id'],
    }, format='json')
    assert issued.status_code == 201, issued.data
    account = Document.objects.get(pk=issued.data['document']['id'])
    _, partial = payment_inputs(billing, '100000.00')
    partial['expected_incomes'] = [{
        'income_id': income.pk, 'concept': 'Saldo del período', 'period_date': '2026-07-20',
        'amount': '133280.00',
    }]
    first = from_incomes(billing, partial)
    assert first.status_code == 201, first.data
    waiting = status_of(account)
    rest = IncomeRecord.objects.get(concept='Saldo del período')

    last = from_incomes(billing, {
        'request_id': str(uuid4()), 'income_ids': [rest.pk], 'total_amount': '133280.00',
        'period_date': '2026-07-20', 'destination': 'pocket',
    })

    assert last.status_code == 201, last.data
    assert waiting == ISSUED
    assert status_of(account) == PAID


def test_one_payment_for_several_incomes_closes_only_the_complete_accounts(operator, client_user):
    """Falla si un cobro de varios ingresos cierra la cuenta del que dejó una parte para otra fecha."""
    whole = expected_income(client_user.profile, '300000.00', 'Primera entrega')
    split = expected_income(client_user.profile, '500000.00', 'Segunda entrega')
    whole_account, split_account = issue_account(whole), issue_account(split)
    result = settle_incomes({
        **payment(split, '500000.00', '300000.00'), 'income_ids': [whole.pk, split.pk],
        'allocations': [{'income_id': whole.pk, 'amount': Decimal('300000.00')},
                        {'income_id': split.pk, 'amount': Decimal('200000.00')}],
    }, operator)
    after_the_first = (status_of(whole_account), status_of(split_account))
    other = expected_income(client_user.profile, '100000.00', 'Tercera entrega')

    settle_incomes({
        **payment(other, '400000.00'), 'income_ids': [other.pk, result['expected_incomes'][0].pk],
    }, operator)

    assert after_the_first == (PAID, ISSUED)
    assert status_of(split_account) == PAID


def test_an_account_issued_after_the_split_charges_only_what_stayed(operator, income):
    """Falla si una cuenta hecha por lo que quedó en el ingreso espera un saldo que no cobra."""
    rest = move_rest(income, operator, '300000.00', '400000.00')
    account = issue_account(income, total='300000.00')
    pay(income, operator, '300000.00')
    paid = status_of(account)

    whole_rest = pay(rest, operator, '400000.00')
    reverse_settlement(whole_rest['settlement_id'], operator)

    assert paid == PAID
    assert status_of(account) == PAID


def test_an_account_waits_only_for_what_moved_after_it_was_issued(operator, income):
    """Falla si una cuenta espera una parte que ya estaba en otra fecha cuando se emitió."""
    earlier = move_rest(income, operator, '200000.00', '300000.00')
    account = issue_account(income, total='500000.00')
    later = move_rest(income, operator, '100000.00', '400000.00')
    waiting = status_of(account)

    pay(later, operator, '400000.00')

    assert waiting == ISSUED
    assert status_of(account) == PAID
    assert income_payment_status(earlier) == 'pending'


def test_an_account_for_the_balance_of_an_earlier_payment_waits_too(operator, income):
    """Falla si una cuenta hecha por el saldo no espera la parte que después cambia de fecha."""
    pay(income, operator, '500000.00')
    account = issue_account(income, total='500000.00')
    rest = move_rest(income, operator, '100000.00', '400000.00')
    waiting = status_of(account)

    pay(rest, operator, '400000.00')

    assert waiting == ISSUED
    assert status_of(account) == PAID


@pytest.mark.parametrize(('received', 'billed', 'later'), [
    ('600000.00', '600000.00', ()),
    ('300000.00', '300000.00', ('300000.00',)),
], ids=['for-what-had-come-in', 'for-what-was-missing'])
def test_loading_an_earlier_payment_again_closes_the_account_it_reopened(
    operator, income, received, billed, later,
):
    """Falla si borrar un pago viejo y cargarlo igual deja abierta una cuenta que ya se cobró entera."""
    split = pay(income, operator, received, '400000.00')
    account = issue_from_the_panel(income, operator, billed)
    pay_each(income, operator, *later)
    collected = status_of(account)

    reverse_settlement(split['settlement_id'], operator)
    undone = status_of(account)
    pay(income, operator, received, '400000.00')

    assert (collected, undone, status_of(account)) == (PAID, ISSUED, PAID)


def test_correcting_an_earlier_payment_never_closes_an_account_without_its_money(operator, income):
    """Falla si una cuenta por el saldo figura pagada cuando ese saldo, sin cobrarse, pasa a otra fecha."""
    earlier = pay(income, operator, '500000.00')
    account = issue_from_the_panel(income, operator, '500000.00')

    corrected = update_settlement(
        earlier['settlement_id'], payment(income, '500000.00', '500000.00'), operator,
    )
    waiting = status_of(account)
    pay(corrected['expected_incomes'][0], operator, '500000.00')

    assert waiting == ISSUED
    assert status_of(account) == PAID


def test_an_account_issued_between_two_splits_waits_only_for_the_second(operator, income):
    """Falla si, al corregir la primera división, la cuenta espera esa parte en lugar de la que cobra."""
    first = pay(income, operator, '200000.00', '300000.00')
    account = issue_from_the_panel(income, operator, '500000.00')
    update_settlement(first['settlement_id'], payment(
        income, '200000.00', '300000.00', period_date=date(2026, 10, 16),
    ), operator)
    second = move_rest(income, operator, '100000.00', '400000.00')
    waiting = status_of(account)

    pay(second, operator, '400000.00')

    assert waiting == ISSUED
    assert status_of(account) == PAID


def test_correcting_only_the_date_of_an_earlier_split_keeps_a_later_account_paid(operator, income):
    """Falla si corregir una liquidación vieja le reabre una cuenta que sólo cobraba lo ya recibido."""
    split = pay(income, operator, '600000.00', '400000.00')
    account = issue_account(income, status=PAID, total='600000.00')

    update_settlement(split['settlement_id'], payment(
        income, '600000.00', '400000.00', period_date=date(2026, 10, 16),
    ), operator)

    assert status_of(account) == PAID


def test_correcting_a_complete_payment_into_a_split_reopens_its_account(operator, income):
    """Falla si una cuenta pagada no vuelve a emitida cuando el pago resulta haber sido parcial."""
    whole = pay(income, operator, '1000000.00')
    account = issue_account(income, status=PAID)

    update_settlement(
        whole['settlement_id'], payment(income, '600000.00', '400000.00'), operator,
    )

    assert status_of(account) == ISSUED


def test_an_account_already_shown_as_paid_is_left_alone(operator, income, account_paid_too_early):
    """Falla si un pago parcial, deshacerlo o corregir la fecha vieja le reabre la cuenta al cliente."""
    account, split = account_paid_too_early
    partial = pay(split['expected_incomes'][0], operator, '100000.00')
    after_paying = status_of(account)
    reverse_settlement(partial['settlement_id'], operator)
    after_undoing = status_of(account)

    update_settlement(split['settlement_id'], payment(
        income, '600000.00', '400000.00', period_date=date(2026, 10, 16),
    ), operator)

    assert (after_paying, after_undoing, status_of(account)) == (PAID, PAID, PAID)


def test_undoing_the_payment_that_completed_an_old_account_reopens_it(operator, account_paid_too_early):
    """Falla si una cuenta vieja que se terminó de cobrar no acompaña la corrección de su último pago."""
    account, split = account_paid_too_early
    last = pay(split['expected_incomes'][0], operator, '400000.00')

    reverse_settlement(last['settlement_id'], operator)

    assert status_of(account) == ISSUED


def test_a_rest_charged_by_the_first_account_asks_for_no_other(operator, income, issued_account):
    """Falla si al equipo se le pide emitir otra cuenta por un saldo que la primera ya cobra."""
    rest = move_rest(income, operator, '600000.00', '400000.00')

    pay(rest, operator, '400000.00')

    rest.refresh_from_db()
    assert IncomeRecordSerializer(rest).data['requires_collection_account'] is False
    assert not IncomeCompletionNotice.objects.filter(income=rest).exists()


def test_a_rest_left_out_of_a_later_account_still_asks_for_its_own(operator, income):
    """Falla si se deja de pedir la cuenta de un saldo que ninguna otra cobra."""
    rest = move_rest(income, operator, '600000.00', '400000.00')
    issue_account(income, status=PAID, total='600000.00')

    pay(rest, operator, '400000.00')

    rest.refresh_from_db()
    assert IncomeRecordSerializer(rest).data['requires_collection_account'] is True
    assert IncomeCompletionNotice.objects.filter(income=rest).count() == 1


@pytest.mark.parametrize(('day', 'overdue'), [
    ('2026-11-20', False), ('2026-11-21', True),
], ids=['on-the-agreed-date', 'after-the-agreed-date'])
def test_an_account_is_not_overdue_until_the_agreed_date_passes(
    api_client, client_user, operator, income, late_account, day, overdue,
):
    """Falla si el cliente lee «Vencida» con la fecha nueva por delante, o deja de leerlo cuando pasa."""
    move_to(income, operator, '600000.00', ('400000.00', date(2026, 11, 20)))

    assert portal_says_overdue(api_client, client_user, late_account, day) == (overdue, overdue)


@pytest.mark.parametrize(('day', 'overdue'), [
    ('2026-11-30', False), ('2026-12-01', True),
], ids=['within-the-month', 'after-the-month'])
def test_a_month_agreed_in_the_panel_lasts_until_it_ends(
    api_client, client_user, operator, income, late_account, day, overdue,
):
    """Falla si el mes acordado en la pantalla («noviembre») se da por vencido el día 2."""
    move_to(income, operator, '600000.00', ('400000.00', date(2026, 11, 1)))

    assert portal_says_overdue(api_client, client_user, late_account, day) == (overdue, overdue)


def test_the_nearest_of_several_dates_decides(api_client, client_user, operator, income, late_account):
    """Falla si una cuota que se pasó queda tapada por otra más lejana, o si cuenta después de cobrada."""
    first, _ = move_to(income, operator, '500000.00', ('250000.00', date(2026, 11, 20)),
                       ('250000.00', date(2026, 12, 20)))
    missed = portal_says_overdue(api_client, client_user, late_account, '2026-11-25')

    pay(first, operator, '250000.00')

    assert missed == (True, True)
    assert portal_says_overdue(api_client, client_user, late_account, '2026-11-25') == (False, False)


def test_a_rest_moved_again_brings_its_new_date(api_client, client_user, operator, income, late_account):
    """Falla si al pasar el resto por segunda vez sigue mandando la primera fecha."""
    [rest] = move_to(income, operator, '600000.00', ('400000.00', date(2026, 11, 20)))

    move_to(rest, operator, '100000.00', ('300000.00', date(2026, 12, 20)))

    assert portal_says_overdue(api_client, client_user, late_account, '2026-11-25') == (False, False)


@pytest.mark.parametrize('agreed', [
    (), (('300000.00', date(2026, 12, 20)),),
], ids=['no-other-date', 'only-a-part-has-another-date'])
def test_what_stays_on_its_income_keeps_the_date_of_the_account(
    api_client, client_user, operator, income, late_account, agreed,
):
    """Guarda: falla si un pago parcial, con plata sin otra fecha acordada, deja de leerse vencido."""
    move_to(income, operator, '600000.00', *agreed)

    assert portal_says_overdue(api_client, client_user, late_account, '2026-11-10') == (True, True)


def test_the_panel_and_both_dashboards_say_the_same(api_client, operator, client_user):
    """Falla si un tablero cuenta como vencida una cuenta que la lista muestra emitida."""
    waiting = waiting_account(client_user.profile, operator, 'Entrega')
    late = issue_account(expected_income(client_user.profile), due_date=date(2026, 10, 10))
    api_client.force_authenticate(operator)

    with freeze_time('2026-11-10 12:00'):
        rows = api_client.get('/api/accounting/collection-accounts/').data['results']
        board = build_panel_dashboard(include_finance=False)

    alerts = {item['type']: item['count'] for item in board['attention']}
    assert {row['id']: row['is_overdue'] for row in rows} == {waiting.pk: False, late.pk: True}
    assert board['operations']['documents']['collection_accounts']['overdue_issued'] == 1
    assert alerts['documents_overdue'] == 1


@pytest.mark.parametrize('url', [
    '/api/accounts/collection-accounts/', '/api/accounting/collection-accounts/',
], ids=['platform', 'panel'])
def test_more_waiting_accounts_do_not_add_queries(api_client, operator, client_user, url):
    """Falla si saber qué espera cada cuenta suma consultas por renglón de la lista."""
    waiting_account(client_user.profile, operator, 'Entrega 1')
    api_client.force_authenticate(operator)
    queries_to_list(api_client, url)  # Warms up what the first request caches.
    with_one = queries_to_list(api_client, url)

    waiting_account(client_user.profile, operator, 'Entrega 2')
    waiting_account(client_user.profile, operator, 'Entrega 3')

    assert queries_to_list(api_client, url) == with_one


def test_more_collected_rests_do_not_add_queries_to_the_incomes(api_client, operator, client_user):
    """Falla si saber qué cuenta cobra cada saldo suma consultas por renglón de la lista de ingresos."""
    collected_rest(client_user.profile, operator, 'Entrega 1')
    api_client.force_authenticate(operator)
    queries_to_list(api_client, INCOMES_URL)  # Warms up what the first request caches.
    with_one = queries_to_list(api_client, INCOMES_URL)

    collected_rest(client_user.profile, operator, 'Entrega 2')
    collected_rest(client_user.profile, operator, 'Entrega 3')

    assert queries_to_list(api_client, INCOMES_URL) == with_one


def test_the_list_says_which_rests_still_need_an_account(api_client, operator, client_user):
    """Guarda: falla si la lista, que lo averigua de una vez, no dice lo mismo que cada ingreso por separado."""
    charged = collected_rest(client_user.profile, operator, 'Entrega 1')
    uncharged = move_rest(expected_income(client_user.profile), operator, '600000.00', '400000.00')
    pay(uncharged, operator, '400000.00')
    api_client.force_authenticate(operator)

    rows = api_client.get(INCOMES_URL).data['results']

    needed = {row['id']: row['requires_collection_account'] for row in rows}
    assert (needed[charged.pk], needed[uncharged.pk]) == (False, True)


def test_balances_in_a_circle_do_not_hang_a_payment_or_the_list(api_client, operator, client_user):
    """Falla si 2 ingresos que se señalan entre sí dejan el pago o la lista dando vueltas sin terminar."""
    first, second = balances_in_a_circle(client_user.profile)
    account = issue_account(first)
    api_client.force_authenticate(operator)

    with failing_after(400):
        pay(first, operator, '1000000.00')
        rows = api_client.get(INCOMES_URL).data['results']

    assert status_of(account) == PAID
    assert {first.pk, second.pk} <= {row['id'] for row in rows}


def test_a_payment_of_the_rest_locks_the_account_it_came_from(operator, income, issued_account):
    """Falla si 2 pagos a la vez del mismo cobro deciden el estado de la cuenta sin esperarse."""
    first = move_rest(income, operator, '600000.00', '400000.00')
    second = move_rest(first, operator, '100000.00', '300000.00')

    locked = lock_billing_rows(income_ids=[second.pk], include_origin_documents=True)

    assert set(locked.incomes) == {income.pk, first.pk, second.pk}
    assert set(locked.documents) == {issued_account.pk}
