"""What each email tool takes: the fields that its Panel view reads, and no others."""
from content.email_copy_families import EMAIL_COPY_FAMILY_VALUES
from content.mcp.editorial_schemas import TEXT_FORMATS_SCHEMA
from content.mcp.schema_policy import closed_object
from content.mcp.schemas.panel_inputs import choice, flag, number, numbers, reads, text, writes

_EMAIL = {'type': 'string', 'format': 'email'}
EMAIL_RECIPIENTS = {
    'recipient_emails': {
        'type': 'array', 'items': _EMAIL, 'minItems': 1, 'maxItems': 10,
        'description': 'Direcciones en Para. Con las de cc_emails suman 10 como máximo, sin repetir.',
    },
    'cc_emails': {
        'type': 'array', 'items': _EMAIL, 'maxItems': 9,
        'description': 'Direcciones en CC, visibles para todos los que reciben el correo.',
    },
    'recipient_email': {**_EMAIL, 'description': 'Alias obsoleto de recipient_emails; se sigue aceptando, y si va, recipient_emails no hace falta.'},
}
EMAIL_BODY = {
    'subject': text('Asunto del correo.', minLength=1),
    'greeting': text('Saludo inicial del correo.'),
    'sections': {
        'type': 'array', 'minItems': 1,
        'items': {'oneOf': [
            {'type': 'string'},
            closed_object({'text': {'type': 'string'}, 'markdown': {'type': 'boolean'}}, ('text',)),
        ]},
        'description': 'Cuerpo del correo, un bloque por elemento: texto simple, o text con markdown=true para darle formato.',
    },
    'footer': text('Cierre del correo, antes de la firma.'),
    'text_formats': TEXT_FORMATS_SCHEMA,
}
_COPY_RECIPIENT = {
    'email': {**_EMAIL, 'description': 'Dirección que recibe la copia oculta; no se puede repetir en la lista.'},
    'is_active': flag('Indica si recibe copias; al crear, true.'),
    'families': {
        'type': 'array', 'items': {'type': 'string', 'enum': list(EMAIL_COPY_FAMILY_VALUES)},
        'description': 'Familias de correo de las que recibe copia; al crear, todas. Un destinatario activo necesita al menos una.',
    },
}

COMMUNICATIONS_BRIDGE_SCHEMAS = {
    'get_email_defaults': reads(),
    'update_email_defaults': writes({
        'greeting': text('Saludo de los correos nuevos. Omitido o vacío, vuelve al original.'),
        'footer': text('Cierre de los correos nuevos. Omitido o vacío, vuelve al original.'),
        'signer': text('Clave de quien firma, de available_signers en get_email_defaults. Omitida o vacía, vuelve a la original.'),
        'text_formats': TEXT_FORMATS_SCHEMA,
    }),
    'list_email_history': reads({
        'scope': choice('all trae todos los correos que salieron de la plataforma; omitido, sólo los escritos en el centro de correos.', 'all'),
        'family': choice('Familia de correo.', *EMAIL_COPY_FAMILY_VALUES),
        'template_key': text('Clave exacta de la plantilla, como sale en cada resultado.'),
        'status': choice('Estado del envío.', 'sent', 'delivered', 'bounced', 'failed', 'skipped'),
        'recipient': text('Dirección, o parte de ella, de quien recibió el correo.'),
        'date_from': text('Primer día del envío, incluido, en formato AAAA-MM-DD.', format='date'),
        'date_to': text('Último día del envío, incluido, en formato AAAA-MM-DD.', format='date'),
        'email_id': number('Id de un correo del historial.'),
        'has_attachments': flag('true trae los que llevaron adjuntos y false los que no.'),
        'attachment_type': text('Tipo de adjunto, con el valor que publica attachment_type_options en la respuesta; por ejemplo, business:contract.'),
        'page': number('Página desde 1, con 20 correos cada una.', default=1),
    }),
    'read_email_body': reads(log_id={'description': 'Id del correo, de list_email_history.'}),
    'download_email_attachment': reads(
        log_id={'description': 'Id del correo, de list_email_history.'},
        attachment_id={'description': 'Id del adjunto dentro de ese correo.'},
    ),
    'preview_email': writes({
        **EMAIL_BODY,
        'attachment_names': {
            'type': 'array', 'items': {'type': 'string'},
            'description': 'Nombres que la vista previa muestra como adjuntos. No adjunta nada: eso se hace al enviar.',
        },
        'proposal_id': number('Id de la propuesta con cuya firma se muestra el correo.'),
    }),
    'send_email': writes({
        **EMAIL_RECIPIENTS, **EMAIL_BODY,
        'document_ids': numbers('Ids de documentos del Gestor que se adjuntan. Si uno no existe o no se puede adjuntar, el correo no sale.'),
    }, ('recipient_emails', 'subject', 'sections')),
    'resend_email': writes(
        EMAIL_RECIPIENTS, ('recipient_emails',), log_id={'description': 'Id del correo que se reenvía, de list_email_history.'},
    ),
    'list_email_copy_recipients': reads(),
    'create_email_copy_recipient': writes(_COPY_RECIPIENT, ('email',)),
    'update_email_copy_recipient': writes(
        _COPY_RECIPIENT, recipient_id={'description': 'Id del destinatario de copia, de list_email_copy_recipients.'},
    ),
    'delete_email_copy_recipient': writes(
        recipient_id={'description': 'Id del destinatario de copia, de list_email_copy_recipients.'},
    ),
}
