"""The API answers in the language of whoever reads it (projectapp/request_language.py)."""
from datetime import date
from decimal import Decimal

import pytest
from django.http import HttpResponse
from django.template import Context, Template
from django.urls import reverse
from django.utils import translation
from rest_framework.fields import Field

from content.services.email_template_registry import get_all_keys
from projectapp.request_language import ApiLanguageMiddleware

SPANISH_BROWSER = 'es-CO,es;q=0.9,en;q=0.8'


def _required(language):
    """The text that DRF itself brings for a missing field."""
    with translation.override(language):
        return str(Field.default_error_messages['required'])


@pytest.mark.django_db
@pytest.mark.parametrize('headers, language', [
    ({}, 'en'),
    ({'HTTP_ACCEPT_LANGUAGE': 'en-US,en;q=0.9'}, 'en'),
    ({'HTTP_ACCEPT_LANGUAGE': SPANISH_BROWSER}, 'es'),
])
def test_a_missing_field_is_told_in_the_language_of_the_person(api_client, headers, language):
    """Bug caught: the team and the clients read «This field is required.» whatever their language is."""
    response = api_client.post(reverse('new-contact'), {}, format='json', **headers)

    assert response.status_code == 400
    assert response.json()['email'] == [_required(language)]
    assert 'Accept-Language' in response['Vary']
    assert _required('es') != _required('en') == 'This field is required.'


@pytest.mark.parametrize('path, header, language', [
    ('/api/new-contact/', SPANISH_BROWSER, 'es'),
    ('/api/new-contact/', 'fr', 'en'),
    ('/api/mcp-connectors/', 'es', 'es'),
    ('/api/mcp/accounting/', 'es', 'en-us'),
    ('/admin/login/', 'es', 'en-us'),
    ('/es-co/panel', 'es', 'en-us'),
])
def test_only_the_api_changes_and_only_while_it_answers(rf, path, header, language):
    """Bug caught: the assistant's connector or the admin site change too, or the next request keeps the language."""
    seen = []

    def view(request):
        seen.append(translation.get_language())
        return HttpResponse()

    ApiLanguageMiddleware(view)(rf.get(path, HTTP_ACCEPT_LANGUAGE=header))

    assert seen == [language]
    assert translation.get_language() == 'en-us'


@pytest.mark.parametrize('written', ['{{ amount }}', '{{ rate }}', '{{ day|date:"SHORT_DATE_FORMAT" }}'])
def test_numbers_and_dates_are_written_as_always(written):
    """Bug caught: with the formats of Spanish, 1234.50 goes out as 1234,50 and the 3rd of May as the 5th of March."""
    values = Context({'amount': Decimal('1234.50'), 'rate': 0.5, 'day': date(2026, 5, 3)})
    with translation.override('es'):
        spanish = Template(written).render(values)

    assert spanish == Template(written).render(values)


@pytest.mark.django_db
@pytest.mark.parametrize('key', get_all_keys())
def test_an_email_reads_the_same_whoever_sends_it(admin_client, key):
    """Bug caught: an email to a client changes with the language of the browser it was sent from."""
    url = reverse('email-template-preview', args=[key])

    as_always, from_a_spanish_browser = (
        admin_client.get(url), admin_client.get(url, HTTP_ACCEPT_LANGUAGE=SPANISH_BROWSER),
    )

    assert as_always.status_code == 200
    assert from_a_spanish_browser.json() == as_always.json()
