"""A change of the discovery reaches its delivery by itself, and whoever makes it knows before saving."""
from uuid import uuid4

import pytest
from django.db import connection, transaction
from django.test.utils import CaptureQueriesContext
from rest_framework.exceptions import ValidationError

from accounts.models import DeliveryWorkspace, Requirement, RequirementCase
from accounts.services import delivery_cases as deliveries
from accounts.services import delivery_workflow as delivery
from accounts.services import requirement_cases as cases
from accounts.services import requirement_outline as outline
from accounts.tests.requirement_category_helpers import labels
from accounts.tests.requirement_delivery_helpers import (
    answer, change, client_reading, confirmed, library_project, place, prepare, publish, published, rewrite, saved, shelves, swap,
)
from accounts.tests.requirement_test_data_helpers import case, node, write
from content.services.proposal_requirements_discovery import changes, document, save

pytestmark = pytest.mark.django_db
TWO_DAYS = 'Queda en la fila dos días.'
BOOK = {'req_id': 'REQ-002'}


@pytest.fixture
def c():
    with transaction.atomic():
        return library_project()


def new_case(c, **fields):
    return confirmed(change, c, {'mode': 'add', 'title': 'Renovar un préstamo', **fields})


def withdraw(c, code):
    return confirmed(change, c, {'mode': 'withdraw', 'code': code})


def codes(c):
    return [row['id'] for row in client_reading(c)['requirements']]


def gone_and_back(c, code='REQ-002', change=lambda text: text):
    """Withdraw a case and send again the document that still had it. Return what was asked and what was saved."""
    text = change(document(c.proposal)['markdown'])
    withdraw(c, code)
    return confirmed(lambda **extra: save(c.proposal, {**document(c.proposal), 'markdown': text, **extra}, actor=c.admin))


def two_days(text):
    return swap(text, 'Queda en la fila tres días.', TWO_DAYS)


# ── En borrador: nadie confirma nada, y la entrega ya está al día ──

def test_a_new_case_enters_the_draft(c):
    prepare(c)

    asked, result = new_case(c)

    assert asked is None
    assert result['added'] == ['REQ-004']
    assert place(c, 'REQ-004').review_status == 'pending'


def test_a_change_in_a_draft_asks_nothing(c):
    prepare(c)

    asked, _ = rewrite(c)

    assert asked is None


def test_a_withdrawn_case_leaves_the_draft(c):
    prepare(c)

    withdraw(c, 'REQ-003')

    assert not Requirement.objects.filter(key='REQ-003').exists()
    assert not RequirementCase.objects.filter(proposal=c.proposal, code='REQ-003').exists()


# ── Publicado: se dice antes de guardar ──

def test_whoever_changes_a_published_case_reads_where_it_goes(c):
    published(c)

    asked, _ = rewrite(c)

    assert str(asked['detail']) == ('Este cambio llega a la entrega «Catálogo y préstamos». El cliente verá lo nuevo en REQ-002, en revisión. '
                                    'Revísalo y confirma.')
    assert asked['preview']['delivery'][0]['cases'][0]['parts'] == ['expected_result']


def test_nothing_is_saved_before_the_confirmation(c):
    published(c)

    with pytest.raises(cases.ConfirmationRequired):
        change(c, {'mode': 'update', 'code': 'REQ-002', 'expected_result': TWO_DAYS})

    assert saved(c, 'REQ-002')['expected_result'] == 'Queda en la fila tres días.'


# Sin una de las tres no hay cómo probarlo. Mientras nadie lo publique, sí se puede guardar a medias.
@pytest.mark.parametrize(('fields', 'part'), [
    ({'description': ''}, 'la descripción'), ({'workflows': []}, 'los pasos'), ({'expected_result': ''}, 'el resultado esperado'),
], ids=['description', 'steps', 'expected result'])
def test_a_published_case_is_never_left_unfinished(c, fields, part):
    published(c)

    with pytest.raises(ValidationError) as error:
        change(c, {'mode': 'update', 'code': 'REQ-002', **fields})

    assert (error.value.detail['code'], str(error.value.detail['detail'])) == (
        'case_incomplete', f'El cliente ya ve estos casos, y no pueden quedar a medias. Les falta: REQ-002: {part}.')


def test_a_case_in_a_draft_can_be_left_unfinished(c):
    prepare(c)

    rewrite(c, workflows=[])

    assert saved(c, 'REQ-002')['workflows'] == []


# A un documento le basta con un rol, así que puede traer un caso sin sus pasos. Quien lo prueba los necesita.
def test_a_document_does_not_bring_back_an_unfinished_case(c):
    published(c)
    steps = '**Evento desencadenante:** El lector pulsa «Reservar».\n**Flujo de trabajo:**\n1. Abre el libro prestado.\n2. Pulsa «Reservar».\n'

    with pytest.raises(ValidationError) as error:
        gone_and_back(c, change=lambda text: swap(text, steps, ''))

    assert str(error.value.detail['detail']) == 'El cliente ya ve estos casos, y no pueden quedar a medias. Les falta: REQ-002: los pasos.'


def test_the_client_reads_the_new_text_at_once(c):
    published(c)

    rewrite(c)

    row = case(client_reading(c), 'REQ-002')
    assert (row['expected_result'], row['delivery']['changed']['parts'], row['delivery']['status']) == (TWO_DAYS, ['expected_result'], 'in_review')


def test_a_case_with_comments_stays_with_the_team_after_the_change(c):
    published(c)
    answer(c, decision='objected')

    rewrite(c)

    row = case(client_reading(c), 'REQ-002')['delivery']
    assert (row['status'], row['answer']['message'], row['changed']['parts']) == ('objected', 'No dice cuánto dura la reserva.', ['expected_result'])


def test_another_round_takes_the_corrected_case_back(c):
    published(c)
    answer(c, decision='objected')
    rewrite(c)

    publish(c)

    assert place(c).review_status == 'in_review'


def test_a_new_case_waits_for_the_next_round(c):
    published(c)
    new_case(c, description='El lector pide más tiempo.', expected_result='Aparece la nueva fecha.',
             workflows=[{'steps': ['Pulsa «Renovar».']}])
    before = codes(c)

    publish(c)

    assert (before, codes(c)) == (['REQ-001', 'REQ-002', 'REQ-003'], ['REQ-001', 'REQ-002', 'REQ-003', 'REQ-004'])


def test_a_closed_stage_does_not_grow(c):
    published(c)
    for code in ('REQ-001', 'REQ-002', 'REQ-003'):
        answer(c, code)

    new_case(c)

    assert not Requirement.objects.filter(key='REQ-004').exists()
    assert deliveries.undelivered(c.project) == [{'proposal_id': c.proposal.pk, 'title': 'Catálogo y préstamos', 'count': 1}]


def test_a_case_that_was_taken_out_does_not_come_back_by_itself(c):
    prepare(c)
    delivery.remove_requirements(c.project.pk, c.admin, {
        'expected_version': DeliveryWorkspace.objects.get(project=c.project).version, 'requirement_ids': [place(c).pk]})

    rewrite(c)

    assert not Requirement.objects.filter(key='REQ-002').exists()


# ── Retirar uno publicado ──

def test_a_published_case_that_is_withdrawn_leaves_what_has_to_be_tested(c):
    published(c)

    asked, _ = withdraw(c, 'REQ-003')

    assert 'Se retira REQ-003.' in str(asked['detail'])
    assert codes(c) == ['REQ-001', 'REQ-002']


def test_a_withdrawn_case_keeps_the_answer_of_the_client(c):
    published(c)
    answer(c, 'REQ-003', 'rejected', 'No es lo que hablamos.')

    withdraw(c, 'REQ-003')

    row = RequirementCase.objects.get(proposal=c.proposal, code='REQ-003')
    assert row.withdrawn_at is not None
    assert row.delivery.reviews.get().message == 'No es lo que hablamos.'


def test_a_withdrawn_case_does_not_hold_its_stage(c):
    published(c)
    answer(c, 'REQ-001')
    answer(c, 'REQ-002')

    withdraw(c, 'REQ-003')

    stage = delivery.overview(c.project.pk, c.client)['scopes'][0]['phases'][0]['stages'][0]
    assert stage['status'] == 'approved'


# ── Volver a poner uno retirado: el cliente lo lee en cuanto se guarda ──

def test_a_code_that_comes_back_is_the_same_case(c):
    published(c)
    answer(c, 'REQ-003', 'rejected', 'No es lo que hablamos.')
    before = RequirementCase.objects.get(proposal=c.proposal, code='REQ-003').pk

    gone_and_back(c, 'REQ-003')

    row = RequirementCase.objects.get(proposal=c.proposal, code='REQ-003')
    assert (row.pk, row.withdrawn_at, row.delivery.reviews.count()) == (before, None, 1)


@pytest.mark.parametrize('change', [lambda text: text, two_days], ids=['same text', 'another text'])
def test_nobody_brings_a_published_case_back_without_knowing(c, change):
    published(c)
    text = change(document(c.proposal)['markdown'])
    withdraw(c, 'REQ-002')

    with pytest.raises(cases.ConfirmationRequired) as asked:
        save(c.proposal, {**document(c.proposal), 'markdown': text}, actor=c.admin)

    assert str(asked.value.detail['detail']) == ('Este cambio llega a la entrega «Catálogo y préstamos». Vuelve REQ-002, en revisión: '
                                                 'el cliente lo verá al guardar. Revísalo y confirma.')
    assert codes(c) == ['REQ-001', 'REQ-003']


# Lo que ya observó o rechazó lo tiene el equipo: vuelve igual, y espera otra ronda como cualquier otro corregido.
@pytest.mark.parametrize(('decision', 'said'), [('objected', 'con observaciones'), ('rejected', 'rechazado')])
def test_an_answered_case_comes_back_as_it_was(c, decision, said):
    published(c)
    answer(c, decision=decision)

    asked, _ = gone_and_back(c, change=two_days)

    row = case(client_reading(c), 'REQ-002')['delivery']
    assert f'Vuelve REQ-002, {said}: el cliente lo verá al guardar.' in str(asked['detail'])
    assert (row['status'], row['answer']['message'], row['changed']['parts']) == (decision, 'No dice cuánto dura la reserva.', ['expected_result'])


def test_another_round_takes_the_returned_case_to_the_client(c):
    published(c)
    answer(c, decision='rejected')
    gone_and_back(c)

    publish(c)

    assert place(c).review_status == 'in_review'


# Mientras no estuvo se publicó otra ronda, que no lo trae: igual se puede responder.
def test_a_case_that_comes_back_after_another_round_is_answered(c):
    published(c)
    text = document(c.proposal)['markdown']
    withdraw(c, 'REQ-002')
    publish(c)
    confirmed(lambda **extra: save(c.proposal, {**document(c.proposal), 'markdown': text, **extra}, actor=c.admin))

    answer(c)

    assert place(c).review_status == 'approved'


def test_a_closed_delivery_opens_again_and_says_so(c):
    published(c)
    answer(c, 'REQ-001')
    answer(c, 'REQ-002')

    asked, _ = gone_and_back(c, 'REQ-003')

    stage = delivery.overview(c.project.pk, c.client)['scopes'][0]['phases'][0]['stages'][0]
    assert 'La entrega está cerrada y se vuelve a abrir.' in str(asked['detail'])
    assert stage['status'] == 'in_review'


# Sus datos se quedaron con él. Si el documento trae otros, se dice cuáles se pierden.
def test_the_data_that_a_returned_case_would_lose_are_told(c):
    published(c)

    asked, _ = gone_and_back(c, change=lambda text: swap(
        text, '**Resultado esperado:** Queda en la fila', '**Datos de prueba:**\n- **Sala:** 2\n**Resultado esperado:** Queda en la fila'))

    assert 'Se borran datos de prueba de REQ-002.' in str(asked['detail'])
    assert [row['label'] for row in asked['preview']['test_data_removed']] == ['Libro']


# Lo que ningún campo reconoce va a las notas del equipo, junto a las que el caso ya tenía.
def test_the_notes_of_a_returned_case_are_kept(c):
    published(c)
    change(c, {'mode': 'update', 'code': 'REQ-002', 'internal_notes': 'Acta del 12'})

    gone_and_back(c, change=lambda text: swap(text, 'Reservar un libro prestado\n', 'Reservar un libro prestado\nActa del 15\n'))

    assert saved(c, 'REQ-002')['internal_notes'] == 'Acta del 12\n\nActa del 15'


def test_the_history_says_that_a_case_came_back(c):
    published(c)

    gone_and_back(c, change=two_days)

    assert 'volvió a poner REQ-002 (el resultado esperado)' in c.proposal.change_logs.filter(field_name='requirements_discovery').latest('pk').description


def test_a_document_says_beforehand_which_case_it_brings_back(c):
    published(c)
    text = two_days(document(c.proposal)['markdown'])
    withdraw(c, 'REQ-002')

    told = changes(c.proposal, text)

    assert (told['added'], told['returned']) == (
        [], [{'req_id': 'REQ-002', 'title': 'Reservar un libro prestado', 'parts': ['expected_result'], 'status': 'in_review'}])


# ── Los datos ──

def test_own_data_of_a_published_case_ask_too(c):
    published(c)

    asked, _ = confirmed(lambda **extra: write(c.admin, c.proposal, {**BOOK, 'mode': 'add', 'entries': [{'label': 'Libro', 'value': 'LIB-0103'}]}, **extra))

    assert 'REQ-002, en revisión' in str(asked['detail'])
    assert [entry['value'] for entry in case(client_reading(c), 'REQ-002')['test_data']] == ['LIB-0102', 'LIB-0103']


@pytest.mark.parametrize(('target', 'readers'), [({'general': True}, 3), ({'category': 'roles', 'subcategory': 'lector'}, 2)])
def test_upper_data_say_how_many_published_cases_read_them(c, target, readers):
    published(c)

    result = write(c.admin, c.proposal, {**target, 'mode': 'add', 'entries': [{'label': 'Nota', 'value': 'Sala 2'}]})

    assert result['published_cases'] == readers


def test_what_a_case_points_to_arrives_without_asking(c):
    account = node(outline.for_proposal(c.proposal), 'roles', 'lector')['test_data'][0]['id']
    published(c)

    asked, _ = confirmed(lambda **extra: write(c.admin, c.proposal, {**BOOK, 'mode': 'point', 'ids': [account]}, **extra))

    assert asked is None
    assert [entry['label'] for entry in case(client_reading(c), 'REQ-002')['uses']] == ['Ana Ruiz']


def test_another_label_moves_the_case_for_the_client(c):
    published(c)

    from accounts.tests.requirement_category_helpers import classify
    classify(c.admin, {'proposal': c.proposal}, 'REQ-002', labels(('roles', 'bibliotecario')))

    assert [(tag['category'], tag['subcategory']) for tag in case(client_reading(c), 'REQ-002')['categories']] == [('roles', 'bibliotecario')]


# ── El equipo ve qué falta ──

def test_the_team_sees_what_the_client_has_not_received(c):
    published(c)
    rewrite(c)
    new_case(c)
    withdraw(c, 'REQ-003')

    stage = delivery.overview(c.project.pk, c.admin)['scopes'][0]['phases'][0]['stages'][0]
    assert stage['moves'] == {'new': 1, 'changed': 1, 'withdrawn': 1}


def test_whoever_had_the_delivery_open_reads_it_again(c):
    prepare(c)
    before = DeliveryWorkspace.objects.get(project=c.project).version

    rewrite(c)

    assert DeliveryWorkspace.objects.get(project=c.project).version > before


def test_a_phase_of_another_project_is_not_touched(c):
    published(c)
    other = shelves(library_project(), title='Otra biblioteca', order=2, data=False)

    confirmed(lambda **extra: cases.write(c.admin, {'request_id': uuid4().hex, 'changes': [
        {'mode': 'update', 'code': 'REQ-002', 'if_match': cases.etag(cases.of(other)['cases'][1]), 'title': 'Apartar un libro'}], **extra}, other))

    assert case(client_reading(c), 'REQ-002')['title'] == 'Reservar un libro prestado'


# ── Con muchos casos ──

# Un levantamiento real pasa de cien: si cada caso costara una consulta, abrir Entregas sería cada vez más lento.
@pytest.mark.parametrize('read', [client_reading, lambda c: delivery.overview(c.project.pk, c.client)], ids=['cases', 'page'])
def test_more_cases_take_the_same_queries(c, read):
    published(c)
    with CaptureQueriesContext(connection) as few:
        read(c)
    body = {name: saved(c, 'REQ-002')[name] for name in ('description', 'workflows', 'expected_result')}
    confirmed(change, c, *({'mode': 'add', 'title': f'Reservar el libro {number}', **body} for number in range(20)))
    publish(c)

    with CaptureQueriesContext(connection) as many:
        read(c)

    assert len(codes(c)) == 23
    assert len(many) == len(few)
