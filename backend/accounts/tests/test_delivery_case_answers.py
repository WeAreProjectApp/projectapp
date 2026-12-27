"""Nobody approves what he did not read, and answering one case bothers nobody else."""
from datetime import timedelta
from uuid import uuid4

import pytest
from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.test import APIClient

from accounts.models import ClientPlatformFeatureSettings, DeliveryOperation, RequirementReview
from accounts.services import delivery_workflow as delivery
from accounts.services.delivery_access import DeliveryConflict
from accounts.services.tokens import get_tokens_for_user
from accounts.tests.delivery_helpers import version
from accounts.tests.requirement_delivery_helpers import (
    answer, change, client_reading, confirmed, library_project, new_version, place, published, rewrite, yesterday,
)
from accounts.tests.requirement_test_data_helpers import case, write
from accounts.tests.test_delivery_review_evidence import evidence_document

pytestmark = pytest.mark.django_db


@pytest.fixture
def c():
    with transaction.atomic():
        return published(library_project())


def seen(c, code='REQ-002'):
    return case(client_reading(c), code)['delivery']


def test_an_answer_says_what_the_case_became(c):
    result = answer(c, decision='objected')

    assert [(row['status'], row['answer']['message']) for row in result['cases']] == [('objected', 'No dice cuánto dura la reserva.')]


@pytest.mark.parametrize('decision', ['objected', 'rejected'])
def test_saying_no_needs_a_reason(c, decision):
    with pytest.raises(ValidationError) as refused:
        answer(c, decision=decision, message='  ')

    assert refused.value.detail['code'] == 'decision_reason_required'


def test_an_answer_keeps_the_exact_text_that_was_read(c):
    answer(c, decision='objected')
    rewrite(c)

    assert RequirementReview.objects.get().content_snapshot['guide']['expected_result'] == 'Queda en la fila tres días.'


@pytest.mark.parametrize('move', [
    lambda c: rewrite(c),
    lambda c: write(c.admin, c.proposal, {'req_id': 'REQ-002', 'mode': 'add', 'entries': [{'label': 'Sala', 'value': '2'}]}, **confirmation(c)),
], ids=['its text', 'its own data'])
def test_an_answer_about_an_older_text_is_not_kept(c, move):
    read = seen(c)
    move(c)

    with pytest.raises(DeliveryConflict) as late:
        answer(c, read=read)

    assert late.value.detail['code'] == 'case_changed'
    assert place(c).review_status == 'in_review'


def confirmation(c):
    from accounts.services import requirement_cases as cases
    with pytest.raises(cases.ConfirmationRequired) as asked, transaction.atomic():
        write(c.admin, c.proposal, {'req_id': 'REQ-002', 'mode': 'add', 'entries': [{'label': 'Sala', 'value': '2'}]})
    return {'confirm': True, 'preview_hash': str(asked.value.detail['preview_hash'])}


def test_what_happens_in_another_case_does_not_stop_the_answer(c):
    read = seen(c)
    rewrite(c, 'REQ-001', title='Encontrar un libro')
    delivery.add_message(c.project.pk, c.admin, {'expected_version': version(c), 'request_id': uuid4().hex, 'level': 'stage',
                                                 'target_id': place(c).stage_id, 'message': 'Revisar mañana.', 'is_internal': True})

    answer(c, read=read)

    assert place(c).review_status == 'approved'


def test_reading_again_lets_him_answer(c):
    rewrite(c)

    answer(c)

    assert place(c).review_status == 'approved'


def test_an_approved_case_is_not_answered_twice(c):
    answer(c)

    with pytest.raises(ValidationError) as refused:
        answer(c, decision='rejected')

    assert refused.value.detail['code'] == 'approved_frozen'


# Tenía otra pestaña abierta, o el equipo se adelantó. Se le dice qué pasó, no una regla de la plataforma.
def test_whoever_already_approved_it_is_told_so(c):
    read = seen(c)
    answer(c)

    with pytest.raises(ValidationError) as refused:
        answer(c, decision='objected', read=read)

    assert refused.value.detail == {'detail': 'Ya lo habías aprobado.', 'code': 'approved_frozen'}


def test_whoever_answers_a_case_that_was_withdrawn_has_nothing_to_do(c):
    read = seen(c)
    confirmed(change, c, {'mode': 'withdraw', 'code': 'REQ-002'})

    with pytest.raises(ValidationError) as refused:
        answer(c, read=read)

    assert refused.value.detail == {
        'detail': 'El equipo retiró este caso mientras respondías. No tienes que hacer nada.', 'code': 'case_withdrawn'}
    assert not RequirementReview.objects.exists()


def test_whoever_already_answered_it_is_told_that_the_team_has_it(c):
    read = seen(c)
    answer(c, decision='objected')

    with pytest.raises(ValidationError) as refused:
        answer(c, read=read)

    assert refused.value.detail == {'detail': 'Ya lo habías respondido. Ahora lo corrige el equipo.', 'code': 'review_round_closed'}


def test_a_corrected_case_waits_for_its_round(c):
    answer(c, decision='rejected')
    rewrite(c)

    with pytest.raises(ValidationError) as refused:
        answer(c)

    assert refused.value.detail['code'] == 'review_round_closed'


# Su etapa ya está publicada, así que quien adivine su número no puede encontrarse nada abierto.
def test_what_was_not_published_is_not_answered(c):
    confirmed(change, c, {'mode': 'add', 'title': 'Renovar un préstamo'})

    with pytest.raises(ValidationError) as refused:
        answer(c, 'REQ-004', read={'version': 1, 'edition': 1})

    assert refused.value.detail['code'] == 'case_not_published'
    assert not RequirementReview.objects.exists()


def test_the_team_does_not_answer_for_the_client(c):
    with pytest.raises(PermissionDenied):
        answer(c, actor=c.admin)


# Es una clienta de verdad, con su cuenta y su proyecto: sólo le falta que éste sea suyo.
def test_another_client_finds_nothing(c):
    other = library_project()

    with pytest.raises(NotFound):
        answer(c, actor=other.client)

    assert not RequirementReview.objects.exists()


def test_the_receipt_keeps_only_what_the_answer_did(c):
    """Fails if each answer stored the whole page again: with sixty cases that is megabytes."""
    answer(c)

    receipt = DeliveryOperation.objects.latest('pk').response
    assert set(receipt) == {'version', 'result'}


def test_repeating_the_same_answer_changes_nothing(c):
    row, read = place(c), seen(c)
    data = {'expected_version': 0, 'request_id': 'una-sola-vez', 'decisions': [
        {'requirement_id': row.pk, 'version': read['version'], 'edition': read['edition'], 'decision': 'approved'}]}

    first = delivery.review_stage(c.project.pk, c.client, row.stage_id, data)

    assert delivery.review_stage(c.project.pk, c.client, row.stage_id, data) == first
    assert RequirementReview.objects.count() == 1


# ── Una aprobación que llegó por fuera ──

def outside(c, occurred_at):
    row = place(c)
    return delivery.review_stage(c.project.pk, c.admin, row.stage_id, {
        'expected_version': version(c), 'request_id': uuid4().hex, 'client_statement': True, 'evidence_message': 'Aprobado, gracias.',
        'original_reviewer': 'Nora Díaz', 'occurred_at': occurred_at.isoformat(), 'evidence_channel': 'document', 'external_reference': 'Carta del 26',
        'evidence_document_ids': [evidence_document(c).pk], 'decisions': [{'requirement_id': row.pk, 'version': row.version, 'decision': 'approved'}]}, historical=True)


def test_an_older_yes_does_not_approve_a_newer_text(c):
    rewrite(c)

    with pytest.raises(ValidationError) as refused:
        outside(c, yesterday())

    assert refused.value.detail['code'] == 'case_changed_after_approval'
    assert 'REQ-002 cambió después de esa aprobación' in str(refused.value.detail['detail'])


def test_a_yes_that_came_after_the_last_change_approves_it(c):
    rewrite(c)

    outside(c, timezone.now())

    assert (seen(c)['status'], seen(c)['answer']['by'], seen(c)['answer']['is_external']) == ('approved', 'Nora Díaz', True)


def test_an_answer_about_the_first_version_does_not_approve_the_second(c):
    answer(c)
    new_version(c)

    with pytest.raises(ValidationError) as refused:
        outside(c, timezone.now() - timedelta(hours=1))

    assert refused.value.detail['code'] == 'case_changed_after_approval'


# ── El resumen del proyecto ──

def waiting(c, user):
    """What the summary of the project tells this person that is waiting for him."""
    api = APIClient()
    api.credentials(HTTP_AUTHORIZATION=f'Bearer {get_tokens_for_user(user)["access"]}')
    return api.get(f'/api/accounts/projects/{c.project.pk}/').json()['cases_to_test_count']


def test_the_summary_says_how_many_cases_wait(c):
    answer(c)
    confirmed(change, c, {'mode': 'withdraw', 'code': 'REQ-003'}, {'mode': 'add', 'title': 'Renovar un préstamo'})

    assert waiting(c, c.client) == 1


# El equipo no prueba, y a quien no tiene Entregas no se le habla de ellas.
def test_the_summary_only_speaks_to_whoever_can_test(c):
    team = waiting(c, c.admin)
    ClientPlatformFeatureSettings.objects.create(user=c.client, values={'platform.delivery': False})

    assert (team, waiting(c, c.client)) == (None, None)
