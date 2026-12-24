"""The reconciled evidence of a hosting keeps the currency of each reference."""
import pytest

from accounts.models import HostingEvidence, HostingEvidenceGroup, ProjectHosting
from accounts.services.billing_read import project_hosting_read
from content.models import Document

pytestmark = pytest.mark.django_db


@pytest.mark.parametrize(('currency', 'differs'), [('USD', True), ('COP', False)])
def test_an_account_is_compared_in_its_own_currency(project, admin_user, payment, account, currency, differs):
    """Fails if an account loses its currency, or if only its number is compared with the payment."""
    Document.objects.filter(pk=account.pk).update(currency=currency)
    group = HostingEvidenceGroup.objects.create(
        hosting=ProjectHosting.objects.create(project=project), label='Ciclo 1',
    )
    HostingEvidence.objects.create(group=group, payment=payment)
    HostingEvidence.objects.create(group=group, document=account)

    shown = project_hosting_read(project.pk, admin_user)['evidence_groups'][0]

    assert {row['kind']: row.get('currency') for row in shown['evidence']} == {'payment': 'COP', 'account': currency}
    assert shown['amounts_differ'] is differs
