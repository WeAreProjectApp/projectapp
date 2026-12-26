"""The link of a new diagnostic ends in random letters, and no edit or change of status gives it another one."""

from io import StringIO

import pytest
from django.core.management import call_command
from django.urls import reverse
from rest_framework.test import APIClient

from content.mcp import diagnostic_tools
from content.models import WebAppDiagnostic
from content.services import diagnostic_service
from content.tests.proposal_links import name_in_link

pytestmark = pytest.mark.django_db


@pytest.fixture
def ana(make_client_profile):
    return make_client_profile(company='', first_name='Ana', last_name='Vega', email='ana@example.com')


def _by_panel(panel, client):
    return panel.post(reverse('create-diagnostic'), {'client_id': client.pk}, format='json').data


def _by_connector(_panel, client):
    return diagnostic_tools.create_diagnostic({'client_id': client.pk})


def _by_sample_data(_panel, _client):
    call_command('create_fake_diagnostics', '--count', '1', stdout=StringIO())
    return WebAppDiagnostic.objects.order_by('pk').values('id', 'slug').last()


@pytest.mark.parametrize('create', [_by_panel, _by_connector, _by_sample_data])
def test_a_new_diagnostic_gets_a_link_with_letters(admin_client, ana, create):
    """Fails if one way to create a diagnostic leaves its link with the name alone or a number."""
    WebAppDiagnostic.objects.create(title='Revisión', client=ana, slug='ana-vega')

    created = create(admin_client, ana)

    assert name_in_link(created['slug']) == 'ana-vega'
    assert WebAppDiagnostic.objects.get(pk=created['id']).slug == created['slug']


def test_a_link_the_team_writes_stays_as_written(admin_client, ana):
    """Fails if a link somebody typed gets letters added."""
    diagnostic = diagnostic_service.create_diagnostic(client=ana)

    response = admin_client.patch(
        reverse('update-diagnostic', args=[diagnostic.pk]), {'slug': 'revision-de-navidad'}, format='json',
    )

    assert (response.status_code, response.data['slug']) == (200, 'revision-de-navidad')


@pytest.mark.parametrize('change', [
    {'title': 'Otra revisión'}, {'client_name': 'Ana Vega Ruiz'}, {'language': 'en'}, {'slug': ''},
], ids=['title', 'name', 'language', 'emptied-link'])
@pytest.mark.parametrize('link', ['ana-vega', 'revision-de-navidad'], ids=['older', 'written'])
def test_an_edit_keeps_the_link(admin_client, ana, link, change):
    """Fails if saving a diagnostic gives it another link, and the one its client has stops opening."""
    diagnostic = WebAppDiagnostic.objects.create(title='Revisión', client=ana, client_name='Ana Vega', slug=link)

    response = admin_client.patch(reverse('update-diagnostic', args=[diagnostic.pk]), change, format='json')

    assert (response.status_code, response.data['slug']) == (200, link)


def test_no_change_of_status_touches_the_link(ana):
    """Fails if moving a diagnostic through its stages gives it another link."""
    diagnostic = diagnostic_service.create_diagnostic(client=ana)
    link = diagnostic.slug

    for status in ('sent', 'negotiating', 'sent', 'accepted', 'finished'):
        diagnostic_service.transition_status(diagnostic, status)

    assert WebAppDiagnostic.objects.values_list('status', 'slug').get(pk=diagnostic.pk) == ('finished', link)


@pytest.mark.parametrize('link', ['ana-cliente', 'ana-cliente-2', 'ana-cliente-kdtrmwbz'], ids=['older', 'numbered', 'new'])
def test_the_link_that_left_in_an_email_keeps_opening(admin_client, diagnostic, make_client_profile, mailoutbox, link):
    """Fails if the link a client received stops opening after the diagnostic is edited or goes to another client."""
    WebAppDiagnostic.objects.filter(pk=diagnostic.pk).update(slug=link)
    admin_client.post(reverse('send-initial-diagnostic', args=[diagnostic.pk]), format='json')
    assert f'/diagnostic/{link}/' in mailoutbox[0].body

    admin_client.patch(reverse('update-diagnostic', args=[diagnostic.pk]), {
        'title': 'Otra revisión', 'client_id': make_client_profile().pk, 'slug': '',
    }, format='json')

    opened = APIClient().get(reverse('retrieve-public-diagnostic-by-slug', args=[link]))
    assert (opened.status_code, opened.data['title']) == (200, 'Otra revisión')
