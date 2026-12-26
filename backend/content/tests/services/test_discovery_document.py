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
    return grammar.parts(text, config)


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
    ('**Descripción:** Busca.\n**Rol:** Bibliotecario\nSólo con carné.\n**Qué puede ver:** Uno\n**Qué puede ver:** Dos',
     'Sólo con carné.\n\nUno'),
], ids=['before the fields', 'under a short field', 'repeated field', 'code block', 'actions without role', 'under a role'])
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

    assert document.unreadable(parts, LIVE) == [{'code': 'REQ-001', 'row': row}]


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
