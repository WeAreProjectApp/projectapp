"""What each proposal tool takes: the fields that its Panel view reads, and no others."""
from content.mcp.editorial_schemas import TEXT_FORMATS_SCHEMA
from content.mcp.schema_policy import closed_object, open_object
from content.mcp.schemas.panel_inputs import asked, choice, count, day, flag, money, number, reads, text, writes
from content.models import BusinessProposal, ProposalDefaultConfig, ProposalSection
from content.services.contract_variants import VARIANTS
from content.services.proposal_formalization_service import DOCUMENTS
from content.services.proposal_stage_tracker import ProposalStageTracker
from content.views.proposal import PREVIEWABLE_TEMPLATE_KEYS

_PROPOSAL_ID = {'description': 'Id de la propuesta, de list_proposals.'}
_DOCUMENT_ID = {'description': 'Id del documento, de list_proposal_documents.'}
_TEMPLATE_KEY = {'description': 'Clave de la plantilla, de list_email_templates.'}
_PAGE = {'page': number('Página desde 1, con 20 correos cada una.', default=1)}
_VARIANT = {'variant': choice(
    'Qué contrato. Con cierre único, combined o nada; con cierre separado hay que decir product o service.', *VARIANTS,
)}
_LANGUAGES = ProposalDefaultConfig.Language.values
# A proposal created by hand in the Panel saves every key that its default sections have: one that no section knows stops it.
_DEFAULT_SECTION = closed_object({
    'section_type': choice('Tipo de sección.', *ProposalSection.SectionType.values),
    'title': text('Título de la sección.', maxLength=255),
    'order': count('Lugar en la propuesta: la menor va primero.'),
    'content_json': open_object(
        'Contenido de la sección; sus claves dependen de section_type.', 'Las claves dependen del tipo de sección.',
    ),
    'is_enabled': flag(
        'false la deja oculta en toda propuesta nueva, también en las de create_proposal: '
        'el texto se guarda y el equipo la muestra desde la propuesta.',
    ),
    'is_wide_panel': flag('Marca de sección ancha. Dejarla como viene en get_proposal_defaults.'),
    'text_formats': TEXT_FORMATS_SCHEMA,
}, ('section_type', 'title', 'order', 'content_json'))

PROPOSALS_BRIDGE_SCHEMAS = {
    'export_proposal_json': reads(proposal_id=_PROPOSAL_ID),
    'preview_proposal_email': writes({
        'template_key': choice(
            'Correo que se muestra.', *sorted(PREVIEWABLE_TEMPLATE_KEYS), default='proposal_sent_client',
        ),
        'email_intro': text('Presentación, sólo para esta vista previa. Omitida, la guardada en la propuesta.'),
        'email_features': {
            'type': 'array', 'items': {'type': 'string'},
            'description': 'Qué incluye, un renglón por elemento, sólo para esta vista previa. Omitido, lo guardado en la propuesta.',
        },
        'email_method_phases': {
            'type': 'array',
            'items': closed_object({
                'number': text('Número que se muestra; por ejemplo, 01.'),
                'title': text('Nombre de la fase.'),
                'duration': text('Duración que se muestra; por ejemplo, 5 días.'),
                'description': text('Qué pasa en esa fase.'),
            }),
            'description': (
                'Las 3 fases del método, sólo para esta vista previa. Omitidas, las guardadas en la propuesta; vacías, las de la marca.'
            ),
        },
        'email_signed_by': choice('Quién firma, sólo para esta vista previa.', *BusinessProposal.EmailSigner.values),
    }, proposal_id=_PROPOSAL_ID),
    'toggle_proposal_active': writes(proposal_id={
        'description': (
            'Id de la propuesta, de list_proposals. Pasa al estado contrario del que tiene, sea cual sea: antes hay que mirar '
            'is_active en get_proposal.'
        ),
    }),
    'get_proposal_scorecard': reads(proposal_id=_PROPOSAL_ID),
    'get_proposal_analytics': reads(proposal_id=_PROPOSAL_ID),
    'export_proposal_analytics_csv': reads(proposal_id=_PROPOSAL_ID),
    'get_proposal_dashboard': reads(),
    'retry_proposal_first_view_notification': writes(proposal_id={
        'description': 'Id de una propuesta con first_view_notification en failed, de get_proposal. Con otro estado se rechaza.',
    }),
    'delete_proposal_section': writes(section_id={'description': 'Id de la sección, de get_proposal.'}),
    'list_proposal_alerts': reads(),
    'list_proposal_activity': reads({
        'page_size': number('Entradas por página, hasta 50.', maximum=50, default=20),
        'cursor': text('El next_cursor de la página anterior. Omitido, trae las más nuevas.'),
    }, proposal_id=_PROPOSAL_ID),
    'get_proposal_defaults': reads({'lang': choice('Idioma de los valores.', *_LANGUAGES, default='es')}),
    'update_proposal_defaults': writes({
        'language': asked(choice('Idioma de los valores que cambian.', *_LANGUAGES)),
        'sections_json': {
            'type': 'array', 'items': _DEFAULT_SECTION,
            'description': (
                'Todas las secciones con las que nace una propuesta: reemplazan a las que hay, y vacía vuelven las originales. '
                'Partir de las de get_proposal_defaults. Omitida, no cambian.'
            ),
        },
        'base_updated_at': text(
            'El updated_at de get_proposal_defaults. Con sections_json, si alguien guardó después se rechaza en vez de pisarlo.',
            type=['string', 'null'],
        ),
        'text_formats': TEXT_FORMATS_SCHEMA,
        'default_currency': choice(
            'Moneda. El Panel la guarda; hoy ninguna propuesta nueva la toma.', *ProposalDefaultConfig.Currency.values,
        ),
        'default_total_investment': money('Inversión. El Panel la guarda; hoy ninguna propuesta nueva la toma.', minimum=0),
        'default_discount_percent': count(
            'Descuento, en porcentaje. El Panel lo guarda; hoy ninguna propuesta nueva lo toma.', maximum=100,
        ),
        'hosting_percent': count(
            'Precio de referencia del hosting de una propuesta nueva, como porcentaje de la inversión.', maximum=100,
        ),
        'hosting_discount_nine_month': count('Descuento del hosting que se paga cada 9 meses, en porcentaje.', maximum=100),
        'hosting_discount_semiannual': count('Descuento del hosting que se paga cada 6 meses, en porcentaje.', maximum=100),
        'hosting_discount_quarterly': count('Descuento del hosting que se paga cada 3 meses, en porcentaje.', maximum=100),
        'expiration_days': number('Días de vigencia de una propuesta nueva que no trae su fecha.', maximum=365),
        'reminder_days': count(
            'Días desde el envío hasta el recordatorio, para las que se crean a mano en el Panel. Las de create_proposal '
            'llevan los suyos.', maximum=365,
        ),
        'urgency_reminder_days': count(
            'Días desde el envío hasta el aviso de urgencia, para las que se crean a mano en el Panel. Las de create_proposal '
            'llevan los suyos.', maximum=365,
        ),
        'default_slug_pattern': text(
            'Modelo de la dirección pública. {client_name} pone el nombre del cliente, {project_type}, el tipo de proyecto, y '
            '{year}, el año en que se crea. Vacío, va el nombre del cliente.', maxLength=200,
        ),
    }, ('language',)),
    'reset_proposal_defaults': writes({
        'language': asked(choice('Idioma que vuelve a los valores originales.', *_LANGUAGES)),
    }, ('language',)),
    'list_email_templates': reads(),
    'get_email_template': reads(template_key=_TEMPLATE_KEY),
    'preview_email_template': reads(template_key=_TEMPLATE_KEY),
    'reset_email_template': writes(template_key=_TEMPLATE_KEY),
    'get_email_deliverability': reads(),
    'render_proposal_contract_pdf': reads(_VARIANT, proposal_id=_PROPOSAL_ID),
    'render_proposal_draft_contract_pdf': reads(_VARIANT, proposal_id=_PROPOSAL_ID),
    'read_proposal_contract_markdown': reads(_VARIANT, proposal_id=_PROPOSAL_ID),
    'list_proposal_documents': reads(proposal_id=_PROPOSAL_ID),
    'read_proposal_document_markdown': reads(proposal_id=_PROPOSAL_ID, doc_id=_DOCUMENT_ID),
    'download_proposal_document': reads(proposal_id=_PROPOSAL_ID, doc_id=_DOCUMENT_ID),
    'delete_proposal_document': writes(proposal_id=_PROPOSAL_ID, doc_id={
        'description': 'Id del documento, de list_proposal_documents. El que generó el sistema no se borra.',
    }),
    'send_proposal_discount_offer': writes(proposal_id={
        'description': 'Id de una propuesta abierta, con descuento y con correo del cliente, de list_proposals.',
    }),
    'get_branded_email_defaults': reads(proposal_id=_PROPOSAL_ID),
    'list_branded_emails': reads(_PAGE, proposal_id=_PROPOSAL_ID),
    'get_proposal_email_defaults': reads(proposal_id=_PROPOSAL_ID),
    'list_proposal_emails': reads(_PAGE, proposal_id=_PROPOSAL_ID),
    'complete_proposal_stage': writes(proposal_id=_PROPOSAL_ID, stage_key={
        'enum': [key for key, _ in ProposalStageTracker.STAGE_DEFINITIONS],
        'description': 'Etapa que se marca como completada: design es el diseño y development, el desarrollo.',
    }),
    'get_proposal_company_settings': reads(),
    'get_proposal_formalization_options': reads(proposal_id=_PROPOSAL_ID),
    'render_proposal_formalization_pdf': reads(proposal_id=_PROPOSAL_ID, kind={
        'enum': list(DOCUMENTS),
        'description': 'Documento que se genera. Cuáles están disponibles lo dice get_proposal_formalization_options.',
    }),
    'read_proposal_formalization_markdown': reads(proposal_id=_PROPOSAL_ID, kind={
        'enum': ['commercial', 'technical'], 'description': 'Anexo que se lee: la propuesta comercial o el detalle técnico.',
    }),
    'get_proposal_approval': reads(proposal_id=_PROPOSAL_ID),
    'download_proposal_approval_file': reads(proposal_id=_PROPOSAL_ID, file_id={
        'description': 'Id del archivo, de confirmed_files en get_proposal_approval.',
    }),
    'preview_proposal_project_reassignment': reads({
        'target_project_id': number('Id del proyecto al que se pasaría, del mismo cliente, de list_projects.'),
        'hosting_start_date': day('Nueva fecha de inicio de hosting para las fases trasladadas.'),
        'accept_hosting_start': flag('Acepta que una fase vencida empiece a cobrarse en el hosting activo del destino.'),
    }, ('target_project_id',), proposal_id=_PROPOSAL_ID),
}
