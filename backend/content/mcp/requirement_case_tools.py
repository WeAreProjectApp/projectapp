"""MCP access to the cases of a discovery, field by field. The document is generated from them."""
from accounts.services import requirement_cases as cases
from content.mcp.requirement_category_schemas import PAIR, flag, many, obj, string
from content.mcp.requirement_test_data_tools import PROPOSAL, proposal_of, staff

ROLE = obj({
    'name': string('Quién participa, por ejemplo Bibliotecario.'),
    'actions': string('Qué puede hacer. Admite Markdown.'), 'visibility': string('Qué puede ver. Admite Markdown.'),
}, 'name')
FLOW = obj({
    'trigger': string('Cuándo empieza.'), 'note': string('Aclaración antes de los pasos, si hace falta.'),
    'steps': {**many('Pasos en orden, uno por elemento y sin número.', string('Un paso. Admite Markdown.')), 'maxItems': cases.MAX_ITEMS},
})
CHANGE = obj({
    'mode': {**string('add crea un caso y le pone código. update cambia sólo los campos que envías. move lo cambia de lugar. '
                      'withdraw lo retira.'), 'enum': list(cases.MODES)},
    'code': string('Código del caso, por ejemplo REQ-001. No cambia nunca y no se envía con add.'),
    'if_match': string('etag del caso en read_requirement_discovery_outline. Hace falta con update y withdraw.'),
    'before': string('Código de otro caso: éste se pone justo antes de él. Con add y move.'),
    'after': string('Código de otro caso: éste se pone justo después de él. Con add y move. Sin before ni after, va al final.'),
    'title': {**string('Título, en una línea.'), 'maxLength': cases.SHORT['title']},
    'description': string('Qué es. Admite Markdown.'),
    'roles': {**many('Quién lo hace.', ROLE), 'maxItems': cases.MAX_ITEMS},
    'workflows': {**many('Uno o varios flujos, cada uno con su comienzo y sus pasos.', FLOW), 'maxItems': cases.MAX_ITEMS},
    'expected_result': string('Qué debe pasar al terminar. Admite Markdown.'),
    'module': {**string('Módulo, para el equipo. Vacío, el caso toma el del título «MÓDULO n · …» que tiene encima, que es lo normal.'),
               'maxLength': cases.SHORT['module']},
    'priority': {**string('Prioridad, para el equipo.'), 'maxLength': cases.SHORT['priority']},
    'scope': string('Ítems de alcance que cubre, para el equipo.'), 'verification': string('Cómo se verifica, para el equipo.'),
    'internal_notes': string('Notas que sólo ve el equipo. No salen en el documento.'),
    'categories': many('Clasificación de un caso nuevo. Para uno que ya existe usa set_requirement_discovery_categories.', PAIR),
}, 'mode')


def _write(arguments):
    actor, values = staff(), dict(arguments)
    proposal = proposal_of(arguments)
    values.pop('proposal_id')
    try:
        return cases.write(actor, values, proposal)
    except cases.ConfirmationRequired as required:
        return {**required.detail, 'saved': False}


REQUIREMENT_CASE_TOOLS = [
    {
        'name': 'set_requirement_discovery_cases',
        'description': (
            'Crea, cambia, mueve o retira casos del levantamiento por sus campos, todos o ninguno. El documento se genera '
            'con ellos. Lee antes read_requirement_discovery_outline con detail full: trae el etag de cada caso. Al retirar '
            'uno, la primera llamada no guarda y devuelve preview con preview_hash; repítela con confirm true. No admite '
            'cambios si el levantamiento está firmado o anexo. Un reintento con el mismo request_id no duplica.'
        ),
        'risk': 'write', 'strict_arguments': True,
        'input_schema': obj({
            'proposal_id': PROPOSAL,
            'request_id': {**string('Identificador estable del intento.'), 'maxLength': 100},
            'changes': {**many('Cambios en orden. Se aplican todos o ninguno.', CHANGE), 'minItems': 1, 'maxItems': cases.MAX_CHANGES},
            'confirm': flag('Confirma la vista previa que devolvió la primera llamada.'),
            'preview_hash': string('Huella de esa vista previa.'),
        }, 'proposal_id', 'request_id', 'changes'),
        'handler': _write,
    },
]
