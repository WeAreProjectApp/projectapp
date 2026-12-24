"""Hand the assistant a private file of a panel record as a short-lived download.

The panel links of these files ask for a session, which the assistant does not
have. The caller looks the record up and checks it; this only copies the file.
"""
import mimetypes
from pathlib import PurePosixPath

from content.mcp.context import current_mcp_context
from content.mcp.protocol import ToolError
from content.mcp.upload_tools import store_artifact


def download_record_file(field_file):
    context = current_mcp_context()
    if not context or not context.credential:
        raise ToolError('La descarga requiere una credencial MCP.', code='FORBIDDEN')
    try:
        with field_file.open('rb') as source:
            body = source.read()
    except (OSError, ValueError) as exc:
        raise ToolError('El archivo ya no está disponible.', code='NOT_FOUND') from exc
    filename = PurePosixPath(field_file.name).name
    return store_artifact(
        connector=context.connector, credential=context.credential, filename=filename,
        content_type=mimetypes.guess_type(filename)[0] or 'application/octet-stream',
        content=body, request=context.request,
    )
