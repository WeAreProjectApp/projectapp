"""One place writes the cases of a discovery: by fields, all or none, and never what somebody signed."""
from uuid import uuid4

import pytest
from rest_framework.exceptions import ValidationError

from accounts.models import RequirementAssignment, RequirementCase, RequirementDatum
from accounts.services import requirement_cases as cases
from accounts.services.delivery_access import DeliveryConflict
from accounts.tests.requirement_test_data_helpers import add, case, classified, confirmed, library, node, reading, write as write_data
from content.models import ProposalChangeLog, ProposalDocument
from content.services.proposal_requirements_discovery import document

pytestmark = pytest.mark.django_db
READER = {'category': 'roles', 'subcategory': 'lector'}
BOOK = {'label': 'Libro', 'value': 'LIB-0102'}
RENEW = {
    'title': 'Renovar un préstamo', 'description': 'El lector pide más días.', 'expected_result': 'Aparece la nueva fecha.',
    'roles': [{'name': 'Lector', 'actions': 'Renovar', 'visibility': 'Sus préstamos'}],
    'workflows': [{'trigger': 'Faltan dos días.', 'note': '', 'steps': ['Se avisa al lector.', 'El lector pulsa «Renovar».']}],
}


@pytest.fixture
def proposal(admin_user):
    return classified(admin_user, library())


def said(proposal):
    return {row['code']: row for row in cases.of(proposal)['cases']}


def write(actor, proposal, *changes, **extra):
    return cases.write(actor, {'request_id': uuid4().hex, 'changes': list(changes), **extra}, proposal)


def change(proposal, mode, code, **fields):
    return {'mode': mode, 'code': code, 'if_match': cases.etag(said(proposal)[code]), **fields}


def last_note(proposal):
    return ProposalChangeLog.objects.filter(proposal=proposal, field_name='requirements_discovery').order_by('-pk').first().description


# ── Un caso nuevo ──

# Nace con el número que sigue, donde se pidió y ya clasificado.
def test_a_new_case_is_born_in_its_place(admin_user, proposal):
    result = write(admin_user, proposal, {'mode': 'add', 'after': 'REQ-001', 'categories': [READER], **RENEW})

    row = said(proposal)['REQ-004']
    assert (result['added'], list(said(proposal))) == (['REQ-004'], ['REQ-001', 'REQ-004', 'REQ-002', 'REQ-003'])
    assert {name: row[name] for name in RENEW} == RENEW
    assert (row['number'], row['edition']) == (1, 1)
    assert case(reading(proposal), 'REQ-004')['categories'] == [READER]


# El primer caso de una propuesta vacía no necesita un documento.
def test_a_discovery_can_start_with_one_case(admin_user):
    from content.models import BusinessProposal
    empty = BusinessProposal.objects.create(title='Biblioteca del Río', client_name='Biblioteca ficticia', status='negotiating')

    write(admin_user, empty, {'mode': 'add', **RENEW})

    assert '### REQ-001 — Renovar un préstamo' in document(empty)['markdown']


# Un caso se puede guardar a medias, y la lectura del equipo dice qué le falta.
def test_an_unfinished_case_says_what_it_lacks(admin_user, proposal):
    write(admin_user, proposal, {'mode': 'add', 'title': 'Renovar un préstamo'}, {'mode': 'add', **RENEW})

    result = reading(proposal)
    assert {code: case(result, code)['missing'] for code in ('REQ-001', 'REQ-002', 'REQ-004', 'REQ-005')} == {
        'REQ-001': ['workflows'], 'REQ-002': [], 'REQ-004': ['description', 'workflows', 'expected_result'], 'REQ-005': []}
    assert 'missing' not in case(reading(proposal, client_preview=True), 'REQ-004')


# ── Corregir ──

def test_only_the_fields_that_were_sent_change(admin_user, proposal):
    before = said(proposal)

    write(admin_user, proposal, change(proposal, 'update', 'REQ-002', expected_result='Queda en la fila tres días.'))

    after = said(proposal)
    assert after['REQ-002'] == {**before['REQ-002'], 'expected_result': 'Queda en la fila tres días.',
                                'edition': 2, 'changed_at': after['REQ-002']['changed_at']}
    assert (after['REQ-001'], after['REQ-003']) == (before['REQ-001'], before['REQ-003'])
    assert 'Queda en la fila tres días.' in document(proposal)['markdown']


# Lo que sólo ve el equipo no cambia lo que el cliente aprobaría, ni sale en el documento.
def test_internal_notes_stay_with_the_team(admin_user, proposal):
    text = document(proposal)

    write(admin_user, proposal, change(proposal, 'update', 'REQ-002', internal_notes='Acta del 12'))

    assert (said(proposal)['REQ-002']['edition'], said(proposal)['REQ-002']['internal_notes']) == (1, 'Acta del 12')
    assert document(proposal) == text


# El historial dice quién, qué caso y qué parte. Nunca el texto.
def test_the_history_names_cases_and_parts(admin_user, proposal):
    write(admin_user, proposal, change(proposal, 'update', 'REQ-002', title='Pedir un libro', expected_result='Otra cosa.'),
          {'mode': 'move', 'code': 'REQ-003', 'before': 'REQ-001'})

    note = last_note(proposal)
    assert note == f'{admin_user.username} cambió REQ-002 (el título, el resultado esperado); movió REQ-003.'


# Guardar lo mismo no deja rastro.
def test_saving_the_same_leaves_no_trace(admin_user, proposal):
    notes = ProposalChangeLog.objects.count()

    result = write(admin_user, proposal, change(proposal, 'update', 'REQ-002', title='Reservar un libro prestado'))

    assert (result['changed'], ProposalChangeLog.objects.count(), said(proposal)['REQ-002']['edition']) == ([], notes, 1)


# Un texto que el documento leería como otro campo no se guarda, y se dice la línea.
@pytest.mark.parametrize('text', ['**Resultado esperado:** otro', '### REQ-009 — Otro caso', '- **Categorías:** Roles › Lector'])
def test_a_text_cannot_become_another_field(admin_user, proposal, text):
    with pytest.raises(ValidationError) as error:
        write(admin_user, proposal, change(proposal, 'update', 'REQ-002', description=f'El lector reserva.\n\n{text}'))

    assert error.value.detail['code'] == 'case_text'
    assert said(proposal)['REQ-002']['description'] == 'El lector reserva un libro.'


# El aviso nombra la parte que cambiaría, y no otra que está bien.
def test_a_refusal_names_the_part_that_would_change(admin_user, proposal):
    with pytest.raises(ValidationError) as error:
        write(admin_user, proposal, change(proposal, 'update', 'REQ-002', priority='Alta · **Verificación:** se mira'))

    assert [(row['code'], row['part']) for row in error.value.detail['cases']] == [('REQ-002', 'priority')]
    assert str(error.value.detail['detail']).startswith('REQ-002, la prioridad: ')


# ── El módulo ──

# Sin uno propio, el caso toma el del título que tiene encima, también recién creado. El documento no lo repite.
@pytest.mark.parametrize(('place', 'title'), [
    ({'after': 'REQ-001'}, 'MÓDULO 1 · Catálogo'), ({'before': 'REQ-003'}, 'MÓDULO 2 · Devoluciones'), ({}, 'MÓDULO 2 · Devoluciones'),
], ids=['below another', 'above another', 'at the end'])
def test_a_new_case_takes_the_module_of_its_place(admin_user, proposal, place, title):
    write(admin_user, proposal, {'mode': 'add', **place, **RENEW})

    row = case(reading(proposal), 'REQ-004')
    assert (row['module'], row['module_place']) == ('', title)
    assert 'Módulo:' not in document(proposal)['markdown']


def test_moving_a_case_gives_it_the_module_of_its_new_place(admin_user, proposal):
    write(admin_user, proposal, {'mode': 'move', 'code': 'REQ-003', 'after': 'REQ-002'})

    assert said(proposal)['REQ-003']['module_place'] == 'MÓDULO 1 · Catálogo'
    assert last_note(proposal) == f'{admin_user.username} movió REQ-003.'


# El que alguien escribió a mano se respeta, y va en el documento porque es otro.
def test_a_module_written_by_hand_follows_its_case(admin_user, proposal):
    write(admin_user, proposal, change(proposal, 'update', 'REQ-002', module='Reservas'))
    write(admin_user, proposal, {'mode': 'move', 'code': 'REQ-002', 'after': 'REQ-003'})

    assert (said(proposal)['REQ-002']['module'], said(proposal)['REQ-002']['module_place']) == ('Reservas', 'MÓDULO 2 · Devoluciones')
    assert '**Módulo:** Reservas' in document(proposal)['markdown']


# Vaciarlo, o escribir el mismo que tiene encima, lo devuelve a su lugar.
@pytest.mark.parametrize('module', ['', 'Catálogo'], ids=['emptied', 'the same'])
def test_a_case_goes_back_to_the_module_of_its_place(admin_user, proposal, module):
    write(admin_user, proposal, change(proposal, 'update', 'REQ-002', module='Reservas'))

    write(admin_user, proposal, change(proposal, 'update', 'REQ-002', module=module))

    assert said(proposal)['REQ-002']['module'] == ''
    assert 'Módulo:' not in document(proposal)['markdown']


# Quien escribe un caso nuevo sabe qué módulo va a tomar.
def test_the_reading_names_the_module_at_the_end(proposal):
    assert reading(proposal)['phases'][0]['end_place'] == 'MÓDULO 2 · Devoluciones'
    assert 'end_place' not in reading(proposal, client_preview=True)['phases'][0]


# ── Mover ──

@pytest.mark.parametrize(('move', 'order'), [
    ({'code': 'REQ-003', 'before': 'REQ-001'}, ['REQ-003', 'REQ-001', 'REQ-002']),
    ({'code': 'REQ-001', 'after': 'REQ-002'}, ['REQ-002', 'REQ-001', 'REQ-003']),
    ({'code': 'REQ-003', 'after': 'REQ-002'}, ['REQ-001', 'REQ-002', 'REQ-003']),
], ids=['up', 'down', 'only across a title'])
def test_a_moved_case_is_the_only_one_named(admin_user, proposal, move, order):
    result = write(admin_user, proposal, {'mode': 'move', **move})

    assert (result['moved'], list(said(proposal))) == ([move['code']], order)


# ── Retirar ──

# Antes de borrar se dice qué caso se va y con cuántos datos. Sólo entonces se lleva sus datos y sus etiquetas.
def test_withdrawing_asks_first(admin_user, proposal):
    withdraw = change(proposal, 'withdraw', 'REQ-001')
    with pytest.raises(cases.ConfirmationRequired) as asked:
        write(admin_user, proposal, withdraw)
    assert asked.value.detail['preview']['withdrawn'] == [
        {'req_id': 'REQ-001', 'title': 'Buscar un libro', 'test_data': 6, 'etag': withdraw['if_match']}]
    assert 'REQ-001' in said(proposal)

    write(admin_user, proposal, withdraw, confirm=True, preview_hash=asked.value.detail['preview_hash'])

    assert list(said(proposal)) == ['REQ-002', 'REQ-003']
    assert not RequirementDatum.objects.filter(case_version__isnull=False).exists()
    assert not RequirementAssignment.objects.filter(case__code='REQ-001').exists()


# La confirmación vale para lo que se vio: con un dato más, se pregunta otra vez.
def test_a_confirmation_covers_only_what_was_seen(admin_user, proposal):
    withdraw = change(proposal, 'withdraw', 'REQ-002')
    with pytest.raises(cases.ConfirmationRequired) as asked:
        write(admin_user, proposal, withdraw)
    write_data(admin_user, proposal, add({'req_id': 'REQ-002'}, BOOK))

    with pytest.raises(cases.ConfirmationRequired):
        write(admin_user, proposal, withdraw, confirm=True, preview_hash=asked.value.detail['preview_hash'])
    assert 'REQ-002' in said(proposal)


# ── Varias personas y varios cambios ──

def test_two_people_in_one_case_do_not_step_on_each_other(admin_user, proposal):
    first, second = (change(proposal, 'update', 'REQ-002', title=title) for title in ('Pedir un libro', 'Apartar un libro'))
    write(admin_user, proposal, first)

    with pytest.raises(DeliveryConflict) as error:
        write(admin_user, proposal, second)
    assert (error.value.detail['code'], error.value.detail['case']) == ('stale_case', 'REQ-002')
    assert said(proposal)['REQ-002']['title'] == 'Pedir un libro'


def test_two_people_in_different_cases_both_save(admin_user, proposal):
    first, second = (change(proposal, 'update', code, title=f'Título de {code}') for code in ('REQ-002', 'REQ-003'))
    write(admin_user, proposal, first)
    write(admin_user, proposal, second)

    assert [said(proposal)[code]['title'] for code in ('REQ-002', 'REQ-003')] == ['Título de REQ-002', 'Título de REQ-003']


# Si un cambio no se puede, no queda ninguno.
def test_a_list_of_changes_is_all_or_nothing(admin_user, proposal):
    with pytest.raises(ValidationError):
        write(admin_user, proposal, change(proposal, 'update', 'REQ-002', title='Pedir un libro'), {'mode': 'add', 'description': 'Sin título'})

    assert said(proposal)['REQ-002']['title'] == 'Reservar un libro prestado'


# Una respuesta perdida se puede pedir otra vez sin crear dos casos.
def test_a_repeated_request_returns_the_same_answer(admin_user, proposal):
    data = {'request_id': 'igual', 'changes': [{'mode': 'add', **RENEW}]}
    first = cases.write(admin_user, data, proposal)

    assert cases.write(admin_user, data, proposal) == first
    assert list(said(proposal)) == ['REQ-001', 'REQ-002', 'REQ-003', 'REQ-004']
    with pytest.raises(DeliveryConflict):
        cases.write(admin_user, {**data, 'changes': [{'mode': 'add', 'title': 'Otro'}]}, proposal)


# ── Lo firmado ──

# La firma no cierra los casos. Añadir o retirar uno se confirma, sabiendo que ya no será lo que se firmó.
@pytest.mark.parametrize(('mode', 'asks'), [('add', True), ('update', False), ('move', False), ('withdraw', True)])
def test_a_signature_leaves_the_cases_open(admin_user, proposal, mode, asks):
    ProposalDocument.objects.create(proposal=proposal, document_type='legal_annex', title='Anexo de prueba')
    before = said(proposal)
    changes = {'add': {'mode': 'add', **RENEW}, 'update': change(proposal, 'update', 'REQ-002', internal_notes='Acta'),
               'move': {'mode': 'move', 'code': 'REQ-003', 'before': 'REQ-001'}, 'withdraw': change(proposal, 'withdraw', 'REQ-002')}

    asked, _ = confirmed(lambda **extra: write(admin_user, proposal, changes[mode], **extra))

    assert bool(asked and asked['preview'].get('signed')) is asks
    assert said(proposal) != before


def test_a_signature_leaves_the_test_data_open(admin_user, proposal):
    ProposalDocument.objects.create(proposal=proposal, document_type='legal_annex', title='Anexo de prueba')

    write_data(admin_user, proposal, add({'req_id': 'REQ-002'}, BOOK), add(READER, {'label': 'Sala'}))

    result = reading(proposal)
    assert [row['value'] for row in case(result, 'REQ-002')['test_data']] == ['LIB-0102']
    assert [row['label'] for row in node(result, 'roles', 'lector')['test_data']] == ['Sala']


# ── Lo que no se acepta ──

# Sin la marca no se sabe qué leyó quien escribe. Se dice qué falta, y no que otra persona cambió el caso.
@pytest.mark.parametrize('mode', ['update', 'withdraw'])
def test_a_change_without_its_mark_says_what_is_missing(admin_user, proposal, mode):
    with pytest.raises(ValidationError) as error:
        write(admin_user, proposal, {'mode': mode, 'code': 'REQ-002'})

    assert str(error.value.detail['detail']).startswith('Falta if_match para REQ-002')


@pytest.mark.parametrize('wrong', [
    {'mode': 'rename', 'code': 'REQ-002'}, {'mode': 'add', 'title': 'Otro', 'code': 'REQ-050'},
    {'mode': 'add', 'title': 'Otro', 'before': 'REQ-001', 'after': 'REQ-002'}, {'mode': 'move', 'code': 'REQ-002'},
    {'mode': 'add', 'title': 'x' * 301}, {'mode': 'add', 'title': ['x']}, {'mode': 'add', 'title': 'Otro', 'roles': [{'nombre': 'Lector'}]},
    {'mode': 'add', 'title': 'Otro', 'workflows': [{'steps': 'uno'}]}, {'mode': 'add', 'title': 'Otro', 'description': 'a\x00b'}, 'REQ-002',
], ids=['mode', 'own code', 'two places', 'no place', 'long title', 'title type', 'role field', 'steps type', 'null character', 'not a change'])
def test_a_malformed_change_is_refused(admin_user, proposal, wrong):
    with pytest.raises(ValidationError) as error:
        write(admin_user, proposal, wrong)
    assert error.value.detail['code'] == 'case_format'
    assert RequirementCase.objects.count() == 3


@pytest.mark.parametrize('wrong', [
    {'mode': 'move', 'code': 'REQ-050', 'before': 'REQ-001'}, {'mode': 'move', 'code': 'REQ-001', 'before': 'REQ-001'},
    {'mode': 'add', 'title': 'Otro', 'after': 'REQ-050'},
], ids=['unknown', 'itself', 'unknown neighbour'])
def test_a_case_that_is_not_there_is_refused(admin_user, proposal, wrong):
    with pytest.raises(ValidationError) as error:
        write(admin_user, proposal, wrong)
    assert error.value.detail['code'] == 'case_target'
