"""Measured layout checks on the proposal's investment PDFs."""

from io import BytesIO

import pytest
from django.urls import reverse
from pypdf import PdfReader
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas
from rest_framework.test import APIClient

from content.models import ProposalSection
from content.services.pdf_utils import CONTENT_W, MARGIN_B, MARGIN_L, _register_fonts
from content.services.proposal_pdf_service import _render_investment


PAYMENT_ROWS = [
    {'label': '50% al iniciar el ensayo', 'description': 'Inicio ficticio'},
    {'label': '50% al entregar la muestra', 'description': 'Entrega ficticia'},
]
INCLUDED_ROWS = [{'title': 'Inventario didáctico', 'description': 'Fichas y material del laboratorio ficticio'}]

pytestmark = pytest.mark.django_db


def _investment(options, included):
    return {
        'title': 'Inversión y Formas de Pago', 'index': '01',
        'paymentOptions': options, 'whatsIncluded': included,
    }


def _card_tops(page, left, width):
    """Read the painted rounded rectangles at the given column bounds."""
    tops = []
    points = []
    for values, operator in page.get_contents().operations:
        if operator == b'n':
            points = []
        elif operator in (b'm', b'l', b'c'):
            points.extend(zip(map(float, values[::2]), map(float, values[1::2])))
        elif points and operator in (b'f', b'f*'):
            xs, ys = zip(*points)
            if min(xs) == pytest.approx(left, abs=0.01) and max(xs) - min(xs) == pytest.approx(width, abs=0.01):
                tops.append(float(max(ys)))
            points = []
    return tops


def _text_baseline(page, label, *, prefix=False):
    baselines = []

    def collect(text, transform, matrix, _font, _size):
        if text.strip() == label or (prefix and text.strip().startswith(label)):
            baselines.append(matrix[4] * transform[1] + matrix[5] * transform[3] + transform[5])

    page.extract_text(visitor_text=collect)
    return baselines


@pytest.mark.parametrize('surface', ('publica', 'general', 'panel-comercial'))
def test_investment_download_aligns_the_first_payment_with_included(
    admin_client, sent_proposal, surface, tmp_path,
):
    """The card style and alignment survive the index rebuild for a proposal without a greeting."""
    ProposalSection.objects.create(
        proposal=sent_proposal, section_type='investment', title='Inversión y Formas de Pago',
        order=1, content_json=_investment(PAYMENT_ROWS, INCLUDED_ROWS),
    )
    if surface == 'publica':
        response = APIClient().get(reverse('download-proposal-pdf', args=[sent_proposal.uuid]))
    elif surface == 'general':
        response = admin_client.get(reverse('download-admin-proposal-pdf', args=[sent_proposal.pk]))
    else:
        response = admin_client.get(reverse('formalization-pdf', args=[sent_proposal.pk, 'commercial']))
    assert (response.status_code, response['Content-Type']) == (200, 'application/pdf')
    (tmp_path / f'alineacion-{surface}.pdf').write_bytes(response.content)

    pages = PdfReader(BytesIO(response.content)).pages
    page = next(page for page in pages if 'Inventario didáctico' in page.extract_text())
    left_width = CONTENT_W * 0.58
    right_width = CONTENT_W - left_width - 20
    payments = _card_tops(page, MARGIN_L, left_width)
    included = _card_tops(page, MARGIN_L + left_width + 20, right_width)
    lines = page.extract_text().splitlines()
    assert len(payments) == 2 and len(included) == 1
    assert max(payments) == pytest.approx(included[0], abs=0.01)
    assert _text_baseline(page, 'Formas de Pago')[0] > max(payments)
    assert lines[lines.index('Forma de pago') - 1] == '50/50'


def _render_investment_pages(proposal, data, y=None):
    _register_fonts()
    target = BytesIO()
    pdf = canvas.Canvas(target, pagesize=A4)
    state = {'num': 1, 'client': 'Laboratorio ficticio', 'show_payment_summary': True}
    _render_investment(pdf, data, proposal, ps=state, y=y)
    pdf.save()
    return target.getvalue()


@pytest.mark.parametrize('with_payments', (True, False), ids=('solo-cuotas', 'solo-incluye'))
def test_investment_keeps_single_column_content(sent_proposal, with_payments, tmp_path):
    """An empty column adds neither its card nor its heading."""
    options = PAYMENT_ROWS if with_payments else []
    included = [] if with_payments else INCLUDED_ROWS
    raw = _render_investment_pages(sent_proposal, _investment(options, included))
    (tmp_path / 'inversion-una-columna.pdf').write_bytes(raw)
    page = PdfReader(BytesIO(raw)).pages[0]
    left_width = CONTENT_W * 0.58
    payments = _card_tops(page, MARGIN_L, left_width)
    sidebar = _card_tops(page, MARGIN_L + left_width + 20, CONTENT_W - left_width - 20)

    assert (len(payments), len(sidebar)) == ((2, 0) if with_payments else (0, 1))
    assert ('Incluye' in page.extract_text()) == (not with_payments)
    assert bool(_text_baseline(page, 'Formas de Pago')) is with_payments


def test_investment_keeps_payment_heading_with_first_card_when_paginated(sent_proposal, tmp_path):
    """The stacked layout moves the heading with its first card and prints every installment."""
    labels = [f'Cuota ficticia {index:02d}' for index in range(1, 22)]
    options = [{'label': label, 'description': 'Condición de entrega ficticia'} for label in labels]
    raw = _render_investment_pages(
        sent_proposal, _investment(options, INCLUDED_ROWS), y=MARGIN_B + 155,
    )
    (tmp_path / 'inversion-paginada.pdf').write_bytes(raw)
    pages = PdfReader(BytesIO(raw)).pages
    texts = [page.extract_text() for page in pages]
    first_page = next(index for index, text in enumerate(texts) if labels[0] in text)
    last_page = next(index for index, text in enumerate(texts) if labels[-1] in text)

    assert first_page < last_page
    heading = _text_baseline(pages[first_page], 'Formas de Pago')
    assert heading and heading[0] > max(_card_tops(pages[first_page], MARGIN_L, CONTENT_W))
    text = '\n'.join(texts)
    assert all(text.count(label) == 1 for label in labels)
    assert 'Incluye' in text and 'Inventario didáctico' in text


def _investment_download(admin_client, proposal, surface, data):
    section = ProposalSection.objects.create(
        proposal=proposal, section_type='investment', title=data['title'], order=1, content_json=data,
    )
    if surface == 'publica':
        response = APIClient().get(reverse('download-proposal-pdf', args=[proposal.uuid]))
    elif surface == 'general':
        response = admin_client.get(reverse('download-admin-proposal-pdf', args=[proposal.pk]))
    else:
        response = admin_client.get(reverse('formalization-pdf', args=[proposal.pk, 'commercial']))
    assert (response.status_code, response['Content-Type']) == (200, 'application/pdf')
    section.refresh_from_db()
    assert section.content_json == data
    return PdfReader(BytesIO(response.content)).pages


@pytest.mark.parametrize('surface', ('publica', 'general', 'panel-comercial'))
def test_columns_move_together_when_only_the_summary_fits(admin_client, sent_proposal, surface):
    """Keep the original investment payload while moving both cards to the next sheet."""
    included = [{'title': f'Entrega {n}', 'description': 'Guía del equipo de laboratorio y su calibración.'}
                for n in range(3)]
    data = _investment(PAYMENT_ROWS, included)
    data['introText'] = '\n'.join(f'Equipo de la estación {n}.' for n in range(31))
    pages = _investment_download(admin_client, sent_proposal, surface, data)

    summary = next(i for i, page in enumerate(pages) if '50/50' in page.extract_text())
    page = pages[summary + 1]
    width = CONTENT_W * .58
    payments = _card_tops(page, MARGIN_L, width)
    sidebar = _card_tops(page, MARGIN_L + width + 20, CONTENT_W - width - 20)
    assert len(payments) == 2 and len(sidebar) == 1
    assert max(payments) == pytest.approx(sidebar[0], abs=.01)
    assert _text_baseline(page, 'Formas de Pago')[0] > sidebar[0]
    assert all(page.extract_text().count(item['title']) == 1 for item in included)


def test_oversized_included_list_keeps_all_entries_in_order(sent_proposal):
    entries = [{'title': f'Unidad {n:03}', 'description': 'Muestra meteorológica.'} for n in range(100)]
    raw = _render_investment_pages(sent_proposal, _investment(PAYMENT_ROWS, entries))
    pages = PdfReader(BytesIO(raw)).pages
    text = '\n'.join(page.extract_text() for page in pages)

    assert len(pages) > 2
    assert all(_card_tops(page, MARGIN_L, CONTENT_W) for page in pages if 'Unidad ' in page.extract_text())
    assert text.count('Unidad ') == 100
    assert [text.index(row['title']) for row in entries] == sorted(text.index(row['title']) for row in entries)
    assert text.count('Muestra meteorológica.') == 100


def _quote_bars(page):
    return [(float(values[1]), float(values[1] + values[3]))
            for values, op in page.get_contents().operations
            if op == b're' and values[0] == MARGIN_L and values[2] == 3]


@pytest.mark.parametrize('surface', ('panel-comercial', 'publica', 'general'))
def test_renewal_formula_and_example_share_one_quote(admin_client, sent_proposal, surface):
    data = _investment(PAYMENT_ROWS, INCLUDED_ROWS)
    data['hostingPlan'] = {'title': 'Hosting, Mantenimiento y Soporte'}
    pages = _investment_download(admin_client, sent_proposal, surface, data)

    page = next(page for page in pages if 'Costo de renovación =' in page.extract_text())
    formula = _text_baseline(page, 'Costo de renovación =', prefix=True)[0]
    example = _text_baseline(page, 'Por ejemplo,', prefix=True)[0]
    assert formula - example >= 20
    assert any(bottom < example < formula < top for bottom, top in _quote_bars(page))
    assert '$113.000 COP' in page.extract_text()


def test_renewal_continuation_keeps_its_frame_and_all_values(sent_proposal):
    data = _investment(PAYMENT_ROWS, INCLUDED_ROWS)
    markers = [f'Muestra{n:04}' for n in range(900)]
    data['hostingPlan'] = {
        'title': 'Servicio',
        'renewalNote': 'Una nota.\n\nCosto de renovación = tarifa más 3%.\n\nPor ejemplo, ' + ' '.join(markers),
    }
    pages = PdfReader(BytesIO(_render_investment_pages(sent_proposal, data))).pages
    quote_pages = [page for page in pages if 'Muestra0' in page.extract_text()]
    assert len(quote_pages) > 1
    assert all(any(bottom >= MARGIN_B and top > bottom for bottom, top in _quote_bars(page))
               for page in quote_pages)
    words = ' '.join(page.extract_text() for page in pages).split()
    assert [word for word in words if word.startswith('Muestra0')] == markers


def test_renewal_without_example_preserves_its_own_terms(sent_proposal):
    data = _investment(PAYMENT_ROWS, INCLUDED_ROWS)
    data['hostingPlan'] = {
        'title': 'Servicio', 'renewalNote': 'Nota propia.\n\nCosto de renovación = tarifa más 4%.\n\nOtra condición.',
    }
    pages = PdfReader(BytesIO(_render_investment_pages(sent_proposal, data))).pages
    text = ' '.join(page.extract_text() for page in pages)
    assert 'Nota propia.' in text
    assert 'Costo de renovación = tarifa más 4%.' in text
    assert 'Otra condición.' in text and 'Por ejemplo' not in text


def test_one_included_item_taller_than_a_page_keeps_text_and_bullet(sent_proposal):
    detail = 'Calibración ' * 1100 + 'CIERRE'
    data = _investment(PAYMENT_ROWS, [{'title': 'Estación', 'description': detail}])
    pages = PdfReader(BytesIO(_render_investment_pages(sent_proposal, data))).pages
    text = '\n'.join(page.extract_text() for page in pages)
    assert text.count('Calibración') == 1100 and text.count('CIERRE') == 1
    assert text.count('•') == 1
    assert all(_card_tops(page, MARGIN_L, CONTENT_W) for page in pages if 'Calibración' in page.extract_text())


@pytest.mark.parametrize('surface', ('panel-comercial', 'publica'))
def test_renewal_can_start_with_formula_and_keep_example_inside_frame(admin_client, sent_proposal, surface):
    data = _investment(PAYMENT_ROWS, INCLUDED_ROWS)
    data['hostingPlan'] = {
        'title': 'Servicio',
        'renewalNote': 'Costo de renovación = base más 6%.\r\n\r\nPor ejemplo, $106.\r\n\r\nCondición aparte.',
    }
    pages = _investment_download(admin_client, sent_proposal, surface, data)
    page = next(p for p in pages if 'Costo de renovación' in p.extract_text())
    formula = _text_baseline(page, 'Costo de renovación = base más 6%.')[0]
    example = _text_baseline(page, 'Por ejemplo, $106.')[0]
    other = _text_baseline(page, 'Condición aparte.')[0]
    assert formula - example >= 20
    assert any(other < bottom < example < formula < top for bottom, top in _quote_bars(page))


def test_custom_renewal_prose_remains_in_order_without_an_example(sent_proposal):
    data = _investment(PAYMENT_ROWS, INCLUDED_ROWS)
    data['hostingPlan'] = {
        'title': 'Servicio', 'renewalNote': 'Condición particular.\n\nSe revisa cada año.',
    }
    pages = PdfReader(BytesIO(_render_investment_pages(sent_proposal, data))).pages
    text = ' '.join(page.extract_text() for page in pages)
    assert text.index('Condición particular.') < text.index('Se revisa cada año.')
    assert 'Por ejemplo' not in text and 'Costo de renovación' not in text
