"""MCP access to the cases of a discovery, field by field. The document is generated from them."""
from accounts.services import requirement_cases as cases
from accounts.services import requirement_test_data as test_data
from accounts.services import requirement_versions as versions
from content.mcp.requirement_category_schemas import PAIR, flag, many, obj, string
from content.mcp.requirement_test_data_tools import ENTRY, FOLLOWS, PREVIOUS, PROPOSAL, asked, proposal_of, staff

ROLE = obj({
    'name': string('Quién participa, por ejemplo Bibliotecario.'),
    'actions': string('Qué puede hacer. Admite Markdown.'), 'visibility': string('Qué puede ver. Admite Markdown.'),
}, 'name')
FLOW = obj({
    'trigger': string('Cuándo empieza.'), 'note': string('Aclaración antes de los pasos, si hace falta.'),
    'steps': {**many('Pasos en orden, uno por elemento y sin número.', string('Un paso. Admite Markdown.')), 'maxItems': cases.MAX_ITEMS},
})
CONTENT = {
    'title': {**string('Título, en una línea.'), 'maxLength': cases.SHORT['title']},
    'description': string('Qué es. Admite Markdown.'),
    'roles': {**many('Quién lo hace.', ROLE), 'maxItems': cases.MAX_ITEMS},
    'workflows': {**many('Uno o varios flujos, cada uno con su comienzo y sus pasos.', FLOW), 'maxItems': cases.MAX_ITEMS},
    'expected_result': string('Qué debe pasar al terminar. Admite Markdown.'),
}
CHANGE = obj({
    'mode': {**string('add crea un caso y le pone código. update cambia sólo los campos que envías. move lo cambia de lugar. '
                      'withdraw lo retira.'), 'enum': list(cases.MODES)},
    'code': string('Código del caso, por ejemplo REQ-001. No cambia nunca y no se envía con add.'),
    'if_match': string('etag del caso en read_requirement_discovery_outline. Hace falta con update y withdraw.'),
    'before': string('Código de otro caso: éste se pone justo antes de él. Con add y move.'),
    'after': string('Código de otro caso: éste se pone justo después de él. Con add y move. Sin before ni after, va al final.'),
    **CONTENT,
    'module': {**string('Módulo, para el equipo. Vacío, el caso toma el del título «MÓDULO n · …» que tiene encima, que es lo normal.'),
               'maxLength': cases.SHORT['module']},
    'priority': {**string('Prioridad, para el equipo.'), 'maxLength': cases.SHORT['priority']},
    'scope': string('Ítems de alcance que cubre, para el equipo.'), 'verification': string('Cómo se verifica, para el equipo.'),
    'internal_notes': string('Notas que sólo ve el equipo. No salen en el documento.'),
    'categories': many('Clasificación de un caso nuevo. Para uno que ya existe usa set_requirement_discovery_categories.', PAIR),
}, 'mode')


OWN_DATA = obj({
    'mode': {**string('add agrega, update cambia por id, remove quita por ids y replace deja sólo entries.'), 'enum': ['add', 'update', 'remove', 'replace']},
    'entries': {**many('Datos en orden, para add, update y replace.', ENTRY), 'maxItems': test_data.MAX_ENTRIES},
    'ids': many('Datos que se quitan con remove.', string('Identificador del dato.')),
}, 'mode')


REQUIREMENT_CASE_TOOLS = [
    {
        'name': 'set_requirement_discovery_cases',
        'description': (
            'Crea, cambia, mueve o retira casos del levantamiento por sus campos, todos o ninguno. El documento se genera '
            'con ellos. Lee antes read_requirement_discovery_outline con detail full: trae el etag de cada caso. '
            f'{FOLLOWS} Retirar un caso también se confirma, y con el contrato firmado, añadirlo. Un reintento con el mismo '
            'request_id no duplica.'
        ),
        'risk': 'write', 'strict_arguments': True,
        'input_schema': obj({
            'proposal_id': PROPOSAL,
            'request_id': {**string('Identificador estable del intento.'), 'maxLength': 100},
            'changes': {**many('Cambios en orden. Se aplican todos o ninguno.', CHANGE), 'minItems': 1, 'maxItems': cases.MAX_CHANGES},
            'confirm': flag('Confirma la vista previa que devolvió la primera llamada.'),
            'preview_hash': string('Huella de esa vista previa.'),
        }, 'proposal_id', 'request_id', 'changes'),
        'handler': asked(cases.write),
    },
    {
        'name': 'create_requirement_discovery_version',
        'description': (
            'Reemplaza un caso que el cliente ya aprobó. Escribe lo que cambia en content o en test_data, y en change_note el '
            'porqué: es una nota interna obligatoria que el cliente nunca ve. La primera llamada no guarda y dice qué va a '
            'pasar; repítela con confirm true y su preview_hash. El caso vuelve a «En revisión», su etapa se abre otra vez y el '
            'cliente recibe un aviso. La versión aprobada se conserva y no se puede deshacer. Un caso sin aprobar se cambia con '
            f'set_requirement_discovery_cases. {PREVIOUS}'
        ),
        'risk': 'write', 'strict_arguments': True,
        'input_schema': obj({
            'proposal_id': PROPOSAL,
            'request_id': {**string('Identificador estable del intento.'), 'maxLength': 100},
            'code': string('Código del caso aprobado, por ejemplo REQ-001. No cambia.'),
            'if_match': string('etag del caso en read_requirement_discovery_outline.'),
            'change_note': {**string('Por qué se cambia lo aprobado. Sólo lo lee el equipo.'), 'maxLength': versions.MAX_NOTE},
            'content': {**obj(CONTENT), 'description': 'Partes del caso que cambian. La que no se menciona queda como se aprobó.'},
            'test_data': {**many('Cambios en los datos propios del caso. Los de la versión aprobada se quedan con ella.', OWN_DATA),
                          'maxItems': test_data.MAX_CHANGES},
            'confirm': flag('Confirma la vista previa que devolvió la primera llamada.'),
            'preview_hash': string('Huella de esa vista previa.'),
        }, 'proposal_id', 'request_id', 'code', 'if_match', 'change_note'),
        'handler': asked(versions.create),
    },
    {
        'name': 'list_requirement_discovery_versions',
        'description': (
            'Lee todas las versiones de un caso: su texto, qué partes cambiaron desde la anterior (parts), quién la aprobó y cuándo, sus '
            'datos sin contraseñas y la nota interna con el porqué de cada cambio. Es sólo para el equipo: no compartas esa nota con el cliente.'
        ),
        'risk': 'read', 'strict_arguments': True,
        'input_schema': obj({
            'proposal_id': PROPOSAL, 'code': string('Código del caso, por ejemplo REQ-001.'),
        }, 'proposal_id', 'code'),
        'handler': lambda arguments: versions.history(staff(), proposal_of(arguments), arguments['code']),
    },
]
