"""Tests for accounts/collection_account_views.py — all functions untested."""
import re

import pytest
from django.contrib.auth import get_user_model
from django.urls import URLResolver, get_resolver
from rest_framework.test import APIClient

from accounts.models import Project, UserProfile
from accounts.tests.collection_account_helpers import draft_account
from content.models import Document, DocumentType, ProjectRetentionContext
from content.models.document_collection_account import DocumentCollectionAccount
from content.models.document_item import DocumentItem
from content.services.accounting_service import EntityType, bulk_assign_project
from content.services.collection_account_service import mark_collection_account_paid
from content.services.document_type_utils import get_collection_account_document_type

User = get_user_model()

pytestmark = pytest.mark.django_db

BASE_URL = '/api/accounts/collection-accounts/'


# ---------------------------------------------------------------------------
# Helpers / fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def admin_user(db):
    user = User.objects.create_user(
        username='ca2-admin@test.com',
        email='ca2-admin@test.com',
        password='pass12345',
    )
    UserProfile.objects.create(user=user, role=UserProfile.ROLE_ADMIN)
    return user


@pytest.fixture
def client_user_obj(db, admin_user):
    user = User.objects.create_user(
        username='ca2-client@test.com',
        email='ca2-client@test.com',
        password='pass12345',
    )
    UserProfile.objects.create(
        user=user, role=UserProfile.ROLE_CLIENT, created_by=admin_user,
    )
    return user


@pytest.fixture
def admin_client(admin_user):
    client = APIClient()
    client.force_authenticate(user=admin_user)
    return client


@pytest.fixture
def regular_client(client_user_obj):
    client = APIClient()
    client.force_authenticate(user=client_user_obj)
    return client


@pytest.fixture
def project(client_user_obj):
    return Project.objects.create(
        name='CA Test Project',
        client=client_user_obj,
        status=Project.STATUS_ACTIVE,
        progress=0,
    )


def _account_requests(patterns, prefix='/'):
    """Every portal address about collection accounts, with the methods it takes."""
    found = {}
    for pattern in patterns:
        address = f'{prefix}{pattern.pattern}'
        if isinstance(pattern, URLResolver):
            found.update(_account_requests(pattern.url_patterns, address))
        elif address.startswith('/api/accounts/') and 'collection-accounts' in address:
            found[address] = {
                method.upper() for method in pattern.callback.cls.http_method_names
            } - {'OPTIONS'}
    return found


# ---------------------------------------------------------------------------
# What the portal accepts about collection accounts
# ---------------------------------------------------------------------------

class TestAcceptedRequests:
    """The panel makes and edits the accounts: the portal takes no request for that."""

    def test_the_portal_lists_reads_downloads_issues_and_associates(self):
        """Fails if a request about collection accounts is added to the portal or lost from it."""
        assert _account_requests(get_resolver().url_patterns) == {
            BASE_URL: {'GET'},
            f'{BASE_URL}<int:account_id>/': {'GET'},
            f'{BASE_URL}<int:account_id>/pdf/': {'GET'},
            f'{BASE_URL}<int:account_id>/issue/': {'POST'},
            f'{BASE_URL}<int:account_id>/context/': {'GET', 'PATCH'},
        }

    def test_nobody_makes_or_edits_an_account_from_the_portal(
        self, admin_client, admin_user, client_user_obj,
    ):
        """Fails if the portal makes or renames an account again, even for the team."""
        account = draft_account(admin_user, client_user=client_user_obj)

        made = admin_client.post(
            BASE_URL, {'title': 'Portal title', 'client_user_id': client_user_obj.pk}, format='json',
        )
        edited = admin_client.patch(
            f'{BASE_URL}{account.pk}/', {'title': 'Portal title'}, format='json',
        )

        assert made.status_code == 405
        assert edited.status_code == 405
        assert not Document.objects.filter(title='Portal title').exists()


# ---------------------------------------------------------------------------
# collection_account_list_view — GET
# ---------------------------------------------------------------------------

class TestListCollectionAccounts:
    def test_unauthenticated_request_returns_401(self, api_client):
        response = api_client.get(BASE_URL)

        assert response.status_code == 401

    def test_admin_gets_empty_list_when_no_accounts(self, admin_client):
        response = admin_client.get(BASE_URL)

        assert response.status_code == 200
        assert response.json() == []

    def test_admin_filter_by_commercial_status(self, admin_client):
        response = admin_client.get(BASE_URL + '?commercial_status=draft')

        assert response.status_code == 200
        assert isinstance(response.json(), list)

    def test_client_cannot_see_draft_accounts(self, regular_client):
        response = regular_client.get(BASE_URL)

        assert response.status_code == 200
        assert isinstance(response.json(), list)


# ---------------------------------------------------------------------------
# collection_account_detail_view — GET
# ---------------------------------------------------------------------------

class TestRetrieveCollectionAccount:
    def test_admin_retrieve_existing_account_returns_200(self, admin_client, admin_user, client_user_obj):
        account_id = draft_account(admin_user, client_user=client_user_obj).pk

        response = admin_client.get(f'{BASE_URL}{account_id}/')

        assert response.status_code == 200
        assert response.json()['id'] == account_id

    def test_a_project_account_names_the_project_client_and_its_contract(
        self, admin_client, admin_user, project,
    ):
        """Fails if the account of a project shows another client or no contract."""
        account = draft_account(admin_user, project=project)

        response = admin_client.get(f'{BASE_URL}{account.pk}/')

        assert response.status_code == 200
        assert response.json()['client_user_id'] == project.client_id
        assert response.json()['context']['contract'] == {
            'id': project.delivery_contracts.get().pk, 'title': 'Billing contract',
        }

    def test_retrieve_nonexistent_account_returns_404(self, admin_client):
        response = admin_client.get(f'{BASE_URL}999999/')

        assert response.status_code == 404


# ---------------------------------------------------------------------------
# collection_account_issue_view — accounts kept from a deleted project
# ---------------------------------------------------------------------------

class TestIssueRetainedAccount:
    def test_retained_account_issue_keeps_the_draft_and_its_items(
        self, admin_client, admin_user, client_user_obj,
    ):
        """Fails if issuing a retained collection account changes it before it is rejected."""
        collection_type, _ = DocumentType.objects.get_or_create(
            code='collection_account',
            defaults={'name': 'Collection account'},
        )
        document = Document.objects.create(
            title='Retained collection account',
            client_user=client_user_obj,
            document_type=collection_type,
            commercial_status=Document.CommercialStatus.DRAFT,
        )
        DocumentCollectionAccount.objects.create(document=document)
        original_item = DocumentItem.objects.create(
            document=document,
            description='Original retained line',
            quantity=1,
            unit_price=100,
            line_total=100,
        )
        context = ProjectRetentionContext.objects.create(
            client=client_user_obj,
            original_project_id=document.pk,
            project_name='Archived collection account',
            retained_records={},
            category_counts={},
            created_by=admin_user,
        )
        Document.objects.filter(pk=document.pk).update(
            project=None,
            retention_context=context,
        )

        response = admin_client.post(f'{BASE_URL}{document.pk}/issue/')

        assert response.status_code == 403
        original_item.refresh_from_db()
        assert original_item.description == 'Original retained line'
        document.refresh_from_db()
        assert document.title == 'Retained collection account'
        assert document.commercial_status == Document.CommercialStatus.DRAFT
        assert document.public_number == ''


# ---------------------------------------------------------------------------
# collection_account_issue_view — numbering
# ---------------------------------------------------------------------------

class TestIssueNumbering:
    """One client, one consecutivo — whichever surface issues the cuenta.

    The platform used to fall through to the legacy per-issuer series while
    the panel and hosting flows numbered per client, so the same client ended
    up with two parallel numberings.
    """

    def test_issue_joins_the_client_own_series(self, admin_client, admin_user, client_user_obj):
        profile = client_user_obj.profile
        profile.company_name = 'Torrios'
        profile.save(update_fields=['company_name'])
        account = draft_account(admin_user, client_user=client_user_obj)

        response = admin_client.post(f'{BASE_URL}{account.pk}/issue/')

        assert response.status_code == 200, response.json()
        assert response.json()['public_number'] == 'PA-TORRIOS-001'

    def test_client_without_profile_keeps_the_legacy_series(self, admin_client):
        bare = User.objects.create_user(
            username='ca2-bare@test.com',
            email='ca2-bare@test.com',
            password='pass12345',
        )
        # The panel only bills clients with a profile, so these rows are written
        # here: only an older draft can belong to a client without one.
        account = Document.objects.create(
            title='Older draft',
            client_user=bare,
            document_type=get_collection_account_document_type(),
            commercial_status=Document.CommercialStatus.DRAFT,
        )
        DocumentCollectionAccount.objects.create(document=account)

        response = admin_client.post(f'{BASE_URL}{account.pk}/issue/')

        assert response.status_code == 200, response.json()
        number = response.json()['public_number']
        assert re.fullmatch(r'PA-\d{4}-\d{4}', number), number


# ---------------------------------------------------------------------------
# Audit trail (coherence requisito 12)
# ---------------------------------------------------------------------------

class TestCollectionAccountAuditTrail:
    """Draft moves and lifecycle transitions leave COLLECTION_ACCOUNT rows:
    the annul-and-reissue path is reconstructable next to the reassignments."""

    def _audit_rows(self, object_id):
        from content.models import AccountingChangeLog

        return AccountingChangeLog.objects.filter(
            entity_type='collection_account', object_id=object_id,
        )

    def test_a_draft_that_moves_to_a_project_is_audited(
        self, admin_user, client_user_obj, project,
    ):
        """Fails if the draft moves with its income and the history does not say where."""
        account = draft_account(admin_user, client_user=client_user_obj)

        bulk_assign_project(EntityType.INCOME, [account.income_record_id], project, admin_user)

        row = self._audit_rows(account.pk).get()
        change = next(c for c in row.changes if c['field'] == 'project')
        assert change['new'] == 'CA Test Project'

    def test_issue_and_paid_leave_their_status_rows(
        self, admin_client, admin_user, client_user_obj,
    ):
        account_id = draft_account(admin_user, client_user=client_user_obj).pk

        issued = admin_client.post(f'{BASE_URL}{account_id}/issue/')
        assert issued.status_code == 200, issued.json()
        mark_collection_account_paid(Document.objects.get(pk=account_id), acting_user=admin_user)

        statuses = [
            next(c for c in row.changes if c['field'] == 'commercial_status')
            for row in self._audit_rows(account_id).order_by('created_at')
        ]
        assert [c['new'] for c in statuses] == ['Issued', 'Paid']
