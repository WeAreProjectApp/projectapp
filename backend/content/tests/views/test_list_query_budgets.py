"""The proposal and diagnostic lists read only what they show, however many rows they have."""
import pytest
from accounts.models import Deliverable, Project
from accounts.services.proposal_client_service import get_or_create_client_for_proposal
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from content.mcp.proposal_tools import list_proposals as assistant_list_proposals
from content.models import BusinessProposal, DiagnosticSection
from content.services.diagnostic_service import create_diagnostic

pytestmark = pytest.mark.django_db


def client_profile(number):
    return get_or_create_client_for_proposal(
        name=f'Cliente {number}', email=f'cliente-{number}@test.com', phone='', company=f'Empresa {number}',
    )


def approved_proposal(number, actor):
    """A proposal whose client and project no other proposal shares."""
    client = client_profile(number)
    project = Project.objects.create(name=f'Proyecto {number}', client=client.user)
    package = Deliverable.objects.create(project=project, title='Propuesta aprobada', uploaded_by=actor)
    return BusinessProposal.objects.create(
        title=f'Propuesta {number}', client=client, client_name=client.company_name, total_investment=1_000_000,
        status=BusinessProposal.Status.ACCEPTED, deliverable=package,
    )


def panel_rows(admin_client):
    return admin_client.get(reverse('list-proposals')).data


def assistant_rows(_admin_client):
    return assistant_list_proposals({})['results']


@pytest.mark.parametrize('read_rows', [panel_rows, assistant_rows])
def test_more_proposals_do_not_add_queries(admin_client, admin_user, read_rows):
    # Bug caught: each proposal adds some 25 queries, for client counts that the list does not show.
    approved_proposal(1, admin_user)
    read_rows(admin_client)  # Warms up what the first request caches.
    with CaptureQueriesContext(connection) as with_one:
        read_rows(admin_client)
    approved_proposal(2, admin_user)
    approved_proposal(3, admin_user)

    with CaptureQueriesContext(connection) as with_three:
        rows = read_rows(admin_client)

    assert len(with_three) == len(with_one)
    assert {row['client']['company'] for row in rows} == {'Empresa 1', 'Empresa 2', 'Empresa 3'}
    assert {row['linked_project']['name'] for row in rows} == {'Proyecto 1', 'Proyecto 2', 'Proyecto 3'}


def test_the_diagnostic_list_does_not_load_the_sections(admin_client):
    # Bug caught: the list brings the whole content of every section of every diagnostic.
    create_diagnostic(client=client_profile(1))

    with CaptureQueriesContext(connection) as captured:
        rows = admin_client.get(reverse('list-diagnostics')).data

    assert [row['client']['company'] for row in rows] == ['Empresa 1']
    assert not [query for query in captured if DiagnosticSection._meta.db_table in query['sql']]
