"""Emailing the attachments of a diagnostic: all the chosen ones, or no email."""
import pytest
from django.core.files.base import ContentFile

from content.models import DiagnosticAttachment
from content.services.diagnostic_documents_service import send_attachments_to_client

pytestmark = pytest.mark.django_db


def _attachment(diagnostic, title):
    return DiagnosticAttachment.objects.create(
        diagnostic=diagnostic, title=title, document_type='other',
        file=ContentFile(b'%PDF-1.4 annex', name='anexo.pdf'),
    )


def test_every_chosen_attachment_goes_in_the_email(diagnostic, mailoutbox):
    """Fails if the email leaves with fewer files than the ones chosen."""
    chosen = [_attachment(diagnostic, 'Anexo legal').pk, _attachment(diagnostic, 'Cronograma').pk]

    ok, error = send_attachments_to_client(diagnostic, chosen)

    assert (ok, error) == (True, None)
    assert len(mailoutbox[0].attachments) == 2


def test_an_attachment_that_no_longer_exists_stops_the_email(diagnostic, mailoutbox):
    """Fails if the client gets part of the attachments and the answer says they were sent."""
    kept = _attachment(diagnostic, 'Anexo legal')
    removed = _attachment(diagnostic, 'Cronograma')
    chosen = [kept.pk, removed.pk]
    removed.delete()

    ok, error = send_attachments_to_client(diagnostic, chosen)

    assert ok is False
    assert 'El correo no se envió' in error
    assert mailoutbox == []


def test_an_attachment_whose_file_is_missing_is_named(diagnostic, mailoutbox):
    """Fails if a lost file breaks the request, or is left out without saying which one."""
    kept = _attachment(diagnostic, 'Anexo legal')
    lost = _attachment(diagnostic, 'Cronograma')
    lost.file.storage.delete(lost.file.name)

    ok, error = send_attachments_to_client(diagnostic, [kept.pk, lost.pk])

    assert ok is False
    assert 'No se pudo adjuntar «Cronograma»' in error
    assert mailoutbox == []
