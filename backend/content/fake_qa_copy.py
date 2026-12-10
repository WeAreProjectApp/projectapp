"""Filesystem and runtime contract shared by isolated DevQA recipes."""

import fcntl
import json
import os
import re
import stat
import subprocess
from contextlib import contextmanager
from pathlib import Path
from tempfile import NamedTemporaryFile

from django.conf import settings
from django.core.management.base import CommandError

from content.fake_data import ensure_fake_data_allowed


SETTINGS_MODULE = 'projectapp.settings_fake_data'
RECIPE_VERSION = 1
MANIFEST_NAME = 'qa-manifest.json'
FILE_MAIL_BACKEND = 'django.core.mail.backends.filebased.EmailBackend'


def configured_copy(expected_sha, command='prepare_fake_qa', *, require_password_entry=True):
    ensure_fake_data_allowed(command)
    if settings.SETTINGS_MODULE != SETTINGS_MODULE:
        raise CommandError(f'Usa --settings={SETTINGS_MODULE} en la copia reservada.')
    if not re.fullmatch(r'[0-9a-f]{40}', expected_sha):
        raise CommandError('--expected-sha debe ser un SHA completo.')

    root = Path(settings.FAKE_DATA_ROOT)
    source = Path(settings.BASE_DIR).resolve().parent
    if os.path.lexists(source / 'backend' / '.env'):
        raise CommandError('La copia QA debe tener una configuración aislada sin backend/.env.')
    for directory in (root, root / 'private'):
        if not directory.is_dir() or directory.is_symlink():
            raise CommandError('Falta el directorio privado de la copia QA.')
        info = directory.stat()
        if info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) != 0o700:
            raise CommandError('La raíz QA y su directorio private deben pertenecer a DevQA y tener modo 0700.')

    database = settings.DATABASES.get('default', {})
    db_path = root / 'db.sqlite3'
    if (set(settings.DATABASES) != {'default'} or database.get('ENGINE') != 'django.db.backends.sqlite3'
            or Path(database.get('NAME', '')) != db_path or not db_path.is_file() or db_path.is_symlink()):
        raise CommandError('La copia requiere su propia base SQLite con esquema preparado.')
    mailer = settings.MAILERS['default']
    mail_path = root / 'mail'
    if mailer['BACKEND'] != FILE_MAIL_BACKEND or Path(mailer['OPTIONS']['file_path']).resolve() != mail_path:
        raise CommandError('La copia debe capturar correo dentro de su propia raíz.')
    storage_locations = [settings.STATIC_ROOT, *(
        settings.STORAGES[alias]['OPTIONS']['location'] for alias in ('default', 'private', 'dbbackup')
    )]
    if any(root not in Path(location).resolve().parents for location in storage_locations):
        raise CommandError('El almacenamiento de QA debe pertenecer a su propia raíz.')
    if require_password_entry and settings.RECAPTCHA_ENABLED:
        raise CommandError('El login local requiere RECAPTCHA_ENABLED=false en la copia QA.')

    def git(*args):
        return subprocess.check_output(
            ['git', '-C', str(source), *args], text=True, stderr=subprocess.DEVNULL,
        ).strip()

    try:
        if Path(git('rev-parse', '--show-toplevel')).resolve() != source:
            raise CommandError('DevQA requiere una copia Git propia del proyecto.')
        if git('rev-parse', 'HEAD') != expected_sha or git('status', '--porcelain', '--untracked-files=no'):
            raise CommandError('El código de la copia difiere de --expected-sha.')
    except (OSError, subprocess.CalledProcessError):
        raise CommandError('No se pudo acreditar el SHA de la copia Git de DevQA.') from None

    db_info = db_path.stat()
    return root, {
        'source': str(source), 'root': str(root), 'database': str(db_path),
        'database_device': db_info.st_dev, 'database_inode': db_info.st_ino,
    }


@contextmanager
def copy_lock(root):
    fd = os.open(root / '.prepare-fake-qa.lock', os.O_WRONLY | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise CommandError('Otra preparación está usando la copia QA.') from None
        yield
    finally:
        os.close(fd)


def read_private_json(path):
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, encoding='utf-8') as source:
            info = os.fstat(source.fileno())
            if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
                    or stat.S_IMODE(info.st_mode) != 0o600):
                raise ValueError
            data = json.load(source)
            if not isinstance(data, dict):
                raise ValueError
            return data
    except (OSError, ValueError):
        raise CommandError(f'Falta un archivo privado válido para {path.name}.') from None


def write_private_json(path, payload):
    with NamedTemporaryFile(mode='w', dir=path.parent, encoding='utf-8', delete=False) as output:
        temporary = Path(output.name)
        try:
            json.dump(payload, output, ensure_ascii=False, indent=2)
            output.write('\n')
            output.flush()
            os.fsync(output.fileno())
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)
