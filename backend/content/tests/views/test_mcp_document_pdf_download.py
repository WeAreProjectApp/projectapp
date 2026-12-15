"""An authorized document PDF has identical bytes in its two delivery paths."""

import base64
import hashlib
import json
from datetime import timedelta
from io import BytesIO
from urllib.parse import urlsplit

import pytest
from django.core.files.base import ContentFile
from django.utils import timezone
from pypdf import PdfReader, PdfWriter

from content.mcp.context import McpExecutionContext, use_mcp_context
from content.mcp.document_pdf_tools import (
    PDF_CHUNK_BYTES,
    pdf_download_reference,
    read_document_pdf_chunk,
)
from content.mcp.upload_tools import DEFAULT_MAX_UPLOAD_BYTES, store_artifact
from content.models import Document, DocumentType, McpConnector, McpCredential, McpUpload
from content.tests.views.test_uploaded_pdf_documents import pdf_bytes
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
    assert response['X-Accel-Buffering'] == 'no'
    assert b''.join(response.streaming_content) == assembled
    assert McpUpload.objects.filter(credential=pdf_access[0]).count() == 1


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
