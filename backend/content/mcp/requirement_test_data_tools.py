"""MCP access to the ordered discovery, its test data and who reads it in Platform.

Writing data never asks for a confirmation: a confirmation would store the
arguments, and they may carry a password. No tool returns a password either.
"""
from rest_framework.exceptions import NotFound, PermissionDenied

from accounts.models import Project
from accounts.services import requirement_categories as cat
from accounts.services import requirement_outline as outline
from accounts.services import requirement_test_data as test_data
from accounts.services import requirement_visibility as sharing
from content.mcp.actor import mcp_actor
from content.mcp.protocol import ToolError
from content.mcp.requirement_category_schemas import flag, many, number, obj, string
from content.models import BusinessProposal

LIVE = 'Mientras esté visible, el cliente ve en Plataforma cada cambio en cuanto se guarda.'
PROJECT_LIVE = ('El cliente ya ve otra fase de este proyecto: puede leer en Plataforma lo general y lo de cada categoría '
                'que no sea interna en cuanto se guarda.')
PROPOSAL = number('Id positivo de la propuesta que tiene el levantamiento.')
ENTRY = obj({
    'id': string('Identificador que devuelve la consulta. Omítelo en un dato nuevo.'),
    'group': number('Número que reúne datos que se leen juntos, por ejemplo una cuenta y dónde se usa.'),
    'label': {**string('Nombre del dato. Puede ir vacío en una nota.'), 'maxLength': test_data.MAX_LABEL},
    'value': {**string('Valor en Markdown. Admite listas y saltos de línea.'), 'maxLength': test_data.MAX_VALUE},
    'password': {**string('Contraseña de prueba. Se guarda cifrada y ninguna herramienta la devuelve. Vacía la quita.'),
                 'maxLength': test_data.MAX_PASSWORD},
})
CHANGE = obj({
    'general': {**flag('Datos que sirven a todos los casos.'), 'enum': [True]},
    'category': string('Clave de la categoría. Sola, los datos sirven a toda la categoría.'),
    'subcategory': string('Clave de la sub-categoría, junto con category.'),
    'req_id': string('Caso al que pertenecen los datos, por ejemplo REQ-001.'),
    'mode': {**string('add agrega, update cambia por id, remove quita por ids, replace deja sólo entries '
                      'y reset devuelve un caso a los datos de su texto.'), 'enum': list(test_data.MODES)},
    'entries': {**many('Datos en orden, para add, update y replace.', ENTRY), 'maxItems': test_data.MAX_ENTRIES},
    'ids': many('Identificadores que se quitan con remove.', string('Identificador del dato.')),
}, 'mode')


def _staff():
    actor = mcp_actor()
    if not (actor.is_active and actor.is_staff):
        raise PermissionDenied('El levantamiento lo administra el equipo.')
    return actor


def _find(model, pk, message):
    if type(pk) is not int or pk < 1:
        raise ToolError('Usa un identificador entero positivo.')
    found = model.objects.filter(pk=pk).first()
    if found is None:
        raise NotFound(message)
    return found


def _proposal(arguments):
    return _find(BusinessProposal, arguments.get('proposal_id'), 'La propuesta no existe.')


def _read(arguments):
    _staff()
    if len({'proposal_id', 'project_id'} & arguments.keys()) != 1:
        raise ToolError('Usa exactamente uno de proposal_id o project_id.')
    if type(arguments.get('client_preview', False)) is not bool or arguments.get('detail', 'summary') not in ('summary', 'full'):
        raise ToolError('Usa client_preview booleano y detail summary o full.')
    preview = arguments.get('client_preview', False)
    if 'project_id' in arguments:
        project = _find(Project, arguments['project_id'], 'El proyecto no existe.')
        result = outline.for_project(project, client_preview=preview)
    else:
        result = outline.for_proposal(_proposal(arguments), client_preview=preview)
    if arguments.get('detail', 'summary') == 'summary':
        for row in result['requirements']:
            for field in outline.BODY:
                row.pop(field)
    return result


def _write(arguments):
    actor, values = _staff(), dict(arguments)
    proposal = _proposal(arguments)
    values.pop('proposal_id')
    result = test_data.write(actor, values, proposal)
    seen = result['client_visibility']
    if seen['shared']:
        return {**result, 'live_notice': LIVE}
    if seen['client_reads_project'] and any('req_id' not in change for change in values['changes']):
        return {**result, 'live_notice': PROJECT_LIVE}
    return result


def _reading(proposal):
    return outline.for_proposal(proposal, client_preview=True)


def _visibility_impact(arguments):
    _staff()
    proposal = _proposal(arguments)
    state = sharing.visibility(proposal)
    if arguments['shared'] is not True:
        return {'summary': 'El cliente deja de ver este levantamiento en Plataforma.', 'current': state}
    if not state['can_share']:
        message = ('La propuesta es de otro cliente: el del proyecto no la ve.' if state['reason'] == 'other_client'
                   else 'Primero carga el levantamiento y vincula la propuesta a un proyecto.')
        raise ToolError(message, code='CONFLICT', details={'client_visibility': state})
    reading = _reading(proposal)
    data = len(list(outline.every_entry(reading)))
    return {
        'summary': f"{state['client']} verá en Plataforma el levantamiento de «{proposal.title}». "
                   f"Casos: {reading['count']}. Datos de prueba: {data}. {LIVE}",
        'requirements': reading['count'], 'test_data': data,
        'categories': [axis['name'] for axis in reading['dimensions'] if axis['key']], 'current': state,
    }


def _visibility_etags(arguments):
    proposal = _proposal(arguments)
    state = sharing.visibility(proposal)
    # Showing another phase changes this field, not what this confirmation does.
    state.pop('client_reads_project')
    return {'requirement_discovery': cat.digest([state, _reading(proposal)])}


def _set_visibility(arguments):
    return sharing.set_visibility(_staff(), {'shared': arguments['shared']}, _proposal(arguments))


REQUIREMENT_TEST_DATA_TOOLS = [
    {
        'name': 'read_requirement_discovery_outline',
        'description': (
            'Lee el levantamiento en orden: datos de prueba generales, categorías, sub-categorías, sus datos y sus casos. '
            'Cada caso y cada dato salen una sola vez. Indica qué contraseñas existen, sin mostrarlas.'
        ),
        'risk': 'read', 'strict_arguments': True,
        'input_schema': obj({
            'proposal_id': PROPOSAL,
            'project_id': number('Id positivo del proyecto, para leer juntas sus fases comerciales.'),
            'detail': {**string('summary trae títulos, clasificación y datos. full añade el contenido de cada caso.'),
                       'enum': ['summary', 'full'], 'default': 'summary'},
            'client_preview': flag('Lee lo que verá el cliente: con proposal_id, como si ya se le mostrara. '
                                   'Con project_id, lo que hoy se le muestra.'),
        }),
        'handler': _read,
    },
    {
        'name': 'set_requirement_discovery_test_data',
        'description': (
            'Crea, cambia o quita datos de prueba generales, de una categoría, de una sub-categoría o de un caso, '
            'sin tocar el documento, aunque esté bloqueado. Escribe cada dato una sola vez, en el nivel más alto que '
            'cobije a los casos que lo usan. Un reintento con el mismo request_id no duplica.'
        ),
        'risk': 'write', 'strict_arguments': True,
        'input_schema': obj({
            'proposal_id': PROPOSAL,
            'if_match': string('test_data_etag de read_requirement_discovery_outline.'),
            'request_id': {**string('Identificador estable del intento.'), 'maxLength': 100},
            'changes': {**many('Cambios por nivel. Se aplican todos o ninguno.', CHANGE),
                        'minItems': 1, 'maxItems': test_data.MAX_CHANGES},
        }, 'proposal_id', 'if_match', 'request_id', 'changes'),
        'handler': _write,
    },
    {
        'name': 'set_requirement_discovery_visibility',
        'description': (
            'Muestra u oculta el levantamiento de una propuesta al cliente de su proyecto en Plataforma. La vista previa '
            'dice cuántos casos y datos verá. Mientras esté visible, ve cada cambio en cuanto se guarda.'
        ),
        'risk': 'sensitive', 'requires_confirmation': True, 'strict_arguments': True,
        'input_schema': obj({
            'proposal_id': PROPOSAL, 'shared': flag('true lo muestra y false lo oculta.'),
        }, 'proposal_id', 'shared'),
        'impact_builder': _visibility_impact, 'etag_resolver': _visibility_etags, 'handler': _set_visibility,
    },
]
