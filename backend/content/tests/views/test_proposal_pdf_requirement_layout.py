"""Check printed requirements, measured badges and actual index targets."""

from io import BytesIO

import pytest
from django.urls import reverse
from pypdf import PdfReader
from rest_framework.test import APIClient

from content.models import ProposalSection

pytestmark = pytest.mark.django_db

CHAPTERS = ('Stack tecnológico', 'Modelo de datos', 'Módulos del producto')
LONG_TITLE = ('Inventario de las estaciones de observación de la región andina '
              'con sus registros de temperatura y de precipitación acumulada')


def _download(admin_client, proposal, source, kind):
    params = {'doc': kind}
    if source == 'public':
        response = APIClient().get(reverse('download-proposal-pdf', args=[proposal.uuid]), params)
    elif source == 'general':
        response = admin_client.get(reverse('download-admin-proposal-pdf', args=[proposal.pk]), params)
    else:
        response = admin_client.get(reverse('formalization-pdf', args=[proposal.pk, kind]))
    assert response.status_code == 200 and response['Content-Type'] == 'application/pdf'
    return PdfReader(BytesIO(response.content))


def _positions(pdf):
    positions = []

    def record(text, transform, matrix, _font, size):
        if text.strip():
            positions.append((text.strip(), size, page.page_number, matrix[4] + transform[4],
                              matrix[5] + transform[5]))

    for page in pdf.pages:
        page.extract_text(visitor_text=record)
    return positions


def _assert_neighbors(positions, title, size, badge):
    _, _, page, x, y = next(row for row in positions if row[:2] == (title, size))
    _, _, badge_page, bx, by = next(row for row in positions if row[0] == badge)
    assert badge_page == page
    assert x < bx and abs(y - by) <= 6


def _assert_index(pdf, chapters):
    index = next(page for page in pdf.pages if 'ÍNDICE' in page.extract_text())
    links = [ref.get_object()['/Dest'][0] for ref in index['/Annots'] if '/Dest' in ref.get_object()]
    assert len(links) == len(chapters)
    assert all(title in index.extract_text() for title in chapters)
    targets = [pdf.pages[pdf.get_page_number(ref.get_object())].extract_text() for ref in links]
    assert all(title in text for title, text in zip(chapters, targets, strict=True))


def _technical_data(complete):
    reqs = [{'title': 'Lectura', 'description': 'Valor de prueba', 'priority': 'critical'}]
    reqs.extend({'title': f'Medición {n}', 'description': 'Nivel del sensor'} for n in range(6))
    epics = [{'title': 'Sensores', 'requirements': reqs},
             {'title': LONG_TITLE, 'requirements': [{'title': 'Humedad', 'priority': 'high'}]}]
    epics.extend({'title': f'Estación {i}', 'requirements': [{'title': f'Alerta {i}'}]} for i in range(4))
    return {
        'epics': epics,
        'stack': [{'layer': 'Red', 'technology': 'Telemetría'}] if complete else [],
        'dataModel': {'summary': 'Historial de lecturas'} if complete else {},
    }


@pytest.mark.parametrize('source', ('documents', 'public', 'general'))
@pytest.mark.parametrize('complete', (True, False), ids=('complete', 'modules-only'))
def test_technical_chapters_follow_the_data_and_link_to_the_body(admin_client, sent_proposal, source, complete):
    """The same projection should keep real chapters and omit empty ones on all surfaces."""
    sent_proposal.language = 'es'
    sent_proposal.save(update_fields=['language'])
    section = ProposalSection.objects.create(
        proposal=sent_proposal, section_type='technical_document', order=1,
        title='Detalle técnico', content_json=_technical_data(complete),
    )
    pdf = _download(admin_client, sent_proposal, source, 'technical')

    _assert_index(pdf, CHAPTERS if complete else CHAPTERS[2:])
    text = ' '.join(' '.join(page.extract_text() for page in pdf.pages).split())
    assert ('Telemetría' in text and 'Historial de lecturas' in text) is complete
    assert all(text.count(title) == (2 if complete else 0) for title in CHAPTERS[:2])
    assert LONG_TITLE in text and text.count('1 requerimiento') == 5
    positions = _positions(pdf)
    _assert_neighbors(positions, 'Sensores', 12, '7 requerimientos')
    _assert_neighbors(positions, 'Lectura', 9, 'Crítico')
    section.refresh_from_db()
    assert section.content_json == _technical_data(complete)


@pytest.mark.parametrize('source', ('documents', 'public', 'general'))
def test_commercial_group_keeps_count_and_requirements_together(admin_client, sent_proposal, source):
    """Inspect the printed heading and its table on the indexed commercial page."""
    title = 'Requerimientos funcionales del proyecto'
    items = [{'name': f'Medición {i}', 'description': f'Detalle {i}'} for i in range(5)]
    ProposalSection.objects.create(
        proposal=sent_proposal, section_type='functional_requirements', order=1, title=title,
        content_json={'groups': [{'title': 'Sensores', 'items': items}]},
    )
    pdf = _download(admin_client, sent_proposal, source, 'commercial')

    _assert_index(pdf, (title,))
    positions = _positions(pdf)
    _assert_neighbors(positions, 'Sensores', 20, '5 elementos')
    heading = next(row for row in positions if row[:2] == ('Sensores', 20))
    table = next(row for row in positions if row[0] == 'Requerimiento')
    assert heading[2] == table[2] and 30 < heading[4] - table[4] < 65
    assert all(any(row[0] == item['name'] for row in positions) for item in items)


def test_summary_table_keeps_its_first_group_after_two_column_investment(admin_client, sent_proposal):
    """Reproduce the page after a 50/50 summary, hosting terms and a renewal example."""
    sent_proposal.language = 'es'
    ProposalSection.objects.create(proposal=sent_proposal, order=0, section_type='greeting',
                                   title='Bienvenida', content_json={'clientName': 'Museo ficticio'})
    sent_proposal.currency = 'COP'
    sent_proposal.total_investment = 12345600
    sent_proposal.save(update_fields=['language', 'currency', 'total_investment'])
    data = {
        'introText': '\n'.join(f'Exposición {n:02}' for n in range(35)),
        'whatsIncluded': [{'title': f'ITEM{n}', 'description':
                           f'Registro del atlas, revisión de sala y orientación de visitantes. CIERRE{n}'}
                          for n in range(3)],
        'paymentOptions': [{'label': '50% al comenzar el recorrido'}, {'label': '50% tras la entrega de las fichas'}],
        'hostingPlan': {'title': 'Hosting, Mantenimiento y Soporte', 'hostingPercent': 8,
                        'description': 'Respaldo semanal del museo simulado.',
                        'specs': [{'label': 'Retención', 'value': '30 días ficticios conservados'}]},
    }
    ProposalSection.objects.create(proposal=sent_proposal, order=1, section_type='investment',
                                   title='Inversión y Formas de Pago', content_json=data)
    ProposalSection.objects.create(proposal=sent_proposal, order=2, section_type='functional_requirements',
                                   title='Requerimientos ficticios', content_json={
                                       'groups': [{'title': 'Archivo', 'items': [{'name': 'Alta'}]}]})
    pdf = _download(admin_client, sent_proposal, 'documents', 'commercial')
    _assert_index(pdf, ('Inversión y Formas de Pago', 'Requerimientos ficticios'))
    bodies = [page.extract_text() for page in pdf.pages]
    assert any('50/50' in text for text in bodies)
    assert any('Por ejemplo,' in text and 'CIERRE2' in text for text in bodies)
    assert 'Requerimientos ficticios' in bodies[4] and 'Ítems' not in bodies[4]
    assert 'Ítems' in bodies[5] and 'Archivo' in bodies[5]
    assert sum(text.count('Ítems') for text in bodies) == 1


@pytest.mark.parametrize('kind', ('commercial', 'technical'))
@pytest.mark.parametrize('lines', (12, 61, 95))
def test_download_keeps_the_first_row_with_the_count_and_repeats_the_table_header(
    admin_client, sent_proposal, kind, lines,
):
    """The first row may fill a sheet or span pages after a preceding group."""
    sent_proposal.language = 'es'
    sent_proposal.save(update_fields=['language'])
    description = '\n'.join(f'Ficha{i:03}' for i in range(lines))
    first = {'name': 'Tarjetas', 'title': 'Tarjetas', 'priority': 'critical', 'description': description}
    technical = kind == 'technical'
    key = 'requirements' if technical else 'items'
    title = 'Módulos del producto' if technical else 'Requerimientos funcionales'
    groups = [
        {'title': 'Galería', key: [{'title': 'Plano', 'name': 'Plano', 'description': 'Orientación'}
                                   for _ in range(11)]},
        {'title': 'Cuaderno', key: [first]},
    ]
    ProposalSection.objects.create(
        proposal=sent_proposal, section_type='technical_document' if technical else 'functional_requirements',
        order=1, title=title, content_json={'epics' if technical else 'groups': groups},
    )
    pdf = _download(admin_client, sent_proposal, 'documents', kind)
    _assert_index(pdf, (title,))
    bodies = [p.extract_text() for p in pdf.pages]
    count = '1 requerimiento' if technical else '1 elemento'
    start = next(i for i, text in enumerate(bodies) if count in text.splitlines())
    assert all(term in bodies[start] for term in ('Cuaderno', 'Requerimiento', 'Tarjetas', 'Crítico', 'Ficha000'))
    assert all('Requerimiento' in text for text in bodies if 'Ficha' in text)
    assert '\n'.join(bodies).count('Ficha') == lines
    assert sum(text.count('Crítico') for text in bodies) == 1
    assert any(f'Ficha{lines - 1:03}' in text for text in bodies)
