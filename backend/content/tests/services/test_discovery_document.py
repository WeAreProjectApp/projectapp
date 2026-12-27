"""The discovery as parts: nothing is lost when a document becomes rows, nor when the rows become a document."""
from copy import deepcopy

import pytest

from accounts.tests.requirement_browser_library import FIRST_PHASE, SECOND_PHASE
from accounts.tests.requirement_category_helpers import markdown as courses
from accounts.tests.requirement_test_data_helpers import LIBRARY
from content.services import discovery_document as document
from content.services import proposal_requirements_grammar as grammar

LIVE = grammar.category_grammar(grammar.DEFAULT_GRAMMAR)
ROLE = '**Rol:** Lector\n**Qué puede hacer:** Buscar\n**Qué puede ver:** Libros\n**Resultado esperado:** Aparece el libro.\n'


def requirement(body, *, title='### REQ-001 — Buscar un libro'):
    return f'{title}\n{body}\n{ROLE}'


FLOW = '''### REQ-001 — Reservar un libro
**Descripción:** El lector guarda su lugar.
**Evento desencadenante:** Pulsa «Reservar».
**Flujo de trabajo:** Sólo con carné vigente.
3) Se comprueba el préstamo:
   - quien reservó primero va delante
   - cada persona puede tener 2 reservas

   Nadie pasa de ese límite.
7) Se guarda su lugar.
**Evento desencadenante:** El libro vuelve.
**Flujo de trabajo:**
1. Se avisa por correo.
**Resultado esperado:** Queda en la fila.

> Una tercera reserva se rechaza.
'''
WRITINGS = {
    'library': LIBRARY, 'first phase': FIRST_PHASE, 'second phase': SECOND_PHASE, 'courses': courses(), 'flows': FLOW,
    'windows rows': requirement('**Descripción:** Busca un libro.  \nSegunda línea.  ').replace('\n', '\r\n'),
    'label alone': requirement('**Descripción**\nBusca un libro.'),
    'bullets': '### REQ-001 — Buscar un libro\n- **Descripción:** Busca un libro.\n- **Rol:** Lector\n'
               '- **Qué puede hacer:** Buscar\n- **Qué puede ver:** Libros\n- **Resultado esperado:** Aparece el libro.\n',
    'table': '### REQ-001 — Buscar\n| Campo | Valor |\n| --- | --- |\n| Descripción | Busca un libro. |\n'
             '| Evento desencadenante | Pulsa. |\n| Flujo de trabajo | 1. Uno<br>2. Dos |\n| Resultado esperado | Aparece. |\n',
    'english': '### REQ-001 — Find a book\n**Description:** Finds it.\n**Role:** Reader\n**What they can do:** Search\n'
               '**What they can see:** Books\n**Expected result:** It is shown.\n',
    'other heading': requirement('**Descripción:** Busca.', title='## req-001: Buscar un libro'),
    'module above': '## MÓDULO 2 · Préstamos\nTexto del módulo.\n\n' + requirement('**Descripción:** Busca.'),
    'deep texts': requirement('**Descripción:** Busca.') + '\n## Notas\nUna.\n\n#### Detalle ##\nOtra.\n\n---\n\n'
                  + requirement('**Descripción:** Dos.', title='### REQ-002 — Prestar'),
    'title inside': requirement('**Descripción:** Busca.\n#### En el celular\nCon una mano.'),
    'closing rule': requirement('**Descripción:** Uno.') + '\n---\n\n' + requirement('**Descripción:** Dos.', title='### REQ-002 — Prestar'),
    'scope list': requirement('**Alcance:**\n- item-a\n- item-b\n**Verificación:** Se mira.\n**Descripción:** Busca.'),
}


def said(parts):
    """Everything a document says, without the numbering of its rows."""
    return [{name: value for name, value in row.items() if name not in ('position', 'test_data', 'internal_notes', 'apart')}
            for row in document.ordered(parts)]


def read(text, config=LIVE):
    return document.read(text, config)


# Leer, escribir y volver a leer da lo mismo, y cada palabra del original tiene casa.
@pytest.mark.parametrize('text', WRITINGS.values(), ids=WRITINGS)
def test_document_comes_back_with_the_same_parts(text):
    parts = read(text)

    written = document.write(parts, LIVE)

    assert parts['cases']
    assert said(read(written)) == said(parts)
    assert document.unplaced(text, parts) == {}


# Lo que las personas leen de cada caso sigue siendo lo que leían.
@pytest.mark.parametrize('text', WRITINGS.values(), ids=WRITINGS)
def test_parts_keep_what_people_read(text):
    fields = document.CONTENT

    assert [[case[name] for name in fields] for case in read(text)['cases']] == [
        [case[name] for name in fields] for case in grammar.cases(text, LIVE)]


# Lo que ningún campo recoge se guarda aparte, en las notas del equipo.
@pytest.mark.parametrize(('body', 'notes'), [
    ('Texto que nadie reconoce.\n**Descripción:** Busca.', 'Texto que nadie reconoce.'),
    ('**Prioridad:** Alta\n**Origen:** Acta del 12\n**Descripción:** Busca.', '**Origen:** Acta del 12'),
    ('**Módulo:** Uno\n**Módulo:** Dos\n**Descripción:** Busca.', 'Módulo: Uno'),
    ('**Descripción:** Mira:\n```\n### REQ-009 — No es un caso\n```\nFin.', '```\n### REQ-009 — No es un caso\n```'),
    ('**Qué puede ver:** Sin rol todavía\n**Descripción:** Busca.', '**Qué puede ver:** Sin rol todavía'),
    ('**Qué puede hacer:**\n- Leer de noche\n- Pedir otro\n**Descripción:** Busca.', '**Qué puede hacer:**\n- Leer de noche\n- Pedir otro'),
    ('**Qué puede ver:**\n\nLas salas.\n**Descripción:** Busca.', '**Qué puede ver:**\n\nLas salas.'),
    ('**Categorías:**\nRoles › Lector\n**Descripción:** Busca.', '**Categorías:**\nRoles › Lector'),
    ('#### Prioridad\nAlta\nHasta marzo\n**Descripción:** Busca.', '#### Prioridad\nAlta\nHasta marzo'),
    ('**Categorías:** Roles<br>Salas\nOtra\n**Descripción:** Busca.', '**Categorías:** Roles<br>Salas\nOtra'),
    ('**Qué puede ver:** Salas · **Prioridad:** Alta\n**Descripción:** Busca.', 'Qué puede ver: Salas'),
    ('**Prioridad:** Alta · **Qué puede ver:** Salas\nNorte\n**Descripción:** Busca.', 'Qué puede ver: Salas\nNorte'),
    ('**Descripción:** Busca.\n**Rol:** Bibliotecario\nSólo con carné.\n**Qué puede ver:** Uno\n**Qué puede ver:** Dos',
     'Sólo con carné.\n\nUno'),
], ids=['before the fields', 'under a short field', 'repeated field', 'code block', 'actions without role', 'actions below their label',
        'visibility after a blank row', 'categories below their label', 'short field as a heading', 'row with breaks', 'first in a shared row', 'last in a shared row', 'under a role'])
def test_reader_sets_apart_what_no_field_keeps(body, notes):
    text = requirement(body)
    parts = read(text)

    assert [case['internal_notes'] for case in parts['cases']] == [notes]
    assert document.unplaced(text, parts) == {}


# El encabezado de una tabla de campos no es una nota de nadie. Otra tabla antes de los campos, sí.
@pytest.mark.parametrize(('text', 'notes'), [
    (WRITINGS['table'], ''),
    (requirement('| Día | Sala |\n| --- | --- |\n| Lunes | Norte |\n**Descripción:** Busca.'), '| Día | Sala |\n| --- | --- |\n| Lunes | Norte |'),
], ids=['of fields', 'of the requirement'])
def test_the_heading_of_a_table_of_fields_is_not_a_note(text, notes):
    parts = read(text)

    assert [case['internal_notes'] for case in parts['cases']] == [notes]
    assert document.unplaced(text, parts) == {}


# El documento no lleva datos de prueba ni notas internas.
def test_document_leaves_out_data_and_notes():
    parts = read(FIRST_PHASE)
    parts['cases'][0]['internal_notes'] = 'Una nota del equipo'

    written = document.write(parts, LIVE)

    assert len(parts['cases'][1]['test_data']) == 6
    assert 'LIB-0101' not in written
    assert 'Una nota del equipo' not in written
    assert 'Notas del equipo que nunca salen del documento.' in written


# Una palabra que se quede sin casa se nombra, también si ya sale en otro sitio.
def test_lost_word_is_named():
    text = requirement('**Descripción:** Busca un libro por su estante.')
    parts = read(text)
    parts['cases'][0]['description'] = 'Busca un libro por.'

    assert document.unplaced(text, parts) == {'su': 1, 'estante': 1}


NIGHT = '''## MÓDULO 1 · Lectura nocturna
La sala abre hasta tarde.

### REQ-001 — Leer de noche
**Qué puede hacer:**
- Lectura nocturna
**Descripción:** El rol lo decide la sala.
**Rol:** Lector
**Qué puede hacer:** Leer
**Qué puede ver:** La sala
**Resultado esperado:** La lectura nocturna queda anotada.

### REQ-002 — Cerrar la sala
**Módulo:** Cierre
**Descripción:** Termina la lectura nocturna.
**Rol:** Bibliotecario
**Qué puede hacer:** Cerrar
**Qué puede ver:** La sala
**Resultado esperado:** La sala queda cerrada.
'''


# Cada caso responde sólo por sus renglones: que la palabra esté también en otro sitio no tapa la que falta.
@pytest.mark.parametrize(('field', 'kept', 'lost'), [
    ('internal_notes', '**Qué puede hacer:**', {'lectura': 1, 'nocturna': 1}),
    ('internal_notes', '- Lectura nocturna', {'qué': 1, 'puede': 1, 'hacer': 1}),
    ('expected_result', 'La queda anotada.', {'lectura': 1, 'nocturna': 1}),
    ('description', 'El lo decide la sala.', {'rol': 1}),
    ('description', 'El rol lo decide.', {'la': 1, 'sala': 1}),
], ids=['also in the module it inherits', 'also a label', 'also in another requirement', 'also the name of a field', 'also in the texts around'])
def test_a_lost_word_is_noticed_although_it_is_somewhere_else(field, kept, lost):
    parts = read(NIGHT)
    assert document.unplaced(NIGHT, parts) == {}

    parts['cases'][0][field] = kept

    assert document.unplaced(NIGHT, parts) == lost


# Un módulo escrito dentro del caso sí es suyo, y perderlo se nota.
def test_the_module_answers_only_where_it_is_written():
    parts = read(NIGHT)
    assert [(case['module'], case['module_place']) for case in parts['cases']] == [
        ('', 'MÓDULO 1 · Lectura nocturna'), ('Cierre', 'MÓDULO 1 · Lectura nocturna')]

    parts['cases'][1]['module'] = ''

    assert document.unplaced(NIGHT, parts) == {'cierre': 1}


# Escribir en el caso el mismo módulo del título no es otro módulo: se toma del lugar, y ninguna palabra queda sin casa.
def test_the_module_of_the_title_is_not_kept_twice():
    text = NIGHT.replace('**Módulo:** Cierre', '**Módulo:** Lectura nocturna')
    parts = read(text)

    assert [case['module'] for case in parts['cases']] == ['', '']
    assert document.unplaced(text, parts) == {}
    assert document.revision(parts) == document.revision(read(NIGHT.replace('**Módulo:** Cierre\n', '')))


# Cada caso conserva el módulo que contaba en el documento, por su lugar o escrito en él.
@pytest.mark.parametrize(('text', 'modules'), [
    (NIGHT, ['Lectura nocturna', 'Cierre']),
    (NIGHT.replace('### REQ-002', '## Module 2 - Closing ##\n\n### REQ-002').replace('**Módulo:** Cierre\n', ''), ['Lectura nocturna', 'Closing']),
    (NIGHT.replace('Termina la lectura nocturna.', 'Termina.\n#### Módulo 7: Apertura') + '\n### REQ-003 — Abrir\n' + ROLE,
     ['Lectura nocturna', 'Cierre', 'Apertura']),
], ids=['title above', 'other ways of writing it', 'title inside a requirement'])
def test_a_requirement_keeps_the_module_that_counted(text, modules):
    parts = read(text)

    assert [grammar.module(case) for case in parts['cases']] == modules
    assert [grammar.module(case) for case in read(document.write(parts, LIVE))['cases']] == modules
    assert document.unreadable(parts, LIVE) == []
    assert document.unplaced(text, parts) == {}


# Un caso entero que falte, o un texto de alrededor, tampoco pasa callado.
def test_a_whole_part_that_is_missing_is_noticed():
    parts = read(NIGHT)

    missing_case = document.unplaced(NIGHT, {**parts, 'cases': parts['cases'][:1]})
    missing_text = document.unplaced(NIGHT, {**parts, 'sections': []})

    assert missing_case['bibliotecario'] == 1
    assert missing_text['tarde'] == 1


# La huella depende de lo que se dice y del orden, no de cómo se escribe.
def test_revision_follows_what_is_said():
    plain = read(requirement('**Descripción:** Busca un libro.'))
    table = read('## REQ-001: Buscar un libro\n\n| Descripción | Busca un libro. |\n' + ROLE)
    other = deepcopy(plain)
    other['cases'][0]['description'] = 'Busca un libro y su autor.'

    assert document.revision(plain) == document.revision(table)
    assert document.revision(other) != document.revision(plain)
    assert document.changed_parts(plain['cases'][0], other['cases'][0]) == ['description']


# Un texto escrito por campos que el documento leería como otra cosa se devuelve con su renglón.
@pytest.mark.parametrize(('name', 'value', 'row'), [
    ('description', 'Busca un libro.\nRol de quien busca.', 'Rol de quien busca.'),
    ('expected_result', 'Aparece.\n### REQ-777 — Otro caso', '### REQ-777 — Otro caso'),
    ('expected_result', 'Aparece.\n# Un título\nMás', '# Un título'),
    ('description', 'Mira:\n```\ncódigo\n```', '```'),
], ids=['field name', 'requirement title', 'document title', 'code block'])
def test_text_read_as_something_else_is_named(name, value, row):
    parts = read(requirement('**Descripción:** Busca un libro.'))
    parts['cases'][0][name] = value

    assert document.unreadable(parts, LIVE) == [{'code': 'REQ-001', 'part': name, 'row': row}]


# Si nada se pierde y aun así se leería distinto, se nombra esa parte y no el título.
def test_a_part_that_changes_without_losing_a_row_is_named():
    parts = read(requirement('**Descripción:** Busca un libro.'))
    parts['cases'][0]['workflows'] = [{'trigger': '', 'note': '', 'steps': []}]

    assert document.unreadable(parts, LIVE) == [{'code': 'REQ-001', 'part': 'workflows', 'row': ''}]


# Listas, tablas y párrafos escritos por campos vuelven iguales.
@pytest.mark.parametrize('value', ['- Uno\n- Dos', '| A | B |\n| --- | --- |\n| 1 | 2 |', 'Uno.\n\nDos.', '1. Uno\n2. Dos', '> Una cita'])
def test_formatted_text_comes_back(value):
    parts = read(requirement('**Descripción:** Busca un libro.'))
    parts['cases'][0]['description'] = value

    assert document.unreadable(parts, LIVE) == []


# Un flujo sin comienzo no le quita el suyo al siguiente.
def test_flows_keep_their_own_beginning():
    parts = read(FLOW)
    parts['cases'][0]['workflows'][0]['trigger'] = ''

    again = read(document.write(parts, LIVE))

    assert again['cases'][0]['workflows'] == parts['cases'][0]['workflows']


# El documento se escribe con las etiquetas y el formato que la guía publica.
@pytest.mark.parametrize('change', [
    {'labels': {**grammar.LABELS, 'expected_result': ['Lo que debe pasar']}}, {'field_formats': ['list']},
    {'field_formats': ['table']}, {'title_separators': [':']}, {'heading_levels': [2, 4]},
], ids=lambda change: next(iter(change)) + str(next(iter(change.values())))[:12])
def test_document_follows_the_published_guide(change):
    config = grammar.category_grammar({**deepcopy(grammar.DEFAULT_GRAMMAR), **change})
    parts = read(FLOW)

    written = document.write(parts, config)

    assert grammar.diagnose(written, config)['valid']
    assert said(read(written, config)) == said(parts)


# En una propuesta en inglés, las etiquetas también.
def test_document_speaks_the_language_of_the_proposal():
    written = document.write(read(WRITINGS['english']), LIVE, lang='en')

    assert written == WRITINGS['english'].replace('book\n**D', 'book\n\n**D')


# Las categorías van bajo el título, como se piden y se leen hoy.
def test_categories_follow_the_title():
    written = document.write(read(requirement('**Descripción:** Busca.')), LIVE, tags={'REQ-001': ['Roles › Lector', 'Módulos › Catálogo']})

    assert written.splitlines()[:3] == ['### REQ-001 — Buscar un libro', '**Categorías:** Roles › Lector; Módulos › Catálogo', '']


# Lo que alguien escribe en un formulario queda como lo devolvería el documento.
def test_form_text_is_tidied():
    case = document.tidy({
        'title': '  Buscar\n un libro ', 'description': '\n\nBusca.   \n\n', 'module': ' Catálogo ',
        'roles': [{'name': '**Lector** ', 'actions': '- Buscar  '}],
        'workflows': [{'trigger': 'Pulsa. ', 'steps': ['Uno\n     - dos\n     - tres', '  ']}],
    })

    assert case['title'] == 'Buscar un libro'
    assert case['description'] == 'Busca.'
    assert case['roles'] == [{'name': 'Lector', 'actions': '- Buscar', 'visibility': ''}]
    assert case['workflows'] == [{'trigger': 'Pulsa.', 'note': '', 'steps': ['Uno\n- dos\n- tres']}]
    assert case['module'] == 'Catálogo'
