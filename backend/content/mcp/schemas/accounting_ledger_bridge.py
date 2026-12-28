"""What each tool of the accounting ledger takes: the fields that its Panel view reads, and no others."""
from content.mcp.schema_policy import closed_object
from content.mcp.schemas.accounting_billing_bridge import EMAIL_LOG_FILTERS, HISTORY_PAGE, history_filters
from content.mcp.schemas.panel_inputs import choice, choices, day, flag, money, number, numbers, reads, text, writes
from content.models import (
    AccountingChangeLog, AdsSpendRecord, CreditCardStatement, EmailLog, ExpenseRecord, HostingRecord, IncomeRecord, Ledger,
    PocketMovement, RecurringPayment, TransactionCategory,
)
from content.views.accounting import MAX_TAB_COUNT_SPECS

_CATEGORY_ID = {'description': 'Id de la categoría, de list_recurring_categories.'}
_INCOMES = numbers('Ingresos que cambian, de list_incomes. Si uno ya no existe, no cambia ninguno.', minItems=1)
_CATEGORY = {
    'name': text('Nombre de la categoría, sin repetir.', minLength=1, maxLength=120),
    'order': {'type': 'integer', 'minimum': 0, 'description': 'Posición en la lista: la menor va primero. Al crear, 0.'},
}
_CHANGE_LOG_FILTERS = {
    'object_repr': text('Texto que se busca en el nombre del registro, también si ya se borró.'),
    'action': choices('Qué se le hizo, una o varias cosas.', *AccountingChangeLog.Action.values),
    'actor': text('Nombre de usuario, o parte de él, de quien hizo el cambio.'),
    **history_filters(AccountingChangeLog.EntityType.values, 'del cambio'),
}


def _in(sections, filters, *names):
    return {name: {**filters[name], 'description': f'En {sections}. {filters[name]["description"]}'} for name in names}


_LINKED = (
    'separados por coma, en income, hosting, email_log y change_log. En income y hosting, none trae los que no tienen.'
)
# The view takes two more sections, credit_card and notification_recipient, that no export knows how to write.
_EXPORT = {
    'section': choice(
        'Qué se exporta. Cada filtro dice en qué secciones cuenta: en las demás no hace nada.',
        'income', 'expense', 'hosting', 'pocket', 'recurring', 'ads', 'card_snapshot', 'statement', 'merchant_alias',
        'email_log', 'change_log',
    ),
    'file_format': choice('Formato del archivo.', 'csv', 'xlsx', default='csv'),
    'q': text('Texto que se busca. No cuenta en email_log ni en change_log.'),
    'year': number('Año. En income, expense, hosting, pocket, ads, card_snapshot y statement.'),
    'date_from': day('Primer día, incluido, en todas menos recurring y merchant_alias.'),
    'date_to': day('Último día, incluido, en todas menos recurring y merchant_alias.'),
    'amount_min': money('Valor mínimo, incluido. No cuenta en merchant_alias, email_log ni change_log.'),
    'amount_max': money('Valor máximo, incluido. No cuenta en merchant_alias, email_log ni change_log.'),
    'client': text(f'Ids de perfil de cliente {_LINKED}'),
    'project': text(f'Ids de proyecto {_LINKED}'),
    'partner': choices('En income y expense. A quién le corresponde.', 'carlos', 'gustavo', 'projectapp'),
    'ledger': choices('En income y expense. Libro de la empresa o personal.', *Ledger.values),
    'kind': choices('En income. Tipo de ingreso.', *IncomeRecord.Kind.values),
    'destination': choices('En income. A dónde fue el dinero.', *IncomeRecord.Destination.values),
    'origin': choices('En income. Línea de negocio; none, los que no la tienen.', *IncomeRecord.Origin.values, 'none'),
    'collection_confidence': choices(
        'En income. Probabilidad de cobro; none, los que no la tienen.', *IncomeRecord.CollectionConfidence.values, 'none',
    ),
    'is_receivable_candidate': flag('En income. true trae los que están en la previsión de cobro.'),
    'reminders_muted': flag('En income. true trae los que tienen los avisos silenciados.'),
    'expected_income': text(
        'En income. Ids de ingresos esperados, separados por coma, para traer sus abonos; none, los que no son un abono.',
    ),
    'payment_status': choices(
        'En income. Estado de cobro de los esperados: sin pagos, pago parcial o pagado.', 'pending', 'partial', 'paid',
    ),
    'category': text(
        'En expense, business o personal. En recurring, ids de list_recurring_categories. Uno o varios, separados por coma.',
    ),
    'deduction_type': choices(
        'En expense. Tipo de deducción; none, los que no son una deducción.', *ExpenseRecord.DeductionType.values, 'none',
    ),
    'nature': choices('En expense. Gasto corriente, o descontado de un ingreso.', 'operational', 'deduction'),
    'payment_modality': choices(
        'En hosting. Periodicidad de pago; monthly y annual quedan sólo en registros viejos.', *HostingRecord.MODALITY_LABELS,
    ),
    'valid_to_from': day('En hosting. Primer día de vencimiento, incluido.'),
    'valid_to_until': day('En hosting. Último día de vencimiento, incluido.'),
    'is_active': flag('En hosting y recurring. true trae los activos y false los inactivos.'),
    'direction': choices('En pocket. Entradas o salidas.', *PocketMovement.Direction.values),
    'attribution': choices('En pocket. A quién se atribuye; none, a nadie.', 'company', 'gustavo', 'carlos', 'none'),
    'linked': flag('En pocket. true trae los que vienen de un ingreso o de un gasto.'),
    'frequency': choices('En recurring. Cada cuánto se paga.', *RecurringPayment.Frequency.values),
    'cost_type': choices('En recurring. Costo fijo o variable.', *RecurringPayment.CostType.values),
    'currency': choices('En recurring. Moneda.', *RecurringPayment.Currency.values),
    'payment_method': choices('En recurring. Medio de pago.', *RecurringPayment.PaymentMethod.values),
    'archive_scope': choice(
        'En recurring. Vigentes, archivados o todos.', 'current', 'archived', 'all', default='current',
    ),
    'platform': choices('En ads. Plataforma.', *AdsSpendRecord.Platform.values),
    'origin_card': text('En ads. Nombres de tarjeta, separados por coma; none, los que no la tienen.'),
    'card_name': text('En card_snapshot y statement. Nombres de tarjeta, separados por coma.'),
    'status': choices(
        'En statement, draft o processed. En email_log, los demás.',
        *CreditCardStatement.Status.values, *EmailLog.Status.values,
    ),
    'default_category': choices('En merchant_alias. Categoría.', *TransactionCategory.values),
    **_in('email_log', EMAIL_LOG_FILTERS, 'template_key', 'recipient', 'subject', 'origin_action'),
    **_in('change_log', _CHANGE_LOG_FILTERS, 'object_repr', 'action', 'actor'),
    **_in('email_log y change_log', EMAIL_LOG_FILTERS, 'entity_type', 'object_id'),
}

ACCOUNTING_LEDGER_BRIDGE_SCHEMAS = {
    'get_accounting_stats': reads({'year': number('Año. Omitido, el actual.')}),
    'duplicate_income_draft': reads(record_id={'description': 'Id del ingreso que se copia, de list_incomes. No guarda nada.'}),
    'suggest_income_period': reads({
        'client': number('Id del perfil del cliente. Sin él, la fecha que vuelve es la de hoy.'),
        'project': number('Id del proyecto. Si el cliente tiene varios hostings activos, sin él vuelve la fecha de hoy.'),
    }),
    'bulk_assign_income_client': writes({
        'income_ids': _INCOMES,
        'client': number(
            'Id del perfil de cliente que se les pone; null los deja sin cliente. Si su proyecto no es de ese cliente, también '
            'se les quita, y los abonos de un ingreso esperado cambian con él. Si uno ya tiene otro cliente y una cuenta de '
            'cobro activa, no cambia ninguno.',
            type=['integer', 'null'],
        ),
    }, ('income_ids', 'client')),
    'bulk_assign_income_project': writes({
        'income_ids': _INCOMES,
        'project': number(
            'Id del proyecto que se les pone, que tiene que ser del cliente de todos; null los deja sin proyecto.',
            type=['integer', 'null'],
        ),
    }, ('income_ids', 'project')),
    'reorder_recurring_payments': writes({
        'items': {
            'type': 'array',
            'items': closed_object({
                'id': number('Id del pago recurrente.'),
                'category': number('Sólo si cambia de categoría; null lo deja sin ninguna.', type=['integer', 'null']),
                'order': {'type': 'integer', 'minimum': 0, 'description': 'Lugar dentro de su categoría, desde 0.'},
            }, ('id', 'order')),
            'description': 'Pagos que se mueven, de list_recurring_payments, cada uno con su lugar nuevo.',
        },
    }, ('items',)),
    'list_recurring_categories': reads(),
    'create_recurring_category': writes(_CATEGORY, ('name',)),
    'update_recurring_category': writes(_CATEGORY, category_id=_CATEGORY_ID),
    'delete_recurring_category': writes(category_id={
        'description': 'Id de la categoría, de list_recurring_categories. Una con pagos no se borra: antes hay que moverlos a otra.',
    }),
    'reorder_recurring_categories': writes({
        'ids': numbers('Todas las categorías, en el orden en que se muestran.'),
    }, ('ids',)),
    'list_accounting_change_logs': reads({**_CHANGE_LOG_FILTERS, **HISTORY_PAGE}),
    'get_accounting_history_counts': writes({
        'scope': choice('sends cuenta los correos enviados y changes, los cambios hechos.', 'sends', 'changes'),
        'tabs': {
            'type': 'array', 'maxItems': MAX_TAB_COUNT_SPECS,
            'items': closed_object({
                'id': text('Nombre con el que vuelve este conteo.', minLength=1),
                'filters': closed_object({**_CHANGE_LOG_FILTERS, **EMAIL_LOG_FILTERS}, description=(
                    'Con sends, los de list_accounting_email_logs; con changes, los de list_accounting_change_logs, y las '
                    'fechas son las del cambio. Los del otro no cuentan.'
                )),
            }, ('id',)),
            'description': 'Conteos que se piden, cada uno con sus filtros. Sin filtros, cuenta todo.',
        },
    }, ('scope', 'tabs')),
    'export_accounting_records': reads(_EXPORT, ('section',)),
    'export_accounting_workbook': reads({
        'year': number('Año de las hojas que tienen fecha. Omitido, el actual. Los pagos recurrentes van todos.'),
    }),
}
