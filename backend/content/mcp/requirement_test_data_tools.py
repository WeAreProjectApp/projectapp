"""MCP access to the ordered discovery, its test data and who reads it in Platform.

Writing data never asks for a confirmation: a confirmation would store the
arguments, and they may carry a password. No tool returns a password either.
"""
from rest_framework.exceptions import NotFound, PermissionDenied

from accounts.models import Project
from accounts.services import requirement_cases as cases
from accounts.services import requirement_categories as cat
from accounts.services import requirement_outline as outline
from accounts.services import requirement_test_data as test_data
from accounts.services import requirement_visibility as sharing
from content.mcp.actor import mcp_actor
from content.mcp.protocol import ToolError
from content.mcp.requirement_category_schemas import flag, many, number, obj, string
from content.models import BusinessProposal

LIVE = 'Mientras esté visible, el cliente ve en Plataforma cada cambio en cuanto se guarda.'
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
    'mode': {**string('add agrega, update cambia por id, remove quita por ids y replace deja sólo entries. point dice qué datos '
                      'de otros niveles usa un caso: envía en ids la lista completa, o vacía para quitarlos.'), 'enum': list(test_data.MODES)},
    'entries': {**many('Datos en orden, para add, update y replace.', ENTRY), 'maxItems': test_data.MAX_ENTRIES},
    'ids': many('Datos que se quitan con remove, o que un caso usa con point.', string('Identificador del dato.')),
}, 'mode')


def staff():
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


def proposal_of(arguments):
    return _find(BusinessProposal, arguments.get('proposal_id'), 'La propuesta no existe.')


def _read(arguments):
    staff()
    if len({'proposal_id', 'project_id'} & arguments.keys()) != 1:
        raise ToolError('Usa exactamente uno de proposal_id o project_id.')
    if type(arguments.get('client_preview', False)) is not bool or arguments.get('detail', 'summary') not in ('summary', 'full'):
        raise ToolError('Usa client_preview booleano y detail summary o full.')
    preview = arguments.get('client_preview', False)
    if 'project_id' in arguments:
        project = _find(Project, arguments['project_id'], 'El proyecto no existe.')
        result = outline.for_project(project, client_preview=preview)
    else:
        result = outline.for_proposal(proposal_of(arguments), client_preview=preview)
    if codes := arguments.get('codes'):
        if not isinstance(codes, list) or any(not isinstance(code, str) for code in codes):
            raise ToolError('Usa en codes una lista de códigos, por ejemplo REQ-001.')
        # The tree and its counts stay whole, so whoever edits one case still knows where it is.
        result['requirements'] = [row for row in result['requirements'] if row['id'] in codes]
    if arguments.get('detail', 'summary') == 'summary':
        for row in result['requirements']:
            for field in (*outline.BODY, *outline.TEAM_TEXT):
                row.pop(field, None)
    return result


def _write(arguments):
    actor, values = staff(), dict(arguments)
    proposal = proposal_of(arguments)
    values.pop('proposal_id')
    try:
        result = test_data.write(actor, values, proposal)
    except cases.ConfirmationRequired as required:
        return {**required.detail, 'saved': False}
    return {**result, 'live_notice': LIVE} if result['client_visibility']['shared'] else result


def _reading(proposal):
    return outline.for_proposal(proposal, client_preview=True)


def _visibility_impact(arguments):
    staff()
    proposal = proposal_of(arguments)
    state = sharing.visibility(proposal)
    if arguments['shared'] is not True:
        return {'summary': 'El cliente deja de ver este levantamiento en Plataforma.', 'current': state}
    if not state['can_share']:
        raise ToolError('Primero carga el levantamiento y vincula la propuesta a un proyecto.', code='CONFLICT',
                        details={'client_visibility': state})
    reading = _reading(proposal)
    data = len(list(outline.every_entry(reading)))
    return {
        'summary': f"{state['client']} verá en Plataforma el levantamiento de «{proposal.title}». "
                   f"Casos: {reading['count']}. Datos de prueba: {data}. {LIVE}",
        'requirements': reading['count'], 'test_data': data,
        'categories': [axis['name'] for axis in reading['dimensions'] if axis['key']], 'current': state,
    }


def _visibility_etags(arguments):
    proposal = proposal_of(arguments)
    return {'requirement_discovery': cat.digest([sharing.visibility(proposal), _reading(proposal)])}


def _set_visibility(arguments):
    return sharing.set_visibility(staff(), {'shared': arguments['shared']}, proposal_of(arguments))


REQUIREMENT_TEST_DATA_TOOLS = [
    {
        'name': 'read_requirement_discovery_outline',
        'description': (
            'Lee el levantamiento en orden: datos de prueba generales, categorías, sub-categorías, sus datos y sus casos. '
            'Cada caso y cada dato salen una sola vez, y uses dice qué datos de otros niveles usa cada caso. Indica qué '
            'contraseñas existen, sin mostrarlas. El etag de un caso sirve para cambiarlo, y missing dice qué le falta para '
            'poder probarlo. Si previous_version trae algo, la versión anterior del sistema escribió ahí y estos casos no lo '
            'tienen: avisa antes de cambiarlos.'
        ),
        'risk': 'read', 'strict_arguments': True,
        'input_schema': obj({
            'proposal_id': PROPOSAL,
            'project_id': number('Id positivo del proyecto, para leer juntas sus fases comerciales.'),
            'detail': {**string('summary trae títulos, clasificación y datos. full añade el contenido de cada caso.'),
                       'enum': ['summary', 'full'], 'default': 'summary'},
            'codes': many('Sólo estos casos, por ejemplo REQ-001. Sin él, todos.', string('Código de un caso.')),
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
            'cobije a los casos que lo usan, y señala con point en cada caso la cuenta con que se prueba. Si quitas un dato '
            'que un caso usa, la primera llamada no guarda y dice cuáles; repítela con confirm true y su preview_hash. '
            'Un reintento con el mismo request_id no duplica.'
        ),
        'risk': 'write', 'strict_arguments': True,
        'input_schema': obj({
            'proposal_id': PROPOSAL,
            'if_match': string('test_data_etag de read_requirement_discovery_outline.'),
            'request_id': {**string('Identificador estable del intento.'), 'maxLength': 100},
            'changes': {**many('Cambios por nivel. Se aplican todos o ninguno.', CHANGE),
                        'minItems': 1, 'maxItems': test_data.MAX_CHANGES},
            'confirm': flag('Confirma la vista previa que devolvió la primera llamada.'),
            'preview_hash': string('Huella de esa vista previa.'),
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
