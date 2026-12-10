"""Guards for the short-lived DevQA login recipe."""

import shutil
import subprocess
from io import StringIO
from types import SimpleNamespace

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import override_settings
from django.urls import NoReverseMatch, reverse

from content import fake_qa_copy, fake_qa_login
from content.fake_qa_profiles import STAFF_ACTOR, SUPERUSER


def test_recipe_and_context_url_are_unavailable_under_the_application_settings():
    """Only the isolated DevQA URLconf and settings enable the recipe."""
    with pytest.raises(NoReverseMatch):
        reverse('qa-role-context')

    with pytest.raises(CommandError, match='sólo está disponible en QA DEV aislado'):
        call_command(
            'qa_login_fixture', 'issue', '--expected-sha', '1' * 40, '--case', 'panel',
            '--actor', STAFF_ACTOR, '--origin', 'http://127.0.0.1:8808',
            '--route', '/es-co/panel/documents', stdout=StringIO(),
        )


@pytest.fixture
def issued_reference(tmp_path, monkeypatch):
    sha = '1' * 40
    options = {
        'expected_sha': sha, 'case': 'panel', 'actor': SUPERUSER,
        'origin': 'http://127.0.0.1:8808', 'route': '/es-co/panel/documents',
        'mode': 'prepare', 'project_id': None, 'workspace_id': None, 'ttl': 120,
    }

    def point_to(root, copy_id):
        (root / 'private').mkdir(parents=True, mode=0o700)
        context = {'id': copy_id, 'sha': sha}
        monkeypatch.setattr(fake_qa_login, 'prepared_context', lambda *a, **kw: (root, {}, context))
        monkeypatch.setattr(
            fake_qa_login, '_fixture',
            lambda manifest, copy, **kw: ({'copy': copy, **kw}, 'fixture-actor-revision'),
        )
        return root / 'private' / 'role-login-panel.json'

    original = point_to(tmp_path / 'first-copy', 'qa-copy-a')
    with override_settings(SECRET_KEY='testing-only-qa-copy-a', SECRET_KEY_FALLBACKS=[]):
        expected = fake_qa_login.role_fixture('issue', **options)
    return options, original, expected, point_to


def test_copied_reference_is_rejected_even_with_a_matching_case_and_origin(
    issued_reference, tmp_path,
):
    """Copying the file to another DevQA root cannot activate an old session."""
    options, original, _, point_to = issued_reference
    destination = point_to(tmp_path / 'other-copy', 'qa-copy-b')
    shutil.copy2(original, destination)

    with override_settings(SECRET_KEY='testing-only-qa-copy-b', SECRET_KEY_FALLBACKS=[]):
        with pytest.raises(CommandError, match='no es válida en esta copia'):
            fake_qa_login.role_fixture('resolve', **options)


def test_reference_is_rejected_if_it_stops_being_private(issued_reference):
    """A loose file mode must not be accepted as a DevQA reference."""
    options, path, _, _ = issued_reference
    path.chmod(0o644)

    with pytest.raises(CommandError, match='archivo privado válido'):
        fake_qa_login.role_fixture('resolve', **options)


@pytest.fixture
def copy_configuration(tmp_path, monkeypatch):
    """Point the copy guard at an independent checkout and storage tree."""
    repo = tmp_path / 'checkout'
    backend = repo / 'backend'
    backend.mkdir(parents=True)
    tracked_file = backend / 'fixture-source'
    tracked_file.write_text('initial revision')
    root = tmp_path / 'runtime'
    root.mkdir(mode=0o700)
    (root / 'private').mkdir(mode=0o700)
    database = root / 'db.sqlite3'
    database.touch()

    def git(*args):
        command = ['git', '-C', str(repo), '-c', 'user.name=DevQA', '-c', 'user.email=devqa@example.test']
        return subprocess.check_output([*command, *args], text=True).strip()

    git('init', '--quiet')
    git('add', str(tracked_file))
    git('commit', '--quiet', '--message', 'Test isolated checkout')
    configuration = SimpleNamespace(
        SETTINGS_MODULE=fake_qa_copy.SETTINGS_MODULE,
        FAKE_DATA_ROOT=root,
        BASE_DIR=backend,
        DATABASES={'default': {'ENGINE': 'django.db.backends.sqlite3', 'NAME': database}},
        MAILERS={'default': {
            'BACKEND': fake_qa_copy.FILE_MAIL_BACKEND, 'OPTIONS': {'file_path': root / 'mail'},
        }},
        STATIC_ROOT=root / 'static',
        STORAGES={alias: {'OPTIONS': {'location': root / alias}} for alias in ('default', 'private', 'dbbackup')},
        RECAPTCHA_ENABLED=False,
    )
    monkeypatch.setattr(fake_qa_copy, 'settings', configuration)
    return configuration, git('rev-parse', 'HEAD'), tracked_file


def test_copy_guard_pins_the_checkout_and_database_file(copy_configuration):
    configuration, sha, _ = copy_configuration
    root, identity = fake_qa_copy.configured_copy(sha)

    assert root == configuration.FAKE_DATA_ROOT
    assert identity['source'] == str(configuration.BASE_DIR.parent)
    assert identity['database'] == str(root / 'db.sqlite3')

    replacement = root / 'replacement-db'
    replacement.touch()
    replacement.replace(root / 'db.sqlite3')
    _, replacement_identity = fake_qa_copy.configured_copy(sha)

    assert replacement_identity['database'] == identity['database']
    assert replacement_identity['database_inode'] != identity['database_inode']


@pytest.mark.parametrize(('setting_name', 'value', 'message'), [
    ('SETTINGS_MODULE', 'projectapp.settings_test', 'Usa --settings'),
    ('DATABASES', {}, 'su propia base SQLite'),
    ('MAILERS', {'default': {'BACKEND': 'django.core.mail.backends.locmem.EmailBackend'}}, 'capturar correo'),
    ('STATIC_ROOT', '/outside-the-qa-runtime', 'almacenamiento de QA'),
    ('RECAPTCHA_ENABLED', True, 'RECAPTCHA_ENABLED=false'),
])
def test_copy_guard_rejects_a_nonisolated_runtime(copy_configuration, setting_name, value, message):
    configuration, sha, _ = copy_configuration
    setattr(configuration, setting_name, value)

    with pytest.raises(CommandError, match=message):
        fake_qa_copy.configured_copy(sha)


def test_copy_guard_rejects_a_dirty_checkout(copy_configuration):
    _, sha, tracked_file = copy_configuration
    tracked_file.write_text('edited revision')

    with pytest.raises(CommandError, match='difiere de --expected-sha'):
        fake_qa_copy.configured_copy(sha)


def test_copy_guard_rejects_exposed_local_settings(copy_configuration):
    configuration, sha, _ = copy_configuration
    (configuration.BASE_DIR / '.env').touch()

    with pytest.raises(CommandError, match=r'sin backend/\.env'):
        fake_qa_copy.configured_copy(sha)


def test_copy_guard_rejects_an_unprotected_private_directory(copy_configuration):
    configuration, sha, _ = copy_configuration
    (configuration.FAKE_DATA_ROOT / 'private').chmod(0o755)

    with pytest.raises(CommandError, match='modo 0700'):
        fake_qa_copy.configured_copy(sha)


def test_copy_lock_rejects_a_second_writer(tmp_path):
    with fake_qa_copy.copy_lock(tmp_path):
        with pytest.raises(CommandError, match='Otra preparación'):
            with fake_qa_copy.copy_lock(tmp_path):
                pytest.fail('A second writer must not enter the same copy')

    with fake_qa_copy.copy_lock(tmp_path):
        assert (tmp_path / '.prepare-fake-qa.lock').stat().st_mode & 0o777 == 0o600
