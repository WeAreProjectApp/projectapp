"""An invited client can use the password that the invitation carries."""
import re

import pytest
from django.contrib.auth import get_user_model

from accounts.access_models import AccessEvent
from accounts.models import UserProfile
from accounts.services.access import change_access, complete_access
from accounts.services.tokens import get_password_reset_verified_token

User = get_user_model()

pytestmark = pytest.mark.django_db

EMAIL = 'ana@example.com'
CHOSEN_PASSWORD = 'NewStrongPass456!'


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


@pytest.fixture
def recover_password(api_client, mailoutbox):
    """Follow a recovery to the end with the emailed code and return its last answer."""
    def recover(email):
        requested = api_client.post(
            '/api/accounts/password-reset/request/', {'email': email}, format='json',
        ).json()
        code = re.search(r'código de verificación es: (\d{6})', mailoutbox[-1].body).group(1)
        verified = api_client.post(
            '/api/accounts/password-reset/verify-code/',
            {'reset_request_token': requested['reset_request_token'], 'code': code},
            format='json',
        ).json()
        return api_client.post(
            '/api/accounts/password-reset/confirm/',
            {'reset_verified_token': verified['reset_verified_token'], 'new_password': CHOSEN_PASSWORD},
            format='json',
        )

    return recover


@pytest.fixture
def team_notices(monkeypatch):
    """Collect what the team would be told, instead of emailing it."""
    notices = []
    for event in ('client_first_login', 'email_validated'):
        monkeypatch.setattr(
            f'accounts.tasks.notify_team_{event}_task',
            lambda user_id, event=event: notices.append((event, user_id)),
        )
    return notices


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


def test_invited_client_enters_with_the_password_chosen_in_the_recovery(
    api_client, emailed_password, recover_password, mailoutbox,
):
    """Fails if a client that recovers before signing in is asked for another code."""
    session = recover_password(EMAIL).json()
    mailoutbox.clear()

    response = api_client.post(
        '/api/accounts/login/', {'email': EMAIL, 'password': CHOSEN_PASSWORD}, format='json',
    )

    assert session['user']['is_onboarded'] is True
    assert User.objects.get(email=EMAIL).profile.is_onboarded is True
    assert response.json()['requires_verification'] is False
    assert mailoutbox == []


def test_recovery_leaves_the_same_trace_as_a_first_sign_in_with_a_code(
    emailed_password, recover_password,
):
    """Fails if the team still reads that the client never entered, or an unverified address."""
    recover_password(EMAIL)

    client = User.objects.get(email=EMAIL)
    events = AccessEvent.objects.filter(user=client).values_list('action', 'method', 'surface')
    assert client.profile.email_verified is True
    assert client.profile.email_verified_at is not None
    assert client.last_login is not None
    assert list(events) == [('login', 'code', 'platform')]


def test_later_sign_in_with_a_code_keeps_the_password_chosen_in_the_recovery(
    emailed_password, recover_password, rf,
):
    """Fails if the next access erases the password that the client has just chosen."""
    recover_password(EMAIL)
    client = User.objects.get(email=EMAIL)

    complete_access(client, method='code', surface='platform', request=rf.post('/'))

    client.refresh_from_db()
    assert client.check_password(CHOSEN_PASSWORD) is True


def test_team_is_told_that_the_client_entered_through_the_recovery(
    emailed_password, recover_password, team_notices, django_capture_on_commit_callbacks,
):
    """Fails if the first access of a client goes unnoticed when it is a recovery."""
    with django_capture_on_commit_callbacks(execute=True):
        recover_password(EMAIL)

    client = User.objects.get(email=EMAIL)
    assert team_notices == [('client_first_login', client.pk), ('email_validated', client.pk)]


def test_recovery_of_a_client_that_had_entered_changes_only_the_password(
    client_user, recover_password, team_notices, django_capture_on_commit_callbacks,
):
    """Fails if a recovery is taken for the first access of someone who already had one."""
    profile = UserProfile.objects.filter(user=client_user).values(
        'is_onboarded', 'email_verified', 'email_verified_at',
    )
    before = profile.get()

    with django_capture_on_commit_callbacks(execute=True):
        response = recover_password(client_user.email)

    client_user.refresh_from_db()
    assert response.status_code == 200
    assert client_user.check_password(CHOSEN_PASSWORD) is True
    assert profile.get() == before
    assert before['is_onboarded'] is True
    assert team_notices == []


def test_recovery_does_not_give_back_an_access_that_the_team_removed(
    api_client, admin_user, emailed_password,
):
    """Fails if a recovery that was under way opens an account that the team turned off."""
    client = User.objects.get(email=EMAIL)
    verified_token = get_password_reset_verified_token(client)
    change_access(client.pk, actor=admin_user, enabled=False)

    response = api_client.post(
        '/api/accounts/password-reset/confirm/',
        {'reset_verified_token': verified_token, 'new_password': CHOSEN_PASSWORD},
        format='json',
    )

    client.refresh_from_db()
    assert response.status_code == 401
    assert client.is_active is False
    assert client.profile.is_onboarded is False
    assert client.check_password(emailed_password) is True


def test_disabled_client_is_not_emailed_a_recovery_code(api_client, disabled_client, mailoutbox):
    """Fails if an account that the team turned off is sent the code that lets it back in."""
    response = api_client.post(
        '/api/accounts/password-reset/request/', {'email': disabled_client.email}, format='json',
    )

    assert response.status_code == 200
    assert mailoutbox == []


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
