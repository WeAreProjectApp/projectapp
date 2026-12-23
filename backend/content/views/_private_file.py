"""Response shared by the views that deliver a file kept in private storage."""

from pathlib import PurePosixPath

from django.http import FileResponse, Http404

# Types a browser can show without running anything the file may contain.
_INLINE_SUFFIXES = frozenset({'.pdf', '.png', '.jpg', '.jpeg', '.webp'})


def private_file_response(file):
    """
    Stream a stored file to a caller already authorized to read its record.

    PDF and raster images open in the browser; any other type is downloaded.
    """
    name = PurePosixPath(file.name or '').name
    try:
        source = file.open('rb')
    except (OSError, ValueError) as exc:
        raise Http404('El archivo ya no está disponible.') from exc
    response = FileResponse(
        source, filename=name,
        as_attachment=PurePosixPath(name).suffix.lower() not in _INLINE_SUFFIXES,
    )
    response['Cache-Control'] = 'private, no-store'
    response['X-Content-Type-Options'] = 'nosniff'
    return response
