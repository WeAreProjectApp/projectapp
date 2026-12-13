"""Immutable admission assignments issued from the private role fixture."""

import json
import re
from hashlib import sha256
from hmac import compare_digest
from pathlib import Path

from django.conf import settings
from django.core.management.base import CommandError
from django.utils import timezone

from content.fake_qa_admission import backend_runtime
from content.fake_qa_copy import copy_lock, read_private_json, write_private_json
from content.fake_qa_login import DEFAULT_TTL, role_fixture


REFERENCE = re.compile(r'[a-zA-Z0-9][a-zA-Z0-9._:-]{0,95}')
INSTANCE = re.compile(r'[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}')
CAPABILITIES = ('file_select', 'download')


def _path(case, attempt):
    if not REFERENCE.fullmatch(case or '') or not REFERENCE.fullmatch(attempt or ''):
        raise CommandError('El caso y el intento necesitan una referencia válida.')
    key = sha256(f'{case}\0{attempt}'.encode()).hexdigest()
    return Path(settings.FAKE_DATA_ROOT) / 'private' / f'qa-binding-{key}.json'


def _digest(assignment):
    return sha256(json.dumps(assignment, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode()).hexdigest()


def bind_browser(fixture, *, attempt, browser, instance, capabilities):
    runtime = backend_runtime()
    if (
        fixture['origin'] != runtime['origin']
        or fixture['copy'] != {'id': runtime['copy_id'], 'sha': runtime['sha']}
        or not REFERENCE.fullmatch(browser or '')
        or not INSTANCE.fullmatch(instance or '')
        or any(capability not in CAPABILITIES for capability in capabilities)
    ):
        raise CommandError('La asignación no corresponde a la copia y al navegador titular.')
    assignment = {
        'schema_version': 1, 'case_id': fixture['case'], 'attempt_id': attempt,
        'origin': fixture['origin'], 'route': fixture['route'],
        'copy_id': fixture['copy']['id'], 'expected_sha': fixture['copy']['sha'],
        'access_mode': fixture['mode'], 'surface': fixture['surface'],
        'actor': {
            'id': fixture['actor']['id'], 'role': fixture['actor']['role'],
            'staff': fixture['permissions']['panel_login'], 'superuser': fixture['permissions']['company_accounting'],
        },
        'scope': fixture['scope'], 'permissions': fixture['permissions'], 'expires_at': fixture['expires_at'],
        'browser_ref': browser, 'browser_instance': instance, 'capabilities': list(dict.fromkeys(capabilities)),
    }
    path = _path(fixture['case'], attempt)
    marker = {
        'launch_id': runtime['launch_id'], 'expires_at': fixture['expires_at'],
        'browser_instance': instance, 'assignment_sha256': _digest(assignment),
        'fixture_sha256': _digest(fixture),
        'reference': {
            'expected_sha': fixture['copy']['sha'],
            'case': fixture['case'], 'actor': fixture['actor']['key'],
            'origin': fixture['origin'], 'route': fixture['route'], 'mode': fixture['mode'],
            'project_id': fixture['scope'].get('project_id'), 'workspace_id': fixture['scope'].get('workspace_id'),
            'ttl': DEFAULT_TTL,
        },
    }
    with copy_lock(Path(settings.FAKE_DATA_ROOT)):
        if path.exists() or path.is_symlink():
            if read_private_json(path) != marker:
                raise CommandError('Este intento ya tiene un navegador titular. Emite una asignación para un intento nuevo.')
        else:
            write_private_json(path, marker)
    return assignment


def binding_matches(case, attempt, instance, digest):
    if not INSTANCE.fullmatch(instance or '') or not re.fullmatch(r'[a-f0-9]{64}', digest or ''):
        return False
    runtime = backend_runtime()
    marker = read_private_json(_path(case, attempt))
    if (
        marker.get('launch_id') != runtime['launch_id']
        or type(marker.get('expires_at')) is not int
        or timezone.now().timestamp() >= marker['expires_at']
        or not isinstance(marker.get('browser_instance'), str)
        or not isinstance(marker.get('assignment_sha256'), str)
        or not compare_digest(marker['browser_instance'], instance)
        or not compare_digest(marker['assignment_sha256'], digest)
        or not isinstance(marker.get('reference'), dict)
        or not isinstance(marker.get('fixture_sha256'), str)
    ):
        return False

    try:
        current = role_fixture('resolve', **marker['reference'])
    except CommandError:
        return False
    return compare_digest(marker['fixture_sha256'], _digest(current))
