"""Verify the table layout in PDFs downloaded from the Document Manager."""
from io import BytesIO

import pytest
from django.urls import reverse
from pypdf import PdfReader
from reportlab.lib.colors import HexColor
from reportlab.pdfbase.pdfmetrics import stringWidth

from content.services.pdf_utils import CONTENT_W, MARGIN_B, MARGIN_L, MARGIN_T, _font


LABEL = 'Electroencefalografía'
HEADERS = ('CONTROL FICTICIO', 'DETALLE DE PRUEBA')
SEGMENTS = tuple(f'Tramo-{index:03d}' for index in range(1, 109))


def table_markdown():
    detail = ' '.join(
        f'{segment} registra la revisión y la entrega de una ficha de laboratorio.'
        for segment in SEGMENTS
    )
    rows = [
        (LABEL if index == 2 else f'Control {index:02d}',
         detail if index == 6 else f'Testigo-{index:02d} con una descripción corta.')
        for index in range(1, 13)
    ]
    return '\n'.join([
        '## Distribución de la tabla ficticia',
        '',
        f'| {HEADERS[0]} | {HEADERS[1]} |',
        '| --- | --- |',
        *(f'| {label} | {description} |' for label, description in rows),
    ]) + '\n'


def _table_bands(page):
    """Read the rendered row backgrounds in drawing order."""
    fill = None
    bands = []
    for operands, operator in page.get_contents().operations:
        if operator == b'rg':
            fill = tuple(map(float, operands))
        elif operator == b're':
            x, bottom, width, height = map(float, operands)
            if x == pytest.approx(MARGIN_L, abs=0.01) and width == pytest.approx(CONTENT_W, abs=0.01):
                bands.append((bottom, height, fill))
    return bands


def _column_offsets(page):
    offsets = {}

    def position(text, transform, matrix, _font_dict, _font_size):
        first_word = text.strip().partition(' ')[0]
        for header in HEADERS:
            if first_word == header.partition(' ')[0]:
                offsets[header] = matrix[4] * transform[0] + matrix[5] * transform[2] + transform[4]

    page.extract_text(visitor_text=position)
    return offsets


@pytest.mark.django_db
@pytest.mark.parametrize(('template', 'header_color'), [
    ('friendly', '#F9FAFB'),
    ('professional', '#002921'),
])
def test_download_keeps_table_labels_whole_and_repeats_headers(admin_client, template, header_color):
    """A wide narrative can span pages without forcing a short label to split."""
    created = admin_client.post(reverse('create-document-from-markdown'), {
        'title': 'Control ficticio de tablas',
        'markdown': table_markdown(),
        'include_portada': False,
        'include_subportada': False,
        'include_contraportada': False,
    }, format='json')
    assert created.status_code == 201
    response = admin_client.get(
        reverse('download-document-pdf', args=[created.json()['id']]),
        {'template': template},
    )
    assert response.status_code == 200
    assert response['Content-Type'] == 'application/pdf'
    assert response['Content-Disposition'].startswith('attachment;')

    reader = PdfReader(BytesIO(response.content))
    pages = [page.extract_text() for page in reader.pages]
    text = '\n'.join(pages)
    assert text.count(LABEL) == 1
    assert len(pages) >= 2
    header_words = ' '.join(HEADERS).split()
    for page_text in pages:
        assert all(page_text.split().count(word) == 1 for word in header_words)
    assert sum(any(segment in page for segment in SEGMENTS) for page in pages) >= 2
    for segment in SEGMENTS:
        assert text.count(segment) == 1
    for index in range(1, 13):
        if index != 6:
            assert text.count(f'Testigo-{index:02d}') == 1

    label_width = stringWidth(LABEL, _font('regular'), 8)
    for page in reader.pages:
        bands = _table_bands(page)
        assert bands[0][2] == pytest.approx(HexColor(header_color).rgb(), abs=0.000001)
        for bottom, height, _ in bands:
            assert bottom >= MARGIN_B
            assert bottom + height <= float(page.mediabox.height) - MARGIN_T + 0.01
        offsets = _column_offsets(page)
        first_column = offsets[HEADERS[1]] - offsets[HEADERS[0]]
        assert label_width + 12 - 0.01 <= first_column < CONTENT_W / 2
