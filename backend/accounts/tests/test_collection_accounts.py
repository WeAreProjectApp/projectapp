from decimal import Decimal
from unittest.mock import patch

import pytest
from django.contrib.auth import get_user_model
from django.urls import resolve

from accounts.models import Deliverable, Project, UserProfile
from accounts.tests.collection_account_helpers import draft_account
from content.models import CompanySettings, Document, DocumentCollectionAccount
from content.services.document_type_codes import COLLECTION_ACCOUNT
from content.services.document_type_utils import get_collection_account_document_type


@pytest.fixture
def other_client(db):
    user = get_user_model().objects.create_user(
        username='other@test.com',
        email='other@test.com',
        password='pass12345',
    )
    UserProfile.objects.create(user=user, role=UserProfile.ROLE_CLIENT, is_onboarded=True)
    return user


@pytest.mark.django_db
def test_client_list_excludes_draft_collection_accounts(
    api_client, admin_user, client_headers, project,
):
    draft_account(admin_user, project=project, concept='Hidden draft')

    resp = api_client.get('/api/accounts/collection-accounts/', **client_headers)

    assert resp.status_code == 200
    assert resp.json() == []


@pytest.mark.django_db
def test_issue_then_client_sees_account(
    api_client, admin_user, admin_headers, client_headers, project,
):
    aid = draft_account(admin_user, project=project, concept='Dev milestone').pk

    issue = api_client.post(
        f'/api/accounts/collection-accounts/{aid}/issue/',
        format='json',
        **admin_headers,
    )
    assert issue.status_code == 200
    assert issue.json()['commercial_status'] == 'issued'
    assert issue.json()['public_number']

    lst = api_client.get('/api/accounts/collection-accounts/', **client_headers)
    assert len(lst.json()) == 1
    assert lst.json()[0]['id'] == aid


@pytest.mark.django_db
@pytest.mark.parametrize('action', ['mark-paid', 'mark-cancelled'])
def test_an_issued_account_changes_only_from_the_panel(api_client, admin_user, admin_headers, project, action):
    """Fails if the portal changes the status of an issued account."""
    url = f'/api/accounts/collection-accounts/{draft_account(admin_user, project=project).pk}/'
    issue = api_client.post(f'{url}issue/', format='json', **admin_headers)
    assert issue.json()['commercial_status'] == 'issued'

    api_client.post(f'{url}{action}/', format='json', **admin_headers)

    assert api_client.get(url, **admin_headers).json()['commercial_status'] == 'issued'
    assert resolve(f'{url}{action}/').url_name == 'nuxt-page'


@pytest.mark.django_db
def test_commercial_is_overdue_derived(project, client_user):
    dt = get_collection_account_document_type()
    doc = Document.objects.create(
        title='Overdue test',
        document_type=dt,
        commercial_status=Document.CommercialStatus.ISSUED,
        project=project,
        client_user=client_user,
        due_date='2020-01-01',
        total=Decimal('1'),
    )
    DocumentCollectionAccount.objects.create(document=doc)
    from content.services.collection_account_service import commercial_is_overdue

    assert commercial_is_overdue(doc) is True


@pytest.mark.django_db
def test_get_collection_account_detail_returns_404_for_unknown_id(api_client, admin_headers):
    resp = api_client.get(
        '/api/accounts/collection-accounts/999999/',
        **admin_headers,
    )

    assert resp.status_code == 404


@pytest.mark.django_db
def test_get_collection_account_pdf_returns_pdf_attachment_when_issued(
    api_client, admin_user, admin_headers, project, settings, tmp_path,
):
    settings.MEDIA_ROOT = tmp_path
    aid = draft_account(admin_user, project=project, concept='PDF doc').pk
    issued = api_client.post(
        f'/api/accounts/collection-accounts/{aid}/issue/',
        format='json',
        **admin_headers,
    )

    document = Document.objects.get(pk=aid)
    with document.generated_file.open('rb') as archived_file:
        archived_pdf = archived_file.read()
    with patch(
        'content.services.collection_account_pdf_service'
        '.CollectionAccountPdfService.generate',
        side_effect=AssertionError('issued PDF must come from storage'),
    ) as generate:
        resp = api_client.get(
            f'/api/accounts/collection-accounts/{aid}/pdf/',
            **admin_headers,
        )

    assert resp.status_code == 200
    assert resp['Content-Type'] == 'application/pdf'
    assert resp.content == archived_pdf
    generate.assert_not_called()
    # The client saves the file under the consecutivo, exactly as the panel and
    # the email attachment name it — not a lowercased slug of it.
    public_number = issued.json()['public_number']
    assert public_number
    assert resp['Content-Disposition'] == (
        f'attachment; filename="{public_number}.pdf"'
    )


@pytest.mark.django_db
def test_issue_collection_account_returns_400_when_no_issuer_profile_exists(
    api_client, admin_user, admin_headers, project,
):
    from content.models import IssuerProfile

    aid = draft_account(admin_user, project=project, concept='No issuer').pk
    IssuerProfile.objects.all().delete()

    resp = api_client.post(
        f'/api/accounts/collection-accounts/{aid}/issue/',
        format='json',
        **admin_headers,
    )

    assert resp.status_code == 400
    assert 'issuer' in resp.json()['detail'].lower()


@pytest.mark.django_db
def test_issue_refuses_a_draft_over_the_deliverable_of_another_project(
    api_client, admin_user, admin_headers, project,
):
    """Fails if an account is issued for something delivered in another project."""
    other = Project.objects.create(
        name='Other CA project', client=project.client, status=Project.STATUS_ACTIVE, progress=0,
    )
    foreign = Deliverable.objects.create(
        project=other, title='Foreign', uploaded_by=admin_user, category=Deliverable.CATEGORY_OTHER,
    )
    account = draft_account(admin_user, project=project)
    Document.objects.filter(pk=account.pk).update(deliverable=foreign)

    resp = api_client.post(
        f'/api/accounts/collection-accounts/{account.pk}/issue/',
        format='json',
        **admin_headers,
    )

    assert resp.status_code == 400
    assert resp.json()['detail'] == 'La entrega pertenece a otro proyecto.'
    account.refresh_from_db()
    assert account.commercial_status == 'draft'


@pytest.mark.django_db
def test_admin_list_collection_accounts_filters_by_project_id_query_param(
    api_client, admin_user, admin_headers, project,
):
    other = Project.objects.create(
        name='Other CA project',
        client=project.client,
        status=Project.STATUS_ACTIVE,
        progress=0,
    )
    draft_account(admin_user, project=project, concept='On target project')
    draft_account(admin_user, project=other, concept='On other project')

    resp = api_client.get(
        f'/api/accounts/collection-accounts/?project_id={project.id}',
        **admin_headers,
    )

    assert resp.status_code == 200
    rows = resp.json()
    assert len(rows) == 1
    assert rows[0]['title'] == 'Cuenta de cobro — On target project'


@pytest.mark.django_db
def test_client_get_pdf_for_draft_collection_account_returns_404(
    api_client, admin_user, client_headers, project,
):
    aid = draft_account(admin_user, project=project, concept='Draft hidden').pk

    resp = api_client.get(
        f'/api/accounts/collection-accounts/{aid}/pdf/',
        **client_headers,
    )

    assert resp.status_code == 404


@pytest.mark.django_db
def test_admin_list_filters_by_client_user_id_query_param(
    api_client, admin_user, admin_headers, project, client_user, other_client,
):
    draft_account(admin_user, project=project, concept='For client')
    draft_account(admin_user, client_user=other_client, concept='For another client')

    resp = api_client.get(
        f'/api/accounts/collection-accounts/?client_user_id={client_user.id}',
        **admin_headers,
    )

    assert resp.status_code == 200
    rows = resp.json()
    assert len(rows) == 1
    assert rows[0]['title'] == 'Cuenta de cobro — For client'


@pytest.mark.django_db
def test_admin_list_filters_by_commercial_status_query_param(
    api_client, admin_user, admin_headers, project,
):
    draft_account(admin_user, project=project, concept='Draft one')

    resp = api_client.get(
        '/api/accounts/collection-accounts/?commercial_status=draft',
        **admin_headers,
    )
    issued = api_client.get(
        '/api/accounts/collection-accounts/?commercial_status=issued',
        **admin_headers,
    )

    assert resp.status_code == 200
    rows = resp.json()
    assert len(rows) == 1
    assert rows[0]['commercial_status'] == 'draft'
    assert issued.json() == []


@pytest.mark.django_db
def test_admin_get_collection_account_detail_returns_200(
    api_client, admin_user, admin_headers, project,
):
    """Fails if the detail hides from the team what the account says."""
    aid = draft_account(
        admin_user, project=project, concept='Detail test', city='Bogotá', notes='Some notes',
    ).pk

    resp = api_client.get(
        f'/api/accounts/collection-accounts/{aid}/',
        **admin_headers,
    )

    assert resp.status_code == 200
    data = resp.json()
    assert data['id'] == aid
    assert data['title'] == 'Cuenta de cobro — Detail test'
    assert data['commercial_status'] == 'draft'
    assert data['document_type']['code'] == COLLECTION_ACCOUNT
    assert data['city'] == 'Bogotá'
    assert data['notes'] == 'Some notes'


@pytest.mark.django_db
def test_admin_detail_shows_where_to_pay(api_client, admin_user, admin_headers, project):
    """Fails if the detail loses the bank account the client has to pay into."""
    company = CompanySettings.load()
    company.bank_name = 'Test bank'
    company.bank_account_number = '123456789'
    company.save()
    aid = draft_account(admin_user, project=project).pk

    resp = api_client.get(
        f'/api/accounts/collection-accounts/{aid}/',
        **admin_headers,
    )

    assert resp.status_code == 200
    assert resp.json()['payment_methods'][0]['bank_name'] == 'Test bank'
    assert resp.json()['payment_methods'][0]['account_number'] == '123456789'


@pytest.mark.django_db
def test_admin_detail_adds_the_tax_to_each_line(api_client, admin_user, admin_headers, project):
    """Fails if a line stops adding its tax to its quantity times its price."""
    aid = draft_account(
        admin_user, project=project, quantity='2', unit_price='50000.00', vat_rate=Decimal('19'),
    ).pk

    resp = api_client.get(
        f'/api/accounts/collection-accounts/{aid}/',
        **admin_headers,
    )

    assert resp.status_code == 200
    items = resp.json()['items']
    assert len(items) == 1
    assert Decimal(items[0]['line_total']) == Decimal('119000.00')
    assert Decimal(items[0]['tax_amount']) == Decimal('19000.00')


@pytest.mark.django_db
def test_client_cannot_list_another_clients_project_collection_accounts(
    api_client, admin_user, admin_headers, client_headers, other_client,
):
    other_project = Project.objects.create(
        name='Other Project', client=other_client, status=Project.STATUS_ACTIVE, progress=0,
    )
    aid = draft_account(admin_user, project=other_project).pk
    issue = api_client.post(
        f'/api/accounts/collection-accounts/{aid}/issue/',
        format='json',
        **admin_headers,
    )
    assert issue.status_code == 200

    resp = api_client.get(
        f'/api/accounts/collection-accounts/?project_id={other_project.id}',
        **client_headers,
    )

    assert resp.status_code == 200
    assert resp.json() == []


@pytest.mark.django_db
def test_issue_collection_account_returns_404_for_nonexistent_account(api_client, admin_headers):
    resp = api_client.post(
        '/api/accounts/collection-accounts/999999/issue/',
        format='json',
        **admin_headers,
    )

    assert resp.status_code == 404
