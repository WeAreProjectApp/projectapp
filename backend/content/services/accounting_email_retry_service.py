"""Retry one failed send, from its own row in Historial.

Only the notices tied to a single record can be retried. The other three are
digests assembled from whatever was due that morning: re-running one would
build today's summary and send it under the guise of the message that
failed, which is worse than not retrying at all.

The retry goes to the address on the row and to no one else. The rest of the
recipients already received their copy — the failure was per-address, and so
is the fix.
"""

import logging
from datetime import date
from decimal import Decimal, InvalidOperation

logger = logging.getLogger(__name__)


class RetryError(Exception):
    """Raised with a user-facing Spanish message when a retry cannot run."""


def _retry_accounting_change(log):
    from content.models import AccountingChangeLog
    from content.services.accounting_email_service import (
        send_accounting_change_email,
    )

    change_log_id = (log.metadata or {}).get('change_log_id')
    if not change_log_id:
        raise RetryError(
            'Este envío no guardó a qué cambio correspondía, así que no se '
            'puede reconstruir.',
        )
    if not AccountingChangeLog.objects.filter(id=change_log_id).exists():
        raise RetryError('El cambio que originó este aviso ya no existe.')
    return send_accounting_change_email(
        change_log_id, recipients=[log.recipient], retry_of=log,
    )


def _retry_collection_account(log):
    from content.models import Document
    from content.services.collection_account_email_service import (
        send_collection_account_email,
    )

    document_id = (log.metadata or {}).get('document_id')
    document = Document.objects.filter(id=document_id).first()
    if document is None:
        raise RetryError('La cuenta de cobro de este envío ya no existe.')
    return send_collection_account_email(
        document, resend=True, retry_of=log, recipient=log.recipient,
    )


def _retry_payment_status(log):
    from accounts.models import Payment
    from accounts.services.payment_notifications import (
        send_payment_status_team_email,
    )

    metadata = log.metadata or {}
    payment_id = metadata.get('payment_id')
    if not Payment.objects.filter(id=payment_id).exists():
        raise RetryError('El pago que originó este aviso ya no existe.')
    return send_payment_status_team_email(
        payment_id,
        metadata.get('to_status', ''),
        metadata.get('source', ''),
        recipients=[log.recipient],
        retry_of=log,
    )


def payment_confirmation_values(log, *, payment_exists=None):
    """Validate the retained facts and the payment they confirm.

    Re-reading the income would state today's balance, not the one the
    client was told about. The payment must still exist, though: confirming
    a settlement that was undone would tell the client something false.
    """
    from content.models import IncomeRecord
    from content.services.income_payment_confirmation_service import (
        values_from_metadata,
    )

    values = values_from_metadata(log.metadata)
    if not values.get('liquid_id'):
        raise RetryError(
            'Este envío no guardó qué pago confirmaba, así que no se puede '
            'reconstruir.',
        )
    try:
        date.fromisoformat(values['payment_date'])
        amount = Decimal(values['amount'])
        pending = Decimal(values['pending_after'])
        valid = (
            amount.is_finite() and amount > 0
            and pending.is_finite() and pending >= 0
            and bool(values['concept'])
            and int(values['income_id']) > 0 and int(values['liquid_id']) > 0
        )
    except (TypeError, ValueError, InvalidOperation):
        valid = False
    if not valid:
        raise RetryError('Este envío no conservó todos los datos del pago para reconstruir la confirmación.')
    if payment_exists is None:
        payment_exists = IncomeRecord.objects.filter(
            id=values['liquid_id'],
            kind=IncomeRecord.Kind.LIQUID,
            expected_income_id=values.get('income_id'),
        ).exists()
    if not payment_exists:
        raise RetryError('El pago que confirmaba este correo ya no existe.')
    return values


def _retry_payment_confirmation(log):
    from content.services.income_payment_confirmation_service import (
        send_payment_confirmation_email,
    )

    values = payment_confirmation_values(log)
    return send_payment_confirmation_email(
        values, recipient=log.recipient, client=log.client_id, retry_of=log,
    )


def _retry_income_completion(log):
    from content.models import IncomeCompletionNotice
    from content.services.income_completion_notice_service import (
        needs_collection_account, send_completion_notice,
    )
    notice = IncomeCompletionNotice.objects.filter(
        pk=(log.metadata or {}).get('completion_notice_id'),
    ).select_related('income').first()
    if notice is None or not needs_collection_account(notice.income):
        raise RetryError('Este ingreso ya no necesita el aviso de cuenta pendiente.')
    return send_completion_notice(notice.pk, recipients=[log.recipient], retry_of=log)


# One entry per notice that names a single record. `is_retryable` on the
# serializer reads the same set, so the row and the endpoint cannot disagree
# about what the button is allowed to do.
RETRY_HANDLERS = {
    'income_completed_account_pending': _retry_income_completion,
    'accounting_change': _retry_accounting_change,
    'collection_account_sent': _retry_collection_account,
    'income_payment_received_client': _retry_payment_confirmation,
    'payment_status_team': _retry_payment_status,
}

# The three digests. Named here rather than imported from the serializers so
# this module keeps no import edge back into them.
DIGEST_TEMPLATE_KEYS = frozenset({
    'accounting_card_reminder',
    'accounting_statement_reminder',
    'accounting_payment_calendar',
})

# Everything else with no handler: proposal and diagnostic traffic, which the
# client's email view lists alongside the accounting notices. Telling those
# rows they "resume varios registros del día" would be nonsense, so they get
# the sentence that actually helps.
UNSUPPORTED_RETRY_REASON = (
    'Los correos de propuestas y diagnósticos no se reenvían desde aquí; '
    'vuelve a enviarlo desde la propuesta o el diagnóstico.'
)


def retry_blocked_reason(template_key):
    """Why this notice cannot be retried, or '' when it can.

    One source of truth for three families, read by both the endpoint and
    the serializer field the button's tooltip renders.
    """
    from content.serializers.accounting import RETRY_BLOCKED_REASON

    if template_key in RETRY_HANDLERS:
        return ''
    if template_key in DIGEST_TEMPLATE_KEYS:
        return RETRY_BLOCKED_REASON
    return UNSUPPORTED_RETRY_REASON


def refuse_outdated_retry(log, *, exact_copy=False):
    """Raise ``RetryError`` when repeating this email would mislead its recipient.

    A failed row stays failed for good, so it does not show that a later attempt
    delivered the email, nor what happened to its account meanwhile. Only the
    attempts after this one and to the same address count: resending to someone
    else leaves this recipient without theirs.
    """
    from content.models import Document, EmailLog

    address = (log.recipient or '').strip().lower()
    root = log
    while root.retry_of_id:
        root = root.retry_of
    family = [root.pk]
    while family:
        attempts = list(EmailLog.objects.filter(
            retry_of__in=family, delivery_role=EmailLog.DeliveryRole.PRIMARY,
        ).values_list('pk', 'status', 'recipient'))
        if any(
            pk > log.pk
            and status in (EmailLog.Status.SENT, EmailLog.Status.DELIVERED)
            and recipient.strip().lower() == address
            for pk, status, recipient in attempts
        ):
            raise RetryError('Este correo ya salió en un reintento posterior. No se envió de nuevo.')
        family = [pk for pk, _status, _recipient in attempts]

    document_id = (log.metadata if isinstance(log.metadata, dict) else {}).get('document_id')
    if log.template_key != 'collection_account_sent' or not document_id:
        return
    account = Document.objects.filter(id=document_id).only('commercial_status').first()
    if account is None:
        raise RetryError('La cuenta de cobro de este envío ya no existe.')
    if account.commercial_status == Document.CommercialStatus.CANCELLED:
        raise RetryError('La cuenta de cobro de este correo está anulada. No se envió de nuevo.')
    # The kept copy still asks for the payment; a rebuilt email says it is settled.
    if exact_copy and account.commercial_status == Document.CommercialStatus.PAID:
        raise RetryError('La cuenta de cobro de este correo ya está pagada. Reenvíala desde Cuentas de cobro.')


def retry_send(log):
    """Re-send the notice this row failed to deliver, to its recipient only.

    Returns the new ``EmailLog`` row, which is linked back to this one by
    ``retry_of``. Raises ``RetryError`` with a message for the panel when the
    retry cannot be attempted at all.
    """
    from content.models import EmailLog

    if log.delivery_role == EmailLog.DeliveryRole.COPY:
        raise RetryError('Las copias internas no se reintentan.')
    if log.status != EmailLog.Status.FAILED:
        raise RetryError('Solo se reintentan los envíos que fallaron.')

    handler = RETRY_HANDLERS.get(log.template_key)
    if handler is None:
        raise RetryError(retry_blocked_reason(log.template_key))
    refuse_outdated_retry(log)

    sent = handler(log)
    attempt = EmailLog.objects.filter(retry_of=log).order_by('-sent_at').first()
    if not sent:
        detail = attempt.error_message if attempt else ''
        logger.warning(
            'Retry of email log %s failed: %s', log.id, detail or 'no detail',
        )
        raise RetryError(
            f'El reintento tampoco salió: {detail}' if detail
            else 'El reintento tampoco salió; revisa los logs.',
        )
    return attempt
