"""Collection accounts for the portal tests, made with the service the panel uses."""
from datetime import date
from decimal import Decimal

from accounts.models import ProjectContract
from content.models import Document, IncomeRecord
from content.services.collection_account_create_service import (
    create_income_collection_account_draft,
)


def project_context(project):
    """Select an actual contract explicitly in project-account test inputs."""
    contract = ProjectContract.objects.filter(project=project, key='billing-test').first()
    if contract is None:
        source = Document.objects.create(title='Billing contract', project=project, client_user=project.client)
        contract = ProjectContract.objects.create(project=project, key='billing-test', title='Billing contract', document=source)
    return {'billing_nature': 'contract', 'contract_id': contract.pk}


def draft_account(
    acting_user, *, project=None, client_user=None, concept='Test service',
    quantity='1', unit_price='100000.00', **fields,
):
    """A draft with one line over a new expected income, ready to be issued.

    With a project, the client is its owner and the account goes under a contract
    of that project. ``fields`` reaches the panel service as it is: ``vat_rate``,
    ``city``, ``contract_id``…
    """
    profile = (project.client if project else client_user).profile
    quantity, unit_price = Decimal(quantity), Decimal(unit_price)
    total = quantity * unit_price
    income = IncomeRecord.objects.create(
        concept=concept, kind=IncomeRecord.Kind.EXPECTED, client=profile, project=project,
        period_date=date(2026, 10, 1), total_amount=total,
        gustavo_amount=total / 2, carlos_amount=total / 2,
    )
    data = {
        'client_profile_id': profile.pk,
        'income_record_id': income.pk,
        'items': [{'description': concept, 'quantity': quantity, 'unit_price': unit_price}],
        **(project_context(project) if project else {}),
        **fields,
    }
    return create_income_collection_account_draft(data, acting_user=acting_user)
