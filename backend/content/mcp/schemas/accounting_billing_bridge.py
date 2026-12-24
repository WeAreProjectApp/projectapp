"""What each tool of hosting cycles, collection accounts and accounting notices takes: the fields that its Panel view reads, and no others."""
from content.mcp.canonical_schemas import accounting_settings_payload
from content.mcp.schemas.panel_inputs import choice, choices, day, flag, money, number, numbers, reads, text, writes
from content.models import EmailLog, HostingRecord
from content.models.email_log_target import ENTITY_TYPE_CHOICES
from content.serializers.accounting import EMAIL_TEMPLATE_LABELS

_HOSTING_ID = {'description': 'Id del hosting, de list_hostings.'}
_ACCOUNT_ID = {'description': 'Id de la cuenta de cobro, de list_collection_accounts.'}
_HOSTINGS = numbers('Hostings que cambian, de list_hostings. Si uno ya no existe, no cambia ninguno.', minItems=1)


def history_filters(kinds, happened):
    """The filters that the two histories of accounting share: the emails sent and the changes made."""
    return {
        'entity_type': choices('Tipos de registro, uno o varios.', *kinds),
        'object_id': number('Id del registro. Con entity_type: el mismo número existe en varios tipos.'),
        'client': numbers('Perfiles de cliente, uno o varios.'),
        'project': numbers('Proyectos, uno o varios.'),
        'date_from': day(f'Primer día {happened}, incluido.'),
        'date_to': day(f'Último día {happened}, incluido.'),
    }


HISTORY_PAGE = {'page': number('Página desde 1, con 20 resultados cada una.', default=1)}
EMAIL_LOG_FILTERS = {
    'template_key': choices('Avisos, uno o varios.', *EMAIL_TEMPLATE_LABELS),
    'status': choices('Estados del envío, uno o varios.', *EmailLog.Status.values),
    'recipient': text('Dirección, o parte de ella, de quien recibió el correo.'),
    'subject': text('Texto que se busca en el asunto.'),
    'origin_action': choices('Qué le pasó al registro, en los avisos de cambio contable.', 'created', 'updated', 'deleted'),
    **history_filters([kind for kind, _ in ENTITY_TYPE_CHOICES], 'del envío'),
}

ACCOUNTING_BILLING_BRIDGE_SCHEMAS = {
    'bulk_assign_hosting_client': writes({
        'hosting_ids': _HOSTINGS,
        'client': number(
            'Id del perfil de cliente que se les pone; null los deja sin cliente. Si su proyecto no es de ese cliente, también '
            'se les quita.',
            type=['integer', 'null'],
        ),
    }, ('hosting_ids', 'client')),
    'bulk_assign_hosting_project': writes({
        'hosting_ids': _HOSTINGS,
        'project': number(
            'Id del proyecto que se les pone, que tiene que ser del cliente de todos; null los deja sin proyecto.',
            type=['integer', 'null'],
        ),
    }, ('hosting_ids', 'project')),
    'list_hosting_cycles': reads(record_id=_HOSTING_ID),
    'create_hosting_cycle': writes({
        'amount': money('Importe recibido en COP. Omitido, el pago por ciclo del hosting.', minimum=0.01),
        'modality': choice('Periodicidad que se pagó. Omitida, la del hosting.', *HostingRecord.Modality.values),
        'paid_at': day('Día en que se recibió. Omitido, hoy.'),
        'period_from': day('Comienzo del período pagado. Omitido, el vencimiento del hosting.'),
        'period_to': day('Fin del período pagado, posterior al comienzo. Omitido, sale de la periodicidad.'),
        'notes': text('Notas internas.'),
        'advance_validity': flag('true lleva el vencimiento del hosting al fin del período pagado. Omitido, true.'),
    }, record_id=_HOSTING_ID),
    'delete_hosting_cycle': writes(
        record_id=_HOSTING_ID,
        cycle_id={'description': 'Id del ciclo, de list_hosting_cycles. Borrarlo no devuelve el vencimiento anterior del hosting.'},
    ),
    'download_collection_account_pdf': reads(doc_id=_ACCOUNT_ID),
    'get_collection_account_next_number': reads({
        'client_profile_id': number('Id del perfil del cliente. El número que vuelve es una sugerencia: no queda reservado.'),
    }, ('client_profile_id',)),
    'resend_collection_account': writes(doc_id=_ACCOUNT_ID),
    'mark_collection_account_paid': writes(doc_id=_ACCOUNT_ID),
    'cancel_collection_account': writes(doc_id=_ACCOUNT_ID),
    'delete_collection_account_draft': writes(doc_id=_ACCOUNT_ID),
    'list_accounting_email_logs': reads({**EMAIL_LOG_FILTERS, **HISTORY_PAGE}),
    'read_accounting_email_body': reads(log_id={'description': 'Id del correo, de list_accounting_email_logs.'}),
    'retry_accounting_email': writes(log_id={
        'description': 'Id de un correo que falló, de list_accounting_email_logs, con is_retryable en true.',
    }),
    'get_accounting_settings_full': reads(),
    'update_accounting_settings_full': writes(accounting_settings_payload()['properties']),
}
