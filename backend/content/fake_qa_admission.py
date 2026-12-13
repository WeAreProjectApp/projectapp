"""Runtime markers for the isolated QA admission path."""

import os
import re
from pathlib import Path
from uuid import UUID, uuid4

from django.conf import settings
from django.core.management.base import CommandError

from content.fake_qa_copy import copy_lock, read_private_json, write_private_json
from content.fake_qa_login import _check_origin, prepared_context


RUNTIME_FILE_ENV = 'QA_ADMISSION_RUNTIME_FILE'
RUNTIME_FILE = re.compile(r'qa-admission-([0-9a-f]{32})\.json')
MARKER_FIELDS = {
    'schema_version', 'origin', 'api_origin', 'copy_id', 'sha', 'boot_id', 'runtime', 'launch_id',
}
_PROCESS_INSTANCE = uuid4().hex


def boot_identity():
    try:
        value = Path('/proc/sys/kernel/random/boot_id').read_text().strip()
        return str(UUID(value))
    except (OSError, ValueError):
        raise CommandError('No se pudo acreditar el identificador de arranque de DEV.') from None


def prepare_runtime(expected_sha, origin, api_origin):
    root, _, context = prepared_context(expected_sha)
    _check_origin(origin)
    _check_origin(api_origin)
    if origin.rsplit(':', 1)[1] == api_origin.rsplit(':', 1)[1]:
        raise CommandError('Nuxt y Django necesitan puertos propios de la copia.')

    frontend_static = Path(settings.STATIC_ROOT) / 'frontend'
    if not frontend_static.resolve().is_relative_to(root) or frontend_static.is_symlink():
        raise CommandError('El manifiesto de versión debe permanecer en la raíz de la copia.')

    runtime = os.environ.get('WSL_DISTRO_NAME') or 'linux'
    if not re.fullmatch(r'[a-zA-Z0-9_.-]{1,64}', runtime):
        raise CommandError('No se pudo acreditar el nombre del runtime de DEV.')
    boot_id = boot_identity()
    launch_id = uuid4().hex
    path = root / 'private' / f'qa-admission-{launch_id}.json'
    with copy_lock(root):
        frontend_static.mkdir(parents=True, exist_ok=True)
        write_private_json(
            frontend_static / 'version.json',
            {'schema_version': 1, 'project': 'projectapp', 'commit': context['sha']},
        )
        write_private_json(path, {
            'schema_version': 1,
            'origin': origin,
            'api_origin': api_origin,
            'copy_id': context['id'],
            'sha': context['sha'],
            'boot_id': boot_id,
            'runtime': runtime,
            'launch_id': launch_id,
        })
    return path


def backend_runtime():
    root, _, context = prepared_context()
    path = Path(os.environ.get(RUNTIME_FILE_ENV, ''))
    filename = RUNTIME_FILE.fullmatch(path.name)
    if path.parent != root / 'private' or filename is None:
        raise CommandError('Falta el marcador de arranque de la copia QA.')

    marker = read_private_json(path)
    if (
        set(marker) != MARKER_FIELDS
        or type(marker['schema_version']) is not int or marker['schema_version'] != 1
        or marker['launch_id'] != filename[1]
        or marker['copy_id'] != context['id']
        or marker['sha'] != context['sha']
        or marker['boot_id'] != boot_identity()
    ):
        raise CommandError('El arranque no pertenece a la copia QA vigente.')
    _check_origin(marker['origin'])
    _check_origin(marker['api_origin'])
    return {**marker, 'component': 'django', 'instance_id': _PROCESS_INSTANCE}
