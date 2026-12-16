"""Test PDF downloads of editorial lists saved through the Document Manager."""

import re

import pytest
from django.urls import reverse
from pypdf import PdfReader

from content.models import DocumentType


RICH_FORMAT = {'/content_markdown': 'markdown_html_v1'}
ITEM_REFERENCES = ((1, 2, 3), (4, 5, 6), (7, 8, 9), (10, 11))
LONG_ITEM_SEGMENTS = tuple(f'TRAMO{index:03}' for index in range(1, 91))
REFERENCE_URLS = {
    number: f'https://example.test/fuentes/{number:02}'
    for number in range(1, 12)
}
PREAMBLE = (
    '<p>Consultar el <a href="https://example.test/indice">índice previo</a> '
    'o el <a href="mailto:archivo@example.test">buzón de archivo</a>.</p>'
)


def _item(number, references):
    links = [
        f'<a href="{REFERENCE_URLS[ref]}">RECURSO{ref:02}'
        + (' con el detalle de la historia, sus anotaciones y los turnos de la '
           'biblioteca ficticia donde se cotejó cada entrega de material autorizado'
           if ref == 5 else '')
        + '</a>'
        for ref in references
    ]
    extra_reference = f' y coteja {links[2]}' if len(references) == 3 else ''
    continuation = ' '.join(
        f'{segment} registra la lectura y la devolución de un cuaderno didáctico.'
        for segment in LONG_ITEM_SEGMENTS
    ) if number == 2 else ''
    return (
        f'<li><strong>FICHA{number:02}</strong> abre el cotejo con {links[0]} '
        f'para el bloque <code>CODIGO{number:02}</code>. Luego confirma '
        f'<strong>ESTADO{number:02}</strong> con {links[1]} y anota '
        f'<em>DETALLE{number:02}</em>{extra_reference}. '
        f'{continuation} CIERRE{number:02} conserva el registro completo.</li>'
    )


@pytest.fixture(params=('friendly', 'professional'))
def downloaded_rich_list(admin_client, request, tmp_path):
    source = '## Fuentes del laboratorio ficticio\n\n' + PREAMBLE + '\n\n<ul>\n'
    source += '\n'.join(
        _item(number, references)
        for number, references in enumerate(ITEM_REFERENCES, start=1)
    ) + '\n</ul>\n'
    DocumentType.objects.get_or_create(code='markdown', defaults={'name': 'Markdown'})
    created = admin_client.post(reverse('create-document-from-markdown'), {
        'title': 'Cuaderno de laboratorio ficticio',
        'markdown': 'Borrador de trabajo.',
        'include_portada': False,
        'include_subportada': False,
        'include_contraportada': False,
    }, format='json')
    assert created.status_code == 201
    document_id = created.json()['id']
    edited = admin_client.patch(reverse('update-document', args=[document_id]), {
        'content_markdown': source,
        'text_formats': RICH_FORMAT,
    }, format='json')
    assert edited.status_code == 200
    reopened = admin_client.get(reverse('retrieve-document', args=[document_id]))
    assert reopened.status_code == 200
    assert (reopened.json()['content_markdown'], reopened.json()['text_formats']) == (
        source, RICH_FORMAT,
    )

    response = admin_client.get(
        reverse('download-document-pdf', args=[document_id]),
        {'template': request.param},
    )
    assert (response.status_code, response['Content-Type']) == (200, 'application/pdf')
    assert response['Content-Disposition'].startswith('attachment;')
    path = tmp_path / f'{request.param}.pdf'
    path.write_bytes(response.content)
    return PdfReader(path)


@pytest.mark.django_db
def test_download_preserves_rich_list_text_order(downloaded_rich_list):
    """Every textual witness, including the long item's continuation, appears once in order."""
    pages = [page.extract_text() for page in downloaded_rich_list.pages]
    text = '\n'.join(pages)
    expected = (
        'FICHA01 RECURSO01 CODIGO01 ESTADO01 RECURSO02 DETALLE01 RECURSO03 CIERRE01 '
        'FICHA02 RECURSO04 CODIGO02 ESTADO02 RECURSO05 DETALLE02 RECURSO06 '
        + ' '.join(LONG_ITEM_SEGMENTS) +
        ' CIERRE02 FICHA03 RECURSO07 CODIGO03 ESTADO03 RECURSO08 DETALLE03 RECURSO09 CIERRE03 '
        'FICHA04 RECURSO10 CODIGO04 ESTADO04 RECURSO11 DETALLE04 CIERRE04'
    )

    assert re.findall(r'\b(?:FICHA|RECURSO|CODIGO|ESTADO|DETALLE|TRAMO|CIERRE)\d+\b', text) == expected.split()
    normalized = ' '.join(text.split())
    assert normalized.count('abre el cotejo con') == 4
    assert normalized.count('para el bloque') == 4
    assert normalized.count('Luego confirma') == 4
    assert normalized.count('conserva el registro completo.') == 4
    assert sum(any(segment in page for segment in LONG_ITEM_SEGMENTS) for page in pages) >= 2


@pytest.mark.django_db
def test_download_attaches_each_bullet_to_its_item(downloaded_rich_list):
    """A leading strong span keeps the bullet on its first line, including at page breaks."""
    text = '\n'.join(page.extract_text() for page in downloaded_rich_list.pages)

    assert re.findall(r'(?m)^[ \t]*•[ \t]+(FICHA\d+)', text) == [
        'FICHA01', 'FICHA02', 'FICHA03', 'FICHA04',
    ]
    assert text.count('•') == 4


@pytest.mark.django_db
def test_download_preserves_rich_list_link_destinations(downloaded_rich_list):
    """Wrapped link labels retain their destinations regardless of the number of annotations."""
    destinations = {
        str(action['/URI'])
        for page in downloaded_rich_list.pages
        for annotation in page.get('/Annots', [])
        if (action := annotation.get_object().get('/A')) and '/URI' in action
    }

    assert destinations == set(REFERENCE_URLS.values()) | {
        'https://example.test/indice', 'mailto:archivo@example.test',
    }


def _inline_witness_fonts(reader, expected):
    fonts = {}

    def record_text(text, _matrix, _text_matrix, font, _size):
        for token in expected.keys() - fonts.keys():
            if token in text:
                fonts[token] = str(font['/BaseFont'])

    for page in reader.pages:
        page.extract_text(visitor_text=record_text)
    return fonts


@pytest.mark.django_db
def test_download_preserves_inline_list_fonts(downloaded_rich_list):
    """The PDF uses bold, italic and monospace fonts for the marked spans."""
    expected = {'FICHA01': 'Bold', 'ESTADO01': 'Bold', 'DETALLE01': 'Italic', 'CODIGO01': 'Courier'}

    fonts = _inline_witness_fonts(downloaded_rich_list, expected)

    assert fonts.keys() == expected.keys()
    assert all(expected[token] in actual for token, actual in fonts.items())
