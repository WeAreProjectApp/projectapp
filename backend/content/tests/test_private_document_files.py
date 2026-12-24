"""Internal files are saved in private storage and delivered only through their views."""

from datetime import date
from pathlib import Path

import pytest
from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage, storages
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from rest_framework.test import APIClient

from content.models import (
    CompanySettings,
    CreditCardStatement,
    DiagnosticAttachment,
    Document,
    ProposalDocument,
)
from content.serializers.proposal import serialize_proposal_document

pytestmark = pytest.mark.django_db


@pytest.fixture
def super_client():
    """Sign in as the only role that can read the accounting module."""
    user = get_user_model().objects.create_superuser(
        username='files-superuser', email='files-superuser@example.com', password='x',
    )
    client = APIClient()
    client.force_authenticate(user)
    return client


@pytest.fixture
def statement():
    """A card statement with its bank PDF attached."""
    row = CreditCardStatement.objects.create(
        card_name='Tarjeta', period_date=date(2026, 9, 1), purchases_total='100.00',
    )
    row.pdf_file.save('extracto.pdf', ContentFile(b'%PDF statement'), save=True)
    return row


def attach(diagnostic, name, content):
    return DiagnosticAttachment.objects.create(
        diagnostic=diagnostic, title='Anexo', document_type='other',
        file=SimpleUploadedFile(name, content),
    )


@pytest.mark.parametrize('model,field_name', [
    (ProposalDocument, 'file'),
    (CreditCardStatement, 'pdf_file'),
    (CompanySettings, 'contractor_signature'),
    (DiagnosticAttachment, 'file'),
    (Document, 'generated_file'),
], ids=['proposal', 'statement', 'signature', 'diagnostic', 'generated'])
def test_new_file_is_saved_in_private_storage(model, field_name):
    """Fails if a new file of these fields is not saved in private storage."""
    row = model()

    getattr(row, field_name).save('archivo.png', ContentFile(b'new bytes'), save=False)

    stored = getattr(row, field_name)
    private_root = Path(storages['private'].location).resolve()
    assert Path(stored.path).resolve().is_relative_to(private_root)
    assert not default_storage.exists(stored.name)
    assert stored.url is None
    with stored.open('rb') as stream:
        assert stream.read() == b'new bytes'


def test_historical_file_is_read_and_deleted_where_it_was_saved(negotiating_proposal):
    """Fails if a file saved before the change stops opening or survives its deletion."""
    name = default_storage.save('proposal_documents/anterior.pdf', ContentFile(b'old bytes'))
    document = ProposalDocument.objects.create(
        proposal=negotiating_proposal, title='Anterior', document_type='other', file=name,
    )

    document.refresh_from_db()
    with document.file.open('rb') as stream:
        assert stream.read() == b'old bytes'
    document.file.delete(save=False)

    assert not default_storage.exists(name)


def test_renamed_reference_follows_the_storage_of_its_new_name(negotiating_proposal):
    """Fails if pointing a row to another stored name keeps reading the previous storage."""
    public_name = default_storage.save('proposal_documents/anterior.pdf', ContentFile(b'old bytes'))
    document = ProposalDocument(proposal=negotiating_proposal, title='Documento')
    document.file.save('nuevo.pdf', ContentFile(b'new bytes'), save=False)

    document.file.name = public_name

    with document.file.open('rb') as stream:
        assert stream.read() == b'old bytes'


def test_proposal_document_link_delivers_the_file_to_the_team(admin_client, negotiating_proposal):
    """Fails if the panel receives a link that is not the protected download."""
    document = ProposalDocument.objects.create(
        proposal=negotiating_proposal, title='Anexo', document_type='other',
        file=SimpleUploadedFile('anexo.pdf', b'%PDF annex'),
    )

    link = serialize_proposal_document(document)['file']

    assert link.startswith(reverse('proposal-attachment-download', args=[negotiating_proposal.pk, document.pk]))
    assert link.endswith('.pdf')
    assert b''.join(admin_client.get(link).streaming_content) == b'%PDF annex'
    assert APIClient().get(link).status_code == 401


def test_diagnostic_attachment_link_opens_in_the_panel_viewer(admin_client, diagnostic):
    """Fails if the attachment preview receives a download or a page that refuses the viewer."""
    attach(diagnostic, 'anexo.pdf', b'%PDF annex')
    link = admin_client.get(reverse('list-diagnostic-attachments', args=[diagnostic.pk])).data[0]['file']

    response = admin_client.get(link)

    assert link.endswith('.pdf')
    assert b''.join(response.streaming_content) == b'%PDF annex'
    assert response['Content-Type'] == 'application/pdf'
    assert response['Content-Disposition'].startswith('inline;')
    assert response['X-Frame-Options'] == 'SAMEORIGIN'
    assert response['Cache-Control'] == 'private, no-store'


def test_diagnostic_attachment_of_another_type_is_downloaded(admin_client, diagnostic):
    """Fails if a file the browser cannot show safely is opened instead of downloaded."""
    attachment = attach(diagnostic, 'notas.docx', b'plain notes')

    response = admin_client.get(
        reverse('diagnostic-attachment-file', args=[diagnostic.pk, attachment.pk, 'notas.docx']),
    )

    assert response.status_code == 200
    assert response['Content-Disposition'].startswith('attachment;')
    assert response['X-Content-Type-Options'] == 'nosniff'


def test_diagnostic_attachment_rejects_anonymous_and_unrelated_requests(admin_client, diagnostic):
    """Fails if an attachment is delivered without a session or through another diagnostic."""
    attachment = attach(diagnostic, 'anexo.pdf', b'%PDF annex')
    own = reverse('diagnostic-attachment-file', args=[diagnostic.pk, attachment.pk, 'anexo.pdf'])
    unrelated = reverse('diagnostic-attachment-file', args=[diagnostic.pk + 1, attachment.pk, 'anexo.pdf'])

    assert APIClient().get(own).status_code == 401
    assert admin_client.get(unrelated).status_code == 404


def test_diagnostic_attachment_is_only_for_the_team(diagnostic):
    """Fails if a signed-in client can open an internal diagnostic attachment."""
    attachment = attach(diagnostic, 'anexo.pdf', b'%PDF annex')
    client_user = get_user_model().objects.create_user(
        username='files-client', email='files-client@example.com', password='x',
    )
    outsider = APIClient()
    outsider.force_authenticate(client_user)

    response = outsider.get(
        reverse('diagnostic-attachment-file', args=[diagnostic.pk, attachment.pk, 'anexo.pdf']),
    )

    assert response.status_code == 403


def test_statement_link_delivers_the_bank_pdf_to_accounting(super_client, statement):
    """Fails if accounting receives a link that does not open the bank PDF."""
    link = super_client.get(reverse('retrieve-statement', args=[statement.pk])).data['pdf_file_url']

    response = super_client.get(link)

    assert link == reverse('statement-pdf', args=[statement.pk])
    assert b''.join(response.streaming_content) == b'%PDF statement'
    assert response['Content-Type'] == 'application/pdf'


def test_statement_pdf_is_only_for_accounting(admin_client, statement):
    """Fails if the statement PDF opens without accounting access."""
    url = reverse('statement-pdf', args=[statement.pk])

    assert admin_client.get(url).status_code == 403
    assert APIClient().get(url).status_code == 401


def test_statement_without_pdf_has_no_link(super_client, statement):
    """Fails if a statement without its PDF offers a link or breaks when it is opened."""
    statement.pdf_file.delete(save=True)

    detail = super_client.get(reverse('retrieve-statement', args=[statement.pk]))
    response = super_client.get(reverse('statement-pdf', args=[statement.pk]))

    assert detail.data['pdf_file_url'] is None
    assert response.status_code == 404
