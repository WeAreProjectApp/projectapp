"""Read a generated document PDF through its authorized MCP connection."""

import base64

from django.core import signing
from django.utils import timezone

from content.mcp.context import current_mcp_context
from content.mcp.protocol import ToolError
from content.mcp.upload_tools import UPLOAD_TTL_MINUTES
from content.models import Document, McpUpload
from content.permissions import CanDownloadDocumentPDF

PDF_CHUNK_BYTES = 64 * 1024
PDF_DOWNLOAD_SALT = 'content.mcp.document-pdf'
REFERENCE_MAX_LENGTH = 512

_REFERENCE_SCHEMA = {
    'type': 'string',
    'minLength': 1,
    'maxLength': REFERENCE_MAX_LENGTH,
    'description': 'Referencia temporal emitida por render_document_pdf para esta credencial.',
}
_DOCUMENT_ID_SCHEMA = {
    'type': 'integer', 'minimum': 1, 'description': 'ID del documento usado para generar el PDF.',
}
_SHA256_SCHEMA = {'type': 'string', 'pattern': '^[0-9a-f]{64}$'}


def pdf_download_reference(context, document_id, asset_id):
    return signing.dumps({
        'document_id': document_id,
        'asset_id': asset_id,
        'connector_id': context.connector.pk,
        'credential_id': context.credential.pk,
    }, salt=PDF_DOWNLOAD_SALT, compress=True)


def _readable_asset(context, document_id, reference):
    try:
        claims = signing.loads(
            reference, salt=PDF_DOWNLOAD_SALT, max_age=UPLOAD_TTL_MINUTES * 60,
        )
    except signing.SignatureExpired as exc:
        raise ToolError('La referencia al PDF expiró.', code='CONFIRMATION_EXPIRED') from exc
    except signing.BadSignature as exc:
        raise ToolError('No existe ese PDF para este documento y credencial.', code='NOT_FOUND') from exc

    if (
        claims['document_id'] != document_id
        or claims['connector_id'] != context.connector.pk
        or claims['credential_id'] != context.credential.pk
        or not Document.objects.filter(pk=document_id).exists()
    ):
        raise ToolError('No existe ese PDF para este documento y credencial.', code='NOT_FOUND')

    asset = McpUpload.objects.filter(
        pk=claims['asset_id'],
        connector=context.connector,
        credential=context.credential,
        status__in=(McpUpload.STATUS_COMPLETE, McpUpload.STATUS_CONSUMED),
        content_type='application/pdf',
    ).first()
    if asset is None or not asset.file:
        raise ToolError('No existe ese PDF para este documento y credencial.', code='NOT_FOUND')
    if asset.expires_at <= timezone.now():
        raise ToolError('La referencia al PDF expiró.', code='CONFIRMATION_EXPIRED')
    return asset


def read_document_pdf_chunk(arguments):
    context = current_mcp_context()
    credential = context.credential if context else None
    if (
        not credential
        or not credential.is_usable
        or context.connector.slug != 'documents'
        or not credential.allows('render_document_pdf')
        or not credential.allows('read_document_pdf_chunk')
        or not CanDownloadDocumentPDF.allows_actor(context.actor)
    ):
        raise ToolError('La credencial no puede descargar ese PDF.', code='FORBIDDEN')

    reference = arguments.get('download_ref')
    document_id = arguments.get('document_id')
    offset = arguments.get('offset')
    if not isinstance(reference, str) or not 1 <= len(reference) <= REFERENCE_MAX_LENGTH:
        raise ToolError('Indica la referencia devuelta por render_document_pdf.')
    if type(document_id) is not int or document_id < 1:
        raise ToolError('document_id debe ser un entero positivo.')
    if type(offset) is not int or offset < 0:
        raise ToolError('offset debe ser un entero desde cero.')

    asset = _readable_asset(context, document_id, reference)
    if offset >= asset.expected_size:
        raise ToolError('offset debe estar dentro del PDF.')
    count = min(PDF_CHUNK_BYTES, asset.expected_size - offset)
    try:
        with asset.file.open('rb') as source:
            source.seek(offset)
            chunk = source.read(count)
    except (OSError, ValueError) as exc:
        raise ToolError('El archivo del PDF ya no está disponible.', code='NOT_FOUND') from exc
    if len(chunk) != count:
        raise ToolError('El tamaño del archivo del PDF cambió.', code='CONFLICT')

    end = offset + count
    return {
        'asset_id': str(asset.pk),
        'document_id': document_id,
        'offset': offset,
        'base64': base64.b64encode(chunk).decode('ascii'),
        'size': asset.expected_size,
        'sha256': asset.expected_sha256,
        'next_offset': end if end < asset.expected_size else None,
        'eof': end == asset.expected_size,
    }


DOCUMENT_PDF_ARTIFACT_SCHEMA = {
    'type': 'object',
    'properties': {
        'asset_id': {'type': 'string', 'format': 'uuid'},
        'filename': {'type': 'string'},
        'content_type': {'type': 'string', 'const': 'application/pdf'},
        'size': {'type': 'integer', 'minimum': 1},
        'sha256': _SHA256_SCHEMA,
        'download_url': {'type': 'string'},
        'expires_at': {'type': 'string', 'format': 'date-time'},
        'download_ref': _REFERENCE_SCHEMA,
    },
    'required': [
        'asset_id', 'filename', 'content_type', 'size', 'sha256',
        'download_url', 'expires_at', 'download_ref',
    ],
    'additionalProperties': False,
}


READ_DOCUMENT_PDF_CHUNK_TOOL = {
    'name': 'read_document_pdf_chunk',
    'description': (
        'Lee hasta 64 KiB del mismo PDF generado, por offset en bytes desde cero. '
        'Requiere la referencia de render_document_pdf y la misma credencial. '
        'Decodifica base64, sigue next_offset y verifica size y sha256 al terminar. '
        'Ante 429, respeta Retry-After y retoma el mismo offset antes de vencer.'
    ),
    'risk': 'read',
    'strict_arguments': True,
    'input_schema': {
        'type': 'object',
        'properties': {
            'document_id': _DOCUMENT_ID_SCHEMA,
            'download_ref': _REFERENCE_SCHEMA,
            'offset': {'type': 'integer', 'minimum': 0, 'description': 'Primer byte del fragmento.'},
        },
        'required': ['document_id', 'download_ref', 'offset'],
        'additionalProperties': False,
    },
    'output_schema': {
        'type': 'object',
        'properties': {
            'asset_id': {'type': 'string', 'format': 'uuid'},
            'document_id': _DOCUMENT_ID_SCHEMA,
            'offset': {'type': 'integer', 'minimum': 0},
            'base64': {
                'type': 'string',
                'contentEncoding': 'base64',
                'maxLength': ((PDF_CHUNK_BYTES + 2) // 3) * 4,
            },
            'size': {'type': 'integer', 'minimum': 1},
            'sha256': _SHA256_SCHEMA,
            'next_offset': {'type': ['integer', 'null'], 'minimum': 1},
            'eof': {'type': 'boolean'},
        },
        'required': [
            'asset_id', 'document_id', 'offset', 'base64',
            'size', 'sha256', 'next_offset', 'eof',
        ],
        'additionalProperties': False,
    },
    'handler': read_document_pdf_chunk,
}
