"""MCP resources visible to credentials that can read the corresponding guide."""

import json

from content.mcp.proposal_requirements_guide_tools import (
    EDITOR_GUIDE_TOOL,
    REQUIREMENTS_GUIDE_TOOL,
    _editor,
    _requirements,
)

_GUIDES = {
    'requirements-discovery': (REQUIREMENTS_GUIDE_TOOL, 'Levantamiento de requerimientos', ('prompt', 'schema', 'template')),
    'commercial-proposal': (EDITOR_GUIDE_TOOL, 'Propuesta comercial', ('prompt', 'template')),
    'technical-detail': (EDITOR_GUIDE_TOOL, 'Detalle técnico', ('prompt', 'template')),
}
_EDITOR_KEYS = {'commercial-proposal': 'commercial', 'technical-detail': 'technical'}
_PARTS = {'prompt': 'Prompt', 'schema': 'JSON Schema', 'template': 'Plantilla'}


def guide_resources(tools):
    names = {tool['name'] for tool in tools}
    return {
        uri: {
            'tool': tool, 'document': document, 'part': part, 'lang': lang,
            'resource': {
                'uri': uri, 'name': f'{document}-{part}-{lang}',
                'title': f'{title} · {_PARTS[part]} ({lang})',
                'mimeType': (
                    'text/markdown'
                    if part == 'prompt' or (part == 'template' and document == 'requirements-discovery')
                    else 'application/json'
                ),
            },
        }
        for document, (tool, title, parts) in _GUIDES.items()
        if tool in names
        for part in parts
        for lang, suffix in (('es', ''), ('en', '?lang=en'))
        for uri in (f'docs://{document}/{part}{suffix}',)
    }


def read_guide_resource(entry):
    arguments = {'lang': entry['lang']}
    if entry['tool'] == REQUIREMENTS_GUIDE_TOOL:
        data = _requirements(arguments)
    else:
        data = _editor({**arguments, 'document': _EDITOR_KEYS[entry['document']]})
    content = data[entry['part']]
    resource = entry['resource']
    return {
        'uri': resource['uri'],
        'mimeType': resource['mimeType'],
        'text': content if isinstance(content, str) else json.dumps(content, ensure_ascii=False, indent=2),
        '_meta': {key: data[key] for key in ('version', 'etag', 'updated_at')},
    }
