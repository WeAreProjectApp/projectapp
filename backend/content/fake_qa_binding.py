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
PROOF = re.compile(r'[a-f0-9]{64}')


def _is_b04_prepare(fixture):
    return (
        fixture['mode'] == 'prepare'
        and fixture['surface'] == 'platform'
        and fixture['profile'] == 'b04'
    )


def _path(case, attempt):
    if not REFERENCE.fullmatch(case or '') or not REFERENCE.fullmatch(attempt or ''):
        raise CommandError('El caso y el intento necesitan una referencia válida.')
    key = sha256(f'{case}\0{attempt}'.encode()).hexdigest()
    return Path(settings.FAKE_DATA_ROOT) / 'private' / f'qa-binding-{key}.json'


def _digest(assignment):
    return sha256(json.dumps(assignment, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode()).hexdigest()


def bind_browser(fixture, *, attempt, browser, instance, capabilities, prepare_proof_sha256=None):
    runtime = backend_runtime()
    if (
        fixture['origin'] != runtime['origin']
        or fixture['copy'] != {'id': runtime['copy_id'], 'sha': runtime['sha']}
        or not REFERENCE.fullmatch(browser or '')
        or not INSTANCE.fullmatch(instance or '')
        or any(capability not in CAPABILITIES for capability in capabilities)
    ):
        raise CommandError('La asignación no corresponde a la copia y al navegador titular.')
    if prepare_proof_sha256 is not None and (
        not PROOF.fullmatch(prepare_proof_sha256) or not _is_b04_prepare(fixture)
    ):
        raise CommandError('La preparación de sesión requiere una prueba válida y un contexto B04 de Plataforma.')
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
    if prepare_proof_sha256 is not None:
        assignment['prepare_session'] = True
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
    if prepare_proof_sha256 is not None:
        marker['prepare_proof_sha256'] = prepare_proof_sha256
    with copy_lock(Path(settings.FAKE_DATA_ROOT)):
        if path.exists() or path.is_symlink():
            if read_private_json(path) != marker:
                raise CommandError('Este intento ya tiene un navegador titular. Emite una asignación para un intento nuevo.')
        else:
            write_private_json(path, marker)
    return assignment


def _matching_binding(case, attempt, instance, digest):
    if not INSTANCE.fullmatch(instance or '') or not PROOF.fullmatch(digest or ''):
        return None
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
        return None

    try:
        current = role_fixture('resolve', **marker['reference'])
    except CommandError:
        return None
    if not compare_digest(marker['fixture_sha256'], _digest(current)):
        return None
    return marker, current


def binding_matches(case, attempt, instance, digest):
    return _matching_binding(case, attempt, instance, digest) is not None


def claim_prepared_platform_access(*, case, attempt, instance, digest, proof):
    """Claim the private fixture for one password login in its bound browser."""
    if not PROOF.fullmatch(proof):
        return None

    root = Path(settings.FAKE_DATA_ROOT)
    used = _path(case, attempt).with_suffix('.prepared.json')
    with copy_lock(root):
        if used.exists() or used.is_symlink():
            return None
        matched = _matching_binding(case, attempt, instance, digest)
        if matched is None:
            return None
        marker, fixture = matched
        expected = marker.get('prepare_proof_sha256')
        if not isinstance(expected, str) or not _is_b04_prepare(fixture):
            return None
        if not compare_digest(expected, sha256(bytes.fromhex(proof)).hexdigest()):
            return None

        actor = fixture['actor']
        password = read_private_json(root / 'private' / 'b04-access.json').get(actor['key'])
        if not isinstance(password, str) or not password:
            return None
        write_private_json(used, {'consumed_at': timezone.now().isoformat()})
        return actor['id'], {'email': actor['key'], 'password': password}
