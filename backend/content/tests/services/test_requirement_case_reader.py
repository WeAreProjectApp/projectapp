"""Readable requirements: the text of a discovery, without losing its format."""
import json
import re
from pathlib import Path

import pytest

from accounts.tests.requirement_category_helpers import markdown
from accounts.tests.requirement_test_data_helpers import LIBRARY
from content.services import proposal_requirements_grammar as grammar

LIVE = grammar.category_grammar(grammar.DEFAULT_GRAMMAR)
PUBLICATION = Path(__file__).resolve().parents[4] / 'contracts/requirements-discovery-categories.json'


def block(text, label='**Datos de prueba:**'):
    """One requirement that carries the given test data."""
    return ('### REQ-001 — Buscar un libro\n**Descripción:** Busca un libro.\n' + label + text
            + '\n**Rol:** Lector\n**Qué puede hacer:** Buscar\n**Qué puede ver:** Libros\n'
            '**Resultado esperado:** Aparece el libro.\n')


def data(text, **options):
    return grammar.cases(block(text, **options), LIVE)[0]['test_data']


def rows(text):
    return [(entry['group'], entry['label'], entry['value']) for entry in data(text)]


# Cada viñeta es un dato y cada línea en blanco separa una cuenta de la siguiente.
def test_reader_keeps_groups_lists_and_notes():
    entries = grammar.cases(LIBRARY, LIVE)[0]['test_data']

    assert [(entry['group'], entry['label'], entry['value']) for entry in entries] == [
        (1, 'Cuenta', 'Ana Ruiz · `ana@example.test` · Lectores'),
        (1, 'Dónde', 'Catálogo › Buscar'),
        (2, 'Cuenta', 'Leo Paz · `leo@example.test`'),
        (2, 'Dónde', 'Catálogo › Novedades'),
        (2, 'Datos para escribir', '- **Título:** El jardín de al lado\n- **Autor:** Una persona inventada'),
        (2, '', 'Usa siempre el buscador grande.'),
    ]


# La etiqueta vale en los dos idiomas y con las tres formas de escribir un campo.
@pytest.mark.parametrize('text', [
    '**Datos de prueba:** Cuenta: ana@example.test', '**Test data:** Cuenta: ana@example.test',
    '- **Datos de prueba:** Cuenta: ana@example.test', '| Datos de prueba | Cuenta: ana@example.test |',
    'Datos de prueba:\n- **Cuenta:** ana@example.test', '#### Datos de prueba\n- **Cuenta:** ana@example.test',
])
def test_label_accepts_every_field_format(text):
    assert [(entry['label'], entry['value']) for entry in data('', label=text)] == [('Cuenta', 'ana@example.test')]


# Una frase que empieza por esas palabras sigue siendo parte de la descripción.
@pytest.mark.parametrize('sentence', ['Datos de prueba que carga el equipo.', 'Test data is loaded by the team.'])
def test_plain_sentence_stays_in_description(sentence):
    case = grammar.cases(block('', label=sentence), LIVE)[0]

    assert case['test_data'] == []
    assert case['description'] == f'Busca un libro.\n{sentence}'


# Los signos de una clave no son formato: se leen como se escribieron.
@pytest.mark.parametrize(('text', 'expected'), [
    (' Clave*2026*', (1, '', 'Clave*2026*')),
    ('\n- **Código:** Libro_2026_', (1, 'Código', 'Libro_2026_')),
    ('\n- **Enlace:** https://catalogo.example.test/a_b', (1, 'Enlace', 'https://catalogo.example.test/a_b')),
    ('\n- https://catalogo.example.test', (1, '', 'https://catalogo.example.test')),
    ('\n- **Un nombre sin dos puntos** y su nota', (1, '', '**Un nombre sin dos puntos** y su nota')),
])
def test_value_is_read_letter_by_letter(text, expected):
    assert rows(text) == [expected]


FORM = '''
- **Datos para escribir:**
  - Nombre: Taller de repaso
  - {}: Un taller corto
  - Cupo: 20
- **Dónde:** Salas'''


# Lo que va sangrado bajo un dato es del dato, aunque se llame como un campo del caso.
@pytest.mark.parametrize('name', [
    'Descripción', 'Resultado esperado', 'Módulo', 'Alcance', 'Prioridad', 'Verificación', 'Rol',
    'Qué puede ver', 'Flujo de trabajo', 'Categorías', 'Datos de prueba',
])
def test_nested_name_of_a_field_stays_inside_its_datum(name):
    named, neutral = (grammar.interpreted(block(FORM.format(label)), LIVE)[0] for label in (name, 'Tema'))

    assert rows(FORM.format(name)) == [
        (1, 'Datos para escribir', f'- Nombre: Taller de repaso\n- {name}: Un taller corto\n- Cupo: 20'),
        (1, 'Dónde', 'Salas')]
    assert named.pop('test_data') != neutral.pop('test_data')
    assert named == neutral
    assert grammar.diagnose(block(FORM.format(name)), grammar.DEFAULT_GRAMMAR)['valid'] is True


# En un caso escrito con viñetas, los datos van un paso adentro y los campos siguen siendo campos.
def test_requirement_written_as_a_list_keeps_its_fields():
    text = block('\n  - **Cuenta:** Ana\n  - **Descripción:** Un taller corto').replace('\n**', '\n- **')

    case = grammar.cases(text, LIVE)[0]
    assert [(entry['label'], entry['value']) for entry in case['test_data']] == [
        ('Cuenta', 'Ana'), ('Descripción', 'Un taller corto')]
    assert (case['description'], case['expected_result']) == ('Busca un libro.', 'Aparece el libro.')
    assert case['roles'] == [{'name': 'Lector', 'actions': 'Buscar', 'visibility': 'Libros'}]


# Una línea que divide el documento cierra el bloque sin volverse un dato.
def test_thematic_break_is_not_a_datum():
    assert rows('\n- **Sala:** Infantil\n\n---') == [(1, 'Sala', 'Infantil')]


# El texto conserva negrillas, viñetas y pasos, que la lectura anterior quitaba.
def test_reader_preserves_format_for_people():
    first, second, _ = grammar.cases(LIBRARY, LIVE)

    assert first['expected_result'] == 'Aparece el libro **con su estante**'
    assert first['roles'] == [
        {'name': 'Lector', 'actions': '- Buscar\n- Filtrar', 'visibility': 'Los libros disponibles'}]
    assert second['workflows'] == [
        {'trigger': 'El lector pulsa «Reservar».', 'note': '',
         'steps': ['Se comprueba el préstamo.', 'Se guarda su lugar.']}]


# Un paso puede llevar su propia lista.
def test_step_keeps_its_nested_list():
    text = LIBRARY.replace('1. Se comprueba el préstamo.', '1. Se comprueba el préstamo:\n   - fecha\n   - lector')

    assert grammar.cases(text, LIVE)[1]['workflows'][0]['steps'][0] == 'Se comprueba el préstamo:\n- fecha\n- lector'


# Los dos lectores ven los mismos casos, con los mismos roles y en el mismo orden.
@pytest.mark.parametrize('text', [LIBRARY, markdown()])
def test_both_readers_agree_on_the_document(text):
    for_counts, for_people = grammar.interpreted(text, LIVE), grammar.cases(text, LIVE)

    assert [row['id'] for row in for_people] == [row['id'] for row in for_counts]
    assert [[role['name'] for role in row['roles']] for row in for_people] == [row['role_labels'] for row in for_counts]


# Un documento sin el bloque se interpreta igual que antes, sin campos nuevos.
def test_document_without_test_data_gains_no_field():
    assert all('test_data' not in row for row in grammar.interpreted(markdown(), LIVE))


# El bloque sale de la descripción y el documento sigue siendo válido con la guía publicada.
def test_published_guide_accepts_the_new_block():
    report = grammar.diagnose(LIBRARY, grammar.DEFAULT_GRAMMAR)

    assert (report['valid'], report['valid_count']) == (True, 3)
    assert grammar.interpreted(LIBRARY, LIVE)[0]['description'] == 'El lector busca un libro por su título.'


# Un dato con nombre de campo sigue siendo un error, y el aviso no repite los datos.
def test_reserved_name_is_reported_without_values():
    report = grammar.diagnose(block(' Clave visible\n- Rol: Lector'), grammar.DEFAULT_GRAMMAR)

    assert [item['rule'] for item in report['diagnostics']] == ['role_fields']
    assert 'Clave visible' not in str(report)


def test_quoted_row_hides_the_test_data():
    assert grammar.quoted('**Datos de prueba:** Clave visible') == '**…'


# La guía explica lo mismo en los dos idiomas.
def test_guide_describes_test_data_in_both_languages():
    spanish, english = (grammar.grammar_rules(lang)['test_data'] for lang in ('es', 'en'))

    assert spanish.keys() == english.keys()
    assert 'set_requirement_discovery_test_data' in spanish['passwords']
    assert 'set_requirement_discovery_test_data' in english['passwords']


# La guía que se publica manda a escribir los casos por campos y los datos aparte, y su propia plantilla la cumple.
@pytest.mark.parametrize('lang', ['es', 'en'])
def test_publication_file_keeps_data_out_of_the_document(lang):
    guide = json.loads(PUBLICATION.read_text(encoding='utf-8'))
    syntax, template = guide['schema'][grammar.GRAMMAR_KEY], guide['template'][lang]

    assert grammar.diagnose(template, syntax, lang=lang)['valid'] is True
    assert [case['test_data'] for case in grammar.cases(template, syntax)] == [[], []]
    assert {'set_requirement_discovery_cases', 'set_requirement_discovery_test_data', 'create_requirement_discovery_version'} <= set(re.findall(r'\w+', guide['prompt'][lang]))
