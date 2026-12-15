"""An authorized document PDF has identical bytes in its two delivery paths."""

import base64
import hashlib
import json
from datetime import timedelta
from io import BytesIO
from pathlib import Path
from stat import S_IMODE
from urllib.parse import urlsplit

import pytest
from django.core.files.base import ContentFile
from django.core.files.storage import storages
from django.http import FileResponse
from django.utils import timezone
from pypdf import PdfReader, PdfWriter

from content.mcp.context import McpExecutionContext, use_mcp_context
from content.mcp.document_pdf_tools import (
    PDF_CHUNK_BYTES,
    pdf_download_reference,
    read_document_pdf_chunk,
)
from content.mcp.panel_bridge import _artifact_payload
from content.mcp.protocol import ToolError
from content.mcp.upload_tools import (
    DEFAULT_MAX_UPLOAD_BYTES,
    purge_expired_document_pdf_deliveries,
    store_artifact,
)
from content.models import Document, DocumentType, McpConnector, McpCredential, McpUpload
from content.tests.views.test_uploaded_pdf_documents import pdf_bytes
from content.video_upload_storage import (
    DOCUMENT_PDF_DELIVERY_PREFIX,
    DOCUMENT_PDF_DELIVERY_STORAGE,
    document_pdf_accel_enabled,
)
from content.views.mcp_blog import McpEndpointThrottle

pytestmark = pytest.mark.django_db
READ_CHUNK = 'read_document_pdf_chunk'


@pytest.fixture
def pdf_access(superuser):
    connector, _ = McpConnector.objects.get_or_create(slug='documents')
    connector.is_active = True
    connector.save(update_fields=['is_active'])
    return _access(connector, 'PA-386 fixture')


def _access(connector, label):
    credential = McpCredential(connector=connector, label=label)
    token = credential.generate_token()
    return credential, token


def _document(superuser, content):
    document_type, _ = DocumentType.objects.get_or_create(
        code='markdown', defaults={'name': 'Markdown'},
    )
    document = Document.objects.create(
        title='PA-386 fixture', document_type=document_type,
        content_format='pdf', created_by=superuser,
    )
    document.uploaded_pdf.save('evidence.pdf', ContentFile(content))
    return document


def _receipt_pdf(attachment_size):
    writer = PdfWriter()
    writer.append(BytesIO(pdf_bytes('Inicio documental PA-386')))
    writer.append(BytesIO(pdf_bytes('Final documental PA-386')))
    writer.add_attachment('fixture.bin', b'x' * attachment_size)
    stream = BytesIO()
    writer.write(stream)
    return stream.getvalue()


def _mcp(api_client, pdf_access, method, params):
    return api_client.post(
        '/api/mcp/documents/',
        {'jsonrpc': '2.0', 'id': 386, 'method': method, 'params': params},
        format='json', HTTP_AUTHORIZATION=f'Bearer {pdf_access[1]}',
        HTTP_ORIGIN='https://claude.ai',
    )


def _call(api_client, pdf_access, tool, arguments):
    return _mcp(api_client, pdf_access, 'tools/call', {'name': tool, 'arguments': arguments})


def _render(api_client, access, document):
    response = _call(api_client, access, 'render_document_pdf', {'document_id': document.pk})
    assert response.status_code == 200
    result = response.data['result']
    assert result['isError'] is False
    return result['structuredContent']


def _chunk_arguments(document, rendered, offset=0):
    return {
        'document_id': document.pk,
        'download_ref': rendered['download_ref'],
        'offset': offset,
    }


def _tool_error_code(response):
    assert response.status_code == 200
    result = response.data['result']
    assert result['isError'] is True
    assert 'base64' not in result['structuredContent']
    return result['structuredContent']['error']['code']


def test_pdf_recovers_through_mcp_after_the_normal_quota(api_client, pdf_access, superuser, monkeypatch):
    # A controlled clock advances only the real throttle. The artifact keeps its actual TTL.
    seconds = [100.0]
    monkeypatch.setattr(McpEndpointThrottle, 'timer', staticmethod(lambda: seconds[0]))
    original = _receipt_pdf(4 * 1024 * 1024)
    document = _document(superuser, original)
    rendered = _render(api_client, pdf_access, document)
    offset = 0
    rate_limits = 0
    assembled = bytearray()

    while offset is not None:
        arguments = _chunk_arguments(document, rendered, offset)
        response = _call(api_client, pdf_access, READ_CHUNK, arguments)
        if response.status_code == 429:
            rate_limits += 1
            assert rate_limits == 1
            assert response.data['error']['code'] == 'THROTTLED'
            before = offset
            seconds[0] += int(response['Retry-After']) + 1
            response = _call(api_client, pdf_access, READ_CHUNK, arguments)
            assert offset == before
        assert response.status_code == 200
        assert response['X-Accel-Buffering'] == 'no'
        result = response.data['result']
        assert result['isError'] is False
        payload = result['structuredContent']
        assert payload['asset_id'] == rendered['asset_id']
        assert payload['sha256'] == rendered['sha256']
        assert payload['document_id'] == document.pk
        assert payload['offset'] == offset == len(assembled)
        chunk = base64.b64decode(payload['base64'], validate=True)
        assert len(chunk) == min(PDF_CHUNK_BYTES, len(original) - offset)
        assembled.extend(chunk)
        offset = payload['next_offset']
        assert payload['eof'] == (offset is None)

    assert rate_limits == 1
    assert assembled == original
    assert hashlib.sha256(assembled).hexdigest() == rendered['sha256']
    assert len(assembled) == rendered['size']
    assert assembled.rstrip().endswith(b'%%EOF')
    reader = PdfReader(BytesIO(assembled), strict=True)
    assert len(reader.pages) == 2
    assert 'Inicio documental PA-386' in reader.pages[0].extract_text()
    assert 'Final documental PA-386' in reader.pages[1].extract_text()

    response = api_client.get(urlsplit(rendered['download_url']).path)
    assert response.status_code == 200
    assert response['Content-Length'] == str(len(original))
    assert 'X-Accel-Buffering' not in response.headers
    assert b''.join(response.streaming_content) == assembled
    assert McpUpload.objects.filter(credential=pdf_access[0]).count() == 1


def test_document_pdf_artifact_requires_its_source_document(pdf_access, superuser):
    credential, _ = pdf_access
    context = McpExecutionContext(
        connector=credential.connector, credential=credential,
        request_id='pa386-unbound-pdf', actor=superuser,
    )
    stream = BytesIO(pdf_bytes())
    response = FileResponse(stream, content_type='application/pdf')
    with use_mcp_context(context), pytest.raises(ToolError, match='ID del documento'):
        _artifact_payload(response, {'name': 'render_document_pdf'})
    assert stream.closed
    assert not McpUpload.objects.filter(credential=credential).exists()


def test_maximum_asset_reconstructs_in_400_bounded_reads(pdf_access, superuser):
    credential, _ = pdf_access
    document = _document(superuser, pdf_bytes())
    original = b'Q' * DEFAULT_MAX_UPLOAD_BYTES
    asset = store_artifact(
        connector=credential.connector, credential=credential, filename='maximum.pdf',
        content_type='application/pdf', content=original, request=None,
    )
    context = McpExecutionContext(
        connector=credential.connector, credential=credential,
        request_id='pa386-maximum', actor=superuser,
    )
    args = {
        'document_id': document.pk,
        'download_ref': pdf_download_reference(context, document.pk, asset['asset_id']),
    }
    digest = hashlib.sha256()
    with use_mcp_context(context):
        for index in range(400):
            offset = index * PDF_CHUNK_BYTES
            chunk = read_document_pdf_chunk({**args, 'offset': offset})
            data = base64.b64decode(chunk['base64'], validate=True)
            assert len(data) == PDF_CHUNK_BYTES
            assert chunk['offset'] == offset
            assert chunk['next_offset'] == (offset + PDF_CHUNK_BYTES if index < 399 else None)
            assert chunk['eof'] == (index == 399)
            digest.update(data)
    assert digest.hexdigest() == asset['sha256']


def test_pdf_reference_and_offsets_stay_bound_to_the_original_document(api_client, pdf_access, superuser):
    document = _document(superuser, pdf_bytes())
    other = _document(superuser, pdf_bytes('Other document'))
    rendered = _render(api_client, pdf_access, document)
    arguments = _chunk_arguments(document, rendered)
    first = _call(api_client, pdf_access, READ_CHUNK, arguments).data['result']
    assert first['isError'] is False
    replay = _call(api_client, pdf_access, READ_CHUNK, arguments).data['result']
    assert replay['structuredContent'] == first['structuredContent']

    for invalid_offset in (-1, True, rendered['size']):
        response = _call(api_client, pdf_access, READ_CHUNK, {**arguments, 'offset': invalid_offset})
        assert _tool_error_code(response) == 'VALIDATION_ERROR'
    wrong_document = _call(api_client, pdf_access, READ_CHUNK, {**arguments, 'document_id': other.pk})
    assert _tool_error_code(wrong_document) == 'NOT_FOUND'
    invalid = _call(api_client, pdf_access, READ_CHUNK, {**arguments, 'download_ref': 'invalid-ref'})
    assert _tool_error_code(invalid) == 'NOT_FOUND'
    document.delete()
    missing = _call(api_client, pdf_access, READ_CHUNK, arguments)
    assert _tool_error_code(missing) == 'NOT_FOUND'


def test_pdf_reference_requires_its_original_credential_and_both_scopes(api_client, pdf_access, superuser):
    document = _document(superuser, pdf_bytes())
    rendered = _render(api_client, pdf_access, document)
    arguments = _chunk_arguments(document, rendered)
    credential, _ = pdf_access
    other_access = _access(credential.connector, 'Other PA-386 fixture')
    other_attempt = _call(api_client, other_access, READ_CHUNK, arguments)
    assert _tool_error_code(other_attempt) == 'NOT_FOUND'

    credential.allowed_tools = [READ_CHUNK]
    credential.save(update_fields=['allowed_tools'])
    without_render = _call(api_client, pdf_access, READ_CHUNK, arguments)
    assert _tool_error_code(without_render) == 'FORBIDDEN'
    credential.allowed_tools = ['render_document_pdf']
    credential.save(update_fields=['allowed_tools'])
    without_read = _call(api_client, pdf_access, READ_CHUNK, arguments)
    assert _tool_error_code(without_read) == 'FORBIDDEN'


def test_pdf_reference_requires_the_acting_staff_permission(api_client, pdf_access, superuser):
    document = _document(superuser, pdf_bytes())
    rendered = _render(api_client, pdf_access, document)
    credential, _ = pdf_access
    credential.refresh_from_db()
    actor = credential.actor
    actor.is_active = False
    actor.save(update_fields=['is_active'])

    chunk = _call(api_client, pdf_access, READ_CHUNK, _chunk_arguments(document, rendered))
    assert _tool_error_code(chunk) == 'FORBIDDEN'
    render = _call(api_client, pdf_access, 'render_document_pdf', {'document_id': document.pk})
    assert _tool_error_code(render) == 'FORBIDDEN'


def test_pdf_reference_cannot_outlive_asset_or_credential(api_client, pdf_access, superuser):
    document = _document(superuser, pdf_bytes())
    rendered = _render(api_client, pdf_access, document)
    arguments = _chunk_arguments(document, rendered)
    asset = McpUpload.objects.get(pk=rendered['asset_id'])
    asset.expires_at = timezone.now() - timedelta(seconds=1)
    asset.save(update_fields=['expires_at'])

    expired = _call(api_client, pdf_access, READ_CHUNK, arguments)
    assert _tool_error_code(expired) == 'CONFIRMATION_EXPIRED'
    download = api_client.get(urlsplit(rendered['download_url']).path)
    assert download.status_code == 410
    assert 'X-Accel-Buffering' not in download.headers

    asset.expires_at = timezone.now() + timedelta(minutes=5)
    asset.save(update_fields=['expires_at'])
    credential, _ = pdf_access
    credential.revoked_at = timezone.now()
    credential.save(update_fields=['revoked_at'])
    assert _call(api_client, pdf_access, READ_CHUNK, arguments).status_code == 404
    assert api_client.get(urlsplit(rendered['download_url']).path).status_code == 410


def _enable_pdf_delivery(settings, *, location=None):
    if location is not None:
        alias = DOCUMENT_PDF_DELIVERY_STORAGE
        configured = settings.STORAGES[alias]
        settings.STORAGES = {
            **settings.STORAGES,
            alias: {**configured, 'OPTIONS': {**configured['OPTIONS'], 'location': location}},
        }
    root = Path(storages[DOCUMENT_PDF_DELIVERY_STORAGE].location)
    root.mkdir(parents=True, exist_ok=True)
    root.chmod(0o750)
    settings.MCP_DOCUMENT_PDF_USE_X_ACCEL_REDIRECT = True
    return root


def _temporary_asset(access, content, content_type='application/pdf'):
    credential, _ = access
    return store_artifact(
        connector=credential.connector, credential=credential,
        filename='Informe ficticio.pdf', content_type=content_type, content=content, request=None,
    )


@pytest.mark.parametrize('use_private_default', [False, True], ids=['separate-override', 'private-default'])
def test_document_pdf_delegation_preserves_the_authorized_asset(
    api_client, pdf_access, superuser, settings, use_private_default,
):
    location = Path(settings.PRIVATE_MEDIA_ROOT) / 'mcp_pdf_delivery' if use_private_default else None
    root = _enable_pdf_delivery(settings, location=location)
    original = pdf_bytes()
    document = _document(superuser, original)
    rendered = _render(api_client, pdf_access, document)
    artifact = McpUpload.objects.get(pk=rendered['asset_id'])
    path = Path(artifact.file.path)
    assert path.is_relative_to(root)
    assert (S_IMODE(path.stat().st_mode), S_IMODE(path.parent.stat().st_mode)) == (0o640, 0o750)

    url = urlsplit(rendered['download_url']).path
    ordinary = api_client.get(url)
    assert ordinary.status_code == 200 and ordinary.streaming
    assert b''.join(ordinary.streaming_content) == original

    response = api_client.get(url, HTTP_X_PROJECTAPP_MCP_PDF_DELIVERY='internal')
    assert response.status_code == 200 and response.content == b''
    assert response['X-Accel-Redirect'].startswith('/_mcp_document_pdfs/')
    assert (response['Content-Type'], response['Cache-Control']) == ('application/pdf', 'private, no-store')
    assert response['Content-Disposition'].startswith('attachment;')

    chunk = _call(api_client, pdf_access, READ_CHUNK, _chunk_arguments(document, rendered)).data['result']
    assert base64.b64decode(chunk['structuredContent']['base64'], validate=True) == original


def test_documental_pdf_fallback_preserves_prior_assets_and_other_types(api_client, pdf_access, settings, tmp_path):
    delivery = DOCUMENT_PDF_DELIVERY_STORAGE
    settings.STORAGES = {
        **settings.STORAGES,
        delivery: {
            **settings.STORAGES[delivery],
            'OPTIONS': {**settings.STORAGES[delivery]['OPTIONS'], 'location': tmp_path / 'not-installed'},
        },
    }
    settings.MCP_DOCUMENT_PDF_USE_X_ACCEL_REDIRECT = True
    pdf = pdf_bytes()
    before_setup = _temporary_asset(pdf_access, pdf)
    _enable_pdf_delivery(settings)
    text = _temporary_asset(pdf_access, b'ficticio', 'text/plain')
    other_connector, _ = McpConnector.objects.get_or_create(slug='commercial')
    outside_scope = _temporary_asset(_access(other_connector, 'Other module PDF'), pdf)

    for artifact, original in ((before_setup, pdf), (text, b'ficticio'), (outside_scope, pdf)):
        stored = McpUpload.objects.get(pk=artifact['asset_id'])
        assert not stored.file.name.startswith(DOCUMENT_PDF_DELIVERY_PREFIX)
        response = api_client.get(
            urlsplit(artifact['download_url']).path, HTTP_X_PROJECTAPP_MCP_PDF_DELIVERY='internal',
        )
        assert response.status_code == 200 and response.streaming
        assert 'X-Accel-Redirect' not in response.headers and 'X-Accel-Buffering' not in response.headers
        assert b''.join(response.streaming_content) == original


def test_documental_pdf_delivery_rejects_a_public_or_owner_only_root(settings, tmp_path):
    alias = DOCUMENT_PDF_DELIVERY_STORAGE
    configured = settings.STORAGES[alias]
    settings.MCP_DOCUMENT_PDF_USE_X_ACCEL_REDIRECT = True

    owner_only = tmp_path / 'owner-only'
    owner_only.mkdir(mode=0o700)
    settings.STORAGES = {
        **settings.STORAGES,
        alias: {**configured, 'OPTIONS': {**configured['OPTIONS'], 'location': owner_only}},
    }
    assert document_pdf_accel_enabled() is False

    public = tmp_path / 'public'
    public.mkdir()
    public.chmod(0o750)
    settings.MEDIA_ROOT = str(public)
    settings.STORAGES = {
        **settings.STORAGES,
        alias: {**configured, 'OPTIONS': {**configured['OPTIONS'], 'location': public}},
    }
    assert document_pdf_accel_enabled() is False


@pytest.mark.parametrize(
    'relative_path',
    ['.', 'private_media', 'private_media/shared_documents'],
    ids=['private-ancestor', 'shared-private-root', 'unrelated-private-child'],
)
def test_documental_pdf_delivery_rejects_other_private_roots(settings, tmp_path, relative_path):
    private_root = tmp_path / 'private_media'
    private_root.mkdir()
    settings.PRIVATE_MEDIA_ROOT = str(private_root)

    _enable_pdf_delivery(settings, location=tmp_path / relative_path)

    assert document_pdf_accel_enabled() is False


@pytest.mark.parametrize('public_root_setting', ['MEDIA_ROOT', 'STATIC_ROOT'])
def test_dedicated_document_pdf_root_rejects_public_overlap(settings, tmp_path, public_root_setting):
    private_root = tmp_path / 'private_media'
    delivery = private_root / 'mcp_pdf_delivery'
    settings.PRIVATE_MEDIA_ROOT = str(private_root)
    setattr(settings, public_root_setting, str(delivery))

    _enable_pdf_delivery(settings, location=delivery)

    assert document_pdf_accel_enabled() is False


def test_documental_pdf_delivery_can_be_disabled_and_expired_files_are_removed(api_client, pdf_access, settings):
    _enable_pdf_delivery(settings)
    pdf = pdf_bytes()
    rendered = _temporary_asset(pdf_access, pdf)
    active = _temporary_asset(pdf_access, pdf)
    stored = McpUpload.objects.get(pk=rendered['asset_id'])
    path = Path(stored.file.path)

    settings.MCP_DOCUMENT_PDF_USE_X_ACCEL_REDIRECT = False
    url = urlsplit(rendered['download_url']).path
    fallback = api_client.get(url, HTTP_X_PROJECTAPP_MCP_PDF_DELIVERY='internal')
    assert fallback.status_code == 200 and fallback.streaming
    assert b''.join(fallback.streaming_content) == pdf
    settings.MCP_DOCUMENT_PDF_USE_X_ACCEL_REDIRECT = True

    stored.expires_at = timezone.now() - timedelta(seconds=1)
    stored.status = McpUpload.STATUS_CONSUMED
    stored.save(update_fields=['expires_at', 'status'])
    expired = api_client.get(url, HTTP_X_PROJECTAPP_MCP_PDF_DELIVERY='internal')
    assert expired.status_code == 410
    assert 'X-Accel-Redirect' not in expired.headers
    assert purge_expired_document_pdf_deliveries() == 1
    assert not path.exists()
    active_asset = McpUpload.objects.get(pk=active['asset_id'])
    assert active_asset.file.storage.exists(active_asset.file.name)


def test_markdown_transport_keeps_both_representations_and_exact_utf8(api_client, pdf_access, superuser):
    document = _document(superuser, pdf_bytes())
    markdown = ('á 漢🙂 e\u0301\n' * 18_000).rstrip()
    document.content_format = 'markdown'
    document.content_markdown = markdown
    document.save(update_fields=['content_format', 'content_markdown'])

    response = _call(api_client, pdf_access, 'read_document', {'document_id': document.pk})
    assert response.status_code == 200
    assert response['X-Accel-Buffering'] == 'no'
    assert response['Cache-Control'] == 'no-store, max-age=0'
    result = response.data['result']
    assert result['structuredContent']['markdown'] == markdown
    assert json.loads(result['content'][0]['text'])['markdown'] == markdown
