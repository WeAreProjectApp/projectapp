from content.mcp.requirement_calculator_tools import CALCULATOR_TOOLS, PROJECT_CALCULATOR_TOOLS
from content.mcp.package_tools import PACKAGE_GENERAL_TOOLS, PACKAGE_PROJECT_TOOLS
"""Single registry of MCP connector identities and ordered tool sources."""
from dataclasses import dataclass, replace
from procurement.mcp_tools import PROCUREMENT_TOOLS

from content.mcp import registry
from content.mcp.data_integrity_tools import DATA_INTEGRITY_TOOLS
from content.mcp.accounting_tools import ACCOUNTING_TOOLS
from content.mcp.building_on_demand_contract_tools import BUILDING_ON_DEMAND_CONTRACT_TOOLS
from content.mcp.building_on_demand_tools import BUILDING_ON_DEMAND_TOOLS
from content.mcp.building_with_us_tools import BUILDING_WITH_US_TOOLS
from content.mcp.consulting_tools import CONSULTING_TOOLS
from content.mcp.client_tools import CLIENT_TOOLS
from content.mcp.commercial_module_tools import (
    ADDITIONAL_MODULE_TOOLS,
    PARTNERSHIP_PROGRAM_TOOLS,
)
from content.mcp.common_tools import build_common_tools
from content.mcp.communication_tools import COMMUNICATION_TOOLS
from content.mcp.diagnostic_tools import DIAGNOSTIC_TOOLS
from content.mcp.document_thread_tools import DOCUMENT_THREAD_TOOLS
from content.mcp.document_tools import DOCUMENT_TOOLS
from content.mcp.expected_income_tools import EXPECTED_INCOME_TOOLS
from content.mcp.linkedin_tools import LINKEDIN_TOOLS
from content.mcp.linktree_template_tools import LINKTREE_TEMPLATE_TOOLS
from content.mcp.operation_catalogs import (
    BILLING_PARITY_TOOLS,
    CARD_PARITY_TOOLS,
    COMMERCIAL_PARITY_TOOLS,
    COMMUNICATION_EMAIL_TOOLS,
    CONTENT_PARITY_TOOLS,
    DOCUMENT_PARITY_TOOLS,
    LEDGER_PARITY_TOOLS,
    OPERATIONS_TOOLS,
    PROJECT_TOOLS,
)
from content.mcp.access_tools import ACCESS_TOOLS
from content.mcp.hosting_control_tools import HOSTING_CONTROL_TOOLS
from content.mcp.platform_billing_tools import PLATFORM_BILLING_TOOLS
from content.mcp.platform_secure_link_tools import PLATFORM_SECURE_LINK_TOOLS
from content.mcp.proposal_document_review import REVIEW_INSTRUCTIONS as PROPOSAL_REVIEW_INSTRUCTIONS
from content.mcp.proposal_formalization_tools import PROPOSAL_FORMALIZATION_TOOLS
from content.mcp.proposal_operations import PROPOSAL_PARITY_TOOLS
from content.mcp.proposal_requirements_guide_tools import PROPOSAL_GUIDE_TOOLS
from content.mcp.proposal_tools import PROPOSAL_TOOLS
from content.mcp.secure_link_tools import SECURE_LINK_TOOLS
from content.mcp.secure_link_folder_tools import SECURE_LINK_FOLDER_TOOLS
from content.mcp.task_tools import TASK_TOOLS
from content.mcp.tools import BLOG_TOOLS
from content.mcp.video_tools import BUILDING_ON_DEMAND_VIDEO_TOOLS, PROPOSAL_VIDEO_TOOLS
from content.mcp.module_catalog import SECTION_NOTES
from content.mcp.section_tools import (
    OFFERING_SECTION_TOOLS, PROGRAM_SECTION_TOOLS,
)


BASE = (
    'Usa tools/list o describe_capabilities para conocer las acciones de este '
    'conector: ambos publican el mismo esquema y respetan el alcance de tu '
    'credencial. Envía sólo los argumentos que declara cada esquema.'
)
CONFIRMATION_NOTICE = (
    'Las acciones con requires_confirmation=true devuelven primero una vista '
    'previa con confirmation_id: ejecútala con confirm_action o descártala '
    'con cancel_action.'
)
DIRECT_EXECUTION_NOTICE = (
    'Este conector está en retirada. Migra al conector {canonical_area}. '
    'Las acciones sensibles conservan la vista previa y se confirman aquí '
    'con confirm_action o se descartan con cancel_action.'
)
UPLOAD_NOTICE = (
    'Para adjuntar un archivo, inicia begin_upload, transfiere sus bytes '
    'mediante PUT a la upload_url firmada o mediante upload_asset_chunk, '
    'valida la carga con complete_upload y envía el asset_id resultante a la '
    'acción que lo usa; abort_upload cancela una carga aún no consumida.'
)
ACCOUNTING_NOTE = (
    'Los recurrentes (recurring) son gastos periódicos y suscripciones que la '
    'empresa paga, no ingresos. Los ingresos (income) usan kind expected '
    '(por cobrar), liquid (recibido) o lost (perdido).'
    ' Para abonar uno o varios esperados sin emitir cuenta usa bulk_settle_incomes; '
    'settle_income y bulk_settle_incomes comparten deducciones y participaciones. Usa preview_income_settlement antes de registrar. Para corregir '
    'todo el abono usa update_income_abono y para deshacerlo delete_income_abono, '
    'con record_id del movimiento de bolsillo, consultable en get_pocket. Para consultar, corregir o revertir cualquier liquidación, incluso sin bolsillo, usa get_income_settlement, update_income_settlement y reverse_income_settlement con settlement_id.'
)


@dataclass(frozen=True)
class ConnectorSpec:
    slug: str
    version: str
    sources: tuple[list[dict], ...]
    compatibility: bool = False
    uploads: bool = False
    confirm_sensitive: bool = False
    canonical_area: str = ''
    notes: tuple[str, ...] = ()
    module_id: str = ''

    @property
    def server_name(self):
        return f'projectapp-{self.slug}-mcp'

    @property
    def server_info(self):
        return {'name': self.server_name, 'version': self.version}

    @property
    def instructions(self):
        parts = [BASE]
        if any(tool.get('requires_confirmation') for tool in TOOLS_BY_SLUG[self.slug]):
            parts.append(CONFIRMATION_NOTICE)
        if self.compatibility:
            parts.append(DIRECT_EXECUTION_NOTICE.format(canonical_area=self.canonical_area))
        if self.uploads:
            parts.append(UPLOAD_NOTICE)
        parts.extend(self.notes)
        return ' '.join(parts)


def accounting_area(area):
    invalid = [
        tool['name'] for tool in ACCOUNTING_TOOLS
        if tool.get('area') not in {'ledger', 'billing', 'cards'}
    ]
    if invalid:
        raise RuntimeError(f'Invalid MCP accounting areas: {", ".join(invalid)}')
    return [tool for tool in ACCOUNTING_TOOLS if tool['area'] == area]


SOURCE_CONNECTORS: dict[str, ConnectorSpec] = {
    'procurement': ConnectorSpec('procurement', '1.0.0', (PROCUREMENT_TOOLS,), confirm_sensitive=True,
        notes=('Contratación estatal interna: sin IA ni acceso a buzones. El asistente externo aporta el análisis y usa owner_id para las búsquedas y clasificaciones personales. Palabras clave O UNSPSC; los demás filtros se combinan con Y.',)),

    'data-integrity': ConnectorSpec('data-integrity', '1.0.1', (DATA_INTEGRITY_TOOLS,), confirm_sensitive=True),
    'blog': ConnectorSpec(
        'blog', '1.1.0', (BLOG_TOOLS,),
        compatibility=True, canonical_area='content',
    ),
    'documents': ConnectorSpec(
        'documents', '7.2.0',
        (DOCUMENT_TOOLS, DOCUMENT_THREAD_TOOLS, DOCUMENT_PARITY_TOOLS),
        uploads=True, confirm_sensitive=True,
        notes=(
            'Los contratos de programa permiten editar contenido y presentación con if_match y change_note. '
            'Los otros espejos contractuales son de solo lectura; ninguno se mueve. Revisa editable, movable y move_blockers antes de '
            'editar o mover.',
        ),
    ),
    'clients': ConnectorSpec(
        'clients', '1.1.0', (CLIENT_TOOLS,),
        compatibility=True, canonical_area='commercial',
    ),
    'communications': ConnectorSpec(
        'communications', '2.2.0',
        (COMMUNICATION_TOOLS, COMMUNICATION_EMAIL_TOOLS, SECURE_LINK_TOOLS, SECURE_LINK_FOLDER_TOOLS,
         PLATFORM_SECURE_LINK_TOOLS),
        uploads=True, confirm_sensitive=True,
    ),
    'tasks': ConnectorSpec(
        'tasks', '2.1.0', (TASK_TOOLS,), confirm_sensitive=True,
    ),
    'accounting': ConnectorSpec(
        'accounting', '1.4.1', (ACCOUNTING_TOOLS, EXPECTED_INCOME_TOOLS),
        compatibility=True,
        canonical_area='accounting-ledger, accounting-billing o accounting-cards',
        notes=(ACCOUNTING_NOTE,),
    ),
    'diagnostics': ConnectorSpec(
        'diagnostics', '1.1.0', (DIAGNOSTIC_TOOLS,),
        compatibility=True, canonical_area='commercial',
    ),
    'proposals': ConnectorSpec(
        'proposals', '5.0.0',
        (PROPOSAL_TOOLS, PROPOSAL_PARITY_TOOLS, PROPOSAL_VIDEO_TOOLS,
         PROPOSAL_FORMALIZATION_TOOLS, PROPOSAL_GUIDE_TOOLS),
        uploads=True, confirm_sensitive=True, notes=(PROPOSAL_REVIEW_INSTRUCTIONS,),
    ),
    'linkedin-personal': ConnectorSpec(
        'linkedin-personal', '1.1.0', (LINKEDIN_TOOLS,),
        compatibility=True, canonical_area='content',
    ),
    'operations': ConnectorSpec('operations', '2.2.0', (OPERATIONS_TOOLS,)),
    'building-with-us': ConnectorSpec(
        'building-with-us', '2.0.0', (BUILDING_WITH_US_TOOLS,), confirm_sensitive=True,
    ),
    'building-on-demand': ConnectorSpec(
        'building-on-demand', '3.0.0',
        (BUILDING_ON_DEMAND_TOOLS, BUILDING_ON_DEMAND_CONTRACT_TOOLS, BUILDING_ON_DEMAND_VIDEO_TOOLS),
        uploads=True, confirm_sensitive=True,
        notes=('Células de Building on Demand reúne programa, economía, contrato y video por idioma; el conector canónico es Programas (programs).',),
    ),
    'partnership-program': ConnectorSpec(
        'partnership-program', '3.0.0', (PARTNERSHIP_PROGRAM_TOOLS,),
        uploads=True, confirm_sensitive=True,
    ),
    'additional-modules': ConnectorSpec(
        'additional-modules', '3.0.0', (ADDITIONAL_MODULE_TOOLS,),
        uploads=True, confirm_sensitive=True,
    ),
    'commercial': ConnectorSpec(
        'commercial', '5.1.0',
        (CLIENT_TOOLS, PROPOSAL_TOOLS, DIAGNOSTIC_TOOLS, COMMERCIAL_PARITY_TOOLS, CONSULTING_TOOLS, CALCULATOR_TOOLS, PACKAGE_GENERAL_TOOLS,
         PROPOSAL_VIDEO_TOOLS, PROPOSAL_FORMALIZATION_TOOLS, PROPOSAL_GUIDE_TOOLS,
         [tool for tool in ADDITIONAL_MODULE_TOOLS + PARTNERSHIP_PROGRAM_TOOLS
          if tool['name'] not in {existing['name'] for existing in COMMERCIAL_PARITY_TOOLS}]),
        uploads=True, confirm_sensitive=True, notes=(SECTION_NOTES['commercial'],),
    ),
    'offerings': ConnectorSpec(
        'offerings', '0.0.0',
        (ADDITIONAL_MODULE_TOOLS, [tool for tool in COMMERCIAL_PARITY_TOOLS
                                 if 'hour_package' in tool['name']], OFFERING_SECTION_TOOLS),
        uploads=True, confirm_sensitive=True, notes=(SECTION_NOTES['offerings'],),
    ),
    'programs': ConnectorSpec(
        'programs', '1.0.0', (PROGRAM_SECTION_TOOLS,),
        uploads=True, confirm_sensitive=True, notes=(SECTION_NOTES['programs'],),
    ),
    'projects': ConnectorSpec(
        'projects', '3.4.0', (PROJECT_TOOLS, ACCESS_TOOLS, PROJECT_CALCULATOR_TOOLS, HOSTING_CONTROL_TOOLS, PACKAGE_PROJECT_TOOLS), uploads=True,
    ),
    'content': ConnectorSpec(
        'content', '2.1.1',
        (BLOG_TOOLS, LINKEDIN_TOOLS, CONTENT_PARITY_TOOLS, LINKTREE_TEMPLATE_TOOLS),
        uploads=True, confirm_sensitive=True,
    ),
    'accounting-ledger': ConnectorSpec(
        'accounting-ledger', '2.4.1', (accounting_area('ledger'), LEDGER_PARITY_TOOLS, EXPECTED_INCOME_TOOLS),
        confirm_sensitive=True, notes=(ACCOUNTING_NOTE,),
    ),
    'accounting-billing': ConnectorSpec(
        'accounting-billing', '2.1.1',
        (accounting_area('billing'), BILLING_PARITY_TOOLS, PLATFORM_BILLING_TOOLS),
        confirm_sensitive=True,
    ),
    'accounting-cards': ConnectorSpec(
        'accounting-cards', '2.1.1', (accounting_area('cards'), CARD_PARITY_TOOLS),
        uploads=True, confirm_sensitive=True,
    ),
}


EDITORIAL_NOTICE = (
    'Formato editorial: Visual y Fuente comparten una sola fuente markdown_html_v1. '
    'Usa Markdown para negrita, listas y tablas, y HTML limitado para color '
    '(span style="color:…"), resaltado (mark style="background-color:…") y '
    'alineación (p/h1–h6/td/th style="text-align:left|center|right|justify"). '
    'Declara text_formats con JSON Pointers relativos al objeto propietario; '
    'los objetos de contenido JSON admiten mapas locales, incluso por elemento. '
    'Los campos nativos markdown/content_markdown usan esta gramática directamente. '
    'WhatsApp usa whatsapp_v1 y su sintaxis propia, sin tablas, color ni alineación. '
    'Omitir el mapa conserva el formato existente; plain conserva texto literal. '
    'HTML o estilos fuera de la gramática se rechazan; consulta docs/EDITORIAL_FORMAT.md.'
)
for _editorial_slug in ('blog', 'documents', 'communications', 'diagnostics', 'proposals',
                        'building-with-us', 'building-on-demand', 'additional-modules',
                        'commercial', 'offerings', 'programs', 'content'):
    SOURCE_CONNECTORS[_editorial_slug] = replace(
        SOURCE_CONNECTORS[_editorial_slug],
        notes=(*SOURCE_CONNECTORS[_editorial_slug].notes, EDITORIAL_NOTICE),
    )


SOURCE_CONNECTORS['commercial'] = replace(
    SOURCE_CONNECTORS['commercial'],
    notes=(*SOURCE_CONNECTORS['commercial'].notes, PROPOSAL_REVIEW_INSTRUCTIONS),
)


# Preserve pre-consolidation catalogs for existing scoped credentials.
from content.mcp.consolidation import build_catalogs  # noqa: E402

PRE_SPLIT_TOOLS_BY_SLUG = {}
CONNECTORS, TOOLS_BY_SLUG, LEGACY_TOOLS_BY_SLUG = build_catalogs(
    SOURCE_CONNECTORS, replace, build_common_tools, pre_split=PRE_SPLIT_TOOLS_BY_SLUG,
)


def tools_for_credential(slug, credential):
    if credential is not None and credential.connector.retired_at:
        return []
    if credential is not None and getattr(credential, 'catalog', '') == 'pre_split':
        return PRE_SPLIT_TOOLS_BY_SLUG[slug]
    if credential is not None and getattr(credential, 'catalog', '') == 'legacy':
        return LEGACY_TOOLS_BY_SLUG[slug]
    from content.mcp.module_catalog import FINANCIAL_PROJECT_TOOLS

    public = TOOLS_BY_SLUG[slug]
    # New section credentials cannot execute tools that moved elsewhere through
    # the hidden-alias compatibility path. Old credentials have their own catalog.
    if slug in {'commercial', 'projects', 'data-integrity'}:
        return public
    if credential is not None and credential.connector.aliases_retired_at:
        return public
    names = {tool['name'] for tool in public}
    aliases = [
        {**tool, '_hidden': True}
        for tool in LEGACY_TOOLS_BY_SLUG[slug]
        if tool['name'] not in names
        and not (slug == 'projects' and tool['name'] in FINANCIAL_PROJECT_TOOLS)
    ]
    return [*public, *aliases]
