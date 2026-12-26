"""Payment eligibility and the separate documentary state of an income."""

ISSUED_ACCOUNT_STATUSES = frozenset({'issued', 'paid'})
MISSING_ACCOUNT_REASON = 'Primero genera y emite una cuenta de cobro para este ingreso.'


def settlement_blocked_reason(*, kind, pending):
    if kind != 'expected':
        return 'Solo se puede liquidar un ingreso esperado.'
    if pending <= 0:
        return 'Este ingreso esperado ya está completamente pagado.'
    return ''


def issued_collection_account(income):
    """The matching issued or paid cuenta, independently of payment eligibility.

    Documentary state: a cuenta de cobro of this
    income, issued or paid, for its project and its client's user. Newest
    first, so a re-issue after a cancellation is the one that answers.
    """
    return issued_collection_accounts([income]).get(income.pk)


def issued_collection_accounts(incomes):
    """{income id: that account} for a whole list, in one query."""
    from content.models import Document

    billed = {income.pk: income for income in incomes if income.client_id}
    documents = (
        Document.objects
        .filter(
            income_record_id__in=billed,
            document_type__code='collection_account',
            commercial_status__in=ISSUED_ACCOUNT_STATUSES,
        )
        .select_related('collection_account')
        .order_by('-created_at', '-pk')
    )
    accounts = {}
    for document in documents:
        income = billed[document.income_record_id]
        if (document.project_id == income.project_id
                and document.client_user_id == income.client.user_id):
            accounts.setdefault(income.pk, document)
    return accounts


def origin_collection_accounts(incomes):
    """{income id: account that charges it} for the balances moved out of another income.

    The account of that income waits for the payment: nobody has to issue
    another one, and it is the one the confirmation names. For a balance with
    an account of its own it only answers while part of it is beyond that
    account, and never for one reassigned to another client.
    """
    from content.services.accounting_settlement_service import (
        balances_moved_out_of, charged_parts, of_another_client, origins_of,
    )

    steps = origins_of(incomes)
    origins = {origin.pk: origin for path in steps.values() for _, origin in path}
    accounts = issued_collection_accounts(origins.values())
    moved = balances_moved_out_of(accounts)
    charged = {
        pk: {part.pk for part, _ in charged_parts(account, origins[pk], moved)}
        for pk, account in accounts.items()
    }
    found = {}
    for income in incomes:
        for _, origin in steps[income.pk]:
            if of_another_client(origin, income):
                break
            if income.pk in charged.get(origin.pk, ()):
                found[income.pk] = accounts[origin.pk]
                break
    return found


def attach_origin_accounts(incomes):
    """Let a whole list answer ``billed_by_its_origin`` with the queries of one balance."""
    incomes = list(incomes)
    moved = [income for income in incomes if income.source_ref.startswith('income:')]
    accounts = origin_collection_accounts(moved)
    for income in moved:
        income.has_origin_account = income.pk in accounts
    return incomes


def billed_by_its_origin(income):
    known = income.__dict__.get('has_origin_account')
    return income.pk in origin_collection_accounts([income]) if known is None else known
