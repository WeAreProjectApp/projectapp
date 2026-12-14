"""Contract checks for the isolated admission configuration."""

from datetime import timedelta
from hashlib import sha256
from stat import S_IMODE
from uuid import uuid4

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import Client, RequestFactory, override_settings
from django.urls import NoReverseMatch, reverse

from accounts.access_models import GoogleIdentity
from accounts.models import UserProfile
from accounts.services.access import complete_access
from content import fake_qa_admission, fake_qa_binding, fake_qa_google, fake_qa_login
from content.fake_qa_copy import SETTINGS_MODULE, write_private_json
from content.fake_qa_profiles import LIMITED_CLIENT, PENDING_CLIENT, PROFILE_ACTORS, STAFF_ACTOR


@pytest.fixture
def runtime_marker(tmp_path, settings, monkeypatch):
    """Provide a private disposable root with a single verified corpus."""
    boot_id = str(uuid4())
    sha = 'a' * 40
    copy = {'id': 'b' * 64, 'sha': sha}
    (tmp_path / 'private').mkdir(mode=0o700)
    settings.STATIC_ROOT = tmp_path / 'static'
    settings.FAKE_DATA_ROOT = tmp_path
    monkeypatch.setattr(fake_qa_admission, 'prepared_context', lambda *_: (tmp_path, {}, copy))
    monkeypatch.setattr(fake_qa_admission, 'boot_identity', lambda: boot_id)
    path = fake_qa_admission.prepare_runtime(sha, 'http://127.0.0.1:4171', 'http://127.0.0.1:4172')
    monkeypatch.setenv(fake_qa_admission.RUNTIME_FILE_ENV, str(path))
    return copy, boot_id


def test_backend_marker_matches_the_prepared_copy(runtime_marker):
    """A process exposes its own launch and verified code identity."""
    copy, boot_id = runtime_marker
    marker = fake_qa_admission.backend_runtime()
    assert (marker['component'], marker['copy_id'], marker['sha'], marker['boot_id']) == (
        'django', copy['id'], copy['sha'], boot_id,
    )
    assert marker['instance_id'] == fake_qa_admission.backend_runtime()['instance_id']


def test_backend_marker_refuses_a_previous_boot(runtime_marker, monkeypatch):
    """A marker left behind by WSL cannot admit the recovered copy."""
    monkeypatch.setattr(fake_qa_admission, 'boot_identity', lambda: str(uuid4()))
    with pytest.raises(CommandError, match='no pertenece'):
        fake_qa_admission.backend_runtime()


@pytest.fixture
def bound_assignment(runtime_marker, monkeypatch):
    """Produce the private registry entry for a single confirmed browser."""
    copy, _ = runtime_marker
    fixture = {
        'case': 'pa-371', 'origin': 'http://127.0.0.1:4171', 'route': '/es-co/platform/projects/35',
        'copy': copy, 'mode': 'prepare', 'surface': 'platform',
        'actor': {'id': 7, 'role': 'admin', 'key': 'qa-team@example.test'},
        'permissions': {'panel_login': False, 'company_accounting': False, 'evaluate_requests': True},
        'scope': {'project_id': 35}, 'expires_at': int(fake_qa_binding.timezone.now().timestamp()) + 120,
    }
    proof = {'attempt': 'first', 'browser': 'titular', 'instance': str(uuid4()), 'capabilities': []}
    monkeypatch.setattr(fake_qa_binding, 'role_fixture', lambda *_a, **_kw: fixture)
    return fixture, proof, fake_qa_binding.bind_browser(fixture, **proof)


def test_browser_binding_corroborates_the_private_assignment(bound_assignment):
    """The origin reads only the match result for its sealed assignment."""
    fixture, proof, assignment = bound_assignment
    digest = fake_qa_binding._digest(assignment)
    assert assignment['permissions'] == fixture['permissions']
    assert fake_qa_binding.binding_matches(fixture['case'], proof['attempt'], proof['instance'], digest)
    assert not fake_qa_binding.binding_matches(fixture['case'], proof['attempt'], str(uuid4()), digest)
    assert not fake_qa_binding.binding_matches(fixture['case'], proof['attempt'], proof['instance'], 'c' * 64)


def test_browser_binding_refuses_a_different_instance_for_the_same_attempt(bound_assignment):
    """Rebinding requires a new attempt, even for an identical role reference."""
    fixture, proof, _ = bound_assignment
    new_instance = {**proof, 'instance': str(uuid4())}
    with pytest.raises(CommandError, match='navegador titular'):
        fake_qa_binding.bind_browser(fixture, **new_instance)


@pytest.fixture
def prepared_platform(runtime_marker, django_user_model, settings, monkeypatch):
    settings.ROOT_URLCONF = 'projectapp.urls_fake_data'
    settings.RECAPTCHA_ENABLED = False
    copy, _ = runtime_marker
    runtime = fake_qa_admission.backend_runtime()
    origin = runtime['origin']
    settings.CSRF_TRUSTED_ORIGINS = [origin]
    actor = django_user_model.objects.create_user(
        username='qa-b04-admin@example.test', email='qa-b04-admin@example.test', password='fixture-test-password',
    )
    UserProfile.objects.create(user=actor, role=UserProfile.ROLE_ADMIN, is_onboarded=True, email_verified=True)
    fixture = {
        'case': 'pa-383', 'origin': origin, 'route': '/es-co/platform/projects/35',
        'copy': copy, 'mode': 'prepare', 'surface': 'platform', 'profile': 'b04',
        'actor': {'id': actor.pk, 'role': actor.profile.role, 'key': actor.username},
        'permissions': {'panel_login': False, 'company_accounting': False, 'evaluate_requests': True},
        'scope': {'project_id': 35, 'workspace_id': 9},
        'expires_at': int(fake_qa_binding.timezone.now().timestamp()) + 120,
    }
    monkeypatch.setattr(fake_qa_binding, 'role_fixture', lambda *_a, **_kw: fixture)
    write_private_json(
        settings.FAKE_DATA_ROOT / 'private' / 'b04-access.json', {actor.username: 'fixture-test-password'},
    )
    proof = 'c' * 64
    instance = str(uuid4())
    assignment = fake_qa_binding.bind_browser(
        fixture, attempt='first', browser='titular', instance=instance, capabilities=[],
        prepare_proof_sha256=sha256(bytes.fromhex(proof)).hexdigest(),
    )
    payload = {
        'case': fixture['case'], 'attempt': 'first', 'instance': instance,
        'digest': fake_qa_binding._digest(assignment), 'proof': proof, 'launch_id': runtime['launch_id'],
    }
    browser = Client(enforce_csrf_checks=True)
    csrf = browser.get('/api/auth/config/').json()['csrf_token']

    def redeem(data=payload, *, source=origin, csrf_token=csrf):
        return browser.post(
            reverse('qa-prepare-platform-session'), data, content_type='application/json',
            HTTP_ORIGIN=source, HTTP_X_CSRFTOKEN=csrf_token,
        )

    return actor, browser, fixture, redeem, payload


@pytest.mark.django_db
def test_prepared_platform_returns_the_native_session_once(prepared_platform):
    actor, browser, _, redeem, payload = prepared_platform
    issued = redeem()
    assert issued.status_code == 200
    session = issued.json()
    assert set(session) == {'requires_verification', 'tokens', 'user'}
    assert session['user']['user_id'] == actor.pk
    assert not session['requires_verification']
    assert 'no-store' in issued.headers['Cache-Control']
    actor.refresh_from_db()
    assert actor.last_login is not None
    profile = browser.get('/api/accounts/me/', HTTP_AUTHORIZATION='Bearer ' + session['tokens']['access'])
    assert profile.json()['user_id'] == actor.pk
    assert redeem().status_code == 403
    assert fake_qa_binding.binding_matches(payload['case'], payload['attempt'], payload['instance'], payload['digest'])


@pytest.mark.django_db
@pytest.mark.parametrize(('field', 'value'), [
    ('case', 'another-case'), ('attempt', 'another-attempt'),
    ('instance', '550e8400-e29b-41d4-a716-446655440000'), ('digest', 'd' * 64),
    ('proof', 'd' * 64), ('launch_id', 'd' * 32),
])
def test_prepared_platform_retains_the_valid_binding_after_a_mismatch(prepared_platform, field, value):
    _, _, _, redeem, payload = prepared_platform
    assert redeem({**payload, field: value}).status_code == 403
    assert redeem().status_code == 200


@pytest.mark.django_db
def test_prepared_platform_requires_csrf(prepared_platform):
    _, _, _, redeem, _ = prepared_platform
    assert redeem(csrf_token='').status_code == 403
    assert redeem().status_code == 200


@pytest.mark.django_db
def test_prepared_platform_rejects_a_foreign_origin(prepared_platform):
    _, _, _, redeem, _ = prepared_platform
    with override_settings(CSRF_TRUSTED_ORIGINS=['http://127.0.0.1:4171', 'http://127.0.0.1:4173']):
        assert redeem(source='http://127.0.0.1:4173').status_code == 403
    assert redeem().status_code == 200


@pytest.mark.django_db
def test_prepared_platform_rejects_an_expired_binding(prepared_platform, monkeypatch):
    _, _, _, redeem, _ = prepared_platform
    later = fake_qa_binding.timezone.now() + timedelta(minutes=3)
    monkeypatch.setattr(fake_qa_binding.timezone, 'now', lambda: later)
    assert redeem().status_code == 403


@pytest.mark.django_db
def test_prepared_platform_keeps_onboarding_anonymous(prepared_platform, monkeypatch):
    actor, _, _, redeem, _ = prepared_platform
    actor.profile.is_onboarded = False
    actor.profile.save(update_fields=['is_onboarded'])

    def unexpected_otp(*_):
        pytest.fail('A prepared session must not start onboarding.')

    monkeypatch.setattr('accounts.views.create_and_send_otp', unexpected_otp)
    assert redeem().status_code == 403
    actor.refresh_from_db()
    assert actor.last_login is None


@pytest.mark.django_db
def test_prepared_platform_rejects_an_inactive_actor(prepared_platform):
    actor, _, _, redeem, _ = prepared_platform
    actor.is_active = False
    actor.save(update_fields=['is_active'])
    assert redeem().status_code in (401, 403)
    actor.refresh_from_db()
    assert actor.last_login is None


@pytest.mark.django_db
@override_settings(ROOT_URLCONF='projectapp.urls')
def test_prepared_platform_route_is_absent_from_the_ordinary_runtime(client):
    assert client.post('/api/qa-role-session/prepare/').status_code == 404


@pytest.mark.django_db
@override_settings(ROOT_URLCONF='projectapp.urls_fake_data')
def test_registration_binding_stops_after_ordinary_first_access(
    runtime_marker, client, django_user_model, settings, monkeypatch,
):
    """An anonymous preflight cannot reuse a first-access reference that was consumed."""
    copy, _ = runtime_marker
    account = django_user_model.objects.create_user(username=PENDING_CLIENT, email=PENDING_CLIENT)
    UserProfile.objects.create(user=account, role=UserProfile.ROLE_CLIENT, is_onboarded=False, email_verified=False)
    manifest = {'recipe': {'profile': 'staff'}}
    monkeypatch.setattr(fake_qa_login, 'prepared_context', lambda *_a, **_kw: (settings.FAKE_DATA_ROOT, manifest, copy))
    options = {
        'expected_sha': copy['sha'], 'ttl': 120, 'case': 'admission-register', 'actor': PENDING_CLIENT,
        'origin': 'http://127.0.0.1:4171', 'route': '/es-co/platform/login', 'mode': 'register',
        'project_id': None, 'workspace_id': None,
    }
    instance = str(uuid4())
    fixture = fake_qa_login.role_fixture('issue', **options)
    assignment = fake_qa_binding.bind_browser(fixture, attempt='first', browser='titular', instance=instance, capabilities=[])
    query = {
        'case': fixture['case'], 'attempt': 'first', 'browser_instance': instance,
        'assignment_sha256': fake_qa_binding._digest(assignment),
    }
    assert client.get(reverse('qa-admission-binding'), query).json() == {'matched': True}

    request = RequestFactory().post('/api/auth/platform/email-verify/')
    complete_access(account, method='code', surface='platform', request=request)
    with pytest.raises(CommandError, match='ya no está pendiente'):
        fake_qa_login.role_fixture('resolve', **options)

    denied = client.get(reverse('qa-admission-binding'), query)
    assert (denied.status_code, denied.json()) == (403, {'matched': False})


@pytest.mark.parametrize('name', ['qa-admission-actor', 'qa-admission-runtime', 'qa-admission-binding'])
def test_admission_route_is_absent_in_the_application_urlconf(name):
    """The new reads are registered only under the disposable URLconf."""
    with pytest.raises(NoReverseMatch):
        reverse(name)


@pytest.mark.parametrize(('settings_module', 'production', 'django_env', 'opt_in', 'client_id'), [
    ('projectapp.settings_prod', False, 'development', '1', fake_qa_google.CLIENT_ID),
    (SETTINGS_MODULE, True, 'development', '1', fake_qa_google.CLIENT_ID),
    (SETTINGS_MODULE, False, 'production', '1', fake_qa_google.CLIENT_ID),
    (SETTINGS_MODULE, False, 'development', '', fake_qa_google.CLIENT_ID),
    (SETTINGS_MODULE, False, 'development', '1', 'another-configured-client'),
])
def test_google_double_refuses_unapproved_configuration(
    monkeypatch, settings_module, production, django_env, opt_in, client_id,
):
    """Isolate each configuration guard before the provider reads identities."""
    monkeypatch.setenv('DJANGO_ENV', django_env)
    monkeypatch.setenv('QA_GOOGLE_SIMULATION', opt_in)
    with (
        override_settings(SETTINGS_MODULE=settings_module, IS_PRODUCTION=production, GOOGLE_OAUTH_CLIENT_ID=client_id),
        pytest.raises(CommandError, match='habilitación expresa'),
    ):
        call_command('qa_google_simulation', 'snapshot')


@pytest.mark.parametrize('field', ['copy_id', 'origin'])
def test_google_provider_refuses_an_attestation_from_another_context(monkeypatch, tmp_path, field):
    """A prepared certificate cannot be reused across origins or disposable copies."""
    identity = {'copy_id': 'copied-here', 'origin': 'http://127.0.0.1:8181'}
    monkeypatch.setattr(fake_qa_google, '_context', lambda: (tmp_path, {}, tmp_path / 'fixture.json', identity))
    foreign = {
        'schema_version': 1, 'mode': 'GOOGLE SIMULADO',
        'identity': {**identity, field: 'mismatched'},
        'client_id': fake_qa_google.CLIENT_ID, 'key_id': fake_qa_google.KEY_ID,
    }
    monkeypatch.setattr(fake_qa_google, 'read_private_json', lambda _path: foreign)
    with pytest.raises(CommandError, match='no pertenece'):
        fake_qa_google.load_provider()


def test_google_certificate_transport_refuses_unrelated_destinations():
    """The replacement has a single read-only provider operation."""
    transport = fake_qa_google.certificate_transport({'public_pem': 'fictitious-public-material'})
    assert transport(fake_qa_google.CERTS_URL).status == 200
    with pytest.raises(RuntimeError, match='lectura del certificado'):
        transport('https://example.test/unrelated')


@pytest.fixture
def admission_actor_url(runtime_marker, settings, monkeypatch):
    """Mount the admission URLconf with a verified test manifest."""
    copy, _ = runtime_marker
    settings.ROOT_URLCONF = 'projectapp.urls_fake_data'
    manifest = {'baseline': {'project': {'id': 42}}}
    monkeypatch.setattr(
        'projectapp.urls_fake_data.prepared_context',
        lambda: (settings.FAKE_DATA_ROOT, manifest, copy),
    )
    return reverse('qa-admission-actor')


@pytest.fixture
def staff_recipe_actors(django_user_model):
    """Use the actual access catalog in the disposable Django database."""
    actors = {}
    for email, (role, staff, superuser) in PROFILE_ACTORS['staff'].items():
        actor = django_user_model.objects.create_user(
            username=email, email=email, is_staff=staff, is_superuser=superuser,
        )
        UserProfile.objects.create(
            user=actor, role=role, is_onboarded=True, email_verified=True, profile_completed=True,
        )
        actors[email] = actor
    return actors


@override_settings(ROOT_URLCONF='projectapp.urls_fake_data')
def test_admission_runtime_serves_the_marker_and_reports_when_it_is_missing(runtime_marker, client, monkeypatch):
    """The isolated HTTP probe exposes its current marker and fails closed when absent."""
    copy, boot_id = runtime_marker
    url = reverse('qa-admission-runtime')
    marker = client.get(url)
    assert marker.status_code == 200
    assert {key: marker.json()[key] for key in ('component', 'sha', 'copy_id', 'boot_id')} == {
        'component': 'django', 'sha': copy['sha'], 'copy_id': copy['id'], 'boot_id': boot_id,
    }
    assert 'no-store' in marker.headers['Cache-Control']

    monkeypatch.delenv(fake_qa_admission.RUNTIME_FILE_ENV)
    missing = client.get(url)
    assert (missing.status_code, missing.json()) == (503, {'code': 'qa_runtime_unavailable'})


def test_admission_actor_reports_anonymous_for_the_ordinary_entry(admission_actor_url, client):
    """The precondition for a login does not authenticate a visitor."""
    response = client.get(admission_actor_url, {'surface': 'panel'})
    assert (response.status_code, response.json()) == (200, {'authenticated': False})


@pytest.mark.django_db
def test_admission_actor_reports_effective_panel_permissions(admission_actor_url, client, staff_recipe_actors):
    """Report the actual staff identity and its ordinary Panel access."""
    actor = staff_recipe_actors[STAFF_ACTOR]
    client.force_login(actor)
    response = client.get(admission_actor_url, {'surface': 'panel'})
    assert response.status_code == 200
    assert response.json() == {
        'authenticated': True,
        'actor': {'id': actor.pk, 'role': UserProfile.ROLE_ADMIN, 'staff': True, 'superuser': False},
        'permissions': {'panel_login': True, 'company_accounting': False},
        'scope': {},
    }


@pytest.mark.django_db
@pytest.mark.parametrize(('actor_key', 'surface'), [(LIMITED_CLIENT, 'panel'), (STAFF_ACTOR, 'platform')])
def test_admission_actor_refuses_a_session_outside_its_permissions(
    admission_actor_url, client, staff_recipe_actors, actor_key, surface,
):
    """Enforce role and authentication surface independently of the browser's claimed scope."""
    client.force_login(staff_recipe_actors[actor_key])
    response = client.get(admission_actor_url, {'surface': surface})
    assert (response.status_code, response.json()) == (403, {'code': 'qa_actor_rejected'})


@pytest.mark.django_db
@pytest.mark.parametrize('project_id', ['not-an-id', 41])
def test_admission_actor_refuses_a_malformed_or_foreign_project(
    admission_actor_url, client, staff_recipe_actors, project_id,
):
    """An eligible session must still match the finite scope of the current recipe."""
    client.force_login(staff_recipe_actors[STAFF_ACTOR])
    response = client.get(admission_actor_url, {'surface': 'panel', 'project_id': project_id})
    assert (response.status_code, response.json()) == (403, {'code': 'qa_scope_rejected'})


def test_admission_actor_refuses_an_unrecognised_surface(admission_actor_url, client):
    """The endpoint accepts only the supported authentication surfaces."""
    response = client.get(admission_actor_url, {'surface': 'unknown'})
    assert (response.status_code, response.json()) == (400, {'code': 'qa_surface_invalid'})


def test_admission_actor_requires_a_verified_copy(admission_actor_url, client, monkeypatch):
    """A missing copy attestation hides the actor probe."""
    def unprepared_copy():
        raise CommandError('Missing test copy attestation')

    monkeypatch.setattr('projectapp.urls_fake_data.prepared_context', unprepared_copy)
    assert client.get(admission_actor_url, {'surface': 'panel'}).status_code == 404


@pytest.fixture
def google_recipe(runtime_marker, settings, monkeypatch):
    """Enable the local provider for this isolated runtime and recipe."""
    copy, _ = runtime_marker
    recipe = {'profile': 'staff', 'seed': 231, 'anchor_date': '2026-11-06'}
    monkeypatch.setenv('DJANGO_ENV', 'development')
    monkeypatch.setenv('QA_GOOGLE_SIMULATION', '1')
    monkeypatch.setattr(
        fake_qa_google, 'prepared_context',
        lambda _sha: (settings.FAKE_DATA_ROOT, {'recipe': recipe}, copy),
    )
    with override_settings(
        SETTINGS_MODULE=SETTINGS_MODULE, IS_PRODUCTION=False, GOOGLE_OAUTH_CLIENT_ID=fake_qa_google.CLIENT_ID,
    ):
        yield recipe


@pytest.mark.django_db
def test_google_provider_prepares_and_loads_the_fictitious_staff_recipe(google_recipe, staff_recipe_actors):
    """Read the real private fixture and account effects after preparing the provider."""
    staff = staff_recipe_actors[STAFF_ACTOR]
    user_model = type(staff)
    path = fake_qa_google.prepare_provider()
    provider = fake_qa_google.load_provider()
    assert S_IMODE(path.stat().st_mode) == 0o600
    assert provider['cases']['staff'] == {
        'email': STAFF_ACTOR, 'subject': fake_qa_google.SUBJECTS['staff'], 'id': staff.pk,
    }

    inactive = user_model.objects.get(username=fake_qa_google.INACTIVE_EMAIL)
    assert inactive.is_staff and not inactive.is_active and not inactive.has_usable_password()
    assert inactive.profile.role == staff.profile.role
    assert provider['cases']['inactive']['id'] == inactive.pk
    assert not user_model.objects.filter(email=fake_qa_google.ABSENT_EMAIL).exists()
    assert set(GoogleIdentity.objects.values_list('user_id', 'subject')) == {
        (staff.pk, fake_qa_google.SUBJECTS['staff']), (inactive.pk, fake_qa_google.SUBJECTS['inactive']),
    }


@pytest.mark.django_db
def test_google_provider_refuses_repreparation_and_keeps_the_snapshot(
    google_recipe, staff_recipe_actors, django_user_model,
):
    """A second preparation of the same runtime preserves account and access evidence."""
    initial_user_count = django_user_model.objects.count()
    fake_qa_google.prepare_provider()
    summary = fake_qa_google.identity_snapshot()
    assert summary['mode'] == 'GOOGLE SIMULADO'
    assert (summary['seed'], summary['anchor_date']) == (231, '2026-11-06')
    assert (summary['users'], summary['links']) == (initial_user_count + 1, 2)
    assert (summary['google_panel_logins'], summary['staff_google_panel_logins']) == (0, 0)
    with pytest.raises(CommandError, match='ya tiene un proveedor simulado'):
        fake_qa_google.prepare_provider()
    assert fake_qa_google.identity_snapshot() == summary


def test_google_preparation_refuses_an_unassigned_recipe(google_recipe):
    """An otherwise isolated runtime still needs the staff recipe for this case."""
    google_recipe['profile'] = 'su'
    with pytest.raises(CommandError, match='requiere la receta ficticia de staff'):
        fake_qa_google.prepare_provider()


@pytest.mark.django_db
@pytest.mark.parametrize(('email', 'message'), [
    (fake_qa_google.INACTIVE_EMAIL, 'no conserva los permisos'),
    (fake_qa_google.ABSENT_EMAIL, 'ausente ya pertenece'),
])
def test_google_preparation_preserves_a_conflicting_local_account(
    google_recipe, staff_recipe_actors, django_user_model, email, message,
):
    """Reject an existing account that contradicts the recipe without leaving a link or account."""
    account = django_user_model.objects.create_user(username=email, email=email, is_staff=True)
    count = django_user_model.objects.count()
    with pytest.raises(CommandError, match=message):
        fake_qa_google.prepare_provider()
    account.refresh_from_db()
    assert account.is_active and account.is_staff
    assert django_user_model.objects.count() == count
    assert not GoogleIdentity.objects.exists()


@pytest.mark.django_db
@pytest.mark.parametrize(('actor_key', 'subject', 'message'), [
    (LIMITED_CLIENT, fake_qa_google.SUBJECTS['staff'], 'pertenece a otro actor'),
    (STAFF_ACTOR, 'previously-linked-subject', 'difiere de la receta'),
])
def test_google_preparation_preserves_existing_links_on_conflict(
    google_recipe, staff_recipe_actors, django_user_model, actor_key, subject, message,
):
    """Keep existing identity ownership and roll back provision of the companion actor."""
    link = GoogleIdentity.objects.create(user=staff_recipe_actors[actor_key], subject=subject)
    count = django_user_model.objects.count()
    with pytest.raises(CommandError, match=message):
        fake_qa_google.prepare_provider()
    assert list(GoogleIdentity.objects.values_list('pk', 'user_id', 'subject')) == [(link.pk, link.user_id, subject)]
    assert django_user_model.objects.count() == count
    assert not django_user_model.objects.filter(username=fake_qa_google.INACTIVE_EMAIL).exists()
