"""A diagnostic that changes hands lets go of who signed its agreement for the previous client."""

import pytest
from django.core.files.base import ContentFile
from django.urls import reverse

from content.models import DiagnosticAttachment, EmailLog

pytestmark = pytest.mark.django_db

SIGNER = {
    'client_full_name': 'Ana Cliente', 'client_cedula': '52.111.222',
    'client_legal_representative': 'Rosa Vega', 'client_email': 'ana@example.com',
}
COMPANY = {'contractor_nit': '900123456-7', 'contract_city': 'Medellín'}


@pytest.fixture
def beto(make_client_profile):
    return make_client_profile(company='', first_name='Beto', last_name='Gil', email='beto@example.com')


@pytest.fixture
def ana_diagnostic(diagnostic):
    """A diagnostic whose agreement was filled in and stored for its first client."""
    diagnostic.confidentiality_params = {**SIGNER, **COMPANY}
    diagnostic.save(update_fields=['confidentiality_params'])
    return diagnostic


@pytest.fixture
def agreement(ana_diagnostic):
    return DiagnosticAttachment.objects.create(
        diagnostic=ana_diagnostic, document_type=DiagnosticAttachment.DOC_TYPE_CONFIDENTIALITY,
        title='Acuerdo de Confidencialidad', file=ContentFile(b'%PDF 52.111.222', name='acuerdo.pdf'),
        is_generated=True,
    )


def _hand_over(admin_client, diagnostic, client):
    response = admin_client.patch(
        reverse('update-diagnostic', args=[diagnostic.pk]), {'client_id': client.pk}, format='json',
    )
    diagnostic.refresh_from_db()
    assert (response.status_code, diagnostic.client_id) == (200, client.pk)


def test_the_next_client_signs_with_their_own_data(admin_client, ana_diagnostic, beto):
    """Fails if the agreement of the new client can be printed with the ID of the previous one."""
    _hand_over(admin_client, ana_diagnostic, beto)

    assert ana_diagnostic.confidentiality_params == COMPANY
    entry = ana_diagnostic.change_logs.get(field_name='confidentiality_agreement')
    assert entry.old_value == (
        'Nombre: Ana Cliente · Documento: 52.111.222 · Representante: Rosa Vega · Correo: ana@example.com'
    )


def test_the_stored_agreement_is_drawn_again(
    admin_client, ana_diagnostic, agreement, beto, monkeypatch, django_capture_on_commit_callbacks,
):
    """Fails if the file that gets attached to an email still is the one of the previous client."""
    monkeypatch.setattr(
        'content.services.confidentiality_pdf_service.generate_confidentiality_pdf',
        lambda diagnostic, draft=False: f'%PDF {sorted(diagnostic.confidentiality_params)}'.encode(),
    )

    with django_capture_on_commit_callbacks(execute=True):
        _hand_over(admin_client, ana_diagnostic, beto)

    agreement.refresh_from_db()
    assert agreement.file.read() == b"%PDF ['contract_city', 'contractor_nit']"


def test_an_agreement_that_cannot_be_drawn_again_does_not_stay(
    admin_client, ana_diagnostic, agreement, beto, monkeypatch, django_capture_on_commit_callbacks,
):
    """Fails if the file of the previous client can still be attached when the new one could not be drawn."""
    monkeypatch.setattr(
        'content.services.confidentiality_pdf_service.generate_confidentiality_pdf',
        lambda _diagnostic, draft=False: None,
    )

    with django_capture_on_commit_callbacks(execute=True):
        _hand_over(admin_client, ana_diagnostic, beto)

    assert list(ana_diagnostic.attachments.all()) == []
    assert not agreement.file.storage.exists(agreement.file.name)
    assert ana_diagnostic.change_logs.filter(description__contains='no se pudo generar de nuevo').count() == 1


@pytest.mark.parametrize('carried', ['by-number', 'by-name'])
def test_an_agreement_that_was_sent_keeps_who_signs(admin_client, ana_diagnostic, agreement, beto, carried):
    """Fails if a change of client rewrites an agreement the previous one already received."""
    names = {
        'by-number': {'attached_doc_ids': [agreement.pk], 'extra_filenames': []},
        'by-name': {'attachment_names': ['Acuerdo_Confidencialidad_Ana_Cliente_2026-12-24.pdf']},
    }[carried]
    EmailLog.objects.create(
        template_key='diagnostic_custom_email', recipient='ana@example.com',
        metadata={'diagnostic_uuid': str(ana_diagnostic.uuid), **names},
    )

    _hand_over(admin_client, ana_diagnostic, beto)

    assert ana_diagnostic.confidentiality_params == {**SIGNER, **COMPANY}


def test_a_blank_copy_that_was_sent_does_not_keep_who_signs(admin_client, ana_diagnostic, agreement, beto):
    """Fails if the copy the documents tab sends, which goes out blank, counts as the agreement."""
    EmailLog.objects.create(
        template_key='diagnostic_documents_sent', recipient='ana@example.com',
        metadata={
            'diagnostic_uuid': str(ana_diagnostic.uuid), 'attached_doc_ids': [],
            'extra_filenames': ['Acuerdo_Confidencialidad_Ana_Cliente_2026-12-24.pdf'],
        },
    )

    _hand_over(admin_client, ana_diagnostic, beto)

    assert ana_diagnostic.confidentiality_params == COMPANY


def test_a_signed_copy_keeps_who_signed(admin_client, ana_diagnostic, agreement, beto):
    """Fails if an agreement that came back signed loses its data."""
    DiagnosticAttachment.objects.filter(pk=agreement.pk).update(is_generated=False)

    _hand_over(admin_client, ana_diagnostic, beto)

    assert ana_diagnostic.confidentiality_params == {**SIGNER, **COMPANY}


def test_saving_the_same_client_leaves_the_agreement_alone(admin_client, ana_diagnostic, diag_client_profile):
    _hand_over(admin_client, ana_diagnostic, diag_client_profile)

    assert ana_diagnostic.confidentiality_params == {**SIGNER, **COMPANY}
