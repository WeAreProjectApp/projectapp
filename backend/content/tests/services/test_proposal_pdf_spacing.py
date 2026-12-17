"""Geometry contracts for readable proposal documents, using a real canvas."""
from io import BytesIO

import pytest
from pypdf import PdfReader
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfgen import canvas

from content.services import pdf_utils as pdf
from content.services import proposal_pdf_layout as layout
from content.services.proposal_pdf_service import (
    _render_requirement_group_page, _render_value_added_modules,
)


class RecordingCanvas:
    def __init__(self):
        pdf._register_fonts()
        self.buffer = BytesIO()
        self.canvas = canvas.Canvas(self.buffer, pagesize=A4)
        self.text = []
        self.pills = []
        self.bands = []

    def drawString(self, x, y, text, *args, **kwargs):
        font, size = self.canvas._fontname, self.canvas._fontsize
        ascent, descent = pdfmetrics.getAscentDescent(font, size)
        self.text.append((str(text), self.canvas.getPageNumber(), x, y + descent,
                          x + pdfmetrics.stringWidth(str(text), font, size), y + ascent, y))
        return self.canvas.drawString(x, y, text, *args, **kwargs)

    def roundRect(self, x, y, width, height, *args, **kwargs):
        self.pills.append((self.canvas.getPageNumber(), x, y, x + width, y + height))
        return self.canvas.roundRect(x, y, width, height, *args, **kwargs)

    def rect(self, x, y, width, height, *args, **kwargs):
        self.bands.append((self.canvas.getPageNumber(), x, y, width, height))
        return self.canvas.rect(x, y, width, height, *args, **kwargs)

    def __getattr__(self, name):
        return getattr(self.canvas, name)


@pytest.fixture
def drawing():
    return RecordingCanvas()


@pytest.fixture
def page_state():
    return {'num': 1, 'client': 'Spacing sample', '_pdf_lang': 'es'}


def pdf_text_positions(buffer):
    positions = []

    def capture_position(value, cm, tm, _font, _size):
        if value.strip():
            positions.append((value.strip(), cm[5] + tm[5]))

    PdfReader(buffer).pages[0].extract_text(visitor_text=capture_position)
    return positions


@pytest.mark.parametrize('kind,label', [
    ('critical', 'Crítico'), ('high', 'Alta'), ('medium', 'Media'), ('low', 'Baja'),
])
def test_priority_fits_next_to_short_title(drawing, page_state, kind, label):
    layout._draw_requirements_table(drawing, 700, [
        {'title': 'Registro', 'priority': kind, 'description': 'Descripción breve.'},
    ], page_state)

    title = next(t for t in drawing.text if t[0] == 'Registro')
    badge = drawing.pills[0]
    assert badge[1] - title[4] == pytest.approx(6)
    assert (badge[2] + badge[4]) / 2 == pytest.approx((title[3] + title[5]) / 2, abs=1)
    assert [t[0] for t in drawing.text].count(label) == 1
    assert badge[3] <= pdf.MARGIN_L + 28 + int((pdf.CONTENT_W - 28) * .36) - 6


def test_long_title_uses_a_compact_second_line_when_priority_cannot_fit(drawing, page_state):
    title = 'Registro de usuarios y permisos de acceso para todas las cuentas de laboratorio y control del clima'
    layout._draw_requirements_table(drawing, 700, [
        {'title': title, 'priority': 'critical', 'description': 'Descripción breve.'},
    ], page_state)

    lines = [t for t in drawing.text if t[2] == pdf.MARGIN_L + 34 and t[5] < 678]
    assert ' '.join(line[0] for line in lines) == title
    assert 3 <= lines[-1][3] - drawing.pills[0][4] <= 9


def test_linked_priority_keeps_its_description_below_the_row(drawing, page_state):
    layout._draw_linked_row(drawing, 700, {
        'title': 'Correo', 'priority': 'high', 'description': 'Enviar invitación.',
    }, page_state)
    title = next(t for t in drawing.text if t[0] == 'Correo')
    desc = next(t for t in drawing.text if t[0] == 'Enviar invitación.')
    badge = drawing.pills[0]
    assert badge[1] - title[4] == pytest.approx(6)
    assert badge[2] > desc[5] >= drawing.bands[0][2]


def test_group_at_the_bottom_moves_with_count_and_first_row(drawing, page_state):
    _render_requirement_group_page(drawing, {
        'title': 'Sensores', 'items': [{'name': 'Acceso', 'description': 'Lectura.'}],
    }, ps=page_state, y=pdf.MARGIN_B + 60, sub_index='01.1')

    title = next(t for t in drawing.text if t[0] == 'Sensores')
    badge = drawing.pills[0]
    table_top = next(r[2] + r[4] for r in drawing.bands if r[4] == 22)
    assert {t[1] for t in drawing.text if t[0] in ('01.1', 'Sensores', '1 elemento', 'Acceso')} == {2}
    assert badge[0] == 2
    assert badge[1] - title[4] == pytest.approx(6)
    assert title[3] - table_top == pytest.approx(28, abs=3)


def test_priority_stays_inside_its_row(drawing, page_state):
    layout._draw_requirements_table(drawing, 700, [{'title': 'Login', 'priority': 'high'}], page_state)

    badge = drawing.pills[0]
    row = [r for r in drawing.bands if r[3] == pdf.CONTENT_W][-1]

    assert badge[2] - row[2] >= 6
    assert row[2] + row[4] - badge[4] >= 6


def test_missing_priority_has_no_empty_badge(drawing, page_state):
    layout._draw_requirements_table(drawing, 700, [{'title': 'Login'}], page_state)

    assert drawing.pills == []
    assert any(t[0] == 'Login' for t in drawing.text)


@pytest.mark.parametrize(('text', 'distance'), [
    ('Primero\nSegundo', 15),
    ('Primero\n\nSegundo', 23),
    ('Primero<br>Segundo', 15),
    ('Primero<br><br>Segundo', 23),
    ('<p>Primero</p><p>Segundo</p>', 23),
])
def test_explicit_breaks_have_visible_spacing(drawing, text, distance):
    layout._draw_paragraphs(drawing, 700, [text])

    drawing.save()
    first, second = pdf_text_positions(drawing.buffer)

    assert first[0] == 'Primero'
    assert second[0] == 'Segundo'
    assert first[1] - second[1] == distance


def test_paragraph_measurement_matches_rendered_height(drawing):
    text = ['Texto largo **con negrita** ' * 15 + '\n\nOtro párrafo.', 'Cierre.']
    measured = layout._estimate_text_height(text, max_width=180)

    bottom = layout._draw_paragraphs(drawing, 700, text, max_width=180)

    assert 700 - bottom == measured


def test_other_pdf_families_keep_default_paragraph_spacing(drawing):
    bottom = pdf._draw_paragraphs(drawing, 700, ['Primero', 'Segundo'])

    assert bottom == 660
    assert drawing.text[0][6] - drawing.text[1][6] == 20


def test_long_heading_badge_stays_inside_page(drawing, page_state):
    _render_requirement_group_page(drawing, {
        'title': 'Gestión de usuarios y permisos de acceso del proyecto ' * 3,
        'items': [{'name': 'Login', 'description': 'Alta.'}],
    }, ps=page_state, y=700)

    assert max(t[4] for t in drawing.text) <= pdf.MARGIN_L + pdf.CONTENT_W + .1
    assert max(b[3] for b in drawing.pills) <= pdf.MARGIN_L + pdf.CONTENT_W + .1


def test_external_badge_has_room_before_next_paragraph(drawing, page_state):
    bottom = layout._draw_heading_badge(drawing, 700, 'Módulo', '2 requerimientos', page_state)
    layout._draw_paragraphs(drawing, bottom, ['Descripción.'], ps=page_state)

    title = next(t for t in drawing.text if t[0] == 'Módulo')
    desc = next(t for t in drawing.text if t[0] == 'Descripción.')
    badge = drawing.pills[0]

    assert title[3] - badge[4] >= 30
    assert badge[2] - desc[5] >= 30


def test_oversized_requirement_keeps_all_content_above_footer(drawing, page_state):
    description = 'Detalle verificable ' * 1300 + 'FINAL_DEL_REQUERIMIENTO'
    layout._draw_requirements_table(drawing, 700, [
        {'title': 'Acceso', 'description': description, 'priority': 'critical'},
    ], page_state)

    body = [t for t in drawing.text if 'Detalle' in t[0] or 'FINAL_DEL_REQUERIMIENTO' in t[0]]

    assert min(t[3] for t in body) >= pdf.MARGIN_B
    assert sum(t[0].count('Detalle') for t in body) == 1300
    assert sum(t[0].count('FINAL_DEL_REQUERIMIENTO') for t in body) == 1
    assert sum(t[0] == 'Requerimiento' for t in drawing.text) > 1


def test_long_title_keeps_priority_on_its_last_page(drawing, page_state):
    title = 'Título largo ' * 750 + 'FIN_TITULO'
    layout._draw_requirements_table(drawing, 700, [{'title': title, 'priority': 'high'}], page_state)

    last = next(t for t in drawing.text if 'FIN_TITULO' in t[0])

    assert drawing.pills[0][0] == last[1]
    badge = drawing.pills[0]
    assert badge[1] >= last[4] + 5.99 or 3 <= last[3] - badge[4] <= 9


def test_badge_group_wraps_without_losing_clickable_links(drawing, page_state):
    layout._draw_badge_group(drawing, 700, [
        {'text': 'Agendar revisión ' * 12, 'link': 'https://example.com/review'},
        {'text': 'Confirmar alcance ' * 12, 'link': 'https://example.com/scope'},
    ], page_state, max_width=180)
    drawing.save()
    reader = PdfReader(drawing.buffer)

    links = [a.get_object()['/A']['/URI'] for a in reader.pages[0]['/Annots']]

    assert links == ['https://example.com/review', 'https://example.com/scope']
    assert all(b[3] <= pdf.MARGIN_L + 180 + .1 for b in drawing.pills)
    assert drawing.pills[0][2] > drawing.pills[1][4]


@pytest.mark.parametrize('font_size', [7, 9])
def test_badge_label_uses_its_measured_font(drawing, page_state, font_size):
    drawing.setFont(pdf._font('light'), 24)
    layout._draw_badge_group(drawing, 700, [
        {'text': '2 requerimientos', 'font_size': font_size},
    ], page_state)

    label = drawing.text[0]
    badge = drawing.pills[0]

    assert badge[1] < label[2] < label[4] < badge[3]
    assert badge[2] <= label[3] < label[5] <= badge[4]


def test_contact_email_keeps_its_explicit_mailto_target(drawing, page_state):
    layout._draw_contact_value(drawing, 700, 'team@example.com', 'mailto:team@example.com', page_state)
    drawing.save()
    page = PdfReader(drawing.buffer).pages[0]

    assert 'team@example.com' in page.extract_text()
    assert [a.get_object()['/A']['/URI'] for a in page['/Annots']] == ['mailto:team@example.com']


def test_oversized_included_module_keeps_closing_paragraph(drawing, page_state):
    page_state['_value_added_catalog'] = {'included': {
        'title': 'Administración',
        'description': 'Contenido de administración ' * 1000 + '\n\nCIERRE_DEL_MODULO',
    }}

    _render_value_added_modules(drawing, {'title': 'Incluido', 'module_ids': ['included']},
                                None, ps=page_state, y=700)

    closing = next(t for t in drawing.text if t[0] == 'CIERRE_DEL_MODULO')
    assert closing[1] > 1
    assert closing[3] >= pdf.MARGIN_B

@pytest.mark.parametrize('spare', [-.1, .1])
def test_requirement_priority_at_the_cell_width_limit(drawing, spare):
    exact = (pdfmetrics.stringWidth('Registro', pdf._font('bold'), 9) + 6
             + pdfmetrics.stringWidth('Alta', pdf._font('medium'), 7) + 16)
    blocks = layout._title_blocks(drawing, 'Registro', exact + spare, 'high')
    layout._paint_cell(drawing, pdf.MARGIN_L, 700, blocks, exact + spare)

    badge = drawing.pills[0]
    title = drawing.text[0]
    assert badge[3] <= pdf.MARGIN_L + exact + spare
    assert (badge[1] > title[4]) == (spare > 0)
    assert (badge[4] < title[3]) == (spare < 0)


def test_full_width_group_count_falls_just_below_its_title(drawing, page_state):
    title = 'M' * int(pdf.CONTENT_W / pdfmetrics.stringWidth('M', pdf._font('light'), 20))
    _render_requirement_group_page(drawing, {
        'title': title, 'items': [{'name': 'Medición', 'description': 'Nivel.'}],
    }, ps=page_state, y=600)
    text = next(t for t in drawing.text if t[0] == title)
    badge = drawing.pills[0]
    table_top = next(r[2] + r[4] for r in drawing.bands if r[4] == 22)
    assert text[1] == badge[0]
    assert 4 < text[3] - badge[4] < 16
    assert badge[2] - table_top == pytest.approx(24)


def test_oversized_group_heading_keeps_final_line_with_count_and_table(drawing, page_state):
    _render_requirement_group_page(drawing, {
        'title': 'Estación regional ' * 150 + 'FIN',
        'items': [{'name': 'Medición', 'description': 'Nivel.'}],
    }, ps=page_state, y=600)
    final = next(t for t in drawing.text if 'FIN' in t[0])
    row = next(t for t in drawing.text if t[0] == 'Medición')
    assert final[1] > 1
    assert final[1] == drawing.pills[0][0] == row[1]
    assert min(t[3] for t in drawing.text if 'Estación' in t[0]) >= pdf.MARGIN_B


@pytest.mark.parametrize('lines', [1, 3, 90])
def test_summary_header_stays_with_a_row_or_its_first_slice(drawing, page_state, lines):
    """At the reported 47.44pt remainder the header alone would fit."""
    detail = '\n'.join(f'Dato {i:03}' for i in range(lines))
    layout._draw_table(drawing, pdf.MARGIN_B + 47.44, ['#', 'Módulo', 'Descripción', 'Ítems'],
                       [['1', 'Archivo', detail, '5']], ps=page_state,
                       col_widths=[.07, .28, .53, .12])

    headers = [t[1] for t in drawing.text if t[0] == 'Módulo']
    body = [t for t in drawing.text if t[0].startswith('Dato ')]
    assert headers[0] == 2
    assert headers == sorted({line[1] for line in body})
    assert [line[0] for line in body] == detail.splitlines()
    assert min(line[3] for line in body) >= pdf.MARGIN_B


def test_table_wraps_the_header_before_reserving_the_first_row(drawing, page_state):
    layout._draw_table(drawing, pdf.MARGIN_B + 64, ['Ítems en la colección', 'Descripción'],
                       [['5', 'Primera fila']], ps=page_state, col_widths=[.12, .88])
    assert next(t[1] for t in drawing.text if 'Ítems' in t[0]) == 2
    assert next(t[1] for t in drawing.text if 'Primera fila' in t[0]) == 2


@pytest.mark.parametrize('lines', (53, 54))
def test_quote_preserves_paragraphs_at_the_page_boundary(drawing, page_state, lines):
    body = '\n'.join(['Registro'] * lines) + '\n\nCierre.'
    pdf._draw_blockquote(drawing, 700, body, ps=page_state, preserve_breaks=True)
    bars = [band for band in drawing.bands if band[3] == 3]
    assert len(bars) == 2
    assert sum(t[0] == 'Registro' for t in drawing.text) == lines
    assert next(t[1] for t in drawing.text if t[0] == 'Cierre.') == bars[-1][0]
    assert all(b[2] >= pdf.MARGIN_B for b in bars)


@pytest.mark.parametrize('repeat', [8, 52, 145])
def test_detail_table_keeps_group_and_first_printable_row_together(drawing, page_state, repeat):
    """A normal row moves intact and a taller one starts under the same heading."""
    description = 'Entrega de las tarjetas con una ficha explicativa y registro de visitante. ' * repeat
    item = {'name': 'Tarjetas166', 'priority': 'medium', 'description': description + 'FINCUADERNO'}
    _render_requirement_group_page(drawing, {'title': 'SALA166', 'items': [item]},
                                   ps=page_state, y=pdf.MARGIN_B + 166, sub_index='03.2')

    first = next(t[1] for t in drawing.text if t[0] == 'Tarjetas166')
    labels = ('03.2', 'SALA166', '1 elemento', 'Media')
    headers = [t[1] for t in drawing.text if t[0] == 'Requerimiento']
    details = [t for t in drawing.text if t[2] > 240 and t[0] != 'Descripción']
    assert {t[1] for t in drawing.text if t[0] in labels} == {first}
    assert headers == sorted({t[1] for t in details})
    assert details[0][1] == first
    assert ' '.join(t[0] for t in details) == description + 'FINCUADERNO'
    assert min(t[3] for t in details) >= pdf.MARGIN_B


def test_detail_without_rows_does_not_emit_an_empty_header(drawing, page_state):
    y = _render_requirement_group_page(drawing, {'title': 'Sin fichas'}, ps=page_state)
    assert layout._draw_requirements_table(drawing, y, [], page_state) == y
    assert [entry[0] for entry in drawing.text] == ['Sin fichas']
    assert not drawing.pills


def test_detail_after_multipage_introduction_preserves_first_row_and_header(drawing, page_state):
    intro = '\n'.join(f'Sala{i:03}' for i in range(68))
    _render_requirement_group_page(drawing, {
        'title': 'Circuito', 'description': intro, 'items': [{'name': 'Consulta', 'priority': 'high'}],
    }, ps=page_state, y=pdf.MARGIN_B + 55)

    pages = {t[0]: t[1] for t in drawing.text}
    assert pages['Circuito'] == pages['1 elemento'] == pages['Sala000']
    assert pages['Sala067'] > pages['Circuito']
    assert pages['Requerimiento'] == pages['Consulta'] == pages['Alta']
    assert [t[0] for t in drawing.text if t[0].startswith('Sala')] == intro.splitlines()
