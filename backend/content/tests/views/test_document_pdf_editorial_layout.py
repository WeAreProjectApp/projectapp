"""Layout regressions through the Document Manager PDF download."""

from collections import Counter, defaultdict
from html import escape

import pytest
from django.urls import reverse
from pypdf import PdfReader
from reportlab.pdfbase.pdfmetrics import stringWidth

from content.models import DocumentType
from content.services.pdf_theme import get_theme
from content.services.pdf_utils import CONTENT_W, MARGIN_L, _font


SPACING_SOURCE = """*Cursiva sencilla de control.*

Texto siguiente uno.

*“**b)** Cita en cursiva que empieza con un literal en negrilla.”*

Texto siguiente dos.

> Texto dentro de un bloque de cita.

Texto siguiente tres.

**a)** Literal de control A.

**b)** Literal de control B.

## Título de control
"""

APPEARANCE_RUNS = (
    ('regular', 'Comparecen al acto de entrega del laboratorio ficticio las personas designadas: '),
    ('bold', 'Magdalena Alcántara Monteverde de las Jacarandas del Valle de las Constelaciones'),
    ('regular', ', en calidad de inspectora del inventario y custodia del material, denominada '),
    ('bold', 'LA PARTE ENTREGANTE'),
    ('regular', ', y por la otra delegación comparece '),
    ('bold', 'Eusebio Robledal de la Vega'),
    ('regular', ', quien recibe las muestras de enseñanza y actúa como '),
    ('bold', 'LA PARTE RECEPTORA'),
    ('regular', ' para dejar constancia de la entrega en este expediente ficticio.'),
)
APPEARANCE_SOURCE = ''.join(
    f'**{text}**' if style == 'bold' else text for style, text in APPEARANCE_RUNS
)
HEADERS = ('FASE', 'SEMANAS', 'INICIO', 'ENTREGA Y DESPLIEGUE', 'FIN DE LA REVISIÓN (5 DÍAS HÁBILES)')
TABLE_RICH_WORD = 'REVISIONDEBITACORASDEENSAYOCONTROLDEVERSIONESDELABORATORIOS'
TABLE_ROW = (
    'PROBETA', '2',
    'Control inicial con simulaciones de lectura, análisis, verificación de materiales y seguimiento de ensayos; '
    'el equipo revisará las fichas ficticias del museo, los conjuntos de práctica y las minutas del laboratorio '
    'durante el ciclo regional. El inicio se confirma con el registro completo y el marcador FINCELDAFICTICIA.',
    'Ciclo demo', 'Validado',
)


def table_source(rich):
    if rich:
        header = ''.join(f'<th>{escape(label)}</th>' for label in HEADERS)
        cells = [escape(value) for value in TABLE_ROW]
        cells[2] = f'<p><span style="color:#274e73">{TABLE_RICH_WORD}</span> {cells[2]}</p>'
        row = ''.join(f'<td>{cell}</td>' for cell in cells)
        return f'<table><thead><tr>{header}</tr></thead><tbody><tr>{row}</tr></tbody></table>'
    rows = (HEADERS, ('---',) * len(HEADERS), TABLE_ROW)
    return '\n'.join('|' + '|'.join(row) + '|' for row in rows)


@pytest.fixture(params=('friendly', 'professional'))
def document_pdf_template(request):
    return request.param


@pytest.fixture
def download_editorial_layout(admin_client, document_pdf_template, tmp_path):
    def download(name, source, *, use_editorial=True, body_pages=1):
        DocumentType.objects.get_or_create(code='markdown', defaults={'name': 'Markdown'})
        created = admin_client.post(reverse('create-document-from-markdown'), {
            'title': f'Laboratorio ficticio · {name}',
            'markdown': source,
            'text_formats': {'/content_markdown': 'markdown_html_v1'} if use_editorial else {},
            'client_name': 'Entidad ficticia',
            'include_portada': True,
            'include_subportada': True,
            'include_contraportada': True,
        }, format='json')
        assert created.status_code == 201
        response = admin_client.get(
            reverse('download-document-pdf', args=[created.json()['id']]),
            {'template': document_pdf_template},
        )
        assert (response.status_code, response['Content-Type']) == (200, 'application/pdf')
        assert response['Content-Disposition'].startswith('attachment;')
        path = tmp_path / f'{name}-{document_pdf_template}.pdf'
        path.write_bytes(response.content)
        reader = PdfReader(path)
        assert len(reader.pages) == body_pages + 3
        return reader

    return download


def _quote_rules(page, theme):
    """Find three-point quote accents in page coordinates and the selected theme."""
    segments = []
    fill = []
    accent = get_theme(theme).quote_accent.rgb()

    def inspect(operator, operands, transform, _text_matrix):
        nonlocal fill
        if operator == b'rg':
            fill = [float(value) for value in operands]
        if operator == b're' and fill == pytest.approx(accent, abs=0.000001):
            x, y, width, height = map(float, operands)
            left = x * transform[0] + y * transform[2] + transform[4]
            if width * transform[0] == pytest.approx(3, abs=0.001) and left == pytest.approx(MARGIN_L, abs=0.001):
                bottom = x * transform[1] + y * transform[3] + transform[5]
                segments.append((bottom, bottom + height * transform[3]))

    page.extract_text(visitor_operand_before=inspect)
    return segments


def _text_runs(page):
    runs = []

    def collect(text, transform, matrix, font, size):
        if text.strip():
            y = matrix[4] * transform[1] + matrix[5] * transform[3] + transform[5]
            runs.append((round(y, 3), text.rstrip('\n'), str(font['/BaseFont']), size))

    page.extract_text(visitor_text=collect)
    return runs


@pytest.mark.django_db
def test_download_spaces_native_and_editorial_paragraphs_evenly(download_editorial_layout):
    """The body baseline interval stays constant across quote and emphasis boundaries."""
    runs = _text_runs(download_editorial_layout('espaciado', SPACING_SOURCE).pages[2])
    anchors = (
        'Cursiva sencilla', 'Texto siguiente uno', 'Cita en cursiva', 'Texto siguiente dos',
        'Texto dentro de un bloque', 'Texto siguiente tres', 'Literal de control A', 'Literal de control B',
    )
    positions = [next(y for y, text, _, _ in runs if anchor in text) for anchor in anchors]
    heading = next(y for y, text, _, _ in runs if text == 'Título de control')

    assert [first - second for first, second in zip(positions, positions[1:])] == pytest.approx([26] * 7)
    assert positions[-1] - heading == pytest.approx(48)
    assert any(text == 'b)' and 'BoldItalic' in font for _, text, font, _ in runs)


@pytest.mark.django_db
def test_download_uses_available_width_and_keeps_emphasis(download_editorial_layout):
    """Every line break follows the available width measured in the PDF's own fonts."""
    runs = _text_runs(download_editorial_layout('comparecencia', APPEARANCE_SOURCE).pages[2])
    lines = defaultdict(list)
    for y, text, font, size in runs:
        if size == 10:
            style = 'bold' if 'Bold' in font else 'regular'
            lines[y].append((text, style))

    line_runs = list(lines.values())
    text = ' '.join(''.join(run for run, _ in line).strip() for line in line_runs)
    assert text == ''.join(run for _, run in APPEARANCE_RUNS)
    bold_text = ' '.join(run.strip() for line in line_runs for run, style in line if style == 'bold')
    assert bold_text == ' '.join(run for style, run in APPEARANCE_RUNS if style == 'bold')
    assert line_runs[0][-1] == ('Magdalena Alcántara', 'bold')
    for line, next_line in zip(line_runs, line_runs[1:]):
        width = sum(stringWidth(run, _font(style), 10) for run, style in line)
        next_run, next_style = next_line[0]
        separator_style = next_style if line[-1][1] == next_style else 'regular'
        next_word = stringWidth(' ', _font(separator_style), 10) + stringWidth(
            next_run.split()[0], _font(next_style), 10,
        )
        assert width <= CONTENT_W < width + next_word


@pytest.mark.django_db
def test_download_preserves_native_inline_code_links_and_long_words(download_editorial_layout):
    """The document wrapper retains atomic runs and still breaks oversized words."""
    long_word = 'InventarioFicticio' * 14
    source = f'Consulta `acta ficticia` en example.com para continuar.\n\nInicio {long_word} cierre.'
    page = download_editorial_layout('elementos-en-linea', source).pages[2]
    text = page.extract_text()
    uris = {
        str(action['/URI']) for ref in page.get('/Annots', [])
        if (action := ref.get_object().get('/A')) and '/URI' in action
    }

    assert 'https://example.com' in uris
    assert any('acta ficticia' in run and 'Courier' in font for _, run, font, _ in _text_runs(page))
    assert long_word in ''.join(text.split())


@pytest.mark.django_db
@pytest.mark.parametrize('rich', (False, True), ids=('normal', 'editorial'))
def test_download_keeps_whole_five_column_headers(download_editorial_layout, rich):
    """A long INICIO cell leaves room for every whole word in both table routes."""
    name = 'tabla-editorial' if rich else 'tabla'
    page = download_editorial_layout(name, table_source(rich)).pages[2]
    header_words = [
        word for _, text, _, size in _text_runs(page) if size == 9 for word in text.split()
    ]

    assert Counter(header_words) == Counter(' '.join(HEADERS).split())
    assert TABLE_ROW[2] in ' '.join(page.extract_text().split())
    if rich:
        assert TABLE_RICH_WORD in ''.join(page.extract_text().split())


@pytest.mark.django_db
@pytest.mark.parametrize('editorial', (True, False), ids=('editorial', 'nativa'))
def test_download_quote_rule_stops_at_the_following_paragraph(
    download_editorial_layout, document_pdf_template, editorial,
):
    """Both Markdown routes paint the theme's quote accent beside the indented text."""
    name = 'cita-editorial' if editorial else 'cita-nativa'
    source = 'Referencia anterior.\n\n> **Cita ficticia** junto a su explicación.\n\nPárrafo de cuerpo.'
    reader = download_editorial_layout(name, source, use_editorial=editorial)
    page = reader.pages[2]
    rules = _quote_rules(page, document_pdf_template)
    runs = _text_runs(page)
    previous = next(y for y, text, _, _ in runs if 'Referencia anterior' in text)
    quote = next(y for y, text, _, _ in runs if 'Cita ficticia' in text)
    body = next(y for y, text, _, _ in runs if 'Párrafo de cuerpo' in text)

    assert len(rules) == 1
    bottom, top = rules[0]
    assert body < bottom < quote < top < previous
    assert any(text == 'Cita ficticia' and 'Bold' in font for _, text, font, _ in runs)


@pytest.mark.django_db
def test_download_editorial_quote_continuation_keeps_its_rule_and_links(
    download_editorial_layout, document_pdf_template,
):
    """The rule follows the actual quote across pages and leaves body text outside it."""
    witnesses = [f'TRAMOCITA{index:02d}' for index in range(1, 73)]
    source = '> [Apertura](https://example.test/cita-inicio) **en negrita**.  \n'
    source += ''.join(f'> {witness} conserva la lectura de la bitácora.  \n' for witness in witnesses)
    source += '> [Cierre](https://example.test/cita-fin).\n\nPárrafo de cuerpo.'
    reader = download_editorial_layout('cita-paginada', source, body_pages=2)
    pages = reader.pages[2:-1]
    combined = '\n'.join(page.extract_text() for page in pages)
    assert [word for word in combined.split() if word.startswith('TRAMOCITA')] == witnesses
    assert combined.count('Párrafo de cuerpo.') == 1
    destinations = set()
    for page in pages:
        rules = _quote_rules(page, document_pdf_template)
        assert len(rules) == 1
        bottom, top = rules[0]
        runs = _text_runs(page)
        quote_positions = [y for y, text, _, _ in runs if 'TRAMOCITA' in text]
        assert quote_positions and bottom < min(quote_positions) <= max(quote_positions) < top
        assert all(y < bottom for y, text, _, _ in runs if 'Párrafo de cuerpo' in text)
        destinations.update(str(action['/URI']) for ref in page.get('/Annots', [])
                            if (action := ref.get_object().get('/A')) and '/URI' in action)
    assert destinations == {'https://example.test/cita-inicio', 'https://example.test/cita-fin'}
