"""Dedicated connectors share the existing Panel operations and domain rules."""
from content.mcp.operation_catalogs import COMMERCIAL_PARITY_TOOLS, _op
from content.mcp.schemas.partnership_bridge import PARTNERSHIP_BRIDGE_SCHEMAS
from content.mcp.video_tools import video_tools

ADDITIONAL_MODULE_TOOLS = [
    tool for tool in COMMERCIAL_PARITY_TOOLS
    if 'additional_module' in tool['name']
] + video_tools('additional-modules')

PARTNERSHIP_PROGRAM_TOOLS = [
    tool for tool in COMMERCIAL_PARITY_TOOLS
    if tool['name'] in ('get_financing_program', 'render_financing_program_pdf')
] + [
    _op('get_partnership_settings', 'Consulta la política vigente, revisiones y condiciones del Programa de Alianza.', 'financing-settings', **PARTNERSHIP_BRIDGE_SCHEMAS['get_partnership_settings']),
    _op('publish_partnership_policy', 'Publica una nueva revisión de política sin cambiar acuerdos históricos.', 'financing-settings', 'POST', risk='sensitive', confirm=True, **PARTNERSHIP_BRIDGE_SCHEMAS['publish_partnership_policy']),
    _op('list_partnership_agreements', 'Lista acuerdos con búsqueda, filtros, paginación e historial de archivados.', 'financing-agreement-list', **PARTNERSHIP_BRIDGE_SCHEMAS['list_partnership_agreements']),
    _op('create_partnership_agreement', 'Crea un acuerdo borrador usando la política vigente.', 'financing-agreement-list', 'POST', risk='write', **PARTNERSHIP_BRIDGE_SCHEMAS['create_partnership_agreement']),
    _op('get_partnership_agreement', 'Consulta el acuerdo, su calendario, documentos e historial.', 'financing-agreement-detail', path=('agreement_id',), **PARTNERSHIP_BRIDGE_SCHEMAS['get_partnership_agreement']),
    _op('update_partnership_agreement', 'Edita un acuerdo borrador con las validaciones del Panel.', 'financing-agreement-detail', 'PATCH', ('agreement_id',), 'write', **PARTNERSHIP_BRIDGE_SCHEMAS['update_partnership_agreement']),
    _op('list_partnership_templates', 'Consulta las plantillas versionadas disponibles para acuerdos.', 'financing-agreement-templates', **PARTNERSHIP_BRIDGE_SCHEMAS['list_partnership_templates']),
    _op('get_partnership_client_context', 'Consulta datos del cliente necesarios para preparar un acuerdo.', 'financing-client-context', **PARTNERSHIP_BRIDGE_SCHEMAS['get_partnership_client_context']),
    _op('render_partnership_agreement_pdf', 'Genera el borrador del acuerdo como PDF temporal descargable.', 'financing-agreement-draft-pdf', path=('agreement_id',), **PARTNERSHIP_BRIDGE_SCHEMAS['render_partnership_agreement_pdf']),
    _op('download_partnership_signed_pdf', 'Descarga el documento firmado del acuerdo como archivo temporal.', 'financing-agreement-signed-pdf', path=('agreement_id',), **PARTNERSHIP_BRIDGE_SCHEMAS['download_partnership_signed_pdf']),
    _op('transition_partnership_agreement', 'Ejecuta mark-ready, reopen, complete, cancel, archive, restore, create-second-cycle o apply-current-policy; conserva las reglas e historial del Panel.', 'financing-agreement-action', 'POST', ('agreement_id', 'action'), 'sensitive', True, **PARTNERSHIP_BRIDGE_SCHEMAS['transition_partnership_agreement']),
    _op('upload_partnership_signed_pdf', 'Registra el PDF firmado mediante un asset_id previamente completado; usa action=upload-signed.', 'financing-agreement-action', 'POST', ('agreement_id', 'action'), 'sensitive', True, assets={'asset_id': {'field': 'signed_document', 'content_types': ['application/pdf']}}, **PARTNERSHIP_BRIDGE_SCHEMAS['upload_partnership_signed_pdf']),
] + video_tools('financing')
