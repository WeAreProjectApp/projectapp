"""Guards for the short-lived DevQA login recipe."""

import shutil
from io import StringIO

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import override_settings
from django.urls import NoReverseMatch, reverse

from content import fake_qa_login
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
