"""MCP parity adapters for Panel operations not covered by domain-native tools.

Every adapter resolves the existing DRF FBV and therefore keeps its serializer,
service, permissions, transaction and audit behavior. Domain-native tools remain
the preferred rich interface; these close the operational gaps without forking
business logic.
"""
import json

from content.mcp.delivery_notification_tools import DELIVERY_NOTIFICATION_TOOLS
from content.mcp.delivery_source_tools import DELIVERY_SOURCE_TOOLS
from content.mcp.delivery_tools import DELIVERY_TOOLS
from content.mcp.document_ownership_tools import POLICY_DESCRIPTION
from content.mcp.document_pdf_tools import DOCUMENT_PDF_ARTIFACT_SCHEMA
from content.mcp.entity_history_tools import history_tools
from content.mcp.hosting_subscription_tools import HOSTING_SUBSCRIPTION_TOOLS
from content.mcp.issue_tools import ISSUE_TOOLS
from content.mcp.operation_builder import _op
from content.mcp.monitoring_tools import MONITORING_TOOLS
from content.mcp.operations_monitoring_tools import OPERATIONS_MONITORING_TOOLS
from content.mcp.platform_billing_tools import PLATFORM_BILLING_TOOLS
from content.mcp.platform_resource_tools import PLATFORM_RESOURCE_TOOLS
from content.mcp.platform_help_video_tools import PLATFORM_HELP_VIDEO_TOOLS
from content.mcp.platform_help_tools import PLATFORM_HELP_TOOLS
from content.mcp.platform_ai_tools import PLATFORM_AI_TOOLS
from content.mcp.platform_feature_tools import PLATFORM_FEATURE_TOOLS
from content.mcp.project_client_access_tools import PROJECT_CLIENT_ACCESS_TOOLS
from content.mcp.project_idea_tools import PROJECT_IDEA_TOOLS
from content.mcp.project_retention_tools import PROJECT_RETENTION_TOOLS
from content.mcp.project_force_delete_tools import PROJECT_FORCE_DELETE_TOOLS
from content.mcp.data_integrity_tools import LEGACY_DATA_INTEGRITY_TOOLS
from content.mcp.proposal_schemas import writable_schema
from content.serializers.additional_modules import AdditionalModuleAdminSerializer
from content.serializers.hour_packages import HourPackageCreateUpdateSerializer
from content.mcp.schema_policy import closed_object
from content.views.project_administration import AddCommercialPhaseSerializer, ReorderCommercialPhasesSerializer
from accounts.serializers import UpdateProjectPhaseSerializer
from content.serializers.project_brand import ProjectBrandAssetUploadSerializer
from content.mcp.proposal_operations import PROPOSAL_PARITY_TOOLS
from content.mcp.schemas.accounting_billing_bridge import ACCOUNTING_BILLING_BRIDGE_SCHEMAS
from content.mcp.schemas.accounting_cards_bridge import ACCOUNTING_CARDS_BRIDGE_SCHEMAS
from content.mcp.schemas.accounting_ledger_bridge import ACCOUNTING_LEDGER_BRIDGE_SCHEMAS
from content.mcp.schemas.additional_modules_bridge import ADDITIONAL_MODULES_BRIDGE_SCHEMAS
from content.mcp.schemas.clients_bridge import CLIENTS_BRIDGE_SCHEMAS
from content.mcp.schemas.communications_bridge import COMMUNICATIONS_BRIDGE_SCHEMAS
from content.mcp.schemas.content_bridge import CONTENT_BRIDGE_SCHEMAS
from content.mcp.schemas.diagnostics_bridge import DIAGNOSTICS_BRIDGE_SCHEMAS
from content.mcp.schemas.documents_bridge import DOCUMENTS_BRIDGE_SCHEMAS
from content.mcp.schemas.hour_packages_bridge import HOUR_PACKAGES_BRIDGE_SCHEMAS
from content.mcp.schemas.partnership_bridge import PARTNERSHIP_BRIDGE_SCHEMAS
from content.mcp.schemas.projects_bridge import PROJECTS_BRIDGE_SCHEMAS
from content.services.document_write_service import DOCUMENT_WRITE_SCHEMA
from accounts.serializers_billing_context import HostingAccountEmissionSerializer
from content.serializers.hosting_payments import CycleReceiptInput, NextIncomeInput
from content.serializers.collection_accounts_panel import CollectionAccountCreateSerializer

# DRF emits Decimal bounds; the published JSON Schema needs JSON numbers.
COLLECTION_ACCOUNT_CREATE_SCHEMA = json.loads(json.dumps(
    writable_schema(CollectionAccountCreateSerializer), default=float,
))
COLLECTION_ACCOUNT_CREATE_SCHEMA['description'] = 'Cuenta de cobro validada por el mismo serializer del panel.'
_COLLECTION_FIELD_DESCRIPTIONS = {
    'period_version': 'Versión del período de hosting revisado antes de emitir la cuenta.',
    'document_pending': 'Decisión explícita de completar el documento después; no admite vínculos parciales.',
    'billing_nature': 'Tipo de cobro contract u hosting; puede omitirse o ser null si document_pending es true.',
    'contract_id': 'Contrato del proyecto seleccionado; omitir al dejar el documento pendiente.',
    'amendment_id': 'Otrosí opcional del contrato; omitir al dejar el documento pendiente.',
    'project_hosting_id': 'Hosting del proyecto; omitir al dejar el documento pendiente.',
    'hosting_payment_id': 'Obligación de hosting que respalda la cuenta; omitir si el documento queda pendiente.',
    'client_profile_id': 'Id del perfil cliente del ingreso que se cobra.',
    'income_record_id': 'Id del ingreso vinculado a la cuenta.',
    'vat_rate': 'Porcentaje de IVA de la cuenta, entre 0 y 100.',
    'show_vat': 'Mostrar el desglose de IVA en el documento y correo. Por defecto true; no cambia los importes.',
    'due_date_mode': 'dated calcula el vencimiento, incluso con cero días; none omite fecha y plazo; legacy conserva la regla histórica.',
    'public_number': 'Consecutivo elegido; vacío deja que el servidor asigne el siguiente.',
    'billing_concept': 'Concepto cobrado; vacío reutiliza el concepto del ingreso.',
    'items': 'Conceptos e importes del documento, con cantidad y precio o importe con modalidad de IVA.',
    'payment_term_days': 'Días para pagar desde la emisión, de 0 a 120.',
    'due_date': 'Fecha fija de vencimiento en formato AAAA-MM-DD.',
    'currency': 'Moneda del documento, por defecto COP.',
    'city': 'Ciudad de emisión.',
    'customer': 'Datos de facturación que sobrescriben los del cliente en el documento.',
    'observations': 'Observaciones visibles en el documento.',
    'notes': 'Notas internas, excluidas del PDF y del correo al cliente.',
}
for _field, _schema in COLLECTION_ACCOUNT_CREATE_SCHEMA['properties'].items():
    _schema['description'] = _COLLECTION_FIELD_DESCRIPTIONS[_field]

COLLECTION_ACCOUNT_QUERY_SCHEMA = closed_object({
    'document_pending': {'type': 'boolean', 'description': 'Filtra la decisión explícita de documento pendiente; excluye los históricos sin asociación.'},
    'client_profile_id': {'type': 'integer', 'minimum': 1, 'description': 'Id del perfil cliente por el que filtrar.'},
    'project_id': {'type': 'integer', 'minimum': 1, 'description': 'Id del proyecto por el que filtrar.'},
    'commercial_status': {'type': 'string', 'enum': ['draft', 'issued', 'paid', 'cancelled'], 'description': 'Estado comercial de la cuenta.'},
    'origin': {'type': 'string', 'enum': ['hosting', 'income', 'project', 'other'], 'description': 'Origen contable de la cuenta.'},
    'date_from': {'type': 'string', 'format': 'date', 'description': 'Fecha inicial de emisión, incluida.'},
    'date_to': {'type': 'string', 'format': 'date', 'description': 'Fecha final de emisión, incluida.'},
    'q': {'type': 'string', 'description': 'Busca por número, título o nombre del cliente impreso.'},
})


def _editorial_catalog_op(name, description, route, serializer_class, *, partial=False, path=()):
    descriptions = {
        'category': 'Id de la categoría a la que pertenece el módulo.',
        'slug': 'Identificador público único del módulo, sin espacios.',
        'icon': 'Emoji que identifica visualmente el módulo.',
        'is_active': 'Indica si el módulo o paquete está disponible en el catálogo.',
        'hours': 'Cantidad de horas de servicio que incluye el paquete.',
        'hourly_rate': 'Tarifa por hora usada para calcular el valor del paquete.',
        'xs_count': 'Cantidad de requerimientos XS incluidos; los cupos no se intercambian entre tallas.',
        's_count': 'Cantidad de requerimientos S incluidos; los cupos no se intercambian entre tallas.',
        'm_count': 'Cantidad de requerimientos M incluidos; los cupos no se intercambian entre tallas.',
        'validity_months': 'Meses desde el pago para solicitar y validar requerimientos; mínimo uno, sin renovación automática.',
        'discount_percent': 'Porcentaje de descuento del paquete respecto a su tarifa.',
        'nationality': 'Mercado del paquete: determina las reglas de moneda y tarifa.',
    }
    for locale, language in (('es', 'español'), ('en', 'inglés')):
        for field, label in (
            ('name', 'Nombre visible'), ('summary', 'Resumen de hasta 360 caracteres visibles'),
            ('what_is', 'Descripción de qué es el módulo'), ('purpose', 'Propósito del módulo'),
            ('problems_solved', 'Lista de problemas que resuelve el módulo'),
            ('integrations', 'Lista de integraciones del módulo'),
            ('implementation_requirements', 'Lista de requisitos para implementar el módulo'),
            ('note', 'Nota comercial del paquete de requerimientos'),
        ):
            descriptions[f'{field}_{locale}'] = f'{label} en {language}.'
    payload = writable_schema(serializer_class, partial=partial)
    payload['description'] = 'Campos editables del catálogo y sus anotaciones opcionales de formato.'
    for field, schema in payload['properties'].items():
        if field in descriptions:
            schema['description'] = descriptions[field]
    tool = _op(name, description, route, 'PATCH' if partial else 'POST', path, 'write', payload_schema=payload)
    for schema_name in ('input_schema', 'accepted_arguments_schema'):
        for field in path:
            tool[schema_name]['properties'][field]['description'] = (
                'Id del módulo que se modifica.' if field == 'module_id' else 'Id del paquete de requerimientos que se modifica.'
            )
    return tool


OPERATIONS_TOOLS = [
    *OPERATIONS_MONITORING_TOOLS,
    _op(
        'get_operations_dashboard',
        'Obtiene el dashboard transversal del Panel con indicadores y alertas.',
        'panel-dashboard', query_schema=closed_object({}),
    ),
]


_PROJECT_DELETE_PREVIEW = _op(
    'preview_project_delete',
    'Comprueba si el proyecto está vacío y lista las dependencias que impiden eliminarlo.',
    'panel-projects-delete-preview', path=('project_id',),
    envelope_aliases=False, **PROJECTS_BRIDGE_SCHEMAS['preview_project_delete'],
)
_PROJECT_DELETE = _op(
    'delete_project',
    'Elimina definitivamente un proyecto vacío. Revalida todas las dependencias; si tiene información relacionada exige conservarla mediante Cambiar estado.',
    'panel-projects-delete', 'DELETE', ('project_id',), 'sensitive', True,
    envelope_aliases=False, **PROJECTS_BRIDGE_SCHEMAS['delete_project'],
)
_delete_project_handler = _PROJECT_DELETE['handler']


def _delete_project_result(arguments):
    _delete_project_handler(arguments)
    return {'deleted': True, 'project_id': arguments['project_id']}


_PROJECT_DELETE['handler'] = _delete_project_result
_PROJECT_DELETE['impact_builder'] = lambda arguments: _PROJECT_DELETE_PREVIEW['handler'](
    {'project_id': arguments['project_id']},
)


def _project_client_change_tools():
    from content.mcp.project_client_change_tools import PROJECT_CLIENT_CHANGE_TOOLS

    return PROJECT_CLIENT_CHANGE_TOOLS


def _project_create_tool():
    from content.mcp.project_create_tools import CREATE_PROJECT

    return CREATE_PROJECT


PROJECT_TOOLS = [
    *(tool for tool in MONITORING_TOOLS if tool['name'] in {
        'get_monitoring_status', 'get_monitoring_server_series',
        'get_monitoring_capacity', 'update_monitoring_capacity',
        'list_monitoring_capacity_history',
    }),
    *PLATFORM_HELP_TOOLS,
    _op('list_projects', 'Lista proyectos y sus indicadores por estado; client_profile_id limita el resultado al perfil de cliente seleccionado.', 'panel-projects-list', envelope_aliases=False, **PROJECTS_BRIDGE_SCHEMAS['list_projects']),
    _op('get_project', 'Consulta el cliente, estado, indicadores y metadatos comerciales de un proyecto sin revelar sus credenciales.', 'panel-project-detail', path=('project_id',), envelope_aliases=False, **PROJECTS_BRIDGE_SCHEMAS['get_project']),
    _project_create_tool(),
    _op('update_project', 'Actualiza nombre y metadatos editables de un proyecto.', 'panel-projects-update', 'PATCH', ('project_id',), 'write', envelope_aliases=False, **PROJECTS_BRIDGE_SCHEMAS['update_project']),
    _PROJECT_DELETE_PREVIEW,
    _PROJECT_DELETE,
    *PROJECT_FORCE_DELETE_TOOLS,
    _op('list_project_unlinked_records', 'Previsualiza registros del cliente todavía sin proyecto, incluidos los conservados de un proyecto eliminado (retained: proyecto de origen, duplicates: posibles duplicados) y sus hilos de comunicación conservados.', 'panel-projects-unlinked-records', path=('project_id',), envelope_aliases=False, **PROJECTS_BRIDGE_SCHEMAS['list_project_unlinked_records']),
    _op('list_project_retention_contexts', 'Audita los datos conservados sin proyecto tras eliminaciones forzadas: por proyecto eliminado, cliente y categoría, cuántos quedaron al eliminar y cuántos siguen conservados (con sus ids), más las propuestas cuyo entregable o fase quedó conservado. client_profile_id filtra por perfil de cliente, page pagina de a 20 y integrity=true agrega las filas conservadas que volvieron a tener proyecto.', 'panel-projects-retained-data-audit', envelope_aliases=False, **PROJECTS_BRIDGE_SCHEMAS['list_project_retention_contexts']),
    _op('assign_project_unlinked_records', 'Asigna al proyecto el conjunto explícito de registros previsualizados (hosting_ids, income_ids, document_ids, thread_ids y reason opcional). Los conservados de un proyecto eliminado del mismo cliente salen de solo consulta con una operación auditada que se puede deshacer; sus cuentas e ingresos vinculados viajan juntos.', 'panel-projects-assign-unlinked', 'POST', ('project_id',), 'sensitive', True, envelope_aliases=False, **PROJECTS_BRIDGE_SCHEMAS['assign_project_unlinked_records']),
    *_project_client_change_tools(),
    _op('list_project_state_groups', 'Lista grupos del catálogo de estados de proyecto.', 'project-state-groups', envelope_aliases=False, **PROJECTS_BRIDGE_SCHEMAS['list_project_state_groups']),
    _op('create_project_state_group', 'Crea un grupo de estados de proyecto.', 'project-state-groups', 'POST', risk='write', envelope_aliases=False, **PROJECTS_BRIDGE_SCHEMAS['create_project_state_group']),
    _op('list_project_states', 'Lista el catálogo de estados de proyecto.', 'project-states', envelope_aliases=False, **PROJECTS_BRIDGE_SCHEMAS['list_project_states']),
    _op('create_project_state', 'Crea un estado en el catálogo de proyectos.', 'project-states', 'POST', risk='write', envelope_aliases=False, **PROJECTS_BRIDGE_SCHEMAS['create_project_state']),
    _op('suggest_project_states', 'Busca estados de proyecto similares antes de crear.', 'project-state-suggestions', envelope_aliases=False, **PROJECTS_BRIDGE_SCHEMAS['suggest_project_states']),
    _op('update_project_state', 'Actualiza nombre, descripción, color y orden de un estado.', 'update-project-state', 'PATCH', ('state_id',), 'write', envelope_aliases=False, **PROJECTS_BRIDGE_SCHEMAS['update_project_state']),
    _op('retire_project_state', 'Retira un estado administrable del catálogo.', 'retire-project-state', 'POST', ('state_id',), 'sensitive', True, envelope_aliases=False, **PROJECTS_BRIDGE_SCHEMAS['retire_project_state']),
    _op('merge_project_state', 'Fusiona un estado de proyecto dentro de otro.', 'merge-project-state', 'POST', ('state_id',), 'sensitive', True, envelope_aliases=False, **PROJECTS_BRIDGE_SCHEMAS['merge_project_state']),
    _op('preview_project_state_transition', 'Calcula consecuencias financieras y operativas de una transición.', 'panel-project-state-transition-preview', 'POST', ('project_id',), envelope_aliases=False, **PROJECTS_BRIDGE_SCHEMAS['preview_project_state_transition']),
    _op('apply_project_state_transition', 'Aplica una transición con el impact_token vigente.', 'panel-project-state-transition', 'POST', ('project_id',), 'sensitive', True, envelope_aliases=False, **PROJECTS_BRIDGE_SCHEMAS['apply_project_state_transition']),
    _op('list_project_state_history', 'Lista episodios y eventos de estado de un proyecto.', 'panel-project-state-history', path=('project_id',), envelope_aliases=False, **PROJECTS_BRIDGE_SCHEMAS['list_project_state_history']),
    _op('list_project_commercial_phases', 'Consulta las fases comerciales asociadas a propuestas y sus fechas de hosting.', 'project-commercial-phases', path=('project_id',), envelope_aliases=False, **PROJECTS_BRIDGE_SCHEMAS['list_project_commercial_phases']),
    _op('add_project_commercial_phase', 'Incorpora como fase una propuesta aceptada ya vinculada a este proyecto; la vinculación inicial requiere revisión de aprobación.', 'project-commercial-phases', 'POST', ('project_id',), 'write', envelope_aliases=False, **PROJECTS_BRIDGE_SCHEMAS['add_project_commercial_phase']),
    _op('update_project_commercial_phase', 'Actualiza la fecha de inicio del hosting de una fase, conservando su vínculo con la propuesta.', 'project-commercial-phase-detail', 'PATCH', ('project_id', 'phase_id'), 'write', envelope_aliases=False, **PROJECTS_BRIDGE_SCHEMAS['update_project_commercial_phase']),
    _op('remove_project_commercial_phase', 'Desvincula una fase sin entrega ni hosting asociado; conserva la propuesta y sus archivos.', 'project-commercial-phase-detail', 'DELETE', ('project_id', 'phase_id'), 'sensitive', True, envelope_aliases=False, **PROJECTS_BRIDGE_SCHEMAS['remove_project_commercial_phase']),
    _op('reorder_project_commercial_phases', 'Reordena todas las fases comerciales con identificadores únicos y posiciones consecutivas.', 'project-commercial-phases-reorder', 'PATCH', ('project_id',), 'write', envelope_aliases=False, **PROJECTS_BRIDGE_SCHEMAS['reorder_project_commercial_phases']),
    _op('get_project_brand', 'Consulta Linktrees y los archivos de marca del proyecto sin exponer rutas de almacenamiento privadas.', 'project-brand', path=('project_id',), envelope_aliases=False, **PROJECTS_BRIDGE_SCHEMAS['get_project_brand']),
    _op('upload_project_brand_asset', 'Adjunta un asset validado a la biblioteca de marca del proyecto, con título y categoría.', 'project-brand', 'POST', ('project_id',), 'write', assets={'asset_id': {'field': 'file'}}, envelope_aliases=False, **PROJECTS_BRIDGE_SCHEMAS['upload_project_brand_asset']),
    _op('download_project_brand_asset', 'Descarga un archivo de marca autorizado como asset temporal perteneciente a esta credencial.', 'project-brand-asset', path=('project_id', 'asset_id'), envelope_aliases=False, **PROJECTS_BRIDGE_SCHEMAS['download_project_brand_asset']),
    _op('delete_project_brand_asset', 'Elimina un archivo de la biblioteca de marca del proyecto tras confirmación explícita.', 'project-brand-asset', 'DELETE', ('project_id', 'asset_id'), 'sensitive', True, envelope_aliases=False, **PROJECTS_BRIDGE_SCHEMAS['delete_project_brand_asset']),
] + history_tools('project') + DELIVERY_TOOLS + PROJECT_IDEA_TOOLS + PROJECT_CLIENT_ACCESS_TOOLS + PLATFORM_BILLING_TOOLS + ISSUE_TOOLS + PLATFORM_RESOURCE_TOOLS + DELIVERY_NOTIFICATION_TOOLS + DELIVERY_SOURCE_TOOLS + PROJECT_RETENTION_TOOLS + HOSTING_SUBSCRIPTION_TOOLS + LEGACY_DATA_INTEGRITY_TOOLS + PLATFORM_HELP_VIDEO_TOOLS + PLATFORM_AI_TOOLS + PLATFORM_FEATURE_TOOLS


DOCUMENT_PARITY_TOOLS = [
    _op('move_documents', 'Mueve documentos activos de forma atómica: todos o ninguno, con resultado y propiedad antes/después por ID.' + POLICY_DESCRIPTION, 'move-documents', 'POST', risk='write', envelope_aliases=False, **DOCUMENTS_BRIDGE_SCHEMAS['move_documents']),
    _op('browse_documents', 'Busca, filtra, ordena y pagina todo el inventario documental.', 'browse-documents', envelope_aliases=False, **DOCUMENTS_BRIDGE_SCHEMAS['browse_documents']),
    _op('get_document_counts', 'Obtiene conteos documentales para filtros y navegación.', 'document-counts', envelope_aliases=False, **DOCUMENTS_BRIDGE_SCHEMAS['get_document_counts']),
    _op('get_document_navigation', 'Obtiene raíces, clientes y proyectos navegables.', 'document-navigation', envelope_aliases=False, **DOCUMENTS_BRIDGE_SCHEMAS['get_document_navigation']),
    _op('get_document_communication_usage', 'Lista comunicaciones que referencian el documento.', 'document-communication-usage', path=('document_id',), envelope_aliases=False, **DOCUMENTS_BRIDGE_SCHEMAS['get_document_communication_usage']),
    _op('get_document_email_usage', 'Lista correos que utilizaron el documento.', 'document-email-usage', path=('document_id',), envelope_aliases=False, **DOCUMENTS_BRIDGE_SCHEMAS['get_document_email_usage']),
    {
        **_op(
            'render_document_pdf',
            'Genera el PDF vigente como asset temporal con enlace firmado y referencia de lectura MCP.',
            'download-document-pdf',
            path=('document_id',),
            envelope_aliases=False,
            **DOCUMENTS_BRIDGE_SCHEMAS['render_document_pdf'],
        ),
        'output_schema': DOCUMENT_PDF_ARTIFACT_SCHEMA,
    },
    _op('duplicate_document', 'Duplica un documento Markdown como borrador independiente.', 'duplicate-document', 'POST', ('document_id',), 'write', envelope_aliases=False, **DOCUMENTS_BRIDGE_SCHEMAS['duplicate_document']),
    _op('archive_document', 'Archiva un documento individual de forma reversible.', 'archive-document', 'PATCH', ('document_id',), 'write', envelope_aliases=False, **DOCUMENTS_BRIDGE_SCHEMAS['archive_document']),
    _op('unarchive_document', 'Restaura un documento archivado individualmente.', 'unarchive-document', 'PATCH', ('document_id',), 'write', envelope_aliases=False, **DOCUMENTS_BRIDGE_SCHEMAS['unarchive_document']),
    _op('list_document_folders', 'Lista carpetas activas o archivadas con filtros del Panel.', 'list-document-folders', envelope_aliases=False, **DOCUMENTS_BRIDGE_SCHEMAS['list_document_folders']),
    _op('get_project_folder_readiness', 'Revisa la disponibilidad de raíces documentales de proyectos.', 'project-folder-readiness', envelope_aliases=False, **DOCUMENTS_BRIDGE_SCHEMAS['get_project_folder_readiness']),
    _op('update_folder', 'Actualiza nombre, padre y metadatos permitidos de una carpeta. Al cambiar de padre evalúa todo su subárbol; la propiedad se decide con las políticas, sin combinar client o project en ese movimiento.' + POLICY_DESCRIPTION, 'update-document-folder', 'PATCH', ('folder_id',), 'write', envelope_aliases=False, **DOCUMENTS_BRIDGE_SCHEMAS['update_folder']),
    _op('delete_folder', 'Elimina una carpeta vacía que el sistema permita eliminar.', 'delete-document-folder', 'DELETE', ('folder_id',), 'sensitive', True, envelope_aliases=False, **DOCUMENTS_BRIDGE_SCHEMAS['delete_folder']),
    _op('archive_folder', 'Archiva una carpeta y la cascada informada por el Panel.', 'archive-document-folder', 'PATCH', ('folder_id',), 'sensitive', True, envelope_aliases=False, **DOCUMENTS_BRIDGE_SCHEMAS['archive_folder']),
    _op('unarchive_folder', 'Restaura una carpeta y los elementos archivados por ella.', 'unarchive-document-folder', 'PATCH', ('folder_id',), 'write', envelope_aliases=False, **DOCUMENTS_BRIDGE_SCHEMAS['unarchive_folder']),
    _op('reorder_folders', 'Reordena carpetas hermanas con una lista explícita de ids.', 'reorder-document-folders', 'POST', risk='write', envelope_aliases=False, **DOCUMENTS_BRIDGE_SCHEMAS['reorder_folders']),
    _op('preview_folder_client_change', 'Calcula la cascada de cambiar el cliente de una carpeta; portal_changes lista los documentos que darían acceso a un nuevo cliente.', 'preview-document-folder-client-change', path=('folder_id',), envelope_aliases=False, **DOCUMENTS_BRIDGE_SCHEMAS['preview_folder_client_change']),
    _op('change_folder_client', 'Aplica el cambio de cliente de carpeta previamente revisado. portal_policy: abort (default MCP) bloquea nueva audiencia, allow la permite y hide_new_exposure oculta los documentos que ganarían acceso.', 'change-document-folder-client', 'POST', ('folder_id',), 'sensitive', True, envelope_aliases=False, **DOCUMENTS_BRIDGE_SCHEMAS['change_folder_client']),
    _op('list_document_tags', 'Lista el catálogo de etiquetas documentales.', 'list-document-tags', envelope_aliases=False, **DOCUMENTS_BRIDGE_SCHEMAS['list_document_tags']),
    _op('create_document_tag', 'Crea una etiqueta documental.', 'create-document-tag', 'POST', risk='write', envelope_aliases=False, **DOCUMENTS_BRIDGE_SCHEMAS['create_document_tag']),
    _op('update_document_tag', 'Actualiza una etiqueta documental.', 'update-document-tag', 'PATCH', ('tag_id',), 'write', envelope_aliases=False, **DOCUMENTS_BRIDGE_SCHEMAS['update_document_tag']),
    _op('delete_document_tag', 'Elimina una etiqueta documental no protegida.', 'delete-document-tag', 'DELETE', ('tag_id',), 'sensitive', True, envelope_aliases=False, **DOCUMENTS_BRIDGE_SCHEMAS['delete_document_tag']),
    _op('list_document_state_groups', 'Lista grupos del workflow documental.', 'document-state-groups', envelope_aliases=False, **DOCUMENTS_BRIDGE_SCHEMAS['list_document_state_groups']),
    _op('create_document_state_group', 'Crea un grupo de workflow documental.', 'document-state-groups', 'POST', risk='write', envelope_aliases=False, **DOCUMENTS_BRIDGE_SCHEMAS['create_document_state_group']),
    _op('update_document_state_group', 'Actualiza un grupo de workflow documental.', 'document-state-group-detail', 'PATCH', ('group_id',), 'write', envelope_aliases=False, **DOCUMENTS_BRIDGE_SCHEMAS['update_document_state_group']),
    _op('list_document_state_catalog', 'Lista estados activos o retirados del catálogo documental.', 'document-states', envelope_aliases=False, **DOCUMENTS_BRIDGE_SCHEMAS['list_document_state_catalog']),
    _op('create_document_state', 'Crea un estado documental administrable.', 'document-states', 'POST', risk='write', envelope_aliases=False, **DOCUMENTS_BRIDGE_SCHEMAS['create_document_state']),
    _op('suggest_document_states', 'Busca estados documentales similares.', 'document-state-suggestions', envelope_aliases=False, **DOCUMENTS_BRIDGE_SCHEMAS['suggest_document_states']),
    _op('update_document_state_catalog_item', 'Actualiza un estado documental.', 'update-document-state', 'PATCH', ('state_id',), 'write', envelope_aliases=False, **DOCUMENTS_BRIDGE_SCHEMAS['update_document_state_catalog_item']),
    _op('retire_document_state', 'Retira un estado documental.', 'retire-document-state', 'POST', ('state_id',), 'sensitive', True, envelope_aliases=False, **DOCUMENTS_BRIDGE_SCHEMAS['retire_document_state']),
    _op('merge_document_state', 'Fusiona un estado documental dentro de otro.', 'merge-document-state', 'POST', ('state_id',), 'sensitive', True, envelope_aliases=False, **DOCUMENTS_BRIDGE_SCHEMAS['merge_document_state']),
    _op('correct_document_state_opening', 'Corrige de forma auditada la fecha de apertura de un episodio.', 'correct-document-state-opening', 'PATCH', ('document_id', 'episode_id'), 'write', envelope_aliases=False, **DOCUMENTS_BRIDGE_SCHEMAS['correct_document_state_opening']),
    _op('list_document_state_history', 'Lista el histórico completo de estados del documento.', 'document-state-history', path=('document_id',), envelope_aliases=False, **DOCUMENTS_BRIDGE_SCHEMAS['list_document_state_history']),
    _op('update_document_note', 'Edita el contenido de una observación activa.', 'update-document-note', 'PATCH', ('document_id', 'note_id'), 'write', envelope_aliases=False, **DOCUMENTS_BRIDGE_SCHEMAS['update_document_note']),
    _op('list_document_note_events', 'Lista eventos atribuidos de observaciones.', 'document-note-events', path=('document_id',), envelope_aliases=False, **DOCUMENTS_BRIDGE_SCHEMAS['list_document_note_events']),
]


COMMUNICATION_EMAIL_TOOLS = [
    _op('get_email_defaults', 'Obtiene saludo, firma y defaults del centro de correos.', 'standalone-email-defaults', **COMMUNICATIONS_BRIDGE_SCHEMAS['get_email_defaults']),
    _op('update_email_defaults', 'Actualiza los defaults del centro de correos.', 'standalone-email-defaults', 'PUT', risk='write', **COMMUNICATIONS_BRIDGE_SCHEMAS['update_email_defaults']),
    _op('list_email_history', 'Lista el historial global de correos con filtros y paginación.', 'list-standalone-emails', **COMMUNICATIONS_BRIDGE_SCHEMAS['list_email_history']),
    _op('read_email_body', 'Abre el cuerpo conservado de un correo del historial.', 'standalone-email-body', path=('log_id',), **COMMUNICATIONS_BRIDGE_SCHEMAS['read_email_body']),
    _op('download_email_attachment', 'Conserva un adjunto histórico como asset temporal.', 'standalone-email-attachment', path=('log_id', 'attachment_id'), **COMMUNICATIONS_BRIDGE_SCHEMAS['download_email_attachment']),
    _op('preview_email', 'Renderiza un correo y sus adjuntos sin enviarlo.', 'preview-composed-email', 'POST', **COMMUNICATIONS_BRIDGE_SCHEMAS['preview_email']),
    _op('send_email', 'Envía el correo previsualizado a recipient_emails y cc_emails (máximo 10 direcciones únicas) y registra una evidencia agrupada.', 'send-standalone-email', 'POST', risk='sensitive', confirm=True, durable=True, assets={
        'attachment_asset_id': {'field': 'attachments'},
    }, **COMMUNICATIONS_BRIDGE_SCHEMAS['send_email']),
    _op('resend_email', 'Reenvía un correo histórico usando su snapshot; sólo permite cambiar recipient_emails y cc_emails, con máximo 10 direcciones únicas.', 'resend-standalone-email', 'POST', ('log_id',), 'sensitive', True, durable=True, **COMMUNICATIONS_BRIDGE_SCHEMAS['resend_email']),
    _op('list_email_copy_recipients', 'Lista destinatarios de copia por familia de correo.', 'client-email-copy-recipients', **COMMUNICATIONS_BRIDGE_SCHEMAS['list_email_copy_recipients']),
    _op('create_email_copy_recipient', 'Crea un destinatario de copia administrable.', 'client-email-copy-recipients', 'POST', risk='write', **COMMUNICATIONS_BRIDGE_SCHEMAS['create_email_copy_recipient']),
    _op('update_email_copy_recipient', 'Actualiza un destinatario de copia.', 'client-email-copy-recipient-detail', 'PATCH', ('recipient_id',), 'write', **COMMUNICATIONS_BRIDGE_SCHEMAS['update_email_copy_recipient']),
    _op('delete_email_copy_recipient', 'Elimina un destinatario de copia.', 'client-email-copy-recipient-detail', 'DELETE', ('recipient_id',), 'sensitive', True, **COMMUNICATIONS_BRIDGE_SCHEMAS['delete_email_copy_recipient']),
]


COMMERCIAL_PARITY_TOOLS = [
    # Client lifecycle and evidence.
    _op('get_client_status_counts', 'Obtiene conteos de clientes por estado.', 'proposal-client-status-counts', **CLIENTS_BRIDGE_SCHEMAS['get_client_status_counts']),
    _op('preview_client_archive', 'Calcula el impacto de archivar un cliente.', 'preview-client-archive', path=('client_id',), **CLIENTS_BRIDGE_SCHEMAS['preview_client_archive']),
    _op('archive_client', 'Archiva el cliente y aplica la cascada confirmada.', 'archive-proposal-client', 'POST', ('client_id',), 'sensitive', True, **CLIENTS_BRIDGE_SCHEMAS['archive_client']),
    _op('unarchive_client', 'Restaura un cliente archivado.', 'unarchive-proposal-client', 'POST', ('client_id',), 'write', **CLIENTS_BRIDGE_SCHEMAS['unarchive_client']),
    _op('list_client_emails', 'Lista el historial de correos de un cliente.', 'list-client-emails', path=('client_id',), **CLIENTS_BRIDGE_SCHEMAS['list_client_emails']),
    _op('read_client_email_body', 'Abre el cuerpo de un correo autorizado por cliente.', 'client-email-body', path=('client_id', 'log_id'), **CLIENTS_BRIDGE_SCHEMAS['read_client_email_body']),
    _op('retry_client_email', 'Reintenta un correo fallido del cliente.', 'retry-client-email', 'POST', ('client_id', 'log_id'), 'sensitive', True, durable=True, **CLIENTS_BRIDGE_SCHEMAS['retry_client_email']),
] + PROPOSAL_PARITY_TOOLS + [
    # Diagnostics administration.
    _op('bulk_action_diagnostics', 'Aplica una acción masiva a diagnósticos.', 'bulk-diagnostic-action', 'POST', risk='sensitive', confirm=True, **DIAGNOSTICS_BRIDGE_SCHEMAS['bulk_action_diagnostics']),
    _op('get_diagnostic_scorecard', 'Obtiene el scorecard del diagnóstico.', 'diagnostic-scorecard', path=('diagnostic_id',), **DIAGNOSTICS_BRIDGE_SCHEMAS['get_diagnostic_scorecard']),
    _op('list_diagnostic_activity', 'Lista actividad atribuida del diagnóstico.', 'list-diagnostic-activity', path=('diagnostic_id',), **DIAGNOSTICS_BRIDGE_SCHEMAS['list_diagnostic_activity']),
    _op('create_diagnostic_activity', 'Registra una actividad en el diagnóstico.', 'create-diagnostic-activity', 'POST', ('diagnostic_id',), 'write', **DIAGNOSTICS_BRIDGE_SCHEMAS['create_diagnostic_activity']),
    _op('get_diagnostic_analytics', 'Obtiene analítica del diagnóstico.', 'diagnostic-analytics', path=('diagnostic_id',), **DIAGNOSTICS_BRIDGE_SCHEMAS['get_diagnostic_analytics']),
    _op('reset_diagnostic_section', 'Restaura una sección diagnóstica.', 'reset-diagnostic-section', 'POST', ('diagnostic_id', 'section_id'), 'sensitive', True, **DIAGNOSTICS_BRIDGE_SCHEMAS['reset_diagnostic_section']),
    _op('list_diagnostic_attachments', 'Lista adjuntos del diagnóstico.', 'list-diagnostic-attachments', path=('diagnostic_id',), **DIAGNOSTICS_BRIDGE_SCHEMAS['list_diagnostic_attachments']),
    _op('upload_diagnostic_attachment', 'Adjunta un asset validado al diagnóstico.', 'upload-diagnostic-attachment', 'POST', ('diagnostic_id',), 'write', assets={
        'asset_id': {'field': 'file'},
    }, **DIAGNOSTICS_BRIDGE_SCHEMAS['upload_diagnostic_attachment']),
    _op('delete_diagnostic_attachment', 'Elimina un adjunto diagnóstico.', 'delete-diagnostic-attachment', 'DELETE', ('diagnostic_id', 'attachment_id'), 'sensitive', True, **DIAGNOSTICS_BRIDGE_SCHEMAS['delete_diagnostic_attachment']),
    _op('send_diagnostic_attachments', 'Envía adjuntos del diagnóstico.', 'send-diagnostic-attachments', 'POST', ('diagnostic_id',), 'sensitive', True, durable=True, **DIAGNOSTICS_BRIDGE_SCHEMAS['send_diagnostic_attachments']),
    _op('update_diagnostic_confidentiality', 'Actualiza parámetros de confidencialidad.', 'diagnostic-update-confidentiality-params', 'PATCH', ('diagnostic_id',), 'write', **DIAGNOSTICS_BRIDGE_SCHEMAS['update_diagnostic_confidentiality']),
    _op('generate_diagnostic_confidentiality', 'Genera el documento de confidencialidad.', 'diagnostic-generate-confidentiality', 'POST', ('diagnostic_id',), 'write', **DIAGNOSTICS_BRIDGE_SCHEMAS['generate_diagnostic_confidentiality']),
    _op('render_diagnostic_confidentiality_pdf', 'Genera el acuerdo vigente como asset temporal.', 'diagnostic-download-confidentiality', path=('diagnostic_id',), **DIAGNOSTICS_BRIDGE_SCHEMAS['render_diagnostic_confidentiality_pdf']),
    _op('render_diagnostic_draft_confidentiality_pdf', 'Genera el borrador de confidencialidad como asset temporal.', 'diagnostic-download-draft-confidentiality', path=('diagnostic_id',), **DIAGNOSTICS_BRIDGE_SCHEMAS['render_diagnostic_draft_confidentiality_pdf']),
    _op('get_diagnostic_email_defaults', 'Obtiene defaults del correo diagnóstico.', 'diagnostic-email-defaults', path=('diagnostic_id',), **DIAGNOSTICS_BRIDGE_SCHEMAS['get_diagnostic_email_defaults']),
    _op('list_diagnostic_emails', 'Lista correos enviados para el diagnóstico.', 'list-diagnostic-emails', path=('diagnostic_id',), **DIAGNOSTICS_BRIDGE_SCHEMAS['list_diagnostic_emails']),
    _op('send_diagnostic_email', 'Envía un correo manual del diagnóstico con recipient_emails y cc_emails visibles (máximo 10 direcciones únicas).', 'send-diagnostic-email', 'POST', ('diagnostic_id',), 'sensitive', True, durable=True, **DIAGNOSTICS_BRIDGE_SCHEMAS['send_diagnostic_email']),
    _op('get_diagnostic_defaults', 'Obtiene defaults de diagnósticos.', 'diagnostic-defaults', **DIAGNOSTICS_BRIDGE_SCHEMAS['get_diagnostic_defaults']),
    _op('update_diagnostic_defaults', 'Actualiza defaults de diagnósticos.', 'diagnostic-defaults', 'PUT', risk='write', **DIAGNOSTICS_BRIDGE_SCHEMAS['update_diagnostic_defaults']),
    _op('reset_diagnostic_defaults', 'Restaura defaults de diagnósticos.', 'reset-diagnostic-defaults', 'POST', risk='sensitive', confirm=True, **DIAGNOSTICS_BRIDGE_SCHEMAS['reset_diagnostic_defaults']),
    # Additional modules, hour packages and financing.
    _op('get_additional_modules_catalog', 'Obtiene categorías, módulos y configuración comercial.', 'admin-additional-module-catalog', **ADDITIONAL_MODULES_BRIDGE_SCHEMAS['get_additional_modules_catalog']),
    _op('create_additional_module_category', 'Crea una categoría de módulos.', 'create-additional-module-category', 'POST', risk='write', **ADDITIONAL_MODULES_BRIDGE_SCHEMAS['create_additional_module_category']),
    _op('update_additional_module_category', 'Actualiza una categoría de módulos.', 'update-additional-module-category', 'PATCH', ('category_id',), 'write', **ADDITIONAL_MODULES_BRIDGE_SCHEMAS['update_additional_module_category']),
    _op('set_additional_module_category_status', 'Activa, archiva o restaura una categoría.', 'set-additional-module-category-status', 'POST', ('category_id', 'action'), 'write', **ADDITIONAL_MODULES_BRIDGE_SCHEMAS['set_additional_module_category_status']),
    _editorial_catalog_op('create_additional_module', 'Crea un módulo adicional bilingüe.', 'create-additional-module', AdditionalModuleAdminSerializer),
    _editorial_catalog_op('update_additional_module', 'Actualiza un módulo adicional.', 'update-additional-module', AdditionalModuleAdminSerializer, partial=True, path=('module_id',)),
    _op('set_additional_module_status', 'Activa, archiva o restaura un módulo.', 'set-additional-module-status', 'POST', ('module_id', 'action'), 'write', **ADDITIONAL_MODULES_BRIDGE_SCHEMAS['set_additional_module_status']),
    _op('reorder_additional_modules', 'Reordena categorías y módulos.', 'reorder-additional-module-catalog', 'POST', risk='write', **ADDITIONAL_MODULES_BRIDGE_SCHEMAS['reorder_additional_modules']),
    _op('list_additional_module_shares', 'Lista enlaces compartidos del catálogo.', 'admin-additional-module-shares', **ADDITIONAL_MODULES_BRIDGE_SCHEMAS['list_additional_module_shares']),
    _op('create_additional_module_share', 'Crea un enlace compartido del catálogo.', 'admin-additional-module-shares', 'POST', risk='write', **ADDITIONAL_MODULES_BRIDGE_SCHEMAS['create_additional_module_share']),
    _op('set_additional_module_share_status', 'Activa, archiva o restaura un enlace compartido.', 'set-additional-module-share-status', 'POST', ('share_uuid', 'action'), 'write', **ADDITIONAL_MODULES_BRIDGE_SCHEMAS['set_additional_module_share_status']),
    _op('update_additional_module_share', 'Muestra u oculta el video explicativo en un enlace compartido del catálogo (show_explainer_video).', 'update-additional-module-share', 'PATCH', ('share_uuid',), 'write', **ADDITIONAL_MODULES_BRIDGE_SCHEMAS['update_additional_module_share']),
    _op('get_explainer_video_settings', 'Obtiene si el catálogo y el Programa de Alianza muestran su video explicativo a los clientes.', 'explainer-video-settings'),
    _op('update_explainer_video_settings', 'Muestra u oculta el video explicativo del catálogo o del Programa de Alianza en la vista pública.', 'update-explainer-video-settings', 'PATCH', risk='write'),
    _op('render_additional_modules_pdf', 'Genera el catálogo de módulos como asset temporal.', 'admin-additional-module-catalog-pdf', 'POST', **ADDITIONAL_MODULES_BRIDGE_SCHEMAS['render_additional_modules_pdf']),
    _op('list_hour_packages', 'Lista paquetes de requerimientos y sus precios.', 'list-admin-hour-packages', **HOUR_PACKAGES_BRIDGE_SCHEMAS['list_hour_packages']),
    _op('get_hour_package', 'Abre un paquete de requerimientos.', 'retrieve-admin-hour-package', path=('package_id',), **HOUR_PACKAGES_BRIDGE_SCHEMAS['get_hour_package']),
    _editorial_catalog_op('create_hour_package', 'Crea un paquete de requerimientos.', 'create-hour-package', HourPackageCreateUpdateSerializer),
    _editorial_catalog_op('update_hour_package', 'Actualiza un paquete de requerimientos.', 'update-hour-package', HourPackageCreateUpdateSerializer, partial=True, path=('package_id',)),
    _op('delete_hour_package', 'Elimina un paquete de requerimientos permitido.', 'delete-hour-package', 'DELETE', ('package_id',), 'sensitive', True, **HOUR_PACKAGES_BRIDGE_SCHEMAS['delete_hour_package']),
    _op('get_hour_package_settings', 'Obtiene ajustes de paquetes de requerimientos.', 'hour-package-settings', **HOUR_PACKAGES_BRIDGE_SCHEMAS['get_hour_package_settings']),
    _op('update_hour_package_settings', 'Actualiza ajustes de paquetes de requerimientos.', 'update-hour-package-settings', 'PATCH', risk='write', **HOUR_PACKAGES_BRIDGE_SCHEMAS['update_hour_package_settings']),
    _op('restore_default_hour_packages', 'Restaura el catálogo inicial de paquetes.', 'restore-default-hour-packages', 'POST', risk='sensitive', confirm=True, **HOUR_PACKAGES_BRIDGE_SCHEMAS['restore_default_hour_packages']),
    _op('get_financing_program', 'Obtiene el Programa de Alianza: financiación, custodia, paquete mensual y exclusividad conceptual de Project App. sólo en la modalidad de cinco años.', 'public-financing-program', **PARTNERSHIP_BRIDGE_SCHEMAS['get_financing_program']),
    _op('render_financing_program_pdf', 'Genera el PDF del Programa de Alianza como asset temporal.', 'public-financing-program-pdf', **PARTNERSHIP_BRIDGE_SCHEMAS['render_financing_program_pdf']),
]


CONTENT_PARITY_TOOLS = [
    _op('duplicate_blog_post', 'Duplica un blog post como borrador.', 'duplicate-blog-post', 'POST', ('post_id',), 'write', **CONTENT_BRIDGE_SCHEMAS['duplicate_blog_post']),
    _op('publish_blog_to_linkedin', 'Publica el resumen del blog en LinkedIn.', 'publish-to-linkedin', 'POST', ('post_id',), 'sensitive', True, durable=True, **CONTENT_BRIDGE_SCHEMAS['publish_blog_to_linkedin']),
    _op('upload_blog_cover', 'Asigna un asset de portada al blog.', 'upload-blog-cover-image', 'POST', ('post_id',), 'write', assets={
        'asset_id': {'field': 'cover_image'},
    }, **CONTENT_BRIDGE_SCHEMAS['upload_blog_cover']),
    _op('list_portfolio_works', 'Lista trabajos administrables de portafolio.', 'list-admin-portfolio-works', **CONTENT_BRIDGE_SCHEMAS['list_portfolio_works']),
    _op('get_portfolio_work', 'Abre el contenido editable de un trabajo.', 'retrieve-admin-portfolio-work', path=('work_id',), **CONTENT_BRIDGE_SCHEMAS['get_portfolio_work']),
    _op('get_portfolio_template', 'Obtiene el template JSON de portafolio.', 'portfolio-json-template', **CONTENT_BRIDGE_SCHEMAS['get_portfolio_template']),
    _op('create_portfolio_work', 'Crea un trabajo de portafolio.', 'create-portfolio-work', 'POST', risk='write', **CONTENT_BRIDGE_SCHEMAS['create_portfolio_work']),
    _op('create_portfolio_from_json', 'Crea un trabajo desde el contrato JSON.', 'create-portfolio-work-from-json', 'POST', risk='write', **CONTENT_BRIDGE_SCHEMAS['create_portfolio_from_json']),
    _op('update_portfolio_work', 'Actualiza un trabajo de portafolio.', 'update-portfolio-work', 'PATCH', ('work_id',), 'write', **CONTENT_BRIDGE_SCHEMAS['update_portfolio_work']),
    _op('duplicate_portfolio_work', 'Duplica un trabajo como borrador.', 'duplicate-portfolio-work', 'POST', ('work_id',), 'write', **CONTENT_BRIDGE_SCHEMAS['duplicate_portfolio_work']),
    _op('delete_portfolio_work', 'Elimina un trabajo permitido.', 'delete-portfolio-work', 'DELETE', ('work_id',), 'sensitive', True, **CONTENT_BRIDGE_SCHEMAS['delete_portfolio_work']),
    _op('upload_portfolio_cover', 'Asigna un asset de portada al trabajo.', 'upload-portfolio-cover-image', 'POST', ('work_id',), 'write', assets={
        'asset_id': {'field': 'cover_image'},
    }, **CONTENT_BRIDGE_SCHEMAS['upload_portfolio_cover']),
    _op('list_qr_cards', 'Lista tarjetas QR.', 'list-admin-qr-cards', **CONTENT_BRIDGE_SCHEMAS['list_qr_cards']),
    _op('create_qr_card', 'Crea una tarjeta QR.', 'create-qr-card', 'POST', risk='write', **CONTENT_BRIDGE_SCHEMAS['create_qr_card']),
    _op('update_qr_card', 'Actualiza una tarjeta QR.', 'update-qr-card', 'PATCH', ('card_id',), 'write', **CONTENT_BRIDGE_SCHEMAS['update_qr_card']),
    _op('delete_qr_card', 'Elimina una tarjeta QR.', 'delete-qr-card', 'DELETE', ('card_id',), 'sensitive', True, **CONTENT_BRIDGE_SCHEMAS['delete_qr_card']),
    _op('list_linktrees', 'Lista Linktrees administrables.', 'list-admin-linktrees', **CONTENT_BRIDGE_SCHEMAS['list_linktrees']),
    _op('get_linktree', 'Abre un Linktree completo.', 'retrieve-admin-linktree', path=('linktree_id',), **CONTENT_BRIDGE_SCHEMAS['get_linktree']),
    _op('create_linktree', 'Crea un Linktree y sus botones; project permite asociarlo a un proyecto.', 'create-linktree', 'POST', risk='write', **CONTENT_BRIDGE_SCHEMAS['create_linktree']),
    _op('update_linktree', 'Actualiza un Linktree y sus botones; project asigna un proyecto y null lo desvincula.', 'update-linktree', 'PATCH', ('linktree_id',), 'write', **CONTENT_BRIDGE_SCHEMAS['update_linktree']),
    _op('delete_linktree', 'Elimina un Linktree.', 'delete-linktree', 'DELETE', ('linktree_id',), 'sensitive', True, **CONTENT_BRIDGE_SCHEMAS['delete_linktree']),
    _op('upload_linktree_logo', 'Asigna un logo JPG, PNG o WebP (máximo 5 MB) al Linktree.', 'upload-linktree-logo', 'POST', ('linktree_id',), 'write', assets={'asset_id': {'field': 'logo'}}, **CONTENT_BRIDGE_SCHEMAS['upload_linktree_logo']),
    _op('remove_linktree_logo', 'Elimina el logo personalizado del Linktree.', 'upload-linktree-logo', 'DELETE', ('linktree_id',), 'write', **CONTENT_BRIDGE_SCHEMAS['remove_linktree_logo']),
    _op('upload_linktree_avatar', 'Asigna un asset de avatar al Linktree.', 'upload-linktree-avatar', 'POST', ('linktree_id',), 'write', assets={
        'asset_id': {'field': 'avatar'},
    }, **CONTENT_BRIDGE_SCHEMAS['upload_linktree_avatar']),
]


_INCOME_PAYMENT_CONFIRMATION = _op(
    'get_income_payment_confirmation',
    'Indica a qué correo saldría la confirmación de pago de un ingreso, o por qué no puede salir.',
    'income-payment-confirmation', path=('record_id',),
)
_INCOME_PAYMENT_CONFIRMATION['input_schema'] = closed_object({
    'record_id': {
        'type': ['integer', 'string'],
        'description': 'Identificador del ingreso cuya confirmación de pago se consulta.',
    },
    'if_match': _INCOME_PAYMENT_CONFIRMATION['input_schema']['properties']['if_match'],
}, required=('record_id',))


LEDGER_PARITY_TOOLS = [
    _op('get_accounting_stats', 'Obtiene indicadores contables del año.', 'accounting-stats', **ACCOUNTING_LEDGER_BRIDGE_SCHEMAS['get_accounting_stats']),
    _op('duplicate_income_draft', 'Obtiene un borrador duplicado de un ingreso.', 'duplicate-income-draft', path=('record_id',), **ACCOUNTING_LEDGER_BRIDGE_SCHEMAS['duplicate_income_draft']),
    _op('suggest_income_period', 'Sugiere el siguiente período para un ingreso.', 'suggest-income-period', **ACCOUNTING_LEDGER_BRIDGE_SCHEMAS['suggest_income_period']),
    _INCOME_PAYMENT_CONFIRMATION,
    _op('bulk_assign_income_client', 'Asigna cliente a una selección de ingresos.', 'bulk-assign-income-client', 'POST', risk='sensitive', confirm=True, **ACCOUNTING_LEDGER_BRIDGE_SCHEMAS['bulk_assign_income_client']),
    _op('bulk_assign_income_project', 'Asigna proyecto a una selección de ingresos.', 'bulk-assign-income-project', 'POST', risk='sensitive', confirm=True, **ACCOUNTING_LEDGER_BRIDGE_SCHEMAS['bulk_assign_income_project']),
    _op('reorder_recurring_payments', 'Reordena pagos recurrentes.', 'reorder-recurring-payments', 'POST', risk='write', **ACCOUNTING_LEDGER_BRIDGE_SCHEMAS['reorder_recurring_payments']),
    _op('list_recurring_categories', 'Lista categorías de pagos recurrentes.', 'list-recurring-categories', **ACCOUNTING_LEDGER_BRIDGE_SCHEMAS['list_recurring_categories']),
    _op('create_recurring_category', 'Crea una categoría recurrente.', 'create-recurring-category', 'POST', risk='write', **ACCOUNTING_LEDGER_BRIDGE_SCHEMAS['create_recurring_category']),
    _op('update_recurring_category', 'Actualiza una categoría recurrente.', 'update-recurring-category', 'PATCH', ('category_id',), 'write', **ACCOUNTING_LEDGER_BRIDGE_SCHEMAS['update_recurring_category']),
    _op('delete_recurring_category', 'Elimina una categoría recurrente permitida.', 'delete-recurring-category', 'DELETE', ('category_id',), 'sensitive', True, **ACCOUNTING_LEDGER_BRIDGE_SCHEMAS['delete_recurring_category']),
    _op('reorder_recurring_categories', 'Reordena categorías recurrentes.', 'reorder-recurring-categories', 'POST', risk='write', **ACCOUNTING_LEDGER_BRIDGE_SCHEMAS['reorder_recurring_categories']),
    _op('list_accounting_change_logs', 'Lista la auditoría contable.', 'list-accounting-change-logs', **ACCOUNTING_LEDGER_BRIDGE_SCHEMAS['list_accounting_change_logs']),
    _op('get_accounting_history_counts', 'Obtiene conteos de tabs del historial contable.', 'accounting-history-tab-counts', 'POST', **ACCOUNTING_LEDGER_BRIDGE_SCHEMAS['get_accounting_history_counts']),
    _op('export_accounting_records', 'Genera una exportación filtrada como asset temporal.', 'export-accounting-records', **ACCOUNTING_LEDGER_BRIDGE_SCHEMAS['export_accounting_records']),
    _op('export_accounting_workbook', 'Genera el workbook contable como asset temporal.', 'export-accounting-workbook', **ACCOUNTING_LEDGER_BRIDGE_SCHEMAS['export_accounting_workbook']),
]


CYCLE_RECEIPT_SCHEMA = json.loads(json.dumps(writable_schema(CycleReceiptInput), default=float))
for field, description in {
    'advance_validity': 'Ampliar la vigencia al registrar un ciclo nuevo. También se admite un abono parcial.',
    'amount': 'Importe de dinero acreditado en COP.',
    'destination': 'Destino contable del dinero recibido.',
    'hosting_receipt': 'Emisor y folio de la acreditación o identificadores de sus asientos previos.',
    'income_id': 'Ingreso esperado del mismo cliente, proyecto y servicio.',
    'modality': 'Periodicidad que se registra en el histórico del pago.',
    'notes': 'Observaciones del pago de ciclo.',
    'paid_at': 'Fecha de recepción del dinero.',
    'period_from': 'Comienzo explícito para el cálculo de vigencia del ciclo.',
    'period_to': 'Destino contractual explícito de la vigencia.',
    'preview_hash': 'Versión devuelta por la revisión de este pago.',
    'request_id': 'UUID del intento, reutilizado si se reintenta.',
}.items():
    CYCLE_RECEIPT_SCHEMA['properties'][field]['description'] = description
FORECAST_CONFIRMATION_SCHEMA = {**writable_schema(NextIncomeInput), 'required': ['version']}
FORECAST_CONFIRMATION_SCHEMA['properties']['version']['description'] = 'Versión de la propuesta revisada.'
FORECAST_CONFIRMATION_SCHEMA['properties']['reference_income_id']['description'] = 'Ingreso del período de referencia.'

BILLING_PARITY_TOOLS = [
    # The three tools that email a collection account are durable: the client must
    # never receive one that a later failure leaves unsaved.
    _op('send_hosting_collection_account', 'Emite y envía el período revisado del servicio o documenta un pago acreditado.',
        'send-hosting-collection-account', 'POST', ('record_id',), 'sensitive', True,
        payload_schema=writable_schema(HostingAccountEmissionSerializer), durable=True),
    _op('get_hosting_receipt_options', 'Consulta los períodos, asientos y ciclos del hosting antes de acreditar un pago.',
        'hosting-cycle-receipt', path=('record_id',), query_schema=closed_object({}), envelope_aliases=False),
    _op('record_hosting_receipt', 'Revisa el comprobante con preview=1. Confirma con el preview_hash obtenido.',
        'hosting-cycle-receipt', 'POST', ('record_id',), 'sensitive', True, payload_schema=CYCLE_RECEIPT_SCHEMA,
        query_schema=closed_object({'preview': {'type': 'string', 'enum': ['1'], 'description': 'Solo revisar el pago.'}}),
        envelope_aliases=False),
    _op('preview_next_hosting_income', 'Consulta el siguiente ingreso esperado del calendario del servicio.',
        'hosting-next-income', path=('record_id',), query_schema=closed_object({
            'reference_income_id': {'type': 'integer', 'minimum': 1, 'description': 'Ingreso del período de referencia.'},
        }), envelope_aliases=False),
    _op('create_next_hosting_income', 'Confirma la versión revisada del próximo ingreso esperado.',
        'hosting-next-income', 'POST', ('record_id',), 'sensitive', True,
        payload_schema=FORECAST_CONFIRMATION_SCHEMA, query_schema=closed_object({}), envelope_aliases=False),
    _op('bulk_assign_hosting_client', 'Asigna cliente a una selección de hostings.', 'bulk-assign-hosting-client', 'POST', risk='sensitive', confirm=True, **ACCOUNTING_BILLING_BRIDGE_SCHEMAS['bulk_assign_hosting_client']),
    _op('bulk_assign_hosting_project', 'Asigna proyecto a una selección de hostings.', 'bulk-assign-hosting-project', 'POST', risk='sensitive', confirm=True, **ACCOUNTING_BILLING_BRIDGE_SCHEMAS['bulk_assign_hosting_project']),
    _op('list_hosting_cycles', 'Lista ciclos facturados de un hosting.', 'list-hosting-cycles', path=('record_id',), **ACCOUNTING_BILLING_BRIDGE_SCHEMAS['list_hosting_cycles']),
    _op('create_hosting_cycle', 'Registra un ciclo de hosting.', 'create-hosting-cycle', 'POST', ('record_id',), 'sensitive', True, **ACCOUNTING_BILLING_BRIDGE_SCHEMAS['create_hosting_cycle']),
    _op('delete_hosting_cycle', 'Elimina un ciclo de hosting permitido.', 'delete-hosting-cycle', 'DELETE', ('record_id', 'cycle_id'), 'sensitive', True, **ACCOUNTING_BILLING_BRIDGE_SCHEMAS['delete_hosting_cycle']),
    _op('list_collection_accounts', 'Lista cuentas de cobro con filtros del Panel.', 'list-collection-accounts', query_schema=COLLECTION_ACCOUNT_QUERY_SCHEMA),
    _op('get_collection_account', 'Abre una cuenta de cobro con su snapshot.', 'retrieve-collection-account', path=('doc_id',), query_schema=closed_object({})),
    _op('download_collection_account_pdf', 'Conserva el PDF inmutable como asset temporal.', 'collection-account-pdf', path=('doc_id',), **ACCOUNTING_BILLING_BRIDGE_SCHEMAS['download_collection_account_pdf']),
    _op('get_collection_account_next_number', 'Obtiene el siguiente consecutivo disponible.', 'collection-account-next-number', **ACCOUNTING_BILLING_BRIDGE_SCHEMAS['get_collection_account_next_number']),
    _op('preview_collection_account', 'Valida y previsualiza una cuenta sin emitirla.', 'preview-collection-account', 'POST', payload_schema=COLLECTION_ACCOUNT_CREATE_SCHEMA),
    _op('create_collection_account', 'Emite una cuenta de cobro y conserva su PDF inmutable.', 'create-collection-account', 'POST', risk='sensitive', confirm=True, payload_schema=COLLECTION_ACCOUNT_CREATE_SCHEMA, durable=True),
    _op('resend_collection_account', 'Reenvía una cuenta emitida usando el snapshot.', 'resend-collection-account', 'POST', ('doc_id',), 'sensitive', True, durable=True, **ACCOUNTING_BILLING_BRIDGE_SCHEMAS['resend_collection_account']),
    _op('mark_collection_account_paid', 'Marca una cuenta emitida como pagada.', 'mark-collection-account-paid', 'POST', ('doc_id',), 'sensitive', True, **ACCOUNTING_BILLING_BRIDGE_SCHEMAS['mark_collection_account_paid']),
    _op('cancel_collection_account', 'Anula una cuenta de cobro.', 'cancel-collection-account', 'POST', ('doc_id',), 'sensitive', True, **ACCOUNTING_BILLING_BRIDGE_SCHEMAS['cancel_collection_account']),
    _op('delete_collection_account_draft', 'Elimina una cuenta que aún sea borrador.', 'delete-collection-account', 'DELETE', ('doc_id',), 'sensitive', True, **ACCOUNTING_BILLING_BRIDGE_SCHEMAS['delete_collection_account_draft']),
    _op('list_accounting_email_logs', 'Lista correos contables y sus resultados.', 'list-accounting-email-log', **ACCOUNTING_BILLING_BRIDGE_SCHEMAS['list_accounting_email_logs']),
    _op('read_accounting_email_body', 'Abre el cuerpo de un correo contable.', 'accounting-email-log-body', path=('log_id',), **ACCOUNTING_BILLING_BRIDGE_SCHEMAS['read_accounting_email_body']),
    _op('retry_accounting_email', 'Reintenta un correo contable fallido.', 'retry-accounting-email-log', 'POST', ('log_id',), 'sensitive', True, durable=True, **ACCOUNTING_BILLING_BRIDGE_SCHEMAS['retry_accounting_email']),
    _op('get_accounting_settings_full', 'Obtiene configuración de recordatorios y agrupación.', 'get-accounting-settings', **ACCOUNTING_BILLING_BRIDGE_SCHEMAS['get_accounting_settings_full']),
    _op('update_accounting_settings_full', 'Actualiza configuración contable.', 'update-accounting-settings', 'PATCH', risk='write', **ACCOUNTING_BILLING_BRIDGE_SCHEMAS['update_accounting_settings_full']),
]


CARD_PARITY_TOOLS = [
    _op('list_credit_cards', 'Lista el catálogo de tarjetas de crédito.', 'list-credit-cards', **ACCOUNTING_CARDS_BRIDGE_SCHEMAS['list_credit_cards']),
    _op('get_credit_card', 'Abre una tarjeta de crédito.', 'retrieve-credit-card', path=('record_id',), **ACCOUNTING_CARDS_BRIDGE_SCHEMAS['get_credit_card']),
    _op('create_credit_card', 'Crea una tarjeta sin almacenar credenciales bancarias.', 'create-credit-card', 'POST', risk='write', **ACCOUNTING_CARDS_BRIDGE_SCHEMAS['create_credit_card']),
    _op('update_credit_card', 'Actualiza metadatos y cupo de una tarjeta.', 'update-credit-card', 'PATCH', ('record_id',), 'write', **ACCOUNTING_CARDS_BRIDGE_SCHEMAS['update_credit_card']),
    _op('delete_credit_card', 'Elimina una tarjeta permitida.', 'delete-credit-card', 'DELETE', ('record_id',), 'sensitive', True, **ACCOUNTING_CARDS_BRIDGE_SCHEMAS['delete_credit_card']),
    _op('create_statement_transaction_batch', 'Crea un lote de transacciones del extracto.', 'batch-create-statement-transactions', 'POST', ('record_id',), 'write', **ACCOUNTING_CARDS_BRIDGE_SCHEMAS['create_statement_transaction_batch']),
    _op('delete_statement_transaction', 'Elimina una transacción de un extracto abierto.', 'delete-statement-transaction', 'DELETE', ('record_id', 'tx_id'), 'sensitive', True, **ACCOUNTING_CARDS_BRIDGE_SCHEMAS['delete_statement_transaction']),
    _op('upload_statement_pdf', 'Adjunta un PDF validado al extracto.', 'upload-statement-pdf', 'POST', ('record_id',), 'write', assets={
        'asset_id': {'field': 'file', 'content_types': ['application/pdf']},
    }, **ACCOUNTING_CARDS_BRIDGE_SCHEMAS['upload_statement_pdf']),
    _op('delete_statement_pdf', 'Elimina el PDF adjunto de un extracto abierto.', 'delete-statement-pdf', 'DELETE', ('record_id',), 'sensitive', True, **ACCOUNTING_CARDS_BRIDGE_SCHEMAS['delete_statement_pdf']),
    _op('create_merchant_alias', 'Crea un alias de comercio.', 'create-merchant-alias', 'POST', risk='write', **ACCOUNTING_CARDS_BRIDGE_SCHEMAS['create_merchant_alias']),
    _op('learn_merchant_alias', 'Aprende un alias desde una transacción revisada.', 'learn-merchant-alias', 'POST', risk='write', **ACCOUNTING_CARDS_BRIDGE_SCHEMAS['learn_merchant_alias']),
    _op('resolve_merchant_aliases', 'Resuelve descriptores contra el catálogo de alias.', 'resolve-merchant-aliases', 'POST', **ACCOUNTING_CARDS_BRIDGE_SCHEMAS['resolve_merchant_aliases']),
]


def _ownership_defaults(handler, *, defaults=(('client_policy', 'abort_on_conflict'), ('portal_policy', 'abort'))):
    def wrapped(arguments):
        arguments = dict(arguments)
        nested = arguments.get('data')
        nested = nested if isinstance(nested, dict) else {}
        for name, value in defaults:
            if name not in arguments and name not in nested:
                arguments[name] = value
        return handler(arguments)
    return wrapped


for _tool in DOCUMENT_PARITY_TOOLS:
    if _tool['name'] in ('move_documents', 'update_folder'):
        _tool['handler'] = _ownership_defaults(_tool['handler'])
    if _tool['name'] == 'change_folder_client':
        _tool['handler'] = _ownership_defaults(_tool['handler'], defaults=(('portal_policy', 'abort'),))
    if _tool['name'] == 'move_documents':
        _tool['output_schema'] = {
            'type': 'object',
            'properties': {
                'ok': {'type': 'boolean'},
                'results': {'type': 'array', 'items': {
                    'type': 'object',
                    'properties': {
                        'id': {'type': 'integer'},
                        'status': {'type': 'string', 'enum': ['moved', 'unchanged', 'failed', 'aborted']},
                        'moved': {'type': 'boolean'},
                        'reason': {'type': ['string', 'object']},
                        'code': {'type': 'string'},
                        'message': {'type': 'string'},
                        'move_blockers': {'type': 'array', 'items': {'type': 'string'}},
                        'before': {'type': 'object'},
                        'after': {'type': 'object'},
                        'document': DOCUMENT_WRITE_SCHEMA,
                    },
                    'required': ['id', 'status', 'moved'],
                }},
            },
            'required': ['ok', 'results'],
        }
        _tool['annotations'] = {'readOnlyHint': False, 'destructiveHint': False, 'idempotentHint': True, 'openWorldHint': False}
    if _tool['name'] in ('duplicate_document', 'archive_document', 'unarchive_document'):
        _tool['output_schema'] = DOCUMENT_WRITE_SCHEMA
        _tool['description'] += ' Resumen por defecto; include_content=true añade markdown.'
