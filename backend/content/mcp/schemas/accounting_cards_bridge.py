"""What each tool of credit cards and their statements takes: the fields that its Panel view reads, and no others."""
from content.mcp.schema_policy import closed_object
from content.mcp.schemas.panel_inputs import choice, flag, money, number, reads, text, writes
from content.models import TransactionCategory

_CARD_ID = {'description': 'Id de la tarjeta, de list_credit_cards.'}
_STATEMENT_ID = {'description': 'Id del extracto, de list_statements.'}

_CARD = {
    'name': text(
        'Nombre de la tarjeta, sin repetir. Si cambia, los extractos y saldos ya guardados conservan el anterior.',
        minLength=1, maxLength=100,
    ),
    'credit_limit': money('Cupo en COP. Cambiarlo no recalcula las deudas ya guardadas.', minimum=0.01),
    'is_active': flag('false la retira y conserva su historia. Al crear, true.'),
    'statements_since': text(
        'Primer mes con extracto del banco, AAAA-MM: los anteriores no cuentan como pendientes. null si no se sabe.',
        type=['string', 'null'],
    ),
    'notes': text('Notas internas.'),
}
_TRANSACTION = closed_object({
    'transaction_date': text('Fecha de la línea, AAAA-MM-DD.', format='date'),
    'raw_description': text('Descripción exacta, como sale en el extracto.', minLength=1, maxLength=255),
    'merchant_name': text(
        'Comercio. Vacío, lo completa el alias aprendido para esa descripción, que también pone la categoría.', maxLength=150,
    ),
    'category': choice('Categoría. Omitida, other.', *TransactionCategory.values),
    'amount': money(
        'Valor en COP con el que la línea suma en «Compras del mes». En una compra nueva a cuotas, el total y no la cuota; '
        'en una devolución, negativo.',
    ),
    'original_amount': money('Valor en la otra moneda; va junto con original_currency.', type=['number', 'string', 'null']),
    'original_currency': text('Moneda de ese valor, como USD.', maxLength=3),
    'installment_number': number('Número de la cuota; va junto con installments_total.', type=['integer', 'null']),
    'installments_total': number('Cantidad de cuotas.', type=['integer', 'null']),
    'is_identified': flag('true si el comercio ya está comprobado. Omitido, false.'),
    'is_reversal': flag('true en una devolución: no entra en la suma con la que se cierra el extracto. Omitido, false.'),
    'notes': text('Notas internas.'),
}, ('transaction_date', 'raw_description', 'amount'))

ACCOUNTING_CARDS_BRIDGE_SCHEMAS = {
    'list_credit_cards': reads({
        'q': text('Texto que se busca en el nombre y en las notas.'),
        'is_active': flag('true trae las activas y false las retiradas. Omitido, todas.'),
        'amount_min': money('Cupo mínimo en COP, incluido.'),
        'amount_max': money('Cupo máximo en COP, incluido.'),
    }),
    'get_credit_card': reads(record_id=_CARD_ID),
    'create_credit_card': writes(_CARD, ('name', 'credit_limit')),
    'update_credit_card': writes(_CARD, record_id=_CARD_ID),
    'delete_credit_card': writes(record_id=_CARD_ID),
    'create_statement_transaction_batch': writes({
        'transactions': {
            'type': 'array', 'minItems': 1, 'items': _TRANSACTION,
            'description': 'Líneas que se agregan a un extracto en borrador. Si una no sirve, no se agrega ninguna.',
        },
    }, ('transactions',), record_id=_STATEMENT_ID),
    'delete_statement_transaction': writes(
        record_id=_STATEMENT_ID, tx_id={'description': 'Id de la línea, de get_statement.'},
    ),
    'upload_statement_pdf': writes(required=('asset_id',), record_id=_STATEMENT_ID),
    'delete_statement_pdf': writes(record_id=_STATEMENT_ID),
    'create_merchant_alias': writes({
        'match_text': text(
            'Texto del extracto que se reconoce; se guarda en mayúsculas y sin los números de 5 cifras o más. '
            'Si ya tiene un alias, se rechaza: para corregirlo, learn_merchant_alias.', minLength=1, maxLength=255,
        ),
        'merchant_name': text('Comercio al que corresponde.', minLength=1, maxLength=150),
        'default_category': choice('Categoría que se le pone. Omitida, other.', *TransactionCategory.values),
        'is_gateway': flag('true si es una pasarela de pago: no se aplica sola, sale como pista por comprobar. Omitido, false.'),
    }, ('match_text', 'merchant_name')),
    'learn_merchant_alias': writes({
        'raw_description': text('Descripción exacta, como sale en el extracto.', minLength=1),
        'merchant_name': text(
            'Comercio al que corresponde; reemplaza al que tenía. Si estaba marcado como pasarela, deja de estarlo y se aplica solo.',
            minLength=1, maxLength=150,
        ),
        'category': choice('Categoría que se le pone. Omitida, other.', *TransactionCategory.values),
        'statement_id': number('Extracto en borrador en el que además se aplica a las líneas sin identificar.', type=['integer', 'null']),
    }, ('raw_description', 'merchant_name')),
    'resolve_merchant_aliases': writes({
        'raw_descriptions': {
            'type': 'array', 'items': {'type': 'string'},
            'description': 'Descripciones exactas del extracto. Vuelven separadas en resueltas, pasarelas por comprobar y sin alias.',
        },
    }, ('raw_descriptions',)),
}
