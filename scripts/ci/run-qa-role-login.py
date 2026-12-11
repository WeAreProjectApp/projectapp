"""Run the role fixture's browser contract in an isolated DEV copy or on CI."""

import argparse
import os
import secrets
import socket
import subprocess
import sys
from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory

from cryptography.fernet import Fernet


def reserve_ports():
    with ExitStack() as stack:
        listeners = [stack.enter_context(socket.socket()) for _ in range(2)]
        for listener in listeners:
            listener.bind(('127.0.0.1', 0))
        return tuple(listener.getsockname()[1] for listener in listeners)


def private_file(path, data):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, 'wb') as stream:
        stream.write(data)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('profile', choices=('b04', 'staff', 'su'))
    parser.add_argument('--google-simulated', action='store_true')
    options = parser.parse_args()
    profile = options.profile
    if options.google_simulated and profile != 'staff':
        parser.error('The Google simulation uses the dedicated staff recipe.')
    repo = Path(__file__).resolve().parents[2]
    if not (repo / '.git').is_dir() or os.path.lexists(repo / 'backend' / '.env'):
        parser.error('Use a standalone isolated checkout without backend/.env.')
    if os.environ.get('DJANGO_ENV') == 'production':
        parser.error('The browser contract is exclusive to QA DEV.')

    sha = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=repo, text=True).strip()
    frontend_port, backend_port = reserve_ports()
    origin = f'http://127.0.0.1:{frontend_port}'
    env = {key: os.environ[key] for key in (
        'PATH', 'HOME', 'LANG', 'LC_ALL', 'LD_LIBRARY_PATH', 'PLAYWRIGHT_BROWSERS_PATH',
        'CI', 'GITHUB_ACTIONS',
    ) if key in os.environ}
    with TemporaryDirectory(prefix='projectapp-qa-role-login-') as temporary:
        root = Path(temporary)
        private = root / 'private'
        private.mkdir(mode=0o700)
        private_file(private / 'django-key', secrets.token_urlsafe(64).encode())
        private_file(private / 'access-key', Fernet.generate_key())
        env.update(
            DJANGO_ENV='development', FAKE_DATA_ROOT=str(root), RECAPTCHA_ENABLED='false',
            DJANGO_CSRF_TRUSTED_ORIGINS=origin, QA_ROLE_ORIGIN=origin,
            QA_ROLE_API_PORT=str(backend_port), QA_ROLE_PROFILE=profile,
            QA_ROLE_PYTHON=sys.executable, QA_ROLE_SHA=sha,
        )

        def manage(*args, result=False):
            return subprocess.run(
                [sys.executable, 'manage.py', *args, '--settings=projectapp.settings_fake_data'],
                cwd=repo / 'backend', env=env, check=True, text=True, stdout=subprocess.PIPE if result else None,
            )

        manage('migrate', '--noinput', '--verbosity=0')
        manage('prepare_fake_qa', '--profile', profile, '--expected-sha', sha,
               '--count', '2', '--seed', '231', '--anchor-date', '2026-11-06')
        launch = manage(
            'prepare_qa_admission', '--expected-sha', sha, '--origin', origin,
            '--api-origin', f'http://127.0.0.1:{backend_port}', result=True,
        )
        env['QA_ADMISSION_RUNTIME_FILE'] = launch.stdout.strip()
        if options.google_simulated:
            env.update(QA_GOOGLE_SIMULATION='1', GOOGLE_OAUTH_CLIENT_ID='projectapp-qa-simulated.invalid')
            fixture = manage('qa_google_simulation', 'prepare', result=True)
            env['QA_GOOGLE_FIXTURE_FILE'] = fixture.stdout.strip()
        subprocess.run(
            ['npm', 'exec', '--', 'playwright', 'test', '--config', 'playwright.qa-role-login.config.js'],
            cwd=repo / 'frontend', env=env, check=True,
        )


if __name__ == '__main__':
    main()
