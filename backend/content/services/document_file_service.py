"""The file of a document that leaves the panel: the one the panel downloads.

Several document types store no text of their own (an uploaded PDF, an approved
revision, a collection account, an archived version), so asking for their blocks
finds nothing. A sender that resolves the file here attaches those bytes, or
learns that there are none, instead of leaving the document out.
"""
import hashlib
import logging
from pathlib import Path

from content.services.collection_account_service import is_collection_account
from content.services.collection_account_snapshot_service import (
    stored_collection_account_pdf,
)
from content.services.contract_mirror_service import mirror_pdf
from content.services.document_content import resolve_blocks
from content.services.document_pdf_service import DocumentPdfService
from content.services.proposal_shared_documents import binding_for

logger = logging.getLogger(__name__)


class DocumentFileUnavailable(Exception):
    """The document has no file to deliver right now."""


def document_file(document):
    """Return ``(content, extension)``, or raise :class:`DocumentFileUnavailable`."""
    try:
        content, extension = _resolve(document)
    except (OSError, ValueError) as exc:
        logger.exception('The file of document %s could not be read', document.pk)
        raise DocumentFileUnavailable from exc
    if not content:
        raise DocumentFileUnavailable
    return content, extension


def _resolve(document):
    """Follow the same order as ``views.document.download_document_pdf``."""
    binding = binding_for(document)
    if binding is not None:
        return _approved_file(binding.current_file)
    if document.content_format == 'pdf' and not document.generated_file:
        return _read(document.uploaded_pdf), '.pdf'
    if document.is_contract_mirror:
        return mirror_pdf(document), '.pdf'
    if is_collection_account(document):
        return stored_collection_account_pdf(document), '.pdf'
    if document.generated_file:
        return _read(document.generated_file), '.pdf'
    # Not `content_json['blocks']`: a document whose writer skipped the parsing
    # still has its markdown, and that is the real content.
    if not resolve_blocks(document):
        return None, '.pdf'
    return DocumentPdfService.generate(document), '.pdf'


def _approved_file(approved):
    """Read the confirmed revision, which may be an annex in another format."""
    if approved is None:
        return None, ''
    content = _read(approved.file)
    if hashlib.sha256(content).hexdigest() != approved.sha256:
        raise ValueError('The approved file does not match its package.')
    return content, Path(approved.filename).suffix


def _read(file):
    with file.open('rb') as source:
        return source.read()
