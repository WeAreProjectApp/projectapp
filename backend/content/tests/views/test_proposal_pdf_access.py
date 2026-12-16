"""PDF access distinguishes public readers from authenticated panel staff."""
import io
from datetime import timedelta
from decimal import Decimal
from uuid import uuid4

import pytest
from django.urls import reverse
from django.utils import timezone
from freezegun import freeze_time
from pypdf import PdfReader
from rest_framework.test import APIClient

from content.models import ProposalDocument, ProposalSection
from content.throttles import ProposalPdfThrottle

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def pdf_throttle_clock(monkeypatch):
    # DRF stores time.time as a class attribute; freezegun replaces it with a
    # Python function, so preserve static binding while controlling the clock.
    monkeypatch.setattr(ProposalPdfThrottle, 'timer', staticmethod(lambda: timezone.now().timestamp()))


@pytest.fixture
def pdf_proposal(sent_proposal):
    ProposalSection.objects.create(
        proposal=sent_proposal, section_type='greeting', title='Greeting',
        order=0, content_json={'clientName': 'Beta Inc'},
    )
    ProposalSection.objects.create(
        proposal=sent_proposal, section_type='executive_summary', title='Summary',
        order=1, content_json={'paragraphs': ['Observable commercial content']},
    )
    ProposalSection.objects.create(
        proposal=sent_proposal, section_type='technical_document', title='Technical',
        order=2, content_json={'purpose': 'Observable technical content'},
    )
    return sent_proposal


def test_sent_single_proposal_downloads_all_three_pdfs(admin_client, pdf_proposal, record_property):
    """One sent proposal without a generated contract can still deliver every annex."""
    assert pdf_proposal.contract_modality == 'single'
    assert pdf_proposal.status == 'sent'
    assert not pdf_proposal.is_expired
    assert not ProposalDocument.objects.filter(
        proposal=pdf_proposal, document_type=ProposalDocument.DOC_TYPE_CONTRACT,
    ).exists()
    technical = pdf_proposal.sections.get(section_type='technical_document')
    technical.content_json['epics'] = [{
        'epicKey': 'PDF', 'title': 'Descargas', 'requirements': [{
            'flowKey': 'PDF-01', 'title': 'Verificar anexos',
            'description': 'Revisar el archivo emitido para el expediente.',
        }],
    }]
    technical.save(update_fields=['content_json'])
    ProposalSection.objects.create(
        proposal=pdf_proposal, section_type='context_diagnostic', title='Contexto y diagnóstico',
        order=3, content_json={
            'title': 'Contexto y diagnóstico',
            'paragraphs': ['La etapa inicial requiere una <b>revisión del proceso</b>.'],
            'issues': ['Validar cada documento antes de enviarlo.'],
        },
    )

    def formal_url(kind):
        return reverse('formalization-pdf', kwargs={'proposal_id': pdf_proposal.pk, 'kind': kind})

    guest = APIClient()
    public_url = reverse('download-proposal-pdf', kwargs={'proposal_uuid': pdf_proposal.uuid})
    downloads = (
        ('panel_commercial', admin_client.get(formal_url('commercial')), 'Observable commercial content'),
        ('panel_technical', admin_client.get(formal_url('technical')), 'Verificar anexos'),
        ('public_commercial', guest.get(public_url), 'Observable commercial content'),
    )
    for name, response, expected_text in downloads:
        record_property(f'{name}_status', response.status_code)
        record_property(f'{name}_bytes', len(response.content))
        assert response.status_code == 200, name
        assert response['Content-Type'] == 'application/pdf', name
        assert response['X-Accel-Buffering'] == 'no', name
        declared_length = int(response['Content-Length'])
        assert declared_length == len(response.content), name
        record_property(f'{name}_content_length', declared_length)
        assert response['Content-Disposition'].startswith('attachment;'), name
        if name.startswith('panel_'):
            assert response['Cache-Control'] == 'private, no-store', name

        pdf = PdfReader(io.BytesIO(response.content), strict=True)
        assert len(pdf.pages) > 0, name
        record_property(f'{name}_pages', len(pdf.pages))
        text = '\n'.join(page.extract_text() for page in pdf.pages)
        assert expected_text in text, name
    assert guest.get(formal_url('commercial')).status_code == 401


@freeze_time('2026-09-29T12:00:00Z')
@pytest.mark.parametrize(('doc', 'expected_text'), [('', 'Observable commercial content'), ('technical', 'Observable technical content')])
@pytest.mark.parametrize(('proposal_status', 'expiry_days'), [
    ('sent', 1), ('sent', -1), ('expired', 1),
])
def test_staff_downloads_readable_pdf(admin_client, pdf_proposal, doc, expected_text, proposal_status, expiry_days):
    """The panel retrieves each real document regardless of expiry source."""
    pdf_proposal.status = proposal_status
    pdf_proposal.expires_at = timezone.now() + timedelta(days=expiry_days)
    pdf_proposal.save()
    url = reverse('download-admin-proposal-pdf', kwargs={'proposal_id': pdf_proposal.pk})

    response = admin_client.get(url, {'doc': doc})

    assert response.status_code == 200
    assert response['Content-Type'] == 'application/pdf'
    assert response['Cache-Control'] == 'private, no-store'
    assert 'X-Accel-Buffering' not in response
    assert '.pdf"' in response['Content-Disposition']
    pdf_text = '\n'.join(page.extract_text() for page in PdfReader(io.BytesIO(response.content)).pages)
    assert expected_text in pdf_text
    pdf_proposal.refresh_from_db()
    assert pdf_proposal.status == proposal_status


@pytest.mark.parametrize(('doc', 'expected_text'), [('', 'Observable commercial content'), ('technical', 'Observable technical content')])
def test_public_active_pdf_is_readable(api_client, pdf_proposal, doc, expected_text):
    url = reverse('download-proposal-pdf', kwargs={'proposal_uuid': pdf_proposal.uuid})

    response = api_client.get(url, {'doc': doc})

    assert response.status_code == 200
    assert response['Content-Type'] == 'application/pdf'
    assert response['X-Accel-Buffering'] == 'no'
    pdf_text = '\n'.join(page.extract_text() for page in PdfReader(io.BytesIO(response.content)).pages)
    assert expected_text in pdf_text


def test_commercial_downloads_apply_chapter_selection(admin_client, pdf_proposal, record_property, tmp_path):
    """The three commercial entry points omit the same chapters and index links."""
    ProposalSection.objects.bulk_create([
        ProposalSection(
            proposal=pdf_proposal, section_type='process_methodology',
            title='Proceso y Metodología', order=3, is_enabled=True,
            content_json={'intro': 'Validar el mapa ficticio Lince.'},
        ),
        ProposalSection(
            proposal=pdf_proposal, section_type='timeline',
            title='Cronograma del Proyecto', order=4, is_enabled=True,
            content_json={
                'totalDuration': '17 semanas',
                'introText': 'Preparar la fase ficticia Nube.',
            },
        ),
        ProposalSection(
            proposal=pdf_proposal, section_type='investment',
            title='Inversión del proyecto', order=5, is_enabled=True,
            content_json={'introText': 'Presupuesto ficticio Tiza.'},
        ),
    ])
    staff_url = reverse('download-admin-proposal-pdf', kwargs={'proposal_id': pdf_proposal.pk})
    public_url = reverse('download-proposal-pdf', kwargs={'proposal_uuid': pdf_proposal.uuid})
    downloads = {
        'general': admin_client.get(staff_url),
        'publica': APIClient().get(public_url),
        'panel-comercial': admin_client.get(reverse('formalization-pdf', args=[pdf_proposal.pk, 'commercial'])),
    }
    kept_titles = ['Summary', 'Inversión del proyecto']
    omitted_titles = ['Proceso y Metodología', 'Cronograma del Proyecto']
    omitted_content = omitted_titles + [
        'Validar el mapa ficticio Lince.', 'Preparar la fase ficticia Nube.',
    ]
    unexpected_content = {}
    index_titles = {}
    index_targets = {}
    for role, response in downloads.items():
        assert (response.status_code, response['Content-Type']) == (200, 'application/pdf'), role
        (tmp_path / f'capitulos-{role}.pdf').write_bytes(response.content)
        pdf = PdfReader(io.BytesIO(response.content))
        record_property(f'{role}_pages', len(pdf.pages))
        text = ' '.join(page.extract_text() for page in pdf.pages)
        assert 'Observable commercial content' in text and 'Presupuesto ficticio Tiza.' in text
        assert '17 semanas' in text
        unexpected_content[role] = [value for value in omitted_content if value in text]
        index = '\n'.join(page.extract_text() for page in pdf.pages if page.get('/Annots'))
        index_titles[role] = [
            line.strip() for line in index.splitlines() if line.strip() in kept_titles + omitted_titles
        ]
        target_pages = {page.indirect_reference.idnum: page for page in pdf.pages}
        index_targets[role] = [
            target_pages[reference.get_object()['/Dest'][0].idnum].extract_text()
            for page in pdf.pages for reference in page.get('/Annots', [])
            if '/Dest' in reference.get_object()
        ]

    assert unexpected_content == dict.fromkeys(downloads, [])
    assert index_titles == dict.fromkeys(downloads, kept_titles)
    for targets in index_targets.values():
        assert len(targets) == 2
        assert 'Observable commercial content' in targets[0]
        assert 'Presupuesto ficticio Tiza.' in targets[1]


@pytest.mark.parametrize(('labels', 'summary', 'has_hosting', 'uncertain_installment', 'calculated_amounts'), (
    pytest.param(
        ('40 % al abrir el cuaderno', '30% a la entrega de las fases 1, 2 y 5 del ensayo ficticio',
         '30% al cerrar el ensayo'),
        '40/30/30', True, None, ('$9.600.000', '$7.200.000', '$7.200.000'), id='tres-hitos',
    ),
    pytest.param(
        ('50% al aprobar el acta', '50% al entregar'),
        '50/50', False, None, ('$12.000.000', '$12.000.000'), id='dos-hitos',
    ),
    pytest.param(
        ('12,5 % al iniciar', '87.5% al entregar'),
        '12,5/87,5', True, None, ('$3.000.000', '$21.000.000'), id='decimales',
    ),
    pytest.param(
        ('40% al iniciar', 'Saldo al entregar'),
        'Por definir', True, 1, ('$9.600.000',), id='parcial',
    ),
    pytest.param(
        ('40% o 50% según alcance', '50% al entregar'),
        'Por definir', True, 0, ('$12.000.000',), id='ambiguo',
    ),
    pytest.param(
        ('Hasta el 50% al acta inicial, pendiente de confirmar', '50% al terminar el cuaderno didáctico'),
        'Por definir', True, 0, ('$12.000.000',), id='tope',
    ),
    pytest.param(
        ('50 % a convenir', '50 % a la aprobación del hito'),
        'Por definir', True, 0, ('$12.000.000',), id='a-convenir',
    ),
    pytest.param(
        ('Aporte inicial del 50% estimado', '50% al entregar el informe'),
        'Por definir', True, 0, ('$12.000.000',), id='estimado',
    ),
    pytest.param((), 'Por definir', True, None, (), id='ausente'),
    pytest.param(
        ('40% al abrir el cuaderno', '30% a la entrega (porcentaje aún por acordar)', '30% al cerrar el ensayo'),
        'Por definir', True, 1, ('$9.600.000', '$7.200.000'), id='porcentaje-por-acordar-en-hito',
    ),
    pytest.param(
        ('40% al abrir el cuaderno', '30% a la entrega con porcentaje estimado', '30% al cerrar el ensayo'),
        'Por definir', True, 1, ('$9.600.000', '$7.200.000'), id='porcentaje-estimado-en-hito',
    ),
    pytest.param(
        ('40% al abrir el cuaderno', '30% a la entrega. El porcentaje definitivo queda por acordar',
         '30% al cerrar el ensayo'),
        'Por definir', True, 1, ('$9.600.000', '$7.200.000'), id='porcentaje-definitivo-pendiente',
    ),
    pytest.param(
        ('40% al abrir el cuaderno', '30% a la entrega; se acordará el porcentaje', '30% al cerrar el ensayo'),
        'Por definir', True, 1, ('$9.600.000', '$7.200.000'), id='porcentaje-a-acordar-despues-del-hito',
    ),
    pytest.param(
        ('50% al aprobar el acta', '50% en la fecha estimada de entrega del informe'),
        '50/50', False, None, ('$12.000.000', '$12.000.000'), id='fecha-estimada',
    ),
    pytest.param(
        ('40% al firmar el acta ficticia', '30% al entregar (aproximadamente en diciembre)',
         '30% al certificar el recorrido de ensayo'),
        '40/30/30', True, None, ('$9.600.000', '$7.200.000', '$7.200.000'), id='mes-aproximado',
    ),
))
def test_downloads_show_only_configured_payment_percentages(
    admin_client, pdf_proposal, labels, summary, has_hosting, uncertain_installment, calculated_amounts, tmp_path,
):
    """Commercial downloads keep explicit installments and any saved undefined amount."""
    pdf_proposal.total_investment = Decimal('24000000')
    pdf_proposal.currency = 'COP'
    pdf_proposal.hosting_percent = 60 if has_hosting else 0
    pdf_proposal.save(update_fields=['total_investment', 'currency', 'hosting_percent'])
    ProposalSection.objects.create(
        proposal=pdf_proposal, section_type='timeline', title='Cronograma del Proyecto', order=4,
        content_json={'totalDuration': '17 semanas'},
    )
    options = [{'label': label, 'description': 'Acuerdo de laboratorio'} for label in labels]
    saved_description = 'Acta ficticia · $3.456.789 acordados'
    if uncertain_installment is not None:
        options[uncertain_installment]['description'] = saved_description
    investment = ProposalSection.objects.create(
        proposal=pdf_proposal, section_type='investment', title='Inversión y Formas de Pago', order=5,
        content_json={
            'paymentOptions': options,
            'modules': [{'id': 'lab', 'name': 'Inventario de laboratorio'}],
            'hostingPlan': {'title': 'Alojamiento del laboratorio'} if has_hosting else {},
        },
    )
    downloads = {
        'publica': APIClient().get(reverse('download-proposal-pdf', args=[pdf_proposal.uuid])),
        'general': admin_client.get(reverse('download-admin-proposal-pdf', args=[pdf_proposal.pk])),
        'panel-comercial': admin_client.get(reverse('formalization-pdf', args=[pdf_proposal.pk, 'commercial'])),
    }
    for surface, response in downloads.items():
        assert (response.status_code, response['Content-Type']) == (200, 'application/pdf')
        (tmp_path / f'pago-{surface}.pdf').write_bytes(response.content)
    for response in downloads.values():
        text = '\n'.join(page.extract_text() for page in PdfReader(io.BytesIO(response.content)).pages)
        lines = [line.strip() for line in text.splitlines()]
        assert lines[lines.index('Forma de pago') - 1] == summary
        assert all(label in ' '.join(text.split()) for label in labels)
        assert {'Inversión Total · COP', '$24.000.000', 'Duración estimada', '17 semanas'} <= set(lines)
        assert 'Inventario de laboratorio' in text
        assert ('Alojamiento del laboratorio' in lines) is has_hosting
        assert 'Hosting y mantenimiento' not in lines
        assert [line for line in lines if line.startswith('$') and line.endswith(' + IVA')] == [
            f'{amount} + IVA' for amount in calculated_amounts
        ]
        assert (saved_description in lines) is (uncertain_installment is not None)
    investment.refresh_from_db()
    assert investment.content_json['paymentOptions'] == options


@pytest.mark.parametrize('label', (
    'Saldo en % por definir', '-40% al iniciar', '120% al iniciar', 'Hasta el 50% al inicio',
    '40 a 50% al iniciar', '50% máximo', '50% pendiente de confirmar', 'Up to 50% at kickoff',
    'Hasta el **50%** al inicio', 'Hasta el <strong>50%</strong> al inicio',
    '50 % por negociar', 'To be negotiated: 50%',
    '50% estimado', 'Aporte inicial del 50% estimado', '50% at most',
    '50% al inicio (estimado)', '50% en estimación',
    '50% al firmar el acta, porcentaje estimado', '50% al entregar, por acordar',
    '30% a la entrega con una cuota todavía sujeta a ajuste',
    '30% a la entrega con el importe aún sin confirmar',
    '30% a la entrega con el monto aún no confirmado',
    '30% a la entrega cuyo importe se ajustará más adelante',
    '30% a la entrega cuando se acuerde el monto',
    '30% a la entrega con un monto máximo',
    '30% on delivery with the amount still to be agreed',
    '30% al finalizar; se va a confirmar el importe final',
    '30% a la entrega; falta definir la cuota definitiva',
    '30% a la entrega. El importe definitivo de la fase inicial todavía queda por acordar',
    '30% a la entrega; se acordarán los porcentajes',
    '30% al entregar (aproximadamente $2.000.000)',
))
def test_invalid_payment_percentage_leaves_the_saved_installment_description(label):
    """An ambiguous or out-of-range percentage cannot generate a payment amount."""
    from content.services.proposal_pdf_service import _payment_pill_desc

    assert _payment_pill_desc(label, 'Importe acordado', 1000) == 'Importe acordado'


@pytest.mark.parametrize('label', (
    '30% en la fecha estimada de entrega',
    '30% al entregar el informe, fecha aún por confirmar',
    '30% al entregar el informe; se acordará la fecha definitiva',
    '30% al entregar el informe; pendiente de confirmar la fecha',
    '30% a la entrega de las fases 1, 2 y 5 (fecha provisional)',
    '30% al entregar (aprox. el 15 de diciembre)',
    '30% al entregar (aproximadamente en 4–6 semanas)',
    '30% on handover (approximately in December)',
    '30% on the estimated delivery date',
    '30% al aprobar el presupuesto estimado del hito',
))
def test_estimated_payment_event_keeps_a_fixed_installment(label):
    """Qualifying the payment date or milestone leaves an explicit share fixed."""
    from content.services.proposal_pdf_service import _payment_pill_desc

    assert _payment_pill_desc(label, 'Acuerdo de laboratorio', 1000, ' + IVA') == '$300 + IVA'


def test_documents_technical_keeps_its_chapters_and_access(admin_client, pdf_proposal, tmp_path):
    """The technical button keeps its own PDF and the same staff access policy."""
    technical = pdf_proposal.sections.get(section_type='technical_document')
    technical.content_json['stack'] = [
        {'layer': 'Backend', 'technology': 'Framework del laboratorio', 'rationale': 'Detalle de ensayo'},
    ]
    technical.save(update_fields=['content_json'])
    for order, (section_type, title) in enumerate((
        ('process_methodology', 'Proceso y Metodología'), ('timeline', 'Cronograma del Proyecto'),
    ), start=4):
        ProposalSection.objects.create(
            proposal=pdf_proposal, section_type=section_type, title=title, order=order,
            content_json={'title': title},
        )
    url = reverse('formalization-pdf', args=[pdf_proposal.pk, 'technical'])
    response = admin_client.get(url)
    assert (response.status_code, response['Content-Type']) == (200, 'application/pdf')
    (tmp_path / 'panel-detalle-tecnico.pdf').write_bytes(response.content)
    text = '\n'.join(page.extract_text() for page in PdfReader(io.BytesIO(response.content)).pages)
    assert 'Framework del laboratorio' in text
    assert all(label not in text for label in ('Proceso y Metodología', 'Cronograma del Proyecto', 'Forma de pago'))
    assert APIClient().get(url).status_code == 401


@freeze_time('2026-09-29T12:00:00Z')
@pytest.mark.parametrize('doc', ['', 'technical'])
@pytest.mark.parametrize(('proposal_status', 'expiry_days'), [('sent', -1), ('expired', 1)])
def test_public_expired_pdf_returns_expiry_code(api_client, pdf_proposal, doc, proposal_status, expiry_days):
    pdf_proposal.status = proposal_status
    pdf_proposal.expires_at = timezone.now() + timedelta(days=expiry_days)
    pdf_proposal.save()
    url = reverse('download-proposal-pdf', kwargs={'proposal_uuid': pdf_proposal.uuid})

    response = api_client.get(url, {'doc': doc})

    assert response.status_code == 410
    assert response.json()['code'] == 'proposal_expired'
    assert 'X-Accel-Buffering' not in response


@pytest.mark.parametrize('doc', ['', 'technical'])
def test_staff_cannot_bypass_public_expiry(admin_client, expired_proposal, doc):
    url = reverse('download-proposal-pdf', kwargs={'proposal_uuid': expired_proposal.uuid})

    response = admin_client.get(url, {'doc': doc})

    assert response.status_code == 410


def test_guest_cannot_download_panel_pdf(api_client, sent_proposal):
    url = reverse('download-admin-proposal-pdf', kwargs={'proposal_id': sent_proposal.pk})

    response = api_client.get(url)

    assert response.status_code == 401


def test_non_staff_cannot_download_panel_pdf(admin_client, admin_user, sent_proposal):
    admin_user.is_staff = False
    admin_user.save(update_fields=['is_staff'])
    url = reverse('download-admin-proposal-pdf', kwargs={'proposal_id': sent_proposal.pk})

    response = admin_client.get(url)

    assert response.status_code == 403


def test_staff_missing_proposal_returns_404(admin_client):
    url = reverse('download-admin-proposal-pdf', kwargs={'proposal_id': 999999})

    response = admin_client.get(url)

    assert response.status_code == 404


def test_public_missing_proposal_returns_404(api_client):
    url = reverse('download-proposal-pdf', kwargs={'proposal_uuid': uuid4()})

    response = api_client.get(url)

    assert response.status_code == 404


def test_staff_missing_technical_document_returns_404(admin_client, sent_proposal):
    url = reverse('download-admin-proposal-pdf', kwargs={'proposal_id': sent_proposal.pk})

    response = admin_client.get(url, {'doc': 'technical'})

    assert response.status_code == 404
    assert response['Cache-Control'] == 'private, no-store'


def test_panel_session_downloads_pdf(api_client, admin_user, pdf_proposal):
    api_client.force_login(admin_user)
    url = reverse('download-admin-proposal-pdf', kwargs={'proposal_id': pdf_proposal.pk})

    response = api_client.get(url)

    assert response.status_code == 200
    assert response['Content-Type'] == 'application/pdf'
