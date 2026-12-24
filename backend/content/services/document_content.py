"""Canonical ``content_json`` construction for markdown documents.

``Document.content_json`` is not derived automatically — no signal, no
``save()`` hook — so every writer has to build it. Keeping that dict in one
place is the point of this module: the shape used to be copy-pasted across the
panel views, the MCP tools and the management commands, and the one writer that
forgot the copy (``create_estimate_document``) shipped documents whose PDF
download answered 400 while their markdown was perfectly fine.
"""

from content.services.markdown_parser import has_editorial_html, markdown_to_blocks


def _is_editorial(document):
    return (getattr(document, 'text_formats', {}) or {}).get('/content_markdown') == 'markdown_html_v1'


def build_content_json(document, markdown_text=None):
    """Build the ``{meta, blocks}`` payload the PDF stage reads.

    Args:
        document: Document instance (saved or not) the meta is read from.
        markdown_text: Markdown to parse. Defaults to the document's own
            ``content_markdown``.

    Returns:
        dict: ``{'meta': {...}, 'blocks': [...]}``.
    """
    text = document.content_markdown if markdown_text is None else markdown_text
    return {
        'meta': {
            'title': document.title,
            'client_name': document.client_name,
            'cover_type': document.cover_type,
            'template_style': document.template_style,
            'include_portada': document.include_portada,
            'include_subportada': document.include_subportada,
            'include_contraportada': document.include_contraportada,
        },
        'blocks': markdown_to_blocks(text or '', editorial=_is_editorial(document), document_style=True),
    }


def resolve_meta(document):
    """Return the meta the PDF prints: the document's own title and client.

    ``content_json['meta']`` copies both when the text is parsed. Renaming the
    document or handing it to another client does not parse the text again, so
    that copy can still carry the previous ones. Whatever else it holds
    (``subtitle``, ``date``) exists nowhere else and is returned as stored.
    """
    stored = (document.content_json or {}).get('meta') or {}
    return {**stored, 'title': document.title, 'client_name': document.client_name}


def resolve_blocks(document):
    """Return the document's blocks, deriving them from markdown when absent.

    Editorial source is parsed with the current document template rules.
    Other documents can reuse their persisted blocks or derive them from the
    Markdown when the writer left the cache empty.

    Nothing is persisted here on purpose — this runs inside GET requests.

    Returns:
        list: Block dicts, empty when the document has no content at all.
    """
    source = getattr(document, 'content_markdown', '')
    text = source if isinstance(source, str) else ''
    if _is_editorial(document) or has_editorial_html(text):
        return markdown_to_blocks(text, editorial=True, document_style=True)
    blocks = (document.content_json or {}).get('blocks')
    if blocks:
        return blocks
    return markdown_to_blocks(text, document_style=True)
