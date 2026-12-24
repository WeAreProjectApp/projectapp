"""Files that the assistant uploads or receives are private and last until they expire."""
import base64
import hashlib
from datetime import timedelta

import pytest
from accounts.models import Deliverable, Project
from django.core.files.base import ContentFile
from django.core.files.storage import storages
from django.utils import timezone

from content import tasks
from content.mcp.upload_tools import store_artifact
from content.models import McpConnector, McpUpload
from content.tests.views.test_mcp_delivery import SIGNED_PDF, confirm
from content.tests.views.test_mcp_delivery import (
    call_projects as call_projects,  # noqa: PLC0414
)
from content.video_upload_storage import McpUploadStorage

pytestmark = pytest.mark.django_db

SHA256 = hashlib.sha256(SIGNED_PDF).hexdigest()


@pytest.fixture
def credential(call_projects):
    return McpConnector.objects.get(slug='projects').credentials.get(label='Default')


@pytest.fixture
def artifact(credential):
    return store(credential)


def store(credential):
    """A file that the assistant asked for, with its temporary link."""
    return store_artifact(
        connector=credential.connector, credential=credential, filename='acuerdo.pdf',
        content_type='application/pdf', content=SIGNED_PDF, request=None,
    )


def where(name):
    return [alias for alias in ('default', 'private') if storages[alias].exists(name)]


def just_now():
    return timezone.now() - timedelta(seconds=1)


def expire(asset_id):
    McpUpload.objects.filter(pk=asset_id).update(expires_at=just_now())


def clean():
    """The task that the worker runs every five minutes."""
    return tasks.cleanup_mcp_temporary_files.call_local()


@pytest.mark.parametrize(('filename', 'content_type'), [
    ('acuerdo.pdf', 'application/pdf'), ('captura.png', 'image/png'), ('recorrido.mp4', 'video/mp4'),
])
def test_an_uploaded_file_is_private(call_projects, filename, content_type):
    """An uploaded file lives in private storage, whatever its type."""
    begun = call_projects('begin_upload', {
        'filename': filename, 'content_type': content_type, 'size': len(SIGNED_PDF), 'sha256': SHA256,
    })
    call_projects('upload_asset_chunk', {
        'asset_id': begun['asset_id'], 'index': 0, 'chunk_sha256': SHA256,
        'base64': base64.b64encode(SIGNED_PDF).decode(),
    })

    upload = McpUpload.objects.get(pk=begun['asset_id'])
    assert where(upload.file.name) == ['private']
    with pytest.raises(ValueError, match='authenticated access'):
        _ = upload.file.url


def test_a_file_for_the_assistant_is_private_and_its_link_delivers_it(api_client, artifact):
    response = api_client.get(artifact['download_url'])

    assert response.status_code == 200
    assert b''.join(response.streaming_content) == SIGNED_PDF
    response.close()
    assert where(McpUpload.objects.get(pk=artifact['asset_id']).file.name) == ['private']


def test_a_used_file_lasts_until_it_expires(call_projects, artifact, django_user_model):
    """The content of the file tells that a request sent again is the same one, so using it is not its end."""
    project = Project.objects.create(name='Recursos', client=django_user_model.objects.create_user('file-owner'))
    arguments = {'project_id': project.pk, 'asset_id': artifact['asset_id'], 'expected_version': 0,
                 'request_id': 'sent-again', 'title': 'Acuerdo', 'category': 'documents'}
    first = confirm(call_projects, 'create_project_resource', arguments)

    assert clean() == 0
    again = confirm(call_projects, 'create_project_resource', arguments)
    assert again['result']['result']['id'] == first['result']['result']['id']

    upload = McpUpload.objects.get(pk=artifact['asset_id'])
    name = upload.file.name
    expire(upload.pk)
    assert clean() == 1
    upload.refresh_from_db()
    assert (upload.status, upload.file.name, where(name)) == (McpUpload.STATUS_CONSUMED, '', [])
    with Deliverable.objects.get(project=project).file.open('rb') as kept:
        assert kept.read() == SIGNED_PDF


@pytest.mark.parametrize('status', [McpUpload.STATUS_PENDING, McpUpload.STATUS_COMPLETE])
def test_a_file_that_nobody_used_goes_when_it_expires(artifact, status):
    upload = McpUpload.objects.get(pk=artifact['asset_id'])
    name = upload.file.name
    McpUpload.objects.filter(pk=upload.pk).update(status=status)
    expire(upload.pk)

    assert [clean(), clean()] == [1, 0]
    upload.refresh_from_db()
    assert (upload.status, where(name)) == (McpUpload.STATUS_ABORTED, [])


@pytest.mark.parametrize(('folder', 'alias'), [
    ('mcp-uploads', 'default'), ('mcp-document-uploads', 'private'), ('mcp-video-uploads', 'private'),
])
def test_a_file_saved_before_keeps_its_place(credential, folder, alias):
    """The task only knows the folder of the new files."""
    name = storages[alias].save(f'{folder}/projects/before/acuerdo.pdf', ContentFile(SIGNED_PDF))
    upload = McpUpload.objects.create(
        connector=credential.connector, credential=credential, filename='acuerdo.pdf',
        content_type='application/pdf', expected_size=len(SIGNED_PDF), expected_sha256=SHA256,
        status=McpUpload.STATUS_CONSUMED, file=name, expires_at=just_now(),
    )

    assert clean() == 0
    upload.refresh_from_db()
    with upload.file.open('rb') as source:
        assert source.read() == SIGNED_PDF


def test_a_file_that_cannot_be_removed_does_not_hold_the_others(call_projects, credential, monkeypatch):
    """Neither the ones that expired with it nor one that starts afterwards."""
    stuck, other = (McpUpload.objects.get(pk=store(credential)['asset_id']) for _ in range(2))
    remove = McpUploadStorage.delete

    def refuse_one(storage, name):
        if name == stuck.file.name:
            raise PermissionError(name)
        remove(storage, name)

    monkeypatch.setattr(McpUploadStorage, 'delete', refuse_one)
    expire(stuck.pk)
    expire(other.pk)

    assert clean() == 1
    assert [where(upload.file.name) for upload in (stuck, other)] == [['private'], []]
    begun = call_projects('begin_upload', {
        'filename': 'nuevo.pdf', 'content_type': 'application/pdf', 'size': len(SIGNED_PDF), 'sha256': SHA256,
    })
    assert McpUpload.objects.get(pk=begun['asset_id']).status == McpUpload.STATUS_PENDING
