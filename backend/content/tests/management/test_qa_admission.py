"""Contract checks for the isolated admission configuration."""

from uuid import uuid4

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import RequestFactory, override_settings
from django.urls import NoReverseMatch, reverse

from accounts.models import UserProfile
from accounts.services.access import complete_access
from content import fake_qa_admission, fake_qa_binding, fake_qa_google, fake_qa_login
from content.fake_qa_copy import SETTINGS_MODULE
from content.fake_qa_profiles import PENDING_CLIENT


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


@pytest.mark.parametrize(('settings_module', 'production', 'opt_in', 'client_id'), [
    ('projectapp.settings_prod', True, '1', fake_qa_google.CLIENT_ID),
    (SETTINGS_MODULE, True, '1', fake_qa_google.CLIENT_ID),
    (SETTINGS_MODULE, False, '', fake_qa_google.CLIENT_ID),
    (SETTINGS_MODULE, False, '1', 'another-configured-client'),
])
def test_google_double_refuses_unapproved_configuration(
    settings, monkeypatch, settings_module, production, opt_in, client_id,
):
    """Production, absent opt-in or a different client stops before loading an identity."""
    settings.SETTINGS_MODULE = settings_module
    settings.IS_PRODUCTION = production
    settings.GOOGLE_OAUTH_CLIENT_ID = client_id
    monkeypatch.setenv('QA_GOOGLE_SIMULATION', opt_in)
    with pytest.raises(CommandError, match='habilitación expresa'):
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
