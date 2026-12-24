"""What each diagnostic tool takes: the fields that its Panel view reads, and no others."""
from content.mcp.editorial_schemas import TEXT_FORMATS_SCHEMA
from content.mcp.schema_policy import closed_object, open_object
from content.mcp.schemas.communications_bridge import EMAIL_BODY, EMAIL_RECIPIENTS
from content.mcp.schemas.panel_inputs import choice, flag, money, number, numbers, reads, text, writes
from content.models import DiagnosticAttachment, DiagnosticChangeLog, DiagnosticDefaultConfig, DiagnosticSection
from content.views.diagnostic_template import TEMPLATES

_DIAGNOSTIC_ID = {'description': 'Id del diagnóstico, de list_diagnostics.'}
_SECTION_ID = {'description': 'Id de la sección, de get_diagnostic.'}
_LANGUAGES = DiagnosticDefaultConfig.Language.values


def _count(description, **limits):
    return {'type': 'integer', 'minimum': 0, 'description': description, **limits}


def _name(whose):
    return text(f'{whose}. Vacío, queda una línea para completar a mano.')


# The Panel keeps only what comes in: a value that is left out is a blank in the agreement.
_CONFIDENTIALITY = closed_object({
    'client_full_name': _name('Nombre o razón social del cliente'),
    'client_cedula': _name('Cédula o NIT del cliente'),
    'client_legal_representative': _name('Representante legal del cliente'),
    'client_email': _name('Correo del cliente'),
    'contractor_full_name': _name('Nombre de quien presta el servicio'),
    'contractor_nit': text('NIT de quien presta el servicio. Hace falta éste o contractor_cedula.', maxLength=64),
    'contractor_cedula': text('Cédula de quien presta el servicio. Hace falta ésta o contractor_nit.', maxLength=64),
    'contractor_email': _name('Correo de quien presta el servicio'),
    'contract_city': _name('Ciudad en la que se firma'),
    'contract_day': _name('Día de la firma'),
    'contract_month': _name('Mes de la firma, en letras'),
    'contract_year': _name('Año de la firma'),
    'penal_clause_value': _name('Valor de la cláusula penal, en letras y números'),
}, description=(
    'Todos los datos del acuerdo, también los que no cambian: los que tiene hoy están en confidentiality_params, de '
    'get_diagnostic, y el que no venga queda en blanco.'
))
_DEFAULT_SECTION = closed_object({
    'section_type': choice('Tipo de sección. Con otro, el diagnóstico nuevo nace sin ella.', *DiagnosticSection.SectionType.values),
    'title': text('Título de la sección.'),
    'order': _count('Lugar en el diagnóstico: la menor va primero.'),
    'content_json': open_object(
        'Contenido de la sección; sus claves dependen de section_type.', 'Las claves dependen del tipo de sección.',
    ),
    'is_enabled': flag('false la deja oculta. Omitido, se ve.'),
    'visibility': choice('En qué envío se ve: el inicial, el final o los dos.', *DiagnosticSection.Visibility.values, default='both'),
    'text_formats': TEXT_FORMATS_SCHEMA,
}, ('section_type', 'title', 'order', 'content_json'))

DIAGNOSTICS_BRIDGE_SCHEMAS = {
    'bulk_action_diagnostics': writes({
        'ids': numbers('Diagnósticos que cambian, de list_diagnostics.', minItems=1),
        'action': choice(
            'delete los borra y no se recuperan. finish termina los aceptados; los demás quedan como están, y affected dice cuántos cambiaron.',
            'delete', 'finish',
        ),
    }, ('ids', 'action')),
    'get_diagnostic_scorecard': reads(diagnostic_id=_DIAGNOSTIC_ID),
    'list_diagnostic_activity': reads(diagnostic_id=_DIAGNOSTIC_ID),
    'create_diagnostic_activity': writes({
        'change_type': choice('Qué se registra.', *DiagnosticChangeLog.ChangeType.values, default='note'),
        'description': text('Texto de la actividad.', minLength=1),
    }, ('description',), diagnostic_id=_DIAGNOSTIC_ID),
    'get_diagnostic_analytics': reads(diagnostic_id=_DIAGNOSTIC_ID),
    'reset_diagnostic_section': writes(diagnostic_id=_DIAGNOSTIC_ID, section_id=_SECTION_ID),
    'list_diagnostic_attachments': reads(diagnostic_id=_DIAGNOSTIC_ID),
    'upload_diagnostic_attachment': writes({
        'document_type': choice(
            'Qué documento es.', *dict(DiagnosticAttachment.DOC_TYPE_CHOICES), default=DiagnosticAttachment.DOC_TYPE_OTHER,
        ),
        'title': text('Título del documento. Omitido, el nombre del archivo.', maxLength=300),
        'custom_type_label': text('Con document_type en other, el nombre de ese tipo. En los demás no se guarda.', maxLength=100),
    }, ('asset_id',), diagnostic_id=_DIAGNOSTIC_ID),
    'delete_diagnostic_attachment': writes(diagnostic_id=_DIAGNOSTIC_ID, attachment_id={
        'description': 'Id del adjunto, de list_diagnostic_attachments. El acuerdo generado por el sistema no se borra.',
    }),
    'send_diagnostic_attachments': writes({
        'attachment_ids': numbers(
            'Adjuntos que se envían, de list_diagnostic_attachments. El que no sea de este diagnóstico no sale, y no se avisa.',
        ),
        'documents': {
            'type': 'array', 'items': {'type': 'string', 'enum': [DiagnosticAttachment.DOC_TYPE_CONFIDENTIALITY]},
            'description': 'Con confidentiality_agreement sale también el borrador del acuerdo, con marca de agua.',
        },
        'subject': text('Asunto del correo. Omitido, uno que nombra al cliente.'),
        'greeting': text('Saludo del correo. Omitido, uno con el nombre del cliente.'),
        'body': text('Texto del correo.'),
        'footer': text('Cierre del correo.'),
        'document_descriptions': {
            'type': 'array',
            'items': closed_object({
                'name': text('Nombre que lee el cliente.'), 'description': text('Para qué sirve ese documento.'),
            }, ('name',)),
            'description': 'Lista de documentos que se explica en el correo. No adjunta nada.',
        },
    }, diagnostic_id=_DIAGNOSTIC_ID),
    'update_diagnostic_confidentiality': writes(
        {'confidentiality_params': _CONFIDENTIALITY}, ('confidentiality_params',), diagnostic_id=_DIAGNOSTIC_ID,
    ),
    'generate_diagnostic_confidentiality': writes(diagnostic_id=_DIAGNOSTIC_ID),
    'render_diagnostic_confidentiality_pdf': reads(diagnostic_id=_DIAGNOSTIC_ID),
    'render_diagnostic_draft_confidentiality_pdf': reads(diagnostic_id=_DIAGNOSTIC_ID),
    'get_diagnostic_email_defaults': reads(diagnostic_id=_DIAGNOSTIC_ID),
    'list_diagnostic_emails': reads(
        {'page': number('Página desde 1, con 20 correos cada una.', default=1)}, diagnostic_id=_DIAGNOSTIC_ID,
    ),
    'send_diagnostic_email': writes({
        **EMAIL_RECIPIENTS, **EMAIL_BODY,
        'attach_confidentiality': flag('true adjunta el acuerdo de confidencialidad, hecho en el momento con los datos guardados.'),
        'doc_refs': {
            'type': 'array',
            'items': closed_object({
                'source': choice(
                    'nda_final es el acuerdo guardado; nda_draft, su borrador con marca de agua; template, una plantilla; '
                    'attachment, un adjunto de este diagnóstico.',
                    'nda_final', 'nda_draft', 'template', 'attachment',
                ),
                'slug': choice('Con template, cuál.', *TEMPLATES),
                'id': number('Con attachment, cuál, de list_diagnostic_attachments.'),
            }, ('source',)),
            'description': 'Documentos que ya existen y se adjuntan. Si uno no existe, el correo no sale.',
        },
    }, ('recipient_emails', 'subject', 'sections'), diagnostic_id=_DIAGNOSTIC_ID),
    'get_diagnostic_defaults': reads({'lang': choice('Idioma de los valores.', *_LANGUAGES, default='es')}),
    'update_diagnostic_defaults': writes({
        'language': choice('Idioma de los valores que cambian. Sin él, cambian los de español.', *_LANGUAGES),
        'sections_json': {
            'type': 'array', 'items': _DEFAULT_SECTION,
            'description': (
                'Todas las secciones con las que nace un diagnóstico: reemplazan a las que hay, y vacía vuelven las originales. '
                'Partir de las de get_diagnostic_defaults. Omitida, no cambian.'
            ),
        },
        'payment_initial_pct': _count('Porcentaje del pago inicial. Con payment_final_pct suma 100.', maximum=100),
        'payment_final_pct': _count('Porcentaje del pago final. Con payment_initial_pct suma 100.', maximum=100),
        'default_currency': choice('Moneda de la inversión.', *DiagnosticDefaultConfig.Currency.values),
        'default_investment_amount': money('Valor de la inversión; null lo deja sin valor.', type=['number', 'string', 'null']),
        'default_duration_label': text('Duración que se muestra; por ejemplo, 4 semanas.', maxLength=80),
        'expiration_days': _count('Días que sigue vigente un diagnóstico desde que se envía por primera vez.'),
        'reminder_days': _count('Días de recordatorio. El Panel los guarda; hoy ningún aviso los usa.'),
        'urgency_reminder_days': _count('Días de urgencia. El Panel los guarda; hoy ningún aviso los usa.'),
        'default_slug_pattern': text(
            'Modelo de la dirección pública. {client_name} pone el nombre del cliente y {year}, el año.', maxLength=200,
        ),
    }, ('language',)),
    'reset_diagnostic_defaults': writes({
        'language': choice('Idioma que vuelve a los valores originales. Sin él, vuelve el español.', *_LANGUAGES),
    }, ('language',)),
}
