"""What each proposal tool takes: the fields that its Panel view reads, and no others."""
from content.mcp.schema_policy import closed_object
from content.mcp.schemas.panel_inputs import choice, day, flag, number, reads, text, writes
from content.models import BusinessProposal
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
    'get_proposal_defaults': reads({'lang': choice('Idioma de los valores.', 'es', 'en', default='es')}),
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
