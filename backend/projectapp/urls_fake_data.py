"""Add a copy identity probe only to ProjectApp's isolated fake-data runtime."""

from django.core.management.base import CommandError
from django.http import Http404, JsonResponse
from django.urls import path
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_safe

from content.fake_qa_login import prepared_context
from projectapp.urls import urlpatterns as application_urls


@never_cache
@require_safe
def qa_role_context(request):
    try:
        _, _, context = prepared_context()
    except CommandError:
        raise Http404 from None
    return JsonResponse(context)


urlpatterns = [
    path('api/qa-role-context/', qa_role_context, name='qa-role-context'),
    *application_urls,
]
