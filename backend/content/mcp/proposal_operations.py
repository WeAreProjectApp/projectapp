"""Proposal Panel operations shared by Proposals and Commercial."""
from content.mcp import requirement_category_schemas as categories
from content.mcp.operation_builder import _op as panel_op
from content.mcp.proposal_approval_tools import PROPOSAL_APPROVAL_TOOLS
from content.mcp.protocol import ToolError
from content.mcp.proposal_schemas import PAYLOAD_SCHEMAS, guarded_arguments
from content.mcp.schemas.proposals_bridge import PROPOSALS_BRIDGE_SCHEMAS


_DISCOVERY_WRITES = frozenset({
    'create_proposal_requirements_discovery', 'update_proposal_requirements_discovery',
})


def _discovery_arguments(arguments):
    sources = {'markdown', 'markdown_asset_id'} & arguments.keys()
    if len(sources) != 1 or ('markdown_asset_id' in sources and (
        not isinstance(arguments['markdown_asset_id'], str) or not arguments['markdown_asset_id'].strip()
    )):
        raise ToolError('Usa exactamente uno de markdown o markdown_asset_id.')
    return arguments


def _op(*args, **kwargs):
    name = args[0]
    schema = PAYLOAD_SCHEMAS.get(name)
    if args[0] in {'send_branded_email', 'send_custom_proposal_email'}:
        kwargs['assets'] = {'attachment_asset_ids': {'field': 'attachments', 'many': True}}
    if name in _DISCOVERY_WRITES:
        kwargs['assets'] = {'markdown_asset_id': {
            'field': 'markdown_file', 'content_types': ['text/markdown', 'text/plain'],
        }}
    tool = panel_op(*args, **{'payload_schema': schema, **kwargs})
    if name in _DISCOVERY_WRITES:
        tool['input_schema'].update({
            'if': {'required': ['markdown_asset_id']},
            'then': {'not': {'required': ['markdown']}},
            'else': {'required': ['markdown']},
        })
        tool['input_schema']['properties']['markdown_asset_id']['description'] = (
            'UUID de un asset Markdown UTF-8 completado por esta credencial.'
        )
        tool['strict_arguments'] = True
    if schema:
        handler = tool['handler']
        def execute(arguments):
            arguments = guarded_arguments(arguments, tool)
            if name in _DISCOVERY_WRITES:
                arguments = _discovery_arguments(arguments)
            return handler(arguments)
        tool['handler'] = execute
        if tool['requires_confirmation']:
            tool['prepare_arguments'] = lambda arguments: guarded_arguments(arguments, tool)
    return tool


PAYLOAD_SCHEMAS.update({
    'preview_requirement_catalog_merge': categories.obj({'project_id': categories.number('Destino. Omite para proyecto nuevo.')}),
    'query_requirement_discovery': categories.obj(categories.QUERY),
    'manage_proposal_requirement_catalog': categories.obj(categories.MANAGE, 'action', 'if_match', 'request_id'),
    'set_requirement_discovery_categories': categories.obj(categories.assignment(True), 'assignments', 'if_match', 'request_id'),
})
def _scoped_category_tool(name, description, operation, method='GET'):
    risk = 'sensitive' if operation == 'manage' else 'read'
    options = {'envelope_aliases': False} if method != 'GET' else {'query_schema': categories.obj({})}
    proposal = _op(name, description, f'proposal-categories-{operation}', method, ('proposal_id',),
                   risk, operation == 'manage', **options)
    project = _op(name, description, f'project-discovery-categories-{operation}', method, ('project_id',),
                  risk, operation == 'manage', **options)

    def select(arguments):
        scopes = {'project_id', 'proposal_id'} & arguments.keys()
        if len(scopes) != 1:
            raise ToolError('Usa exactamente uno de project_id o proposal_id.')
        key = next(iter(scopes))
        if type(arguments[key]) is not int or arguments[key] < 1:
            raise ToolError(f'{key} debe ser un entero positivo.')
        return project if key == 'project_id' else proposal

    def prepare(arguments):
        selected = select(arguments)
        if selected.get('prepare_arguments'):
            return selected['prepare_arguments'](arguments)
        return arguments

    schema = proposal['input_schema']
    required = [field for field in schema.get('required', []) if field != 'proposal_id']
    schema['properties']['project_id'] = categories.number('Proyecto de las fases comerciales.')
    schema.update({
        'if': {'required': ['proposal_id']},
        'then': {'not': {'required': ['project_id']}},
        'else': {'required': ['project_id']},
    })
    if required:
        schema['required'] = required
    else:
        schema.pop('required', None)
    if accepted := proposal.get('accepted_arguments_schema'):
        accepted['properties']['project_id'] = schema['properties']['project_id']
        accepted['required'] = required
    handler = proposal['handler']

    def execute(arguments):
        selected = select(arguments)
        return (handler if selected is proposal else selected['handler'])(arguments)

    return {**proposal, 'handler': execute, 'prepare_arguments': prepare, 'strict_arguments': True}


PROPOSAL_PARITY_TOOLS = [
    _op('preview_requirement_catalog_merge', 'Revisa choques por key y ambas huellas antes de vincular una propuesta.',
        'proposal-categories-preview', 'POST', ('proposal_id',), envelope_aliases=False),
    _scoped_category_tool('get_proposal_requirement_catalog',
                          'Lee catálogo, conteos, historial y categories_etag del proyecto o de la propuesta.', 'catalog'),
    _scoped_category_tool('query_requirement_discovery',
                          'Filtra los REQ de una propuesta o de las fases comerciales de un proyecto.', 'query', 'POST'),
    _op('suggest_requirement_discovery_categories', 'Propone asignaciones sin guardarlas.',
        'proposal-categories-suggest', path=('proposal_id',), query_schema=categories.obj({})),
    _scoped_category_tool('manage_proposal_requirement_catalog',
                          'Edita el catálogo del proyecto o la propuesta. Revisa la previa de operaciones sensibles.',
                          'manage', 'POST'),
    _op('set_requirement_discovery_categories', 'Clasifica los REQ sin modificar el documento. En los casos publicados, el cliente ve el cambio de grupo al guardar.',
        'proposal-categories-assign', 'POST', ('proposal_id',), 'write', envelope_aliases=False),
    # Proposal editing, analytics and delivery.
    _op('export_proposal_json', 'Obtiene el JSON completo editable de una propuesta y la revisión del levantamiento si existe.', 'export-proposal-json', path=('proposal_id',), **PROPOSALS_BRIDGE_SCHEMAS['export_proposal_json']),
    _op('get_proposal_requirements_discovery', 'Consulta el levantamiento privado como documento. Se genera con sus casos: no lleva datos de prueba ni notas internas. Con text_locked true hay un anexo legal o una firma: los textos que no son casos ya no se cambian; los casos sin aprobar, sí. signed_copies lista lo que se firmó; con signed_copy se lee ese texto exacto. Si previous_version trae algo, la versión anterior del sistema escribió ahí y este documento no lo tiene: avisa antes de reemplazarlo.', 'proposal-requirements-discovery', path=('proposal_id',), query_schema={'type': 'object', 'properties': {'include_categories': {'type': 'boolean', 'description': 'Incluir líneas proyectadas, por defecto sí.'}, 'signed_copy': {'type': 'integer', 'minimum': 1, 'description': 'Id de una copia firmada, para leer su texto exacto en lugar del vigente.'}}, 'additionalProperties': False}),
    _op('create_proposal_requirements_discovery', 'Crea el levantamiento privado. Usa schema_version y markdown o markdown_asset_id. Los errores incluyen diagnósticos por línea.', 'proposal-requirements-discovery', 'POST', ('proposal_id',), 'write', envelope_aliases=False),
    _op('update_proposal_requirements_discovery', 'Reemplaza el levantamiento completo con su revision vigente. Usa markdown o markdown_asset_id. Reconoce cada caso por su código, que no cambia nunca. Lo que no se menciona, como los datos de prueba y las notas internas, no se toca. Para cambiar uno o varios casos usa set_requirement_discovery_cases. Lo que cambies llega a Entregas al guardar: si toca un caso que el cliente ya ve, retira alguno o trae de vuelta uno que él había visto, la primera llamada no guarda y dice cuáles; repítela con confirm true y su preview_hash. Si toca uno aprobado no se guarda nada: usa create_requirement_discovery_version. Los errores incluyen diagnósticos por línea.', 'proposal-requirements-discovery', 'PATCH', ('proposal_id',), 'write', envelope_aliases=False),
    _op('validate_requirements_discovery', 'Valida Markdown sin guardar. Devuelve conteos por REQ y diagnósticos con línea, regla y ejemplo. changes dice qué casos entrarían, volverían, cambiarían o se retirarían si se enviara ahora, y cuáles aprobó ya el cliente. No reserva nada: al guardar se comprueba otra vez.', 'proposal-requirements-discovery-validate', 'POST', ('proposal_id',), envelope_aliases=False),
    _op('update_proposal_from_json', 'Reemplaza el contenido editable usando el contrato JSON. Si trae el levantamiento, sus casos siguen las reglas de update_proposal_requirements_discovery.', 'update-proposal-from-json', 'PUT', ('proposal_id',), 'write'),
    _op('preview_proposal_email', 'Previsualiza el correo inicial de la propuesta.', 'preview-proposal-email', 'POST', ('proposal_id',), **PROPOSALS_BRIDGE_SCHEMAS['preview_proposal_email']),
    _op('toggle_proposal_active', 'Cambia si el cliente puede abrir la propuesta: la desactiva si está activa, y la activa si no.', 'toggle-proposal-active', 'POST', ('proposal_id',), 'write', **PROPOSALS_BRIDGE_SCHEMAS['toggle_proposal_active']),
    _op('get_proposal_scorecard', 'Obtiene el scorecard comercial de una propuesta.', 'proposal-scorecard', path=('proposal_id',), **PROPOSALS_BRIDGE_SCHEMAS['get_proposal_scorecard']),
    _op('get_proposal_analytics', 'Obtiene visitas e interacciones de una propuesta.', 'proposal-analytics', path=('proposal_id',), **PROPOSALS_BRIDGE_SCHEMAS['get_proposal_analytics']),
    _op('get_proposal_dashboard', 'Obtiene indicadores del módulo de propuestas.', 'proposal-dashboard', **PROPOSALS_BRIDGE_SCHEMAS['get_proposal_dashboard']),
    _op('retry_proposal_first_view_notification', 'Reintenta la alerta fallida de primera vista.', 'retry-first-view-notification', 'POST', ('proposal_id',), 'sensitive', True, **PROPOSALS_BRIDGE_SCHEMAS['retry_proposal_first_view_notification']),
    _op('create_proposal_section', 'Crea una sección en una propuesta.', 'create-proposal-section', 'POST', ('proposal_id',), 'write'),
    _op('update_proposal_section', 'Actualiza contenido y configuración de una sección.', 'update-proposal-section', 'PATCH', ('section_id',), 'write'),
    _op('delete_proposal_section', 'Elimina una sección de la propuesta.', 'delete-proposal-section', 'DELETE', ('section_id',), 'sensitive', True, **PROPOSALS_BRIDGE_SCHEMAS['delete_proposal_section']),
    _op('reorder_proposal_sections', 'Reordena todas las secciones de una propuesta.', 'reorder-sections', 'POST', ('proposal_id',), 'write'),
    _op('preview_proposal_section_sync', 'Previsualiza cambios de sincronización de una sección.', 'section-sync-preview', 'POST', ('section_id',)),
    _op('apply_proposal_section_sync', 'Aplica exactamente la sincronización previsualizada.', 'section-apply-sync', 'POST', ('section_id',), 'sensitive', True),
    _op('list_proposal_alerts', 'Lista alertas comerciales de propuestas.', 'proposal-alerts', **PROPOSALS_BRIDGE_SCHEMAS['list_proposal_alerts']),
    _op('create_proposal_alert', 'Crea una alerta comercial.', 'create-proposal-alert', 'POST', risk='write'),
    _op('dismiss_proposal_alert', 'Descarta una alerta comercial.', 'dismiss-proposal-alert', 'PATCH', ('alert_id',), 'write'),
    _op('log_proposal_activity', 'Registra una actividad atribuida en la propuesta.', 'log-activity', 'POST', ('proposal_id',), 'write'),
    _op('bulk_action_proposals', 'Aplica una acción masiva explícita sobre propuestas.', 'bulk-action', 'POST', risk='sensitive', confirm=True, durable=True),
    _op('get_proposal_defaults', 'Obtiene contenido y ajustes predeterminados por idioma; usa lang=es o en y conserva updated_at para editar.', 'proposal-defaults', **PROPOSALS_BRIDGE_SCHEMAS['get_proposal_defaults']),
    _op('update_proposal_defaults', 'Cambia los textos y valores con los que nace una propuesta nueva en el idioma indicado.', 'proposal-defaults', 'PUT', risk='write', **PROPOSALS_BRIDGE_SCHEMAS['update_proposal_defaults']),
    _op('reset_proposal_defaults', 'Borra lo guardado en un idioma: sus propuestas nuevas vuelven a nacer con los textos y valores originales.', 'reset-proposal-defaults', 'POST', risk='sensitive', confirm=True, **PROPOSALS_BRIDGE_SCHEMAS['reset_proposal_defaults']),
    _op('list_email_templates', 'Lista templates administrables de correo.', 'email-template-list', **PROPOSALS_BRIDGE_SCHEMAS['list_email_templates']),
    _op('get_email_template', 'Abre un template de correo.', 'email-template-detail', path=('template_key',), **PROPOSALS_BRIDGE_SCHEMAS['get_email_template']),
    _op('update_email_template', 'Actualiza un template de correo.', 'email-template-detail', 'PUT', ('template_key',), 'write'),
    _op('preview_email_template', 'Renderiza un template sin enviarlo.', 'email-template-preview', path=('template_key',), **PROPOSALS_BRIDGE_SCHEMAS['preview_email_template']),
    _op('reset_email_template', 'Restaura un template de correo.', 'email-template-reset', 'POST', ('template_key',), 'sensitive', True, **PROPOSALS_BRIDGE_SCHEMAS['reset_email_template']),
    _op('get_email_deliverability', 'Obtiene salud y métricas de entregabilidad.', 'email-deliverability-dashboard', **PROPOSALS_BRIDGE_SCHEMAS['get_email_deliverability']),
    _op('update_proposal_contract', 'Actualiza parámetros contractuales editables; variant (combined, product o service) indica el contrato que se genera o edita.', 'update-contract-params', 'PATCH', ('proposal_id',), 'write'),
    _op('update_proposal_contract_modality', 'Elige, sólo en negociación, si el negocio cierra con contrato único (single) o con contrato de producto y de servicio (split).', 'update-contract-modality', 'PATCH', ('proposal_id',), 'write'),
    _op('render_proposal_contract_pdf', 'Genera el contrato vigente como asset temporal; en cierre separado exige variant=product o variant=service.', 'download-contract-pdf', path=('proposal_id',), **PROPOSALS_BRIDGE_SCHEMAS['render_proposal_contract_pdf']),
    _op('render_proposal_draft_contract_pdf', 'Genera el borrador contractual como asset temporal; en cierre separado exige variant=product o variant=service.', 'download-draft-contract-pdf', path=('proposal_id',), **PROPOSALS_BRIDGE_SCHEMAS['render_proposal_draft_contract_pdf']),
    _op('save_proposal_contract_negotiation', 'Guarda condiciones y pasa la propuesta a negociación.', 'save-contract-and-negotiate', 'POST', ('proposal_id',), 'sensitive', True),
    _op('list_proposal_documents', 'Lista documentos adjuntos a una propuesta.', 'list-proposal-documents', path=('proposal_id',), **PROPOSALS_BRIDGE_SCHEMAS['list_proposal_documents']),
    _op('upload_proposal_document', 'Adjunta un asset validado a una propuesta.', 'upload-proposal-document', 'POST', ('proposal_id',), 'write', assets={
        'asset_id': {'field': 'file'},
    }),
    _op('delete_proposal_document', 'Elimina un adjunto de propuesta.', 'delete-proposal-document', 'DELETE', ('proposal_id', 'doc_id'), 'sensitive', True, **PROPOSALS_BRIDGE_SCHEMAS['delete_proposal_document']),
    _op('send_proposal_documents', 'Envía al cliente los documentos seleccionados.', 'send-documents-to-client', 'POST', ('proposal_id',), 'sensitive', True, durable=True),
    _op('send_proposal_discount_offer', 'Envía una oferta manual de descuento.', 'send-discount-offer', 'POST', ('proposal_id',), 'sensitive', True, durable=True, **PROPOSALS_BRIDGE_SCHEMAS['send_proposal_discount_offer']),
    _op('get_branded_email_defaults', 'Obtiene defaults del correo de marca.', 'branded-email-defaults', path=('proposal_id',), **PROPOSALS_BRIDGE_SCHEMAS['get_branded_email_defaults']),
    _op('list_branded_emails', 'Lista correos de marca enviados para la propuesta.', 'list-branded-emails', path=('proposal_id',), **PROPOSALS_BRIDGE_SCHEMAS['list_branded_emails']),
    _op('send_branded_email', 'Envía un correo de marca asociado a la propuesta con recipient_emails y cc_emails visibles (máximo 10 direcciones únicas).', 'send-branded-email', 'POST', ('proposal_id',), 'sensitive', True, durable=True),
    _op('get_proposal_email_defaults', 'Obtiene defaults del compositor de propuesta.', 'proposal-email-defaults', path=('proposal_id',), **PROPOSALS_BRIDGE_SCHEMAS['get_proposal_email_defaults']),
    _op('list_proposal_emails', 'Lista correos manuales de la propuesta.', 'list-proposal-emails', path=('proposal_id',), **PROPOSALS_BRIDGE_SCHEMAS['list_proposal_emails']),
    _op('send_custom_proposal_email', 'Envía un correo manual de propuesta con recipient_emails y cc_emails visibles (máximo 10 direcciones únicas).', 'send-proposal-email', 'POST', ('proposal_id',), 'sensitive', True, durable=True),
    _op('update_proposal_stage', 'Actualiza una etapa del cronograma.', 'update-project-stage', 'PUT', ('proposal_id', 'stage_key'), 'write'),
    _op('complete_proposal_stage', 'Marca una etapa del cronograma como completada.', 'complete-project-stage', 'POST', ('proposal_id', 'stage_key'), 'write', **PROPOSALS_BRIDGE_SCHEMAS['complete_proposal_stage']),
]

PROPOSAL_PARITY_TOOLS += PROPOSAL_APPROVAL_TOOLS + [
    _op('update_proposal_settings', 'Edita parcialmente los ajustes del panel. Si envías porcentajes de pago, usa if_match con la huella de la edición. Para cambiar estado usa update_proposal_status.', 'update-proposal', 'PATCH', ('proposal_id',), 'write'),
    _op('get_proposal_company_settings', 'Consulta los datos de empresa y opciones vigentes del contrato de servicio.', 'get-company-settings', **PROPOSALS_BRIDGE_SCHEMAS['get_proposal_company_settings']),
    _op('update_proposal_service_settings', 'Actualiza las opciones numéricas y valores predeterminados del contrato de servicio.', 'get-company-settings', 'PATCH', risk='write'),
    _op('read_proposal_contract_markdown', 'Lee el Markdown guardado del contrato; en modalidad split indica variant=product o service.', 'contract-markdown', path=('proposal_id',), **PROPOSALS_BRIDGE_SCHEMAS['read_proposal_contract_markdown']),
    _op('read_proposal_document_markdown', 'Extrae el Markdown de un documento adjunto perteneciente a la propuesta.', 'proposal-attachment-markdown', path=('proposal_id', 'doc_id'), **PROPOSALS_BRIDGE_SCHEMAS['read_proposal_document_markdown']),
    _op('download_proposal_document', 'Descarga un adjunto de la propuesta como archivo temporal de esta credencial.', 'proposal-attachment-download', path=('proposal_id', 'doc_id'), **PROPOSALS_BRIDGE_SCHEMAS['download_proposal_document']),
    _op('export_proposal_analytics_csv', 'Exporta la analítica de la propuesta como archivo CSV temporal descargable.', 'proposal-analytics-csv', path=('proposal_id',), **PROPOSALS_BRIDGE_SCHEMAS['export_proposal_analytics_csv']),
    _op('send_multi_proposal', 'Envía juntas las propuestas seleccionadas del mismo cliente, previa confirmación.', 'send-multi-proposal', 'POST', ('proposal_id',), 'sensitive', True, durable=True),
    _op('render_proposal_email_markdown_pdf', 'Convierte Markdown en un PDF temporal para adjuntar al correo de la propuesta.', 'generate-email-markdown-attachment', 'POST', ('proposal_id',), 'read'),
]

from content.mcp.contract_template_tools import CONTRACT_TEMPLATE_TOOLS
PROPOSAL_PARITY_TOOLS += CONTRACT_TEMPLATE_TOOLS

from content.mcp.proposal_contract_modality_tools import configure_modality_tool, CONTRACT_SNAPSHOT_TOOLS
for _tool in PROPOSAL_PARITY_TOOLS:
    if _tool['name'] == 'update_proposal_contract_modality':
        configure_modality_tool(_tool)
PROPOSAL_PARITY_TOOLS += CONTRACT_SNAPSHOT_TOOLS

from content.mcp.proposal_project_tools import PROPOSAL_PROJECT_TOOLS
from content.mcp.requirement_test_data_tools import REQUIREMENT_TEST_DATA_TOOLS
from content.mcp.requirement_case_tools import REQUIREMENT_CASE_TOOLS
PROPOSAL_PARITY_TOOLS += REQUIREMENT_TEST_DATA_TOOLS + REQUIREMENT_CASE_TOOLS

from content.mcp.entity_history_tools import history_tools
PROPOSAL_PARITY_TOOLS += PROPOSAL_PROJECT_TOOLS + history_tools('proposal') + [
    _op('list_proposal_activity', 'Carga actividad atribuida en páginas de 20 entradas; next_cursor permite continuar sin límite de 50.',
        'list-proposal-activity', path=('proposal_id',), **PROPOSALS_BRIDGE_SCHEMAS['list_proposal_activity']),
]
