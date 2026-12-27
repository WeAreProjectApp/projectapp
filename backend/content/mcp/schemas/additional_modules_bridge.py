"""What each tool of the additional-module catalog takes: the fields that its Panel view reads, and no others."""
from content.mcp.schema_policy import closed_object
from content.mcp.schemas.panel_inputs import choice, flag, number, numbers, reads, text, writes

_CATEGORY = {
    'slug': text('Identificador público único de la categoría: letras, números, guiones y guiones bajos.', maxLength=140),
    'name_es': text('Nombre visible en español.', minLength=1, maxLength=160),
    'name_en': text('Nombre visible en inglés.', minLength=1, maxLength=160),
}
_CATEGORY_ID = {'description': 'Id de la categoría, de get_additional_modules_catalog.'}
_MODULE_ID = {'description': 'Id del módulo, de get_additional_modules_catalog.'}
_SHARE_UUID = {'format': 'uuid', 'description': 'uuid del enlace compartido, de list_additional_module_shares.'}
_LANGUAGE = choice('Idioma del catálogo.', 'es', 'en', default='es')

ADDITIONAL_MODULES_BRIDGE_SCHEMAS = {
    'get_additional_modules_catalog': reads(),
    'create_additional_module_category': writes(_CATEGORY, ('slug', 'name_es', 'name_en')),
    'update_additional_module_category': writes(_CATEGORY, category_id=_CATEGORY_ID),
    'set_additional_module_category_status': writes(category_id=_CATEGORY_ID, action=choice(
        'retire la saca del catálogo, si no le quedan módulos activos; restore la vuelve a mostrar.', 'retire', 'restore',
    )),
    'set_additional_module_status': writes(module_id=_MODULE_ID, action=choice(
        'retire lo saca del catálogo; restore lo vuelve a mostrar, si su categoría está activa.', 'retire', 'restore',
    )),
    'reorder_additional_modules': writes({
        'revision': text('revision de get_additional_modules_catalog. Si el catálogo cambió desde entonces, no se reordena nada.', minLength=1),
        'category_ids': numbers('Todas las categorías, en el orden en que se muestran.'),
        'module_groups': {
            'type': 'array',
            'items': closed_object({
                'category_id': {'type': 'integer', 'minimum': 1},
                'module_ids': {'type': 'array', 'items': {'type': 'integer', 'minimum': 1}},
            }, ('category_id', 'module_ids')),
            'description': 'Un grupo por cada categoría con todos sus módulos en orden; un módulo cambia de categoría si se lo pone en otro grupo.',
        },
    }, ('revision', 'category_ids', 'module_groups')),
    'list_additional_module_shares': reads(),
    'create_additional_module_share': writes({
        'recipient_label': text('Para quién es el enlace; sale en la portada de su PDF.', minLength=1, maxLength=255),
        'client_id': number('Id del perfil del cliente al que se le comparte; null u omitido si no es un cliente.', type=['integer', 'null']),
        'language': _LANGUAGE,
        'selected_module_ids': numbers('Módulos activos que muestra el enlace, sin repetir. Después no se pueden cambiar.', minItems=1, uniqueItems=True),
        'show_explainer_video': flag('Muestra el video explicativo en el enlace.', default=True),
    }, ('recipient_label', 'selected_module_ids')),
    'set_additional_module_share_status': writes(share_uuid=_SHARE_UUID, action=choice(
        'revoke deja de mostrar el enlace; restore lo vuelve a abrir.', 'revoke', 'restore',
    )),
    'update_additional_module_share': writes({
        'show_explainer_video': flag('Muestra u oculta el video explicativo en este enlace.'),
    }, ('show_explainer_video',), share_uuid=_SHARE_UUID),
    'render_additional_modules_pdf': writes({
        'language': _LANGUAGE,
        'recipient_label': text('Para quién es el PDF; omitido, sale sin destinatario.', maxLength=255),
        'module_ids': numbers('Módulos activos que incluye el PDF, sin repetir.', minItems=1, uniqueItems=True),
    }, ('module_ids',)),
}
