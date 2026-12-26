"""The script that proposes shared levels moves what repeats and loses nothing. Every datum is invented."""
import importlib.util
import json
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / 'scripts/propose_requirement_test_data.py'
spec = importlib.util.spec_from_file_location('propose_requirement_test_data', SCRIPT)
script = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = script
spec.loader.exec_module(script)

READER, LIBRARIAN = script.Level('roles', 'lector'), script.Level('roles', 'bibliotecario')
NAMES = {READER: 'Roles › Lector', LIBRARIAN: 'Roles › Bibliotecario'}
ANA = '- **Cuenta:** Ana Ruiz · `ana@example.test` · Sala infantil'


def requirement(number, levels, data):
    tags = f"**Categorías:** {'; '.join(NAMES[level] for level in levels)}\n" if levels else ''
    block = '\n'.join(['**Datos de prueba:**', '', *data, '', '']) if data else ''
    return (f'### REQ-{number:03} — Caso {number}\n{tags}**Descripción:** Algo que ana@example.test no cambia.\n\n{block}'
            '**Rol:** Lector\n**Qué puede hacer:** Leer\n**Qué puede ver:** Libros\n**Resultado esperado:** Funciona.\n')


def text(cases, section=''):
    return section + '\n'.join(requirement(number, levels, data) for number, (levels, data) in cases.items())


def reading(general=(), reader=()):
    """The answer of the outline tool, with the data that the shared levels already have."""
    return {'general': list(general), 'requirements': [], 'dimensions': [{
        'key': 'roles', 'name': 'Roles', 'test_data': [], 'subcategories': [
            {'key': 'lector', 'name': 'Lector', 'test_data': list(reader)},
            {'key': 'bibliotecario', 'name': 'Bibliotecario', 'test_data': []}],
    }]}


def propose(*markdowns, **data):
    """Run the proposal over one or two phases. Losing an address always fails."""
    payload = reading(**data)
    catalog = script.Catalog([payload])
    phases = [script.Phase(f'fase-{index}', markdown, payload, catalog) for index, markdown in enumerate(markdowns, 1)]
    moves, levels, documents, pending = script.propose(phases, catalog)
    assert script.lost(phases, levels, documents, [payload] * len(phases), catalog) == []
    return script.changes_of(moves), documents, script.report(moves, levels, catalog, phases, pending)


def blocks(markdown):
    grammar = script.load_grammar()
    return {case['id']: [(entry['label'], entry['value']) for entry in case['test_data']]
            for case in grammar.cases(markdown, grammar.DEFAULT_GRAMMAR)}


# La cuenta sube a la sub-categoría de los casos que la usan, y cada caso conserva quién es.
def test_account_moves_to_the_subcategory_that_covers_it():
    changes, documents, _ = propose(text({1: ([READER], [ANA]), 2: ([READER, LIBRARIAN], [ANA]), 3: ([LIBRARIAN], [])}))

    assert changes == [{'category': 'roles', 'subcategory': 'lector', 'mode': 'add',
                        'entries': [{'group': 1, 'label': 'Ana Ruiz', 'value': '`ana@example.test`'}]}]
    assert blocks(documents['fase-1'])['REQ-001'] == [('Cuenta', 'Ana Ruiz · Sala infantil')]


@pytest.mark.parametrize(('cases', 'expected'), [
    ({1: ([READER], [ANA]), 2: ([LIBRARIAN], [ANA])}, {'general': True}),
    ({1: ([READER], [ANA]), 2: ([LIBRARIAN], [ANA]), 3: ([READER], [])}, {'category': 'roles'}),
    ({1: ([READER], [ANA]), 2: ([], [ANA]), 3: ([READER], [])}, {'general': True}),
], ids=['every-requirement', 'whole-category', 'without-common-category'])
def test_level_covers_every_requirement_that_uses_the_value(cases, expected):
    change, = propose(text(cases))[0]

    assert {key: value for key, value in change.items() if key not in ('mode', 'entries')} == expected


# Lo que usa un solo caso se queda en él, letra por letra.
def test_unique_data_stay_in_their_requirement():
    source = text({1: ([READER], [ANA]), 2: ([READER], ['- **Hoja:** `libros.csv`'])})
    changes, documents, _ = propose(source)

    assert changes == []
    assert documents['fase-1'] == source


# Dos fases del mismo proyecto comparten sus categorías: el dato va una sola vez para las dos.
def test_two_phases_share_one_datum():
    changes, documents, _ = propose(text({1: ([READER], [ANA]), 2: ([LIBRARIAN], [])}), text({1: ([READER], [ANA])}))

    assert [len(change['entries']) for change in changes] == [1]
    assert 'ana@example.test' not in str([blocks(document) for document in documents.values()])


SECTION = '''## Datos de prueba

- **Todo es ficticio.** Nadie recibe correos.
- **Dirección:** https://biblioteca.example.test

### Lector

| Para qué sirve | Cuenta |
| --- | --- |
| Usar la biblioteca | Ana Ruiz · `ana@example.test` · Sala infantil<br>Leo Paz · `leo@example.test` |

No uses la cuenta de Sara.

## Casos

'''


# El apartado común se reparte: lo suelto es general y cada encabezado va a su sub-categoría.
def test_common_section_is_placed_by_its_headings():
    changes, documents, _ = propose(text({1: ([READER], [ANA]), 2: ([LIBRARIAN], [])}, SECTION))

    general, reader = changes
    assert [entry['label'] for entry in general['entries']] == ['Todo es ficticio', 'Dirección']
    assert [(entry['label'], entry['value']) for entry in reader['entries']] == [
        ('', 'No uses la cuenta de Sara.'), ('Usar la biblioteca', 'Ana Ruiz · `ana@example.test` · Sala infantil'),
        ('Usar la biblioteca', 'Leo Paz · `leo@example.test`')]
    assert documents['fase-1'].startswith('## Casos')
    assert blocks(documents['fase-1'])['REQ-001'] == [('Cuenta', 'Ana Ruiz · Sala infantil')]


# La introducción del apartado habla del propio apartado: no sube como dato, y el informe lo dice.
def test_introduction_of_the_common_section_is_not_a_datum():
    opening = 'Lo común está aquí,\nuna sola vez.'
    changes, _, notes = propose(text({1: ([READER], [])}, SECTION.replace('- **Todo es', f'{opening}\n\n- **Todo es')))

    assert [entry['label'] for entry in changes[0]['entries']] == ['Todo es ficticio', 'Dirección']
    assert 'no se propone como dato: «Lo común está aquí, una sola vez.»' in notes


# La misma cuenta con otro propósito en la otra fase no sale dos veces ni pierde el propósito.
def test_second_purpose_joins_the_first():
    other = SECTION.replace('Usar la biblioteca', 'Renovar un préstamo')
    changes, _, _ = propose(text({1: ([READER], [])}, SECTION), text({1: ([READER], [])}, other))

    accounts = [entry for entry in changes[1]['entries'] if 'ana@' in entry['value']]
    assert [(entry['label'], entry['value'].split('\n')[1]) for entry in accounts] == [
        ('Usar la biblioteca', '- También: Renovar un préstamo')]


# Una cuenta que ya tiene sitio no se propone otra vez: el caso que no la hereda conserva su copia y se avisa.
def test_account_out_of_reach_is_reported():
    changes, documents, notes = propose(text({1: ([READER], []), 2: ([LIBRARIAN], [ANA])}, SECTION))

    assert str(changes).count('ana@example.test') == 1
    assert blocks(documents['fase-1'])['REQ-002'] == [('Cuenta', 'Ana Ruiz · `ana@example.test` · Sala infantil')]
    assert 'fase-1 REQ-002 usa `ana@example.test`, que está en Roles › Lector.' in notes


# Un enlace con el mismo nombre arriba sobra en el caso. El bloque vacío desaparece.
def test_link_inherited_by_name_leaves_the_requirement():
    link = '- **Dirección:** https://biblioteca.example.test'
    _, documents, _ = propose(text({1: ([READER], [link]), 2: ([READER], [link, '- **Sala:** Infantil'])}))

    assert blocks(documents['fase-1']) == {'REQ-001': [], 'REQ-002': [('Sala', 'Infantil')]}
    assert documents['fase-1'].count('Datos de prueba') == 1


# Un enlace sube como se escribió, y dos que sólo cambian en una mayúscula son dos.
def test_links_keep_their_capitals():
    first, second = ('- **Sala:** https://biblioteca.example.test/Sala-A', '- **Sala:** https://biblioteca.example.test/sala-a')
    cases = {1: ([READER], [first]), 2: ([READER], [first]), 3: ([READER], [second]), 4: ([READER], [second]), 5: ([LIBRARIAN], [])}
    changes, _, _ = propose(text(cases))

    assert [entry['value'] for entry in changes[0]['entries']] == [
        '`https://biblioteca.example.test/Sala-A`', '`https://biblioteca.example.test/sala-a`']


# Un campo de formulario que se llama «Descripción» no termina los datos del caso.
def test_nested_field_name_does_not_end_the_block():
    form = ['- **Datos para escribir:**', '  - Descripción: Un taller corto', ANA]
    _, documents, _ = propose(text({1: ([READER], form), 2: ([READER], [ANA]), 3: ([LIBRARIAN], [])}))

    assert blocks(documents['fase-1'])['REQ-001'] == [
        ('Datos para escribir', '- Descripción: Un taller corto'), ('Cuenta', 'Ana Ruiz · Sala infantil')]


# Entre varias cuentas el caso sigue diciendo cuál es la suya, aunque no tuviera nombre.
def test_requirement_still_says_which_account_it_uses():
    first, second = '- **Cuenta:** `ana@example.test`', '- **Cuenta:** `leo@example.test`'
    cases = {1: ([READER], [first]), 2: ([READER], [first]), 3: ([READER], [second]), 4: ([READER], [second]), 5: ([LIBRARIAN], [])}
    _, documents, _ = propose(text(cases))

    assert blocks(documents['fase-1'])['REQ-003'] == [('Cuenta', 'leo')]


# Lo que ya está guardado arriba no se vuelve a proponer, sólo sale del texto.
def test_saved_level_is_not_proposed_again():
    saved = [{'label': 'Cuenta', 'value': 'Ana Ruiz · `ana@example.test`'}]
    changes, documents, _ = propose(text({1: ([READER], [ANA]), 2: ([READER], [ANA])}), reader=saved)

    assert changes == []
    assert blocks(documents['fase-1'])['REQ-002'] == [('Cuenta', 'Ana Ruiz · Sala infantil')]


# Fuera del bloque de datos no cambia nada, ni los finales de línea.
def test_only_test_data_change():
    source = text({1: ([READER], [ANA]), 2: ([READER], [ANA]), 3: ([LIBRARIAN], [])}).replace('\n', '\r\n')
    documents = propose(source)[1]

    assert documents['fase-1'].count('Algo que ana@example.test no cambia.\r\n') == 3
    assert documents['fase-1'] == source.replace(' · `ana@example.test`', '')


# Un correo dentro de una frase se queda: sin él la frase no se entiende.
def test_value_inside_a_sentence_stays():
    sentence = '- **Aviso:** escribe a ana@example.test y espera'
    _, documents, notes = propose(text({1: ([READER], [ANA]), 2: ([READER], [ANA, sentence]), 3: ([LIBRARIAN], [])}))

    assert blocks(documents['fase-1'])['REQ-002'][1] == ('Aviso', 'escribe a ana@example.test y espera')


# Una sublista conserva su sangría y el resto de sus líneas.
def test_nested_data_keep_their_shape():
    nested = ['- **Datos para escribir:**', '  - **Correo:** `ana@example.test`', '  - **Sala:** Infantil']
    _, documents, _ = propose(text({1: ([READER], nested), 2: ([READER], [ANA]), 3: ([LIBRARIAN], [])}))

    assert blocks(documents['fase-1'])['REQ-001'] == [('Datos para escribir', '- **Correo:** Ana Ruiz\n- **Sala:** Infantil')]


# Un archivo y una línea entera que se repiten se listan para decidir a mano.
def test_report_lists_what_a_person_decides():
    data = [ANA, '- **Dónde:** Catálogo › Buscar', '- **Hoja:** `libros.csv`']
    changes, documents, notes = propose(text({1: ([READER], data), 2: ([READER], data), 3: ([LIBRARIAN], [])}))

    assert len(changes[0]['entries']) == 1
    assert '`libros.csv` se nombra en fase-1 REQ-001, fase-1 REQ-002.' in notes
    assert '- **Dónde:** Catálogo › Buscar\n  Se repite entero en fase-1 REQ-001, fase-1 REQ-002.' in notes
    assert 'Estaba en fase-1 REQ-001, fase-1 REQ-002.' in notes


def run(folder, markdown, payload):
    (folder / 'fase.md').write_text(markdown, encoding='utf-8')
    (folder / 'fase.json').write_text(json.dumps(payload), encoding='utf-8')
    return script.main(['--phase', str(folder / 'fase.md'), str(folder / 'fase.json'), '--output', str(folder / 'out')])


# La orden escribe la propuesta y deja intactos los originales. Sin líneas de categorías usa la clasificación del JSON.
def test_command_writes_a_proposal(tmp_path, capsys):
    source = text({1: ([], [ANA]), 2: ([], [ANA]), 3: ([], [])})
    rows = [{'id': key, 'categories': [{'category': 'roles', 'subcategory': 'lector'}]} for key in ('REQ-001', 'REQ-002')]

    code = run(tmp_path, source, {**reading(), 'requirements': rows})

    assert code == 0
    assert json.loads((tmp_path / 'out/changes.json').read_text())[0]['subcategory'] == 'lector'
    assert (tmp_path / 'fase.md').read_text(encoding='utf-8') == source
    assert '1 datos suben de nivel' in capsys.readouterr().out


# Si algo se fuera a perder, no se escribe nada.
def test_command_refuses_to_lose_data(tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(script, 'rewrite', lambda phase, *_: phase.markdown.replace('`ana@example.test`', ''))

    code = run(tmp_path, text({1: ([READER], [ANA]), 2: ([LIBRARIAN], [])}), reading())

    assert code == 1
    assert 'fase · REQ-001 · ana@example.test' in capsys.readouterr().err
    assert not (tmp_path / 'out').exists()
