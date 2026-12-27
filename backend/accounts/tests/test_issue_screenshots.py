"""Screenshots of bugs and change requests are private files, shown only with the session."""

import io

import pytest
from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage, storages
from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image
from rest_framework.test import APIClient

from accounts.models import BugReport, ChangeRequest, UserProfile
from content.models import ProjectRetentionContext

pytestmark = pytest.mark.django_db

both_kinds = pytest.mark.parametrize('kind', ['bug', 'change'])


def _image():
    content = io.BytesIO()
    Image.new('RGB', (40, 30), color='blue').save(content, format='PNG')
    return SimpleUploadedFile('shot.png', content.getvalue(), content_type='image/png')


def _ticket(kind, project, **changes):
    data = {'project': project, 'title': 'Con captura', 'screenshot': _image(), **changes}
    if kind == 'bug':
        return BugReport.objects.create(reported_by=project.client, severity='medium', **data)
    return ChangeRequest.objects.create(created_by=project.client, suggested_priority='medium', **data)


def _route(kind, ticket):
    return f'/api/accounts/projects/{ticket.project_id}/issue-reports/{kind}/{ticket.pk}/screenshot/'


def test_a_bug_kept_from_a_deleted_project_does_not_break_the_team_list(
    api_client, admin_headers, admin_user, project,
):
    """Fails if one kept bug with a screenshot leaves the team without its whole list of bugs."""
    kept, current = _ticket('bug', project), _ticket('bug', project)
    context = ProjectRetentionContext.objects.create(
        client=project.client, original_project_id=901002, project_name='Borrado', created_by=admin_user,
    )
    BugReport.objects.filter(pk=kept.pk).update(project=None, retention_context=context)

    response = api_client.get('/api/accounts/bug-reports/', **admin_headers)

    assert response.status_code == 200
    assert {row['id']: row['screenshot_url'] for row in response.data} == {
        kept.pk: None, current.pk: _route('bug', current),
    }


@both_kinds
def test_the_client_sees_a_new_screenshot_with_the_session(api_client, client_headers, project, kind):
    """Fails if a new screenshot is saved in the public folder, or if its owner cannot see it."""
    ticket = _ticket(kind, project)

    response = api_client.get(_route(kind, ticket), **client_headers)

    with storages['private'].open(ticket.screenshot.name) as stored:
        assert b''.join(response.streaming_content) == stored.read()
    assert response.status_code == 200
    assert response['Content-Type'] == 'image/jpeg'
    assert response['Cache-Control'] == 'private, no-store'
    assert not default_storage.exists(ticket.screenshot.name)


@both_kinds
def test_without_a_session_the_screenshot_is_refused(project, kind):
    """Fails if the link alone is enough to see the screenshot."""
    response = APIClient().get(_route(kind, _ticket(kind, project)))

    assert response.status_code == 401


@both_kinds
def test_a_client_of_another_project_does_not_see_it(project, kind):
    """Fails if any signed-in client can open the screenshots of the others."""
    stranger = get_user_model().objects.create_user(
        username='stranger@shots.com', email='stranger@shots.com', password='pass12345',
    )
    UserProfile.objects.create(
        user=stranger, role=UserProfile.ROLE_CLIENT, is_onboarded=True, profile_completed=True,
    )
    client = APIClient()
    client.force_authenticate(stranger)

    response = client.get(_route(kind, _ticket(kind, project)))

    assert response.status_code == 404


@both_kinds
def test_an_archived_ticket_shows_it_only_to_the_team(api_client, admin_headers, client_headers, project, kind):
    """Fails if the client can open what the team already took out of the list."""
    ticket = _ticket(kind, project, is_archived=True)

    assert api_client.get(_route(kind, ticket), **admin_headers).status_code == 200
    assert api_client.get(_route(kind, ticket), **client_headers).status_code == 404


@pytest.mark.parametrize('kind, folder', [('bug', 'bug_reports'), ('change', 'change_requests')])
def test_a_screenshot_saved_before_is_delivered_from_where_it_is(api_client, client_headers, project, kind, folder):
    """Fails if the screenshots that already exist stop opening."""
    ticket = _ticket(kind, project, screenshot=None)
    name = default_storage.save(f'{folder}/before.png', ContentFile(_image().read()))
    type(ticket).objects.filter(pk=ticket.pk).update(screenshot=name)

    response = api_client.get(_route(kind, ticket), **client_headers)

    assert response.status_code == 200
    assert response['Content-Type'] == 'image/png'


@both_kinds
def test_deleting_the_ticket_deletes_its_private_file(project, kind):
    """Fails if the screenshot stays on the server after its ticket is gone."""
    ticket = _ticket(kind, project)
    name = ticket.screenshot.name
    assert storages['private'].exists(name)

    ticket.delete()

    assert not storages['private'].exists(name)


@pytest.mark.parametrize('kind', ['bug', 'other'], ids=['without-screenshot', 'unknown-kind'])
def test_a_route_without_a_screenshot_is_not_found(api_client, client_headers, project, kind):
    """Fails if a link that leads nowhere ends in a server error."""
    ticket = _ticket('bug', project, screenshot=None)

    response = api_client.get(_route(kind, ticket), **client_headers)

    assert response.status_code == 404
