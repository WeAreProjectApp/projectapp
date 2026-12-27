"""A discovery goes from one text to cases without losing a word, and can go back with the latest of everything."""
from datetime import datetime, timezone as tz
from uuid import uuid4

import pytest
from django.core.management import CommandError, call_command
from django.db import connection

from accounts.management.commands.requirement_cases import GOING_BACK
from accounts.models import (
    RequirementAssignment, RequirementCase, RequirementCaseVersion, RequirementDatum, RequirementSignedCopy, RequirementTestData,
)
from accounts.services import requirement_cases as cases
from accounts.services import requirement_categories as cat
from accounts.services import requirement_conversion as conversion
from accounts.services import requirement_forms as forms
from accounts.tests.requirement_conversion_helpers import entry, keep, label, old_library, old_text, revision, seen_before
from accounts.tests.requirement_test_data_helpers import LIBRARY, add, case, node, reading, roles, write
from content.models import ProposalChangeLog, ProposalDocument
from content.services import discovery_document as document
from content.services import proposal_requirements_grammar as grammar
from content.services.proposal_requirements_guide import current_grammar

pytestmark = pytest.mark.django_db
TOKEN = 'gAAAAABinvented-token'
BOOK = {'label': 'Libro', 'value': 'LIB-0102'}
ACCOUNTS = ['Ana Ruiz · `ana@example.test` · Lectores', 'Catálogo › Buscar', 'Leo Paz · `leo@example.test`']
NOTHING, ONE = 'No se escribió nada.', '1 levantamientos convertidos.'


@pytest.fixture
def proposal():
    return old_library()


def levels(proposal):
    """The catalog of the proposal with its readers."""
    catalog = cat.catalog_for(cat.owner(proposal))
    return catalog, catalog.categories.get(key='roles'), catalog.categories.get(key='roles').subcategories.get(key='lector')


def said(proposal):
    return {row['code']: row for row in cases.of(proposal)['cases']}


def own(proposal, code):
    return [(row.group, row.label, row.value) for row in RequirementDatum.objects.filter(
        case_version__case__proposal=proposal, case_version__case__code=code)]


def change(actor, proposal, **fields):
    data = {'request_id': uuid4().hex, 'changes': [{'if_match': cases.etag(said(proposal)[fields['code']]), **fields}]}
    return cases.write(actor, data, proposal)


def everything():
    models = (RequirementCase, RequirementCaseVersion, RequirementDatum, RequirementAssignment, RequirementTestData, ProposalChangeLog)
    return [list(model.objects.order_by('pk').values()) for model in models]


# ── De un texto a casos ──

# Cada caso dice lo que leía el lector de antes, y el texto original se queda como estaba.
def test_each_case_says_what_the_text_said(proposal):
    before = seen_before(proposal)

    conversion.convert()

    after = said(proposal)
    assert list(after) == list(before)
    assert all(after[code][name] == before[code][name] for code in before for name in document.CONTENT)
    proposal.refresh_from_db()
    assert proposal.requirements_discovery['markdown'] == LIBRARY


# Un caso empieza en su primera versión, con la fecha del último cambio del texto y sin parecer editado hoy.
def test_a_case_keeps_the_date_of_its_text(proposal):
    ProposalChangeLog.objects.update(created_at=datetime(2026, 3, 2, tzinfo=tz.utc))

    conversion.convert()

    marks = RequirementCaseVersion.objects.values_list('number', 'edition', 'created_at', 'changed_at', 'created_by')
    assert set(marks) == {(1, 1, *[datetime(2026, 3, 2, tzinfo=tz.utc)] * 2, None)}


# Si había datos en el texto y guardados aparte mandan los guardados, y lo que tapaban pasa a las notas del equipo.
@pytest.mark.parametrize(('code', 'saved', 'kept', 'noted'), [
    ('REQ-001', None, ACCOUNTS, False), ('REQ-002', [BOOK], ['LIB-0102'], False),
    ('REQ-001', [BOOK], ['LIB-0102'], True), ('REQ-001', [], [], True),
], ids=['in the text', 'saved', 'both', 'emptied on purpose'])
def test_the_data_that_counted_are_the_ones_that_stay(proposal, code, saved, kept, noted):
    if saved is not None:
        keep(*(entry(**row) for row in saved), proposal=proposal, req_id=code)

    conversion.convert()

    assert [value for _, _, value in own(proposal, code)][:3] == kept
    assert ('ana@example.test' in said(proposal)[code]['internal_notes']) is noted


# La contraseña pasa con la misma cifra: nadie la descifra para moverla.
def test_a_password_travels_encrypted(proposal):
    keep(entry('Cuenta', 'ana', 1, TOKEN), entry('Sala', '2', 2), proposal=proposal, req_id='REQ-002')

    conversion.convert()

    assert own(proposal, 'REQ-002') == [(1, 'Cuenta', 'ana'), (2, 'Sala', '2')]
    assert list(RequirementDatum.objects.filter(label='Cuenta', value='ana').values_list('password_encrypted', flat=True)) == [TOKEN]


# Cada nivel conserva sus datos y cada caso su clasificación.
def test_levels_and_labels_stay_where_they_were(admin_user, proposal):
    roles(admin_user, {'proposal': proposal})
    catalog, category, reader = levels(proposal)
    keep(entry('Dirección', 'https://biblioteca.example.test'), catalog=catalog)
    keep(entry('Sala', '1'), category=category)
    keep(entry('Cuenta', 'ana', 1, TOKEN), entry('Dónde', 'Catálogo'), subcategory=reader)
    label(proposal, 'REQ-002', reader)

    conversion.convert()

    result = reading(proposal)
    assert [row['label'] for row in result['general']] == ['Dirección']
    assert [row['label'] for row in node(result, 'roles')['test_data']] == ['Sala']
    assert [(row['label'], row['has_password']) for row in node(result, 'roles', 'lector')['test_data']] == [('Cuenta', True), ('Dónde', False)]
    assert case(result, 'REQ-002')['categories'] == [{'category': 'roles', 'subcategory': 'lector'}]


# Repetirla no toca nada, aunque el servidor la corra dos veces.
def test_converting_twice_changes_nothing(admin_user, proposal):
    roles(admin_user, {'proposal': proposal})
    keep(entry('Sala', '1'), category=levels(proposal)[1])
    conversion.convert()
    once = everything()

    assert conversion.convert() == []
    assert everything() == once


# Lo que no cabe detiene todo: ninguna propuesta queda a medias, y el aviso dice cuál y dónde, sin enseñar el texto.
def test_it_stops_before_losing_anything(proposal):
    long = old_library(LIBRARY.replace('Reservar un libro prestado', 'Reservar ' * 40))

    with pytest.raises(conversion.ConversionError) as error:
        conversion.convert()

    assert f'Propuesta {long.pk}: REQ-002' in str(error.value)
    assert 'Reservar' not in str(error.value)
    assert not RequirementCase.objects.exists()


# Sin la palabra que falta no se guarda nada: la comprobación mira lo que quedó en las tablas, no lo que se quiso guardar.
def test_it_reads_the_tables_again(monkeypatch, proposal):
    monkeypatch.setattr(conversion, '_rows', lambda entries: [])

    with pytest.raises(conversion.ConversionError, match='REQ-001: sus datos de prueba no son los mismos'):
        conversion.convert()
    assert not RequirementCase.objects.exists()


# Un renglón bajo una etiqueta que nadie recoge va a las notas del equipo, aunque diga lo mismo que el título del módulo.
def test_a_row_below_a_label_is_not_lost():
    proposal = old_library('## MÓDULO 1 · Lectura nocturna\n' + LIBRARY.replace(
        '**Descripción:** El lector reserva un libro.', '**Qué puede hacer:**\n- Lectura nocturna\n**Descripción:** El lector reserva un libro.'))

    conversion.convert()

    assert said(proposal)['REQ-002']['internal_notes'] == '**Qué puede hacer:**\n- Lectura nocturna'


# Con una pérdida puesta a propósito la conversión se detiene, aunque la palabra esté en el módulo, en otro caso o en un dato guardado aparte.
def test_it_stops_when_a_word_that_is_also_elsewhere_is_lost(monkeypatch):
    text = '## MÓDULO 1 · Lectura nocturna\n' + LIBRARY.replace('El lector reserva un libro.', 'El lector reserva una lectura nocturna.')
    proposal, reader = old_library(text), grammar.parts
    keep(entry('Sala', 'Lectura nocturna'), proposal=proposal, req_id='REQ-002')

    def careless(markdown, config):
        parts = reader(markdown, config)
        parts['cases'][1]['description'] = parts['cases'][1]['description'].replace(' una lectura nocturna', '')
        return parts

    monkeypatch.setattr(grammar, 'parts', careless)

    row = text.splitlines().index('**Descripción:** El lector reserva una lectura nocturna.') + 1
    with pytest.raises(conversion.ConversionError, match=rf'3 palabras sin casa, renglones .*\b{row}\b'):
        conversion.convert()
    assert not RequirementCase.objects.exists()


# De lo ya firmado queda una copia exacta, con la huella que cita el historial.
def test_a_signed_text_keeps_its_bytes(proposal):
    ProposalDocument.objects.create(proposal=proposal, document_type='legal_annex', title='Anexo de prueba')

    conversion.convert()

    copy = RequirementSignedCopy.objects.get(proposal=proposal)
    assert (copy.markdown, copy.revision) == (LIBRARY, revision(LIBRARY))


# Las tablas de la migración son las de ese momento, sin los servicios: la conversión no depende de ellos.
def test_it_runs_with_the_tables_of_a_migration(proposal):
    from django.apps import apps
    from django.db.migrations.state import ProjectState

    conversion.convert(forms.tables(ProjectState.from_apps(apps).apps))

    assert list(said(proposal)) == ['REQ-001', 'REQ-002', 'REQ-003']


# ── Sólo mirar ──

def test_checking_writes_nothing_and_needs_no_new_table(capsys, monkeypatch, proposal):
    keep(entry(**BOOK), proposal=proposal, req_id='REQ-001')
    new = [model._meta.db_table for model in (RequirementCase, RequirementCaseVersion, RequirementDatum, RequirementSignedCopy)]
    monkeypatch.setattr(connection.introspection, 'table_names', lambda: ['content_businessproposal', 'accounts_requirementtestdata'])

    def refuse(execute, sql, params, many, context):
        assert not sql.startswith(('INSERT', 'UPDATE', 'DELETE'))
        assert not any(f'"{table}"' in sql for table in (*new, 'accounts_requirementsection', 'case_id'))
        return execute(sql, params, many, context)

    with connection.execute_wrapper(refuse):
        call_command('requirement_cases', 'check')

    lines = capsys.readouterr().out.splitlines()
    assert lines[1:] == [
        '  3 casos · 3 textos · 6 datos en el texto · 1 guardados aparte',
        '  REQ-001 · 6 datos del texto, ocultos por los guardados → notas internas',
        '  Cada palabra tiene su casa · se puede convertir', 'No se escribió nada.']


# Una contraseña que estaba a la vista en el texto se avisa, también si ya no se usaba y pasa a las notas.
@pytest.mark.parametrize('hidden', [False, True])
def test_checking_notices_a_password_in_sight(capsys, hidden):
    proposal = old_library(LIBRARY.replace('- Usa siempre el buscador grande.', '- **Contraseña:** Estante*2026*'))
    if hidden:
        keep(entry(**BOOK), proposal=proposal, req_id='REQ-001')

    call_command('requirement_cases', 'check')

    shown = capsys.readouterr().out
    assert 'Revisar: REQ-001 · parece que tiene una contraseña a la vista' in shown
    assert 'Estante' not in shown


# Lo que conviene revisar antes se dice con su caso y su renglón, y nunca con sus palabras.
def test_checking_points_to_what_needs_a_look(capsys, admin_user):
    text = LIBRARY.replace('El bibliotecario recibe el libro.', 'El bibliotecario recibe el libro.\n\nNota interna: Acta del 12.')
    proposal = old_library(text)
    ProposalDocument.objects.create(proposal=proposal, document_type='legal_annex', title='Anexo de prueba')
    ProposalChangeLog.objects.create(proposal=proposal, change_type='updated', field_name='requirements_discovery', new_value='otra huella')
    roles(admin_user, {'proposal': proposal})
    label(proposal, 'REQ-009', levels(proposal)[2])
    row = text.splitlines().index('Nota interna: Acta del 12.') + 1

    call_command('requirement_cases', 'check')

    shown = capsys.readouterr().out
    assert [line.strip() for line in shown.splitlines() if 'Revisar' in line] == [
        f'Revisar: REQ-003 · renglón {row}: una nota interna que el cliente lee',
        'Revisar: REQ-009 · tiene etiquetas o datos y ya no está en el texto: no se convierte',
        'Revisar: el texto no es el último que anotó el historial']
    assert 'Acta' not in shown


def test_checking_fails_when_something_does_not_match(capsys, proposal):
    old_library(LIBRARY.replace('### REQ-003', '### REQ-002'))

    with pytest.raises(CommandError, match='1 levantamientos no se pueden convertir'):
        call_command('requirement_cases', 'check')
    assert 'No cuadra: REQ-002' in capsys.readouterr().out


# Desde una terminal, Django revisa el sistema antes de cada orden, y la orden hace sólo lo que se le pidió.
@pytest.mark.parametrize(('action', 'ending'), [('check', NOTHING), ('convert', ONE), ('restore', GOING_BACK)])
def test_the_command_runs_from_a_terminal(capsys, proposal, action, ending):
    call_command('requirement_cases', action, skip_checks=False)

    assert [line for line in capsys.readouterr().out.splitlines() if line in (NOTHING, ONE, GOING_BACK)] == [ending]


# ── La vuelta atrás ──

# La versión anterior lee lo último que se escribió: texto, datos y clasificación.
def test_going_back_reads_the_latest(admin_user, proposal):
    conversion.convert()
    roles(admin_user, {'proposal': proposal})
    change(admin_user, proposal, mode='update', code='REQ-002', expected_result='Queda en la fila tres días.')
    write(admin_user, proposal, add({'req_id': 'REQ-002'}, BOOK), add({'category': 'roles', 'subcategory': 'lector'}, {'label': 'Sala'}))
    cat.change_tags(cat.catalog_for(cat.owner(proposal), lock=True), admin_user, [
        {'req_id': 'REQ-002', 'mode': 'replace', 'categories': [{'category': 'roles', 'subcategory': 'lector'}]}], proposal=proposal)

    conversion.restore()

    before = seen_before(proposal)
    assert before['REQ-002']['expected_result'] == 'Queda en la fila tres días.'
    assert [row['value'] for row in before['REQ-002']['test_data']] == ['LIB-0102']
    assert [row['value'] for row in before['REQ-001']['test_data']][:3] == ACCOUNTS
    assert [row['label'] for row in RequirementTestData.objects.get(subcategory__key='lector').entries] == ['Sala']
    assert list(RequirementAssignment.objects.values_list('proposal', 'req_id')) == [(proposal.pk, 'REQ-002')]


# Donde nadie cambió nada quedan los bytes de siempre.
def test_going_back_keeps_an_untouched_text(proposal):
    conversion.convert()

    assert conversion.restore() == [(proposal, 'same')]
    proposal.refresh_from_db()
    assert proposal.requirements_discovery['markdown'] == LIBRARY


# Un caso al que se le quitaron los datos no los recupera del texto viejo.
def test_going_back_does_not_revive_removed_data(admin_user, proposal):
    conversion.convert()
    write(admin_user, proposal, {'req_id': 'REQ-001', 'mode': 'replace', 'entries': []})

    conversion.restore()

    assert seen_before(proposal)['REQ-001']['test_data'] == []


# Lo que nace y lo que se retira también vuelve: el texto se escribe con los casos que hay.
def test_going_back_carries_new_and_withdrawn_cases(admin_user, proposal):
    conversion.convert()
    cases.write(admin_user, {'request_id': 'nuevo', 'changes': [{'mode': 'add', 'title': 'Renovar un préstamo', 'after': 'REQ-001'}]}, proposal)
    with pytest.raises(cases.ConfirmationRequired) as asked:
        change(admin_user, proposal, mode='withdraw', code='REQ-003')
    cases.write(admin_user, {
        'request_id': 'retiro', 'confirm': True, 'preview_hash': asked.value.detail['preview_hash'],
        'changes': [{'mode': 'withdraw', 'code': 'REQ-003', 'if_match': cases.etag(said(proposal)['REQ-003'])}]}, proposal)

    conversion.restore()

    assert {code: row['title'] for code, row in seen_before(proposal).items()} == {
        'REQ-001': 'Buscar un libro', 'REQ-004': 'Renovar un préstamo', 'REQ-002': 'Reservar un libro prestado'}


# Al avanzar otra vez se empareja por código: quedan las notas, las señales y las filas de siempre.
def test_going_forward_again_keeps_what_the_old_form_cannot_say(admin_user, proposal):
    conversion.convert()
    roles(admin_user, {'proposal': proposal})
    write(admin_user, proposal, add({'category': 'roles', 'subcategory': 'lector'}, {'label': 'Cuenta', 'value': 'ana'}))
    account = RequirementDatum.objects.get(subcategory__key='lector')
    write(admin_user, proposal, {'req_id': 'REQ-002', 'mode': 'point', 'ids': [str(account.pk)]})
    change(admin_user, proposal, mode='update', code='REQ-002', internal_notes='Acta del 12')
    kept = RequirementCase.objects.get(code='REQ-002').pk
    conversion.restore()
    proposal.refresh_from_db()
    proposal.requirements_discovery['markdown'] = proposal.requirements_discovery['markdown'].replace('Queda en la fila.', 'Queda en la fila dos días.')
    proposal.save(update_fields=['requirements_discovery'])

    conversion.convert()

    row = said(proposal)['REQ-002']
    assert (row['pk'], row['expected_result'], row['internal_notes']) == (kept, 'Queda en la fila dos días.', 'Acta del 12')
    assert [used['id'] for used in case(reading(proposal), 'REQ-002')['uses']] == [str(account.pk)]


# La versión anterior cambia un dato de un nivel y añade otro: el que sigue igual conserva su fila, y quien lo señala no lo pierde.
def test_going_forward_again_reads_the_data_of_a_level(admin_user, proposal):
    roles(admin_user, {'proposal': proposal})
    keep(entry('Cuenta', 'ana', 1, TOKEN), entry('Sala', '1', 2), subcategory=levels(proposal)[2])
    conversion.convert()
    account = RequirementDatum.objects.get(subcategory__key='lector', label='Cuenta')
    write(admin_user, proposal, {'req_id': 'REQ-002', 'mode': 'point', 'ids': [str(account.pk)]})
    conversion.restore()
    old = RequirementTestData.objects.get(subcategory__key='lector')
    old.entries = [old.entries[0], {**old.entries[1], 'value': '2'}, entry('Dónde', 'Catálogo', 3)]
    old.save(update_fields=['entries'])

    conversion.convert()

    rows = RequirementDatum.objects.filter(subcategory__key='lector')
    assert [(row.label, row.value) for row in rows] == [('Cuenta', 'ana'), ('Sala', '2'), ('Dónde', 'Catálogo')]
    assert (rows[0], [used['id'] for used in case(reading(proposal), 'REQ-002')['uses']]) == (account, [str(account.pk)])


# Volver y arrepentirse no pierde lo que se siguió escribiendo: sin nadie en la versión anterior, los casos mandan.
def test_going_back_by_mistake_loses_no_edit(admin_user, proposal):
    conversion.convert()
    conversion.restore()
    change(admin_user, proposal, mode='update', code='REQ-002', title='Pedir un libro')

    call_command('requirement_cases', 'convert')
    assert said(proposal)['REQ-002']['title'] == 'Pedir un libro'
    conversion.restore()

    assert seen_before(proposal)['REQ-002']['title'] == 'Pedir un libro'


# Lo que escribió la versión anterior no se pisa: ya es lo último, y volver otra vez lo deja como está.
def test_going_back_again_does_not_step_on_the_previous_version(capsys, proposal):
    conversion.convert()
    conversion.restore()
    old_text(proposal, 'Queda en la fila.', 'Queda en la fila dos días.')

    call_command('requirement_cases', 'restore')

    assert 'conserva lo que escribió la versión anterior' in capsys.readouterr().out
    assert seen_before(proposal)['REQ-002']['expected_result'] == 'Queda en la fila dos días.'


# Un levantamiento que nunca se convirtió sólo existe en su forma anterior: volver no lo toca.
def test_going_back_leaves_alone_what_was_never_converted(admin_user, proposal):
    roles(admin_user, {'proposal': proposal})
    keep(entry('Sala', '1'), category=levels(proposal)[1])
    before = (seen_before(proposal), list(RequirementTestData.objects.values()))

    assert conversion.restore() == [(proposal, 'previous')]

    assert (seen_before(proposal), list(RequirementTestData.objects.values())) == before


# Un caso a medias no impide avanzar otra vez: se conserva y se dice qué le falta.
def test_going_forward_again_keeps_an_unfinished_case(admin_user, capsys, proposal):
    conversion.convert()
    cases.write(admin_user, {'request_id': 'a-medias', 'changes': [{'mode': 'add', 'title': 'Renovar un préstamo'}]}, proposal)
    kept = said(proposal)['REQ-004']
    conversion.restore()
    proposal.refresh_from_db()
    proposal.requirements_discovery['markdown'] += '\n'
    proposal.save(update_fields=['requirements_discovery'])

    call_command('requirement_cases', 'check')
    conversion.convert()

    assert said(proposal)['REQ-004'] == kept
    assert [line.rpartition(': ')[2] for line in capsys.readouterr().out.splitlines() if 'Revisar' in line] == [
        'Completa descripción.', 'Completa resultado esperado.', 'Describe un rol o un flujo de trabajo.']


# Ir y volver sin que nadie escriba no mueve la marca que el cliente tendría que aprobar, ni la fila que otro caso señala.
def test_going_back_and_forward_alone_changes_no_case(admin_user, proposal):
    roles(admin_user, {'proposal': proposal})
    keep(entry('Cuenta', 'ana', 1, TOKEN), subcategory=levels(proposal)[2])
    conversion.convert()
    write(admin_user, proposal, add({'req_id': 'REQ-002'}, BOOK))
    before = [list(model.objects.order_by('pk').values()) for model in (RequirementCaseVersion, RequirementDatum)]

    conversion.restore()
    conversion.convert()

    assert [list(model.objects.order_by('pk').values()) for model in (RequirementCaseVersion, RequirementDatum)] == before


# El documento que sale de los casos lo lee igual el lector de siempre.
def test_the_written_document_reads_the_same(proposal):
    conversion.convert()
    discovery = cases.of(proposal)

    text = cases.write_document(proposal, discovery)

    assert document.revision(document.read(text, current_grammar())) == document.revision(discovery)
