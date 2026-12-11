"""Add a copy identity probe only to ProjectApp's isolated fake-data runtime."""

from django.core.management.base import CommandError
from django.http import Http404, JsonResponse
from django.urls import path
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_safe
from rest_framework.authentication import SessionAuthentication
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.permissions import AllowAny

from accounts.authentication import SessionJWTAuthentication
from accounts.services.access import eligible
from content.fake_qa_admission import backend_runtime
from content.fake_qa_binding import binding_matches
from content.fake_qa_login import _permissions, _scope, prepared_context
from projectapp.urls import urlpatterns as application_urls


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


urlpatterns = [
    path('api/qa-role-context/', qa_role_context, name='qa-role-context'),
    path('api/qa-admission-binding/', qa_admission_binding, name='qa-admission-binding'),
    path('api/qa-admission-runtime/', qa_admission_runtime, name='qa-admission-runtime'),
    path('api/qa-admission-actor/', qa_admission_actor, name='qa-admission-actor'),
    *application_urls,
]
