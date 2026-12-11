"""Issue and check role login fixtures for a single prepared DevQA copy."""

import json
import os
import re
from pathlib import Path
from urllib.parse import urlsplit

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core import signing
from django.core.management.base import CommandError
from django.utils import timezone
from django.utils.crypto import salted_hmac
from rest_framework.exceptions import APIException

from accounts.models import DeliveryWorkspace
from accounts.services import access, delivery_access, platform_features
from content.fake_qa_copy import (
    MANIFEST_NAME, RECIPE_VERSION, SETTINGS_MODULE, configured_copy, copy_lock,
    read_private_json, write_private_json,
)
from content.fake_qa_profiles import PENDING_CLIENT, PROFILE_ACTORS, check_b04_actor_catalog, profile_actors


SCHEMA_VERSION = 1
DEFAULT_TTL = 15 * 60
MAX_TTL = 20 * 60
MODES = ('prepare', 'login', 'register', 'recover')
SIGNING_SALT = 'projectapp.qa-role-login.v1'
AUTH_ROUTES = {
    '/panel/login', '/platform/login', '/platform/admin-login', '/platform/forgot-password',
    '/platform/reset-password', '/platform/verify', '/platform/verify-code', '/platform/complete-profile',
}


def prepared_context(expected_sha=None, *, require_password_entry=False):
    if settings.SETTINGS_MODULE != SETTINGS_MODULE:
        raise CommandError('La receta de ingreso sólo está disponible en QA DEV aislado.')

    root = Path(settings.FAKE_DATA_ROOT)
    manifest = read_private_json(root / MANIFEST_NAME)
    recipe = manifest.get('recipe')
    if not isinstance(recipe, dict) or manifest.get('schema_version') != RECIPE_VERSION:
        raise CommandError('El manifiesto del corpus no es compatible.')
    sha = recipe.get('sha')
    if (not isinstance(sha, str) or (expected_sha is not None and sha != expected_sha)
            or recipe.get('settings') != SETTINGS_MODULE or recipe.get('profile') not in PROFILE_ACTORS):
        raise CommandError('El corpus pertenece a otra copia o revisión.')
    check_b04_actor_catalog(manifest)
    root, identity = configured_copy(
        sha, 'qa_login_fixture', require_password_entry=require_password_entry,
    )
    if manifest.get('copy') != identity:
        raise CommandError('El corpus pertenece a otra copia o revisión.')

    fingerprint = json.dumps({'sha': recipe['sha'], **identity}, sort_keys=True)
    context = {
        'id': salted_hmac('projectapp.qa-copy.v1', fingerprint, algorithm='sha256').hexdigest(),
        'sha': recipe['sha'],
    }
    return root, manifest, context


def _check_origin(origin):
    if not re.fullmatch(r'http://(?:127\.0\.0\.1|localhost|\[::1\]):[1-9][0-9]{0,4}', origin):
        raise CommandError('Indica el origen HTTP local de la copia, con puerto explícito.')
    if int(origin.rsplit(':', 1)[1]) > 65535:
        raise CommandError('El puerto del origen está fuera de rango.')


def _route(route, mode):
    try:
        parsed = urlsplit(route)
    except ValueError:
        raise CommandError('Indica una ruta interna de Panel o Plataforma.') from None
    if (parsed.scheme or parsed.netloc or parsed.fragment or route != route.strip()
            or any(ord(char) < 32 or char == '\\' for char in route)
            or not re.fullmatch(r'/(?:[a-zA-Z0-9_~.-]+/)*[a-zA-Z0-9_~.-]*', parsed.path)
            or any(part in {'.', '..'} for part in parsed.path.split('/'))):
        raise CommandError('Indica una ruta interna de Panel o Plataforma.')
    path = re.sub(r'^/(es-co|en-us)(?=/)', '', parsed.path).rstrip('/')
    surface = path.split('/')[1] if '/' in path else ''
    if surface not in {'panel', 'platform'}:
        raise CommandError('Indica una ruta interna de Panel o Plataforma.')

    preconditions = {
        'login': {'/panel/login', '/platform/login'},
        'register': {'/platform/login'},
        'recover': {'/platform/forgot-password'},
    }
    if mode == 'prepare' and path in AUTH_ROUTES:
        raise CommandError('Los guiones de acceso usan login, register o recover como precondición.')
    if mode in preconditions and path not in preconditions[mode]:
        raise CommandError('La ruta no corresponde a la precondición de acceso solicitada.')
    project_match = re.match(r'^/(?:panel|platform)/projects/([0-9]+)(?:/|$)', path)
    return surface, int(project_match[1]) if project_match else None


def _actor(manifest, key, mode, surface):
    if mode == 'register':
        if key != PENDING_CLIENT:
            raise CommandError('El alta usa el cliente pendiente del catálogo QA.')
        actor = get_user_model().objects.select_related('profile').filter(username=key, email=key).first()
        if (not access.eligible(actor, surface) or not actor.profile.is_client
                or actor.profile.is_onboarded or actor.profile.email_verified):
            raise CommandError('El cliente ficticio ya no está pendiente de primer acceso.')
        return actor

    profile = manifest['recipe']['profile']
    actor = profile_actors(profile).get(key)
    expected = next((item for item in manifest['baseline']['actors'] if item['key'] == key), None)
    if (expected is None or not access.eligible(actor, surface) or actor.pk != expected['id']
            or not actor.has_usable_password()):
        raise CommandError('El actor no pertenece al perfil preparado o perdió su acceso.')
    return actor


def _scope(manifest, actor, route_project, project_id, workspace_id):
    if route_project is not None and project_id not in (None, route_project):
        raise CommandError('El proyecto solicitado no coincide con la ruta.')
    project_id = project_id if project_id is not None else route_project
    if project_id is None:
        if workspace_id is not None:
            raise CommandError('Indica el proyecto para identificar el workspace.')
        if actor.profile.is_client:
            return {'client_user_id': actor.pk, 'client_profile_id': actor.profile.pk}
        return {}
    expected = manifest['baseline']['project']
    if expected['id'] != project_id:
        raise CommandError('El proyecto no pertenece al contexto del corpus.')
    try:
        project = delivery_access.project_for_actor(project_id, actor)
    except APIException:
        raise CommandError('El actor no tiene acceso al proyecto del fixture.') from None
    if project.client_id != expected['client_user_id']:
        raise CommandError('El cliente del proyecto cambió desde que se preparó el corpus.')
    workspace = DeliveryWorkspace.objects.filter(project=project).values_list('pk', flat=True).first()
    if workspace_id is not None and workspace_id != workspace:
        raise CommandError('El workspace no pertenece al proyecto del fixture.')
    return {
        'project_id': project.pk, 'client_user_id': project.client_id,
        'client_profile_id': project.client.profile.pk, 'workspace_id': workspace,
    }


def _permissions(actor, scope):
    permissions = {'panel_login': actor.is_staff, 'company_accounting': actor.is_superuser}
    if 'project_id' in scope:
        permits_changes = platform_features.enabled(actor, 'platform.change_requests')
        permissions['evaluate_requests'] = permits_changes and delivery_access.is_admin(actor)
    return permissions


def _fixture(manifest, context, *, case, actor, mode, origin, route, project_id, workspace_id):
    _check_origin(origin)
    surface, route_project = _route(route, mode)
    actor = _actor(manifest, actor, mode, surface)
    scope = _scope(manifest, actor, route_project, project_id, workspace_id)

    child = {
        'schema_version': SCHEMA_VERSION, 'case': case, 'mode': mode, 'surface': surface,
        'profile': manifest['recipe']['profile'], 'copy': context, 'origin': origin, 'route': route,
        'actor': {'key': actor.username, 'id': actor.pk, 'role': actor.profile.role},
        'permissions': _permissions(actor, scope), 'scope': scope,
    }
    return child, access.identity_digest(actor)


def role_fixture(action, *, expected_sha, ttl, **options):
    case = options['case']
    if not re.fullmatch(r'[a-z0-9][a-z0-9-]{0,63}', case):
        raise CommandError('Indica una clave de caso QA válida.')
    if not 1 <= ttl <= MAX_TTL:
        raise CommandError(f'La vigencia debe estar entre 1 y {MAX_TTL} segundos.')

    root, manifest, context = prepared_context(
        expected_sha, require_password_entry=options['mode'] == 'prepare',
    )
    path = root / 'private' / f'role-login-{case}.json'
    child, revision = _fixture(manifest, context, **options)
    if action == 'issue':
        expires_at = int(timezone.now().timestamp()) + ttl
        payload = {'child': child, 'actor_revision': revision, 'expires_at': expires_at}
        with copy_lock(root):
            if os.path.lexists(path):
                raise CommandError('El caso ya tiene una referencia privada. Usa otra clave para una nueva vigencia.')
            write_private_json(path, {'reference': signing.dumps(payload, salt=SIGNING_SALT)})
    else:
        signed = read_private_json(path).get('reference')
        try:
            payload = signing.loads(
                signed if isinstance(signed, str) else '', salt=SIGNING_SALT, max_age=MAX_TTL,
            )
        except signing.SignatureExpired:
            raise CommandError('La referencia de ingreso venció.') from None
        except signing.BadSignature:
            raise CommandError('La referencia de ingreso no es válida en esta copia.') from None
        expires_at = payload['expires_at']
        if timezone.now().timestamp() >= expires_at:
            raise CommandError('La referencia de ingreso venció.')
        if payload['child'] != child or payload['actor_revision'] != revision:
            raise CommandError('La referencia de ingreso pertenece a otro contexto o actor.')

    return {**child, 'expires_at': expires_at}
