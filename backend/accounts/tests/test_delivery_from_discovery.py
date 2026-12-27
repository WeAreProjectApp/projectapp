"""A delivery is prepared from the discovery, follows it and shows the client only what was published."""
import json
from uuid import uuid4

import pytest
from django.db import transaction
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError

from accounts.models import DeliveryPhase, DeliveryPublication, DeliveryStage, ProjectContract, ProjectPhase, Requirement
from accounts.services import delivery_workflow as delivery
from accounts.services import requirement_outline as outline
from accounts.tests.delivery_helpers import GUIDE, version
from accounts.tests.requirement_category_helpers import classify, send
from accounts.tests.requirement_delivery_helpers import (
    LOANS, change, client_reading, confirmed, library_project, place, prepare, publish, published, shelves,
)
from accounts.tests.requirement_test_data_helpers import SECRET, case, node, write

pytestmark = pytest.mark.django_db


@pytest.fixture
def c():
    with transaction.atomic():
        return library_project()


def refusal(call, *args, **extra):
    with pytest.raises(ValidationError) as refused:
        call(*args, **extra)
    return str(refused.value.detail['code'])


def leave_out(c, *codes):
    return delivery.remove_requirements(c.project.pk, c.admin, {
        'expected_version': version(c), 'requirement_ids': [place(c, code).pk for code in codes]})


def test_preparing_leaves_every_case_of_the_phase_in_one_draft(c):
    result = prepare(c)

    stage = DeliveryStage.objects.get(pk=result['id'])
    assert result['added'] == ['REQ-001', 'REQ-002', 'REQ-003']
    assert (stage.title, stage.editorial_status) == ('Catálogo y préstamos', 'draft')
    assert stage.phase.commercial_phase.business_proposal == c.proposal


def test_a_prepared_case_keeps_no_text_of_its_own(c):
    prepare(c)

    row = place(c)
    assert (row.title, row.description, row.guide, row.key, row.version) == ('', '', {}, 'REQ-002', 1)


def test_preparing_again_completes_the_same_draft(c):
    first = prepare(c)
    leave_out(c, 'REQ-002')

    again = prepare(c)

    assert (again['id'], again['added']) == (first['id'], ['REQ-002'])
    assert DeliveryStage.objects.count() == 1


def test_an_emptied_draft_is_filled_again(c):
    first = prepare(c)
    leave_out(c, 'REQ-001', 'REQ-002', 'REQ-003')

    assert prepare(c)['id'] == first['id']


def test_repeating_the_request_prepares_only_once(c):
    data = {'expected_version': 0, 'request_id': 'prepare-once'}
    first = delivery.prepare_from_discovery(c.project.pk, c.admin, data)
    again = delivery.prepare_from_discovery(c.project.pk, c.admin, data)

    assert again['result'] == first['result']
    assert Requirement.objects.count() == 3


def test_a_phase_already_delivered_has_nothing_to_prepare(c):
    published(c)

    assert refusal(prepare, c) == 'nothing_to_deliver'


def test_without_a_contract_it_says_what_is_missing(c):
    c.scope.delete()
    ProjectContract.objects.all().delete()

    assert refusal(prepare, c) == 'delivery_contract_required'


def test_with_several_phases_it_asks_for_one(c):
    other = shelves(c, title='Multas', text=LOANS, order=2, data=False)

    with pytest.raises(ValidationError) as asked:
        prepare(c)

    assert str(asked.value.detail['code']) == 'delivery_phase_choice'
    assert f'{other.pk} · Multas' in str(asked.value.detail['detail'])


def test_naming_the_phase_prepares_only_its_cases(c):
    other = shelves(c, title='Multas', text=LOANS, order=2, data=False)

    assert prepare(c, proposal_id=other.pk)['added'] == ['REQ-101', 'REQ-102', 'REQ-103']


def test_a_case_that_was_taken_out_stays_waiting(c):
    prepare(c)

    result = leave_out(c, 'REQ-002')

    assert result['undelivered'] == [{'proposal_id': c.proposal.pk, 'title': 'Catálogo y préstamos', 'count': 1}]


def test_a_published_case_is_not_taken_out(c):
    published(c)

    assert refusal(leave_out, c, 'REQ-002') == 'published_frozen'


def test_only_the_team_prepares(c):
    with pytest.raises(PermissionDenied):
        delivery.prepare_from_discovery(c.project.pk, c.client, {'expected_version': 0, 'request_id': uuid4().hex})


def test_a_delivery_keeps_its_commercial_phase(c):
    prepare(c)
    phase = DeliveryPhase.objects.get()

    assert refusal(delivery.mutate_node, c.project.pk, c.admin, 'phases', {
        'expected_version': version(c), 'commercial_phase_id': None}, node_id=phase.pk) == 'commercial_phase_tied'


# ── Publishing ──

def test_publishing_needs_the_description_the_steps_and_the_result(c):
    change(c, {'mode': 'update', 'code': 'REQ-002', 'workflows': []})
    prepare(c)

    with pytest.raises(ValidationError) as refused:
        publish(c)

    assert refused.value.detail['cases'] == [{'req_id': 'REQ-002', 'missing': ['workflows']}]
    assert 'REQ-002: los pasos' in str(refused.value.detail['detail'])


def test_publishing_asks_for_no_environment_nor_negative_cases(c):
    prepare(c)
    publish(c)

    assert place(c).review_status == 'in_review'


def test_a_mandatory_category_names_the_case_that_lacks_it(c):
    target = {'proposal': c.proposal}
    send(c.admin, target, 'upsert', entries=[{'key': 'roles', 'name': 'Roles', 'required': True}])
    classify(c.admin, target, 'REQ-003', [])
    prepare(c)

    with pytest.raises(ValidationError) as refused:
        publish(c)

    assert str(refused.value.detail['code']) == 'category_required'
    assert 'Roles en REQ-003' in str(refused.value.detail['detail'])


def test_a_publication_keeps_the_text_of_the_case(c):
    published(c)

    row = next(row for row in DeliveryPublication.objects.get().payload['requirements'] if row['key'] == 'REQ-002')
    assert (row['title'], row['guide']['steps'], row['guide']['expected_result']) == (
        'Reservar un libro prestado', ['Abre el libro prestado.', 'Pulsa «Reservar».'], 'Queda en la fila tres días.')


def test_the_team_sees_how_much_the_client_is_about_to_receive(c):
    result = prepare(c)

    reach = delivery.publication_reach(c.project.pk, c.admin, result['id'])

    assert reach == {'requirements': 3, 'new': 3, 'approved': 0, 'test_data': 4, 'passwords': 2, 'incomplete': []}


# ── What the client reads ──

def test_nothing_is_there_before_the_first_delivery(c):
    prepare(c)

    assert client_reading(c) == {'phases': [], 'count': 0, 'general': [], 'dimensions': [], 'requirements': []}


# Hasta ahora un interruptor enseñaba el levantamiento entero. Donde quedó encendido, lo no publicado vuelve a ser sólo del equipo.
def test_the_former_switch_shows_nothing(c):
    ProjectPhase.objects.filter(project=c.project).update(discovery_share=f'{c.project.pk}:{c.project.client_id}')
    account = node(outline.for_proposal(c.proposal), 'roles', 'lector')['test_data'][0]['id']
    prepare(c)

    assert client_reading(c) == {'phases': [], 'count': 0, 'general': [], 'dimensions': [], 'requirements': []}
    with pytest.raises(NotFound):
        outline.reveal({'id': account}, project=c.project, actor=c.client)


def test_a_published_case_brings_its_data_and_the_ones_of_its_group(c):
    published(c)

    result = client_reading(c)
    assert [entry['label'] for entry in result['general']] == ['Dirección']
    assert [entry['label'] for entry in node(result, 'roles', 'lector')['test_data']] == ['Ana Ruiz']
    assert [entry['value'] for entry in case(result, 'REQ-002')['test_data']] == ['LIB-0102']


def test_a_group_without_published_cases_does_not_exist_for_the_client(c):
    prepare(c)
    leave_out(c, 'REQ-003')
    publish(c)

    result = client_reading(c)
    assert [sub['key'] for sub in node(result, 'roles')['subcategories']] == ['lector']
    assert 'leo@example.test' not in json.dumps(result, ensure_ascii=False)


def test_a_case_shows_the_account_that_it_points_to_from_another_group(c):
    account = node(outline.for_proposal(c.proposal), 'roles', 'bibliotecario')['test_data'][0]['id']
    write(c.admin, c.proposal, {'req_id': 'REQ-002', 'mode': 'point', 'ids': [account]})
    prepare(c)
    leave_out(c, 'REQ-003')
    publish(c)

    uses = case(client_reading(c), 'REQ-002')['uses']
    assert [(entry['value'], entry['from']['subcategory']) for entry in uses] == [('leo@example.test', 'bibliotecario')]


def test_the_password_of_an_unpublished_group_is_not_there(c):
    librarian = node(outline.for_proposal(c.proposal), 'roles', 'bibliotecario')['test_data'][0]['id']
    prepare(c)
    leave_out(c, 'REQ-003')
    publish(c)

    with pytest.raises(NotFound):
        outline.reveal({'id': librarian}, project=c.project, actor=c.client)


def test_the_client_reveals_the_password_of_a_published_group(c):
    reader = node(outline.for_proposal(c.proposal), 'roles', 'lector')['test_data'][0]['id']
    published(c)

    assert outline.reveal({'id': reader}, project=c.project, actor=c.client) == {'password': SECRET}


def test_hiding_the_contract_hides_its_cases(c):
    published(c)
    ProjectContract.objects.update(client_visible=False)

    assert client_reading(c)['count'] == 0


def test_the_overview_of_the_client_reads_the_case_as_it_is_now(c):
    published(c)
    confirmed(change, c, {'mode': 'update', 'code': 'REQ-002', 'title': 'Apartar un libro prestado'})

    stage = delivery.overview(c.project.pk, c.client)['scopes'][0]['phases'][0]['stages'][0]
    assert [row['title'] for row in stage['requirements']] == ['Buscar un libro', 'Apartar un libro prestado', 'Registrar una devolución']


def test_the_team_reads_also_what_is_still_a_draft(c):
    prepare(c)

    result = outline.for_actor(c.project, c.admin)
    assert (result['count'], {row['delivery']['status'] for row in result['requirements']}) == (3, {'pending'})


def test_a_delivery_written_by_hand_does_not_change(c):
    """Fails if joining cases touched the guides that somebody writes in the delivery itself."""
    phase = DeliveryPhase.objects.create(scope=c.scope, key='mano', title='Escrita a mano')
    stage = DeliveryStage.objects.create(phase=phase, key='mano', title='Escrita a mano')
    Requirement.objects.create(stage=stage, key='uno', title='Guardar registro', guide=GUIDE)
    published(c)

    delivery.publish_stage(c.project.pk, c.admin, stage.pk, {'expected_version': version(c), 'request_id': 'by-hand'})

    row = stage.publications.get().payload['requirements'][0]
    assert (row['title'], row['guide'], 'edition' in row) == ('Guardar registro', GUIDE, False)


# Cada caso se responde en su etapa: desde otra, aunque también sea suya, no se toca.
def test_a_case_is_not_answered_from_another_stage(c):
    published(c)
    prepare(c, proposal_id=shelves(c, title='Multas', text=LOANS, order=2, data=False).pk)
    publish(c)
    row, elsewhere = place(c), Requirement.objects.get(key='REQ-101').stage_id

    with pytest.raises(ValidationError) as refused:
        delivery.review_stage(c.project.pk, c.client, elsewhere, {'expected_version': 0, 'request_id': uuid4().hex, 'decisions': [
            {'requirement_id': row.pk, 'version': 1, 'edition': 1, 'decision': 'approved'}]})

    assert 'no pertenece a esta publicación' in str(refused.value.detail['detail'])
    assert place(c).review_status == 'in_review'
