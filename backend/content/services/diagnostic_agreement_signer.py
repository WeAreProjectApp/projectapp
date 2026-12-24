"""Who signs the confidentiality agreement of a diagnostic, and what a new client does to it."""

from django.db import transaction

from content.models import DiagnosticAttachment, DiagnosticChangeLog, EmailLog, WebAppDiagnostic
from content.services import diagnostic_service

# What the agreement keeps of the client who signs it.
SIGNER_LABELS = {
    'client_full_name': 'Nombre',
    'client_cedula': 'Documento',
    'client_legal_representative': 'Representante',
    'client_email': 'Correo',
}
AGREEMENT_PREFIX = 'Acuerdo_Confidencialidad'


def _signed_or_sent(diagnostic):
    """Whether somebody already has the agreement with its data.

    Every email of a diagnostic logs what it carried. The copy the documents tab
    sends goes out blank and is logged apart, in ``extra_filenames``.
    """
    if diagnostic.status in (WebAppDiagnostic.Status.ACCEPTED, WebAppDiagnostic.Status.FINISHED):
        return True
    agreements = dict(
        diagnostic.attachments.filter(document_type=DiagnosticAttachment.DOC_TYPE_CONFIDENTIALITY)
        .values_list('pk', 'is_generated')
    )
    # One the team uploaded is a copy that came back signed.
    if not all(agreements.values()):
        return True
    deliveries = EmailLog.objects.filter(metadata__diagnostic_uuid=str(diagnostic.uuid)).exclude(
        status__in=(EmailLog.Status.FAILED, EmailLog.Status.SKIPPED),
    ).values_list('metadata', flat=True)
    return any(
        agreements.keys() & set(sent.get('attached_doc_ids') or [])
        or any(name.startswith(AGREEMENT_PREFIX) for name in sent.get('attachment_names') or [])
        for sent in deliveries
    )


def _redraw(diagnostic):
    """The stored file is the one that gets attached, so it says what the data says, or it is not there."""
    from content.views.diagnostic import _generate_and_save_confidentiality_pdf

    stored = diagnostic.attachments.filter(
        document_type=DiagnosticAttachment.DOC_TYPE_CONFIDENTIALITY, is_generated=True,
    )
    if not stored.exists() or _generate_and_save_confidentiality_pdf(diagnostic):
        return
    # Without a new one, the file of the previous client would stay in its place.
    # The row goes first: a file that could not be deleted is then out of reach.
    for agreement in stored:
        agreement.delete()
        agreement.file.delete(save=False)
    diagnostic_service.log_change(
        diagnostic,
        change_type=DiagnosticChangeLog.ChangeType.UPDATED,
        field_name='confidentiality_agreement',
        description='Acuerdo de confidencialidad: no se pudo generar de nuevo y se quitó el del cliente anterior. '
                    'Genéralo desde Documentos.',
        actor_type=DiagnosticChangeLog.ActorType.SYSTEM,
    )


def release_agreement_signer(diagnostic):
    """Drop who signs for the previous client from a diagnostic that changed hands.

    The change log, which only the team reads, keeps the data. An agreement that
    was signed or sent is left alone.
    """
    params = diagnostic.confidentiality_params or {}
    left = [f'{label}: {params[key]}' for key, label in SIGNER_LABELS.items() if str(params.get(key) or '').strip()]
    if not left or _signed_or_sent(diagnostic):
        return
    diagnostic.confidentiality_params = {key: value for key, value in params.items() if key not in SIGNER_LABELS}
    diagnostic.save(update_fields=['confidentiality_params', 'updated_at'])
    diagnostic_service.log_change(
        diagnostic,
        change_type=DiagnosticChangeLog.ChangeType.UPDATED,
        field_name='confidentiality_agreement',
        old_value=' · '.join(left),
        description='Acuerdo de confidencialidad: salieron los datos de quien firmaba, '
                    'porque el diagnóstico cambió de cliente.',
        actor_type=DiagnosticChangeLog.ActorType.SELLER,
    )
    # Drawing it replaces the file, so it waits until the change is final.
    transaction.on_commit(lambda: _redraw(diagnostic), robust=True)
