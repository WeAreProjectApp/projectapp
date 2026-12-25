"""Creating a client with an email that already has an account: nobody is created, and it says whose it is."""
import pytest
from django.contrib.auth import get_user_model
from django.utils import timezone

from accounts.models import UserProfile
from accounts.services import proposal_client_service
from content.models import McpConnector

pytestmark = pytest.mark.django_db

EMAIL = 'ana@acme.co'


@pytest.fixture
def ana(db):
    return proposal_client_service.get_or_create_client_for_proposal(
        name='Ana Ruiz', email=EMAIL, phone='3001112233', company='Acme',
    )


def _create_from_panel(admin_client, **data):
    return admin_client.post('/api/proposals/client-profiles/create/', data, format='json')


def _create_from_assistant(api_client, **arguments):
    connector, _ = McpConnector.objects.get_or_create(slug='clients', defaults={'name': 'Gestor de Clientes'})
    connector.is_active = True
    connector.save(update_fields=['is_active'])
    response = api_client.post(f'/api/mcp/clients/{connector.generate_token()}/', {
        'jsonrpc': '2.0', 'id': 1, 'method': 'tools/call',
        'params': {'name': 'create_client', 'arguments': arguments},
    }, format='json')
    return response.data['result']['structuredContent']['error']


def _was_created(first_name):
    return UserProfile.objects.filter(user__first_name=first_name).exists()


def test_the_panel_says_whose_email_it_is_and_creates_nobody(admin_client, ana):
    """Fails if the data just typed is dropped while the answer says the client was created."""
    response = _create_from_panel(
        admin_client, name='Beto Gil', email=' ANA@acme.co', phone='3009998877', company='Otra',
    )

    assert response.status_code == 400
    assert response.data['error'] == 'client_email_taken'
    assert response.data['email'] == [
        'Ese correo ya es de «Ana Ruiz». Búscalo en la lista de clientes para usarlo.',
    ]
    ana.refresh_from_db()
    assert (ana.phone, ana.company_name) == ('3001112233', 'Acme')
    assert not _was_created('Beto')


def test_the_panel_says_that_the_client_with_that_email_is_archived(admin_client, ana):
    """Fails if it sends the operator to a list where an archived client is not shown."""
    ana.archived_at = timezone.now()
    ana.save(update_fields=['archived_at'])

    response = _create_from_panel(admin_client, name='Ana Ruiz', email=EMAIL)

    assert response.status_code == 400
    assert response.data['email'] == [
        'Ese correo ya es de «Ana Ruiz», un cliente archivado. Desarchívalo en Clientes para usarlo.',
    ]


def test_the_panel_does_not_drop_the_email_of_a_team_account_in_silence(admin_client, admin_user):
    """Fails if the client is created without the email that was typed, and nobody is told."""
    response = _create_from_panel(admin_client, name='Beto Gil', email=admin_user.email)

    assert response.status_code == 400
    assert response.data['email'] == [
        'Ese correo es de una cuenta del equipo. Escribe otro o deja el campo vacío.',
    ]
    assert not _was_created('Beto')


def test_an_account_without_a_profile_becomes_the_client(admin_client):
    """Fails if an email is refused when there is no client to look for in the list."""
    account = get_user_model().objects.create_user(username='suelta@acme.co', email='suelta@acme.co')

    response = _create_from_panel(admin_client, name='Beto Gil', email='suelta@acme.co')

    assert response.status_code == 201
    assert UserProfile.objects.get(pk=response.data['id']).user == account


def test_a_taken_billing_code_is_said_under_its_field(admin_client, ana):
    """Fails if the forms that only show errors by field stay silent when the code is taken."""
    ana.billing_code = 'ACME'
    ana.save(update_fields=['billing_code'])

    response = _create_from_panel(admin_client, name='Beto Gil', email='beto@otra.co', billing_code='acme')

    assert response.status_code == 400
    assert response.data['billing_code'] == ['Ese código de facturación ya está en uso.']


def test_the_assistant_points_to_the_client_that_has_the_email(api_client, ana):
    """Fails if the assistant announces a new client and hands back an old one, without the new data."""
    error = _create_from_assistant(api_client, name='Beto Gil', email=EMAIL, phone='3009998877')

    assert error['message'].startswith('Ese correo ya es de «Ana Ruiz».')
    assert f'No se creó ningún cliente: usa client_id={ana.pk}' in error['message']
    assert error['details'] == {'client_id': ana.pk}
    assert not _was_created('Beto')


def test_the_assistant_does_not_drop_the_email_of_a_team_account(api_client, admin_user):
    """Fails if the assistant creates the client without its email and does not say so."""
    error = _create_from_assistant(api_client, name='Beto Gil', email=admin_user.email)

    assert error['message'] == (
        'Ese correo es de una cuenta del equipo. Escribe otro o deja el campo vacío. No se creó ningún cliente.'
    )
    assert not _was_created('Beto')
