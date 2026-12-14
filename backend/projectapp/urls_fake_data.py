"""Add a copy identity probe only to ProjectApp's isolated fake-data runtime."""

import json
import logging

from django.core.management.base import CommandError
from django.http import Http404, JsonResponse
from django.urls import path
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_POST, require_safe
from rest_framework.authentication import SessionAuthentication
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.permissions import AllowAny

from accounts.authentication import SessionJWTAuthentication
from accounts.services.access import eligible
from accounts.views import platform_password_login
from content.fake_qa_admission import backend_runtime
from content.fake_qa_binding import binding_matches, claim_prepared_platform_access
from content.fake_qa_login import _permissions, _scope, prepared_context
from projectapp.urls import urlpatterns as application_urls


logger = logging.getLogger(__name__)


@never_cache
@require_safe
def qa_role_context(request):
    try:
        _, _, context = prepared_context()
    except CommandError:
        raise Http404 from None
    return JsonResponse(context)


@never_cache
@require_safe
def qa_admission_runtime(request):
    try:
        marker = backend_runtime()
    except CommandError:
        return JsonResponse({'code': 'qa_runtime_unavailable'}, status=503)
    return JsonResponse(marker)


@never_cache
@api_view(['GET'])
@authentication_classes([SessionJWTAuthentication, SessionAuthentication])
@permission_classes([AllowAny])
def qa_admission_actor(request):
    try:
        _, manifest, _ = prepared_context()
    except CommandError:
        raise Http404 from None

    surface = request.query_params.get('surface')
    service = {'panel': SessionAuthentication, 'platform': SessionJWTAuthentication}.get(surface)
    if service is None:
        return JsonResponse({'code': 'qa_surface_invalid'}, status=400)
    actor = request.user
    if not actor.is_authenticated:
        return JsonResponse({'authenticated': False})
    if not isinstance(request.successful_authenticator, service) or not eligible(actor, surface):
        return JsonResponse({'code': 'qa_actor_rejected'}, status=403)

    candidate = request.query_params.get('project_id')
    try:
        project_id = int(candidate) if candidate is not None else None
        scope = _scope(manifest, actor, None, project_id, None)
    except (ValueError, CommandError):
        return JsonResponse({'code': 'qa_scope_rejected'}, status=403)
    return JsonResponse({
        'authenticated': True,
        'actor': {
            'id': actor.pk, 'role': actor.profile.role, 'staff': actor.is_staff, 'superuser': actor.is_superuser,
        },
        'scope': scope, 'permissions': _permissions(actor, scope),
    })


@never_cache
@require_safe
def qa_admission_binding(request):
    try:
        matched = binding_matches(
            request.GET.get('case'), request.GET.get('attempt'),
            request.GET.get('browser_instance'), request.GET.get('assignment_sha256'),
        )
    except CommandError:
        matched = False
    return JsonResponse({'matched': matched}, status=200 if matched else 403)


@never_cache
@require_POST
@csrf_protect
def qa_prepare_platform_session(request):
    rejected = {'code': 'qa_prepared_access_rejected'}
    try:
        runtime = backend_runtime()
    except CommandError:
        raise Http404 from None

    if request.headers.get('Origin') != runtime['origin']:
        return JsonResponse(rejected, status=403)
    if request.content_type != 'application/json' or len(request.body) > 2048:
        return JsonResponse(rejected, status=400)
    try:
        fields = json.loads(request.body)
    except (ValueError, UnicodeError):
        return JsonResponse(rejected, status=400)
    required = {'case', 'attempt', 'instance', 'digest', 'proof', 'launch_id'}
    if not isinstance(fields, dict) or fields.keys() != required or not all(
        isinstance(value, str) and value for value in fields.values()
    ):
        return JsonResponse(rejected, status=400)

    if fields.pop('launch_id') != runtime['launch_id']:
        return JsonResponse(rejected, status=403)
    try:
        credentials = claim_prepared_platform_access(**fields)
    except CommandError:
        credentials = None
    if credentials is None:
        return JsonResponse(rejected, status=403)

    actor_id, payload = credentials
    try:
        response = platform_password_login(request, payload, prepared_actor_id=actor_id)
    except Exception as exc:
        logger.error('QA Platform session preparation failed (%s).', type(exc).__name__)
        return JsonResponse(rejected, status=503)
    if response.status_code != 200:
        return JsonResponse(rejected, status=response.status_code)
    return JsonResponse(response.data)


urlpatterns = [
    path('api/qa-role-context/', qa_role_context, name='qa-role-context'),
    path('api/qa-admission-binding/', qa_admission_binding, name='qa-admission-binding'),
    path('api/qa-admission-runtime/', qa_admission_runtime, name='qa-admission-runtime'),
    path('api/qa-admission-actor/', qa_admission_actor, name='qa-admission-actor'),
    path('api/qa-role-session/prepare/', qa_prepare_platform_session, name='qa-prepare-platform-session'),
    *application_urls,
]
