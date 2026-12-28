"""MCP access to the ordered discovery and its test data.

Writing data never uses the common confirmation: it would store the arguments, and
they may carry a password. The first call answers what is going to happen and the
second one does it. No tool returns a password either.
"""
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError

from accounts.models import Project
from accounts.services import delivery_cases as deliveries
from accounts.services import requirement_cases as cases
from accounts.services import requirement_categories as cat
from accounts.services import requirement_outline as outline
from accounts.services import requirement_test_data as test_data
from accounts.services.requirement_conversion import unread
from content.mcp.actor import mcp_actor
from content.mcp.protocol import ToolError
from content.mcp.requirement_category_schemas import flag, many, number, obj, string
from content.models import BusinessProposal

# Every tool that writes in a discovery says it: many times whoever edits it is another agent.
PREVIOUS = ('Si previous_version trae algo, la versión anterior del sistema escribió ahí y estos casos no lo tienen: avisa antes de '
            'cambiarlos.')
FOLLOWS = ('Lo que cambies llega a Entregas al guardar. Si toca un caso que el cliente ya ve, la primera llamada no guarda y '
           'devuelve preview con preview_hash; repítela con confirm true. Un caso aprobado no se cambia así: usa '
           f'create_requirement_discovery_version. {PREVIOUS}')
LIVE = 'El cliente ve los cambios de los casos publicados en cuanto se guarda.'
PROJECT_LIVE = ('El cliente ya ve otra fase de este proyecto. Los cambios de los datos que usa se ven en Plataforma '
                'en cuanto se guarda.')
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
        try:
            result = outline.for_proposal(proposal_of(arguments), client_preview=preview)
        except ValidationError as exc:
            if not isinstance(exc.detail, dict) or exc.detail.get('code') != 'other_client':
                raise
            raise ToolError(outline.OTHER_CLIENT, code='CONFLICT',
                            details={'client_visibility': {'reason': 'other_client'}}) from exc
    if codes := arguments.get('codes'):
        if not isinstance(codes, list) or any(not isinstance(code, str) for code in codes):
            raise ToolError('Usa en codes una lista de códigos, por ejemplo REQ-001.')
        # The tree and its counts stay whole, so whoever edits one case still knows where it is.
        result['requirements'] = [row for row in result['requirements'] if row['id'] in codes]
    if arguments.get('detail', 'summary') == 'summary':
        for row in result['requirements']:
            for field in (*outline.BODY, *outline.TEAM_TEXT):
                row.pop(field, None)
            if row['delivery'] and 'approved' in row['delivery']:
                row['delivery']['approved'].pop('content', None)
    return result


def asked(write):
    """The first call says what is going to happen and saves nothing. The second one confirms exactly that.

    Both say whether the previous version of the system wrote in the same place: nobody has chosen yet which one stays.
    """
    def handler(arguments):
        actor, values = staff(), dict(arguments)
        proposal = proposal_of(arguments)
        values.pop('proposal_id')
        try:
            result = write(actor, values, proposal)
        except cases.ConfirmationRequired as required:
            result = {**required.detail, 'saved': False}
        waiting = unread(proposal, cat.catalog_for(cat.owner(proposal)))
        return {**result, 'previous_version': waiting} if waiting else result
    return handler


def _write(actor, values, proposal):
    result = test_data.write(actor, values, proposal)
    catalog = cat.catalog_for(cat.owner(proposal))
    audience = deliveries.readership(catalog)
    published = audience['proposal', proposal.pk]
    if any(change.get('req_id') in published for change in values['changes']):
        return {**result, 'live_notice': LIVE}
    if result['published_cases']:
        return {**result, 'live_notice': LIVE if published else PROJECT_LIVE}
    return result


REQUIREMENT_TEST_DATA_TOOLS = [
    {
        'name': 'read_requirement_discovery_outline',
        'description': (
            'Lee el levantamiento en orden: datos de prueba generales, categorías, sub-categorías, sus datos y sus casos. '
            'Cada caso y cada dato salen una sola vez, y uses dice qué datos de otros niveles usa cada caso. Indica qué '
            'contraseñas existen, sin mostrarlas. El etag de un caso sirve para cambiarlo, y missing dice qué le falta para '
            'poder probarlo. delivery dice en qué etapa está, en qué estado y qué respondió el cliente; vacío, ninguna '
            f'entrega lo tiene todavía. Con locked true el cliente ya lo aprobó y no se cambia. {PREVIOUS}'
        ),
        'risk': 'read', 'strict_arguments': True,
        'input_schema': obj({
            'proposal_id': PROPOSAL,
            'project_id': number('Id positivo del proyecto, para leer juntas sus fases comerciales.'),
            'detail': {**string('summary trae títulos, clasificación y datos. full añade el contenido de cada caso.'),
                       'enum': ['summary', 'full'], 'default': 'summary'},
            'codes': many('Sólo estos casos, por ejemplo REQ-001. Sin él, todos.', string('Código de un caso.')),
            'client_preview': flag('Lee lo que verá el cliente: con proposal_id, como si todo estuviera publicado. '
                                   'Con project_id, lo que ya se le publicó.'),
        }),
        'handler': _read,
    },
    {
        'name': 'set_requirement_discovery_test_data',
        'description': (
            'Crea, cambia o quita datos de prueba generales, de una categoría, de una sub-categoría o de un caso, '
            'sin tocar el documento. Escribe cada dato una sola vez, en el nivel más alto que cobije a los casos que lo '
            'usan, y señala con point en cada caso la cuenta con que se prueba. Los datos propios de un caso son parte de lo '
            f'que el cliente aprueba. {FOLLOWS} Lo mismo si quitas un dato que un caso usa, o uno de los que dejó un '
            'cliente anterior. Los demás de otros niveles y point no piden confirmación: published_cases cuenta los casos publicados que usan los datos de nivel superior. '
            'live_notice avisa si el cliente ya los ve, también en otra fase. Un reintento con el mismo '
            'request_id no duplica.'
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
        'handler': asked(_write),
    },
]
