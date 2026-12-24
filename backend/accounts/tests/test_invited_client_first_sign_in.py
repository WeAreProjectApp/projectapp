"""An invited client can use the password that the invitation carries."""
import re

import pytest
from django.contrib.auth import get_user_model

User = get_user_model()

pytestmark = pytest.mark.django_db

EMAIL = 'ana@example.com'


@pytest.fixture
def emailed_password(api_client, admin_headers, mailoutbox):
    """Invite a client from the portal and return the password of the email."""
    api_client.post(
        '/api/accounts/clients/',
        {'email': EMAIL, 'first_name': 'Ana', 'last_name': 'Vega'},
        format='json',
        **admin_headers,
    )
    return re.search(r'Contraseña temporal: (\S+)', mailoutbox[-1].body).group(1)


@pytest.fixture
def disabled_client(client_user):
    """A client whose access the team turned off."""
    client_user.is_active = False
    client_user.save(update_fields=['is_active'])
    return client_user


def test_invited_client_signs_in_with_the_emailed_password(api_client, emailed_password):
    """Fails if the invitation carries a password that the sign-in rejects."""
    response = api_client.post(
        '/api/accounts/login/', {'email': EMAIL, 'password': emailed_password}, format='json',
    )

    assert response.status_code == 200
    assert response.json()['requires_verification'] is True


def test_invited_client_receives_a_recovery_code(api_client, emailed_password, mailoutbox):
    """Fails if a client that never signed in asks for a code and none is sent."""
    mailoutbox.clear()

    api_client.post('/api/accounts/password-reset/request/', {'email': EMAIL}, format='json')

    assert [message.to for message in mailoutbox] == [[EMAIL]]


def test_invited_client_is_listed_as_pending(api_client, admin_headers, emailed_password):
    """Fails if the team cannot find the client that it has just invited."""
    response = api_client.get('/api/accounts/clients/?filter=pending', **admin_headers)

    assert [client['email'] for client in response.json()] == [EMAIL]


def test_client_without_company_or_phone_is_invited(api_client, admin_headers, mailoutbox):
    """Fails if the invite window, which sends both fields empty, is rejected."""
    response = api_client.post(
        '/api/accounts/clients/',
        {'email': EMAIL, 'first_name': 'Ana', 'last_name': 'Vega', 'company_name': '', 'phone': ''},
        format='json',
        **admin_headers,
    )

    assert response.status_code == 201
    assert mailoutbox[-1].to == [EMAIL]


def test_rejected_field_says_why_in_spanish(api_client, admin_headers):
    """Fails if the window would show a reason in English that does not name the field."""
    response = api_client.post(
        '/api/accounts/clients/',
        {'email': EMAIL, 'first_name': 'Ana', 'last_name': 'Vega', 'phone': '3' * 31},
        format='json',
        **admin_headers,
    )

    assert response.status_code == 400
    assert response.json() == {'phone': ['El teléfono no puede tener más de 30 caracteres.']}


def test_invitation_needs_an_address_of_the_client(api_client, admin_headers):
    """Fails if an account is enabled on an address that nobody reads."""
    placeholder = 'cliente_7@temp.example.com'

    response = api_client.post(
        '/api/accounts/clients/',
        {'email': placeholder, 'first_name': 'Ana', 'last_name': 'Vega'},
        format='json',
        **admin_headers,
    )

    assert response.status_code == 400
    assert response.json()['detail'].startswith('Escribe el correo del cliente')
    assert User.objects.filter(email=placeholder).exists() is False


def test_resending_to_a_disabled_client_changes_nothing(
    api_client, admin_headers, disabled_client, mailoutbox,
):
    """Fails if a disabled client is emailed a password that the sign-in rejects."""
    response = api_client.post(
        f'/api/accounts/clients/{disabled_client.pk}/resend-invite/', **admin_headers,
    )

    disabled_client.refresh_from_db()
    assert response.status_code == 400
    assert response.json()['detail'] == 'Su acceso está desactivado. Reactívalo antes de reenviar la invitación.'
    assert disabled_client.check_password('pass12345') is True
    assert disabled_client.profile.is_onboarded is True
    assert mailoutbox == []
