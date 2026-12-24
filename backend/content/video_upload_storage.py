"""Route MCP media to private storage while keeping existing files readable."""
from pathlib import Path
from stat import S_IMODE, S_ISDIR

from django.conf import settings
from django.core.files.storage import Storage, default_storage, storages
from django.utils.deconstruct import deconstructible

DOCUMENT_PDF_DELIVERY_PREFIX = 'mcp-document-delivery/'
DOCUMENT_PDF_DELIVERY_STORAGE = 'mcp_document_delivery'
# Every new file is saved here, and purge_expired_temporary_files removes it when it expires.
TEMPORARY_FILE_PREFIX = 'mcp-temporary/'
# Files saved under this name before then are still read from where they are.
EARLIER_FILE_PREFIX = 'mcp-uploads/'


def document_pdf_accel_enabled():
    if not settings.MCP_DOCUMENT_PDF_USE_X_ACCEL_REDIRECT:
        return False
    try:
        root = Path(storages[DOCUMENT_PDF_DELIVERY_STORAGE].location).resolve()
        mode = root.stat().st_mode
        other_roots = (
            Path(settings.MEDIA_ROOT).resolve(),
            Path(settings.STATIC_ROOT).resolve(),
        )
        private_root = Path(settings.PRIVATE_MEDIA_ROOT).resolve()
        # Only the dedicated direct child may overlap the private media tree.
        if root != private_root / 'mcp_pdf_delivery':
            other_roots += (private_root,)
    except (OSError, RuntimeError):
        return False
    return (
        S_ISDIR(mode) and S_IMODE(mode) in (0o750, 0o2750)
        and all(not (root.is_relative_to(other) or other.is_relative_to(root)) for other in other_roots)
    )


@deconstructible
class McpUploadStorage(Storage):
    def _storage(self, name):
        if name.startswith(DOCUMENT_PDF_DELIVERY_PREFIX):
            return storages[DOCUMENT_PDF_DELIVERY_STORAGE]
        return default_storage if name.startswith(EARLIER_FILE_PREFIX) else storages['private']

    def _open(self, name, mode='rb'):
        return self._storage(name).open(name, mode)

    def _save(self, name, content):
        return self._storage(name).save(name, content)

    def exists(self, name):
        return self._storage(name).exists(name)

    def delete(self, name):
        return self._storage(name).delete(name)

    def size(self, name):
        return self._storage(name).size(name)

    def path(self, name):
        return self._storage(name).path(name)

    def url(self, name):
        if name.startswith(DOCUMENT_PDF_DELIVERY_PREFIX):
            raise ValueError('MCP document deliveries require signed access.')
        if not name.startswith(EARLIER_FILE_PREFIX):
            raise ValueError('MCP files require authenticated access.')
        return default_storage.url(name)
