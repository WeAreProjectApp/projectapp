"""The API answers in the language of whoever reads it."""
from django.utils import translation
from django.utils.cache import patch_vary_headers
from django.utils.translation import get_language_from_request


class ApiLanguageMiddleware:
    """Django and DRF bring their validation messages in Spanish too: this only asks for them.

    The pages, the admin site and the assistant's connector keep the language they have always had."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        path = request.path_info
        if not path.startswith('/api/') or path.startswith('/api/mcp/'):
            return self.get_response(request)
        with translation.override(get_language_from_request(request)):
            response = self.get_response(request)
        patch_vary_headers(response, ('Accept-Language',))
        return response
