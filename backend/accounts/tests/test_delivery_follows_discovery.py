"""A change of the discovery reaches its delivery by itself, and whoever makes it knows before saving."""
from uuid import uuid4

import pytest
from django.db import connection, transaction
from django.test.utils import CaptureQueriesContext

from accounts.models import DeliveryWorkspace, Requirement, RequirementCase
from accounts.services import delivery_cases as deliveries
from accounts.services import delivery_workflow as delivery
from accounts.services import requirement_cases as cases
from accounts.services import requirement_outline as outline
from accounts.tests.requirement_category_helpers import labels
from accounts.tests.requirement_delivery_helpers import (
    answer, change, client_reading, confirmed, library_project, place, prepare, publish, published, rewrite, saved, shelves,
)
from accounts.tests.requirement_test_data_helpers import case, node, write
from content.services.proposal_requirements_discovery import document, save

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


def test_a_code_that_comes_back_is_the_same_case(c):
    published(c)
    answer(c, 'REQ-003', 'rejected', 'No es lo que hablamos.')
    before, text = RequirementCase.objects.get(proposal=c.proposal, code='REQ-003').pk, document(c.proposal)
    withdraw(c, 'REQ-003')

    confirmed(lambda **extra: save(c.proposal, {**text, 'revision': document(c.proposal)['revision'], **extra}, actor=c.admin))

    row = RequirementCase.objects.get(proposal=c.proposal, code='REQ-003')
    assert (row.pk, row.withdrawn_at, row.delivery.reviews.count()) == (before, None, 1)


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
