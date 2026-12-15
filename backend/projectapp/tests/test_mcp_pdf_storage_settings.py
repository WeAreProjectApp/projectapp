"""Runtime settings for private Documental MCP PDF delivery."""

from pathlib import Path
from runpy import run_path

from django.conf import settings


def test_default_mcp_document_pdf_storage_is_under_private_media(monkeypatch):
    monkeypatch.delenv('MCP_DOCUMENT_PDF_DELIVERY_ROOT', raising=False)

    base_settings = run_path(str(settings.BASE_DIR / 'projectapp' / 'settings.py'))
    options = base_settings['STORAGES']['mcp_document_delivery']['OPTIONS']

    assert Path(options['location']) == base_settings['BASE_DIR'] / 'private_media' / 'mcp_pdf_delivery'
