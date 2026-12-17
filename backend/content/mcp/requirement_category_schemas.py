"""Shared, closed input contracts for classification tools."""


def obj(fields, *required):
    value = {'type': 'object', 'properties': fields, 'additionalProperties': False}
    if required:
        value['required'] = list(required)
    return value


def string(label):
    return {'type': 'string', 'description': label}


def number(label):
    return {'type': 'integer', 'minimum': 1, 'description': label}


def flag(label):
    return {'type': 'boolean', 'description': label}


def many(label, item):
    return {'type': 'array', 'items': item, 'description': label}


PAIR = obj({'category': string('Clave de categoría.'), 'subcategory': string('Clave de subcategoría.')},
           'category', 'subcategory')
QUERY = {
    'phase_id': number('Fase o todas si se omite.'), 'stage_id': number('Etapa autorizada.'),
    'group_by': string('stage o clave de categoría.'),
    'subcategories': many('Unión por eje, intersección entre ejes.', PAIR),
    'status': many('Estados de validación.', string('Estado.')), 'text': string('Buscar texto de la guía.'),
    'uncategorized': flag('Sin clasificación en el eje.'), 'page': number('Página desde 1.'),
    'page_size': {**number('Resultados por página.'), 'maximum': 100},
    'client_preview': flag('Ocultar categorías internas.'),
}
CONTROL = {
    'if_match': string('categories_etag del catálogo vigente.'),
    'request_id': string('Identificador estable del intento.'),
    'confirm': flag('Confirmar una vista previa revisada.'),
}
MANAGE = {
    **CONTROL,
    'action': {**string('Operación de catálogo.'), 'enum': ['seed', 'upsert', 'merge']},
    'template': string('default si el catálogo está vacío.'),
    'category': string('Clave de la categoría en una fusión.'),
    'from': string('Clave de origen.'), 'into': string('Clave de destino.'),
    'preview_hash': string('Huella de la vista previa de fusión o archivo.'),
    'entries': many('Categorías o subcategorías ordenadas.', obj({
        'key': string('Clave estable.'), 'category': string('Clave del padre si es una subcategoría.'),
        'name': string('Etiqueta de respaldo.'),
        'name_es': string('Nombre en español.'), 'name_en': string('Nombre en inglés.'),
        'description': string('Descripción de la categoría o subcategoría.'),
        'aliases': many('Sinónimos.', string('Alias.')),
        'order': {'type': 'integer', 'minimum': 0}, 'archived': flag('Archivar o restaurar.'),
        'client_visible': flag('Visible para el cliente.'), 'required': flag('Exigir al publicar.'),
        'selection': {**string('Cardinalidad.'), 'enum': ['single', 'multiple']},
        'derive_from': {**string('Sugerencias.'), 'enum': ['', 'role_labels', 'module_labels', 'scope_items']},
    }, 'key')),
}


def assignment(discovery):
    field = 'req_id' if discovery else 'delivery_requirement_id'
    return {
        **CONTROL,
        'complete': flag('Validar obligatoriedad.'), 'accept_suggestions': flag('Aceptar derivaciones revisadas.'),
        'assignments': many('Operaciones por requerimiento.', obj({
            field: string('REQ de origen.') if discovery else number('Requerimiento de entrega.'),
            'mode': {**string('Operación.'), 'enum': ['add', 'remove', 'replace']},
            'categories': many('Pares del catálogo.', PAIR),
        }, field, 'mode', 'categories')),
    }


LINK = {
    **obj({'source_etag': string('ETag del origen.'), 'target_etag': string('ETag del destino.'),
           'preview_hash': string('Huella de la previa.'), 'strategy': {**string('Conservar destino.'), 'enum': ['keep_target']},
           'confirm': flag('Confirmación expresa.')}, 'source_etag', 'target_etag', 'preview_hash', 'strategy', 'confirm'),
    'description': 'Confirmación de preview_requirement_catalog_merge.',
}
