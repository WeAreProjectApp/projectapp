"""MCP access to the proposal editors' authoring guides and version history."""

import json
from hashlib import sha256

from content.mcp.actor import mcp_actor
from content.mcp.context import current_mcp_context
from content.mcp.protocol import ToolError
from content.mcp.schema_policy import closed_object
from content.services import proposal_requirements_guide as guide

REQUIREMENTS_GUIDE_TOOL = 'get_requirements_discovery_guide'
EDITOR_GUIDE_TOOL = 'get_proposal_editor_guide'
_EDITOR_DOCUMENTS = ('commercial', 'technical')
_LANGUAGE = {
    'type': 'string', 'enum': ['es', 'en'], 'default': 'es',
    'description': 'Idioma de la guía o del contenido que se edita.',
}
_MATCH = {'type': 'string', 'minLength': 1, 'description': 'ETag vigente devuelto por la consulta de la guía.'}
_NOTE = {'type': 'string', 'minLength': 1, 'maxLength': 4000, 'description': 'Motivo que se registra en el historial.'}
_VERSION = {'type': 'integer', 'minimum': 1, 'description': 'Identificador de una versión de la guía.'}
_TEXT = {'type': 'string', 'minLength': 1, 'maxLength': guide.MAX_GUIDE_TEXT}
_LOCALIZED = {
    'oneOf': [
        _TEXT,
        {
            **closed_object({
                'es': {**_TEXT, 'description': 'Contenido en español.'},
                'en': {**_TEXT, 'description': 'Contenido en inglés.'},
            }),
            'minProperties': 1,
        },
    ],
}
_CHANGE_SCHEMA = closed_object({
    'lang': _LANGUAGE, 'if_match': _MATCH, 'change_note': _NOTE,
    'prompt': {**_LOCALIZED, 'description': 'Prompt en lang, o un objeto con es y en.'},
    'template': {**_LOCALIZED, 'description': 'Plantilla Markdown válida en lang, o un objeto con es y en.'},
    'schema': {
        'type': 'object', 'additionalProperties': True,
        'description': 'Esquema obtenido de la guía. Edita x-markdown-grammar. El servidor deriva y comprueba sus campos.',
        'x-mcp-open-reason': 'La gramática y el esquema derivado se verifican en el servidor.',
    },
}, required=['if_match', 'change_note'])
_CHANGE_SCHEMA.update({
    'if': {'not': {'required': ['prompt']}},
    'then': {
        'if': {'not': {'required': ['schema']}},
        'then': {'required': ['template']},
    },
})


def _run(fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except guide.GuideError as exc:
        raise ToolError(str(exc), code=exc.code, details=exc.details) from exc


def _requirements(arguments):
    return _run(guide.read_guide, arguments.get('lang', 'es'))


def _editor(arguments):
    from content.mcp.proposal_tools import get_proposal_template

    document = arguments.get('document')
    if document not in _EDITOR_DOCUMENTS:
        raise ToolError('Usa commercial o technical en document.')
    lang = _run(guide.language, arguments.get('lang', 'es'))
    defaults = get_proposal_template({'lang': lang})['template']
    if document == 'commercial':
        template = {key: value for key, value in defaults.items() if key != 'technicalDocument'}
    else:
        template = {'technicalDocument': defaults['technicalDocument']}
    payload = {
        'document': document, 'lang': lang,
        'prompt': guide.editor_prompt(document),
        'template': template, 'version': 1,
        'updated_at': guide.DEFAULT_DATE.isoformat(),
    }
    value = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(',', ':'))
    return {**payload, 'etag': sha256(value.encode('utf-8')).hexdigest()}


def _versions(arguments):
    return _run(guide.list_versions, mcp_actor(), **arguments)


def _preview(arguments, *, restore=False):
    return {
        'summary': 'Crea una nueva versión de la guía del levantamiento.',
        **_run(guide.preview, arguments, actor=mcp_actor(), restore=restore),
    }


def _apply(arguments, *, restore=False):
    context = current_mcp_context()
    if context is None or not context.confirmation_bypass:
        raise ToolError('La operación requiere confirm_action.', code='CONFIRMATION_REQUIRED')
    return _run(guide.apply, arguments, actor=mcp_actor(), credential=context.credential, restore=restore)


def _sensitive(name, description, schema, *, restore=False):
    return {
        'name': name, 'description': description, 'risk': 'sensitive',
        'requires_confirmation': True, 'strict_arguments': True, 'input_schema': schema,
        'impact_builder': lambda arguments: _preview(arguments, restore=restore),
        'etag_resolver': guide.resource_etags,
        'handler': lambda arguments: _apply(arguments, restore=restore),
    }


PROPOSAL_GUIDE_TOOLS = [
    {
        'name': REQUIREMENTS_GUIDE_TOOL,
        'description': (
            'Lee el prompt vigente del Panel, el JSON Schema, la gramática exacta, una plantilla válida '
            'con rol y flujo, y el ETag de la guía de levantamiento en es o en.'
        ),
        'risk': 'read', 'strict_arguments': True, 'input_schema': closed_object({'lang': _LANGUAGE}),
        'handler': _requirements,
    },
    {
        'name': EDITOR_GUIDE_TOOL,
        'description': 'Lee el prompt predeterminado del Panel y el template JSON de propuesta comercial o detalle técnico.',
        'risk': 'read', 'strict_arguments': True,
        'input_schema': closed_object({
            'document': {'type': 'string', 'enum': list(_EDITOR_DOCUMENTS),
                         'description': 'Editor comercial o editor de detalle técnico.'},
            'lang': _LANGUAGE,
        }, required=['document']),
        'handler': _editor,
    },
    _sensitive(
        'update_requirements_discovery_guide',
        'Previsualiza una edición de prompt, schema o template. Confirma con confirm_action para publicar la versión.',
        _CHANGE_SCHEMA,
    ),
    {
        'name': 'list_requirements_discovery_guide_versions',
        'description': 'Lista las versiones de la guía con ETag, autor, fecha, nota y origen de restauración.',
        'risk': 'read', 'strict_arguments': True,
        'input_schema': closed_object({
            'offset': {'type': 'integer', 'minimum': 0, 'description': 'Número de versiones que se omiten.'},
            'limit': {'type': 'integer', 'minimum': 1, 'maximum': 50, 'description': 'Número máximo de versiones.'},
            'include_content': {'type': 'boolean', 'description': 'Incluye prompt, plantilla y esquema de cada versión.'},
        }),
        'handler': _versions,
    },
    _sensitive(
        'restore_requirements_discovery_guide_version',
        'Previsualiza la restauración por version_id. Confirma con confirm_action para publicar una nueva versión.',
        closed_object({'version_id': _VERSION, 'if_match': _MATCH, 'change_note': _NOTE},
                      required=['version_id', 'if_match', 'change_note']),
        restore=True,
    ),
]
