"""Another version of an approved case: on purpose, with a note for the team, and back to review in the same write."""
import json
from datetime import UTC, datetime

import pytest
from django.db import transaction
from rest_framework.exceptions import PermissionDenied, ValidationError

from accounts.models import DeliveryPublication, RequirementCaseVersion, RequirementReview
from accounts.services import requirement_cases as cases
from accounts.services import requirement_outline as outline
from accounts.services import requirement_versions as versions
from accounts.services.delivery_access import DeliveryConflict
from accounts.tests.requirement_delivery_helpers import (
    NOTE, answer, approved, client_reading, library_project, new_version, place, rewrite, saved, version_data,
)
from accounts.tests.requirement_test_data_helpers import case

pytestmark = pytest.mark.django_db


@pytest.fixture
def c():
    with transaction.atomic():
        return approved(library_project())


def test_the_case_goes_back_to_review_with_its_new_text(c):
    _, result = new_version(c)

    row = case(client_reading(c), 'REQ-002')
    assert (result['version'], place(c).review_status, place(c).approved_version) == (2, 'in_review', 1)
    assert (row['expected_result'], row['delivery']['approved']['parts']) == ('Queda en la fila dos días.', ['expected_result'])


# La fecha es la de Colombia: a esa hora, para el servidor ya es el día siguiente.
def test_it_says_what_is_going_to_happen_before_it_does(c):
    for code in ('REQ-001', 'REQ-003'):
        answer(c, code)
    RequirementReview.objects.update(reviewed_at=datetime(2026, 12, 27, 3, 30, tzinfo=UTC))

    asked, _ = new_version(c)

    assert str(asked['detail']) == (
        'Lo aprobó Nora Díaz (Sáb, 26 dic 2026). REQ-002 vuelve a «En revisión» y el cliente recibe un aviso para revisarlo otra vez. '
        'Leerá que cambió el resultado esperado. La etapa «Catálogo y préstamos» está cerrada y se '
        'vuelve a abrir. La versión aprobada se conserva. No se puede deshacer: volver al texto anterior es crear otra versión.')
    assert (asked['preview']['approved_by'], asked['preview']['parts'], asked['preview']['stage']['reopens']) == ('Nora Díaz', ['expected_result'], True)


# Una versión puede traer sólo otros datos. El cliente lo lee, porque es con lo que va a probar.
def test_a_version_with_other_data_says_so(c):
    new_version(c, content={}, test_data=[{'mode': 'add', 'entries': [{'label': 'Sala', 'value': 'Norte'}]}])

    assert case(client_reading(c), 'REQ-002')['delivery']['approved']['parts'] == ['test_data']


def test_nothing_changes_until_somebody_confirms(c):
    with pytest.raises(cases.ConfirmationRequired):
        versions.create(c.admin, version_data(c), c.proposal)

    assert RequirementCaseVersion.objects.filter(case__code='REQ-002').count() == 1
    assert place(c).review_status == 'approved'


@pytest.mark.parametrize('note', ['', '   ', None, 7])
def test_without_the_note_there_is_no_version(c, note):
    with pytest.raises(ValidationError) as refused:
        new_version(c, change_note=note)

    assert refused.value.detail['code'] == 'version_note_required'


def test_without_a_change_there_is_no_version(c):
    with pytest.raises(ValidationError) as refused:
        new_version(c, content={'expected_result': 'Queda en la fila tres días.'})

    assert refused.value.detail['code'] == 'version_without_changes'


def test_it_cannot_leave_a_case_that_nobody_could_test(c):
    with pytest.raises(ValidationError) as refused:
        new_version(c, content={'workflows': []})

    assert refused.value.detail['code'] == 'case_incomplete'


def test_only_an_approved_case_takes_another_version(c):
    with pytest.raises(ValidationError) as refused:
        new_version(c, code='REQ-001')

    assert refused.value.detail['code'] == 'case_not_approved'


def test_only_the_team_creates_one(c):
    with pytest.raises(PermissionDenied):
        versions.create(c.client, version_data(c), c.proposal)


def test_the_approved_version_stays_as_it_was(c):
    before = RequirementCaseVersion.objects.filter(case__code='REQ-002').values().get()

    new_version(c)

    after = RequirementCaseVersion.objects.filter(case__code='REQ-002', number=1).values().get()
    assert (after, RequirementReview.objects.get().content_snapshot['guide']['expected_result']) == (before, 'Queda en la fila tres días.')


def test_its_own_data_start_like_the_approved_ones(c):
    new_version(c)

    assert [entry['value'] for entry in case(client_reading(c), 'REQ-002')['test_data']] == ['LIB-0102']


def test_only_its_own_data_may_be_the_change(c):
    _, result = new_version(c, content={}, test_data=[{'mode': 'replace', 'entries': [{'label': 'Libro', 'value': 'LIB-0999'}]}])

    assert result['version'] == 2
    assert [entry['value'] for entry in case(client_reading(c), 'REQ-002')['test_data']] == ['LIB-0999']
    assert [row.value for row in RequirementCaseVersion.objects.get(case__code='REQ-002', number=1).data.all()] == ['LIB-0102']


def test_the_others_keep_their_state(c):
    answer(c, 'REQ-003', 'rejected', 'No es lo que hablamos.')

    new_version(c)

    assert [place(c, code).review_status for code in ('REQ-001', 'REQ-002', 'REQ-003')] == ['in_review', 'in_review', 'rejected']


def test_only_that_case_has_another_round(c):
    before = {row['id']: row for row in DeliveryPublication.objects.get().payload['requirements']}

    new_version(c)

    after = {row['id']: row for row in DeliveryPublication.objects.order_by('-round').first().payload['requirements']}
    assert {pk for pk in before if before[pk] != after[pk]} == {place(c).pk}


def test_the_new_version_is_edited_like_any_other_case(c):
    new_version(c)

    rewrite(c, expected_result='Queda en la fila un día.')

    assert RequirementCaseVersion.objects.filter(case__code='REQ-002').count() == 2
    assert saved(c, 'REQ-002')['expected_result'] == 'Queda en la fila un día.'


def test_approving_again_closes_the_new_version(c):
    new_version(c)

    answer(c)

    assert (place(c).review_status, place(c).approved_version) == ('approved', 2)
    assert 'approved' in case(client_reading(c), 'REQ-002')['delivery']


def test_a_third_version_starts_from_the_second(c):
    new_version(c)
    answer(c)

    _, result = new_version(c, content={'expected_result': 'Queda en la fila un día.'}, change_note='Sólo un día.')

    history = versions.history(c.admin, c.proposal, 'REQ-002')['versions']
    assert (result['version'], [(row['number'], row['approved'], row['change_note']) for row in history]) == (
        3, [(3, False, 'Sólo un día.'), (2, True, NOTE), (1, True, '')])
    assert [row['parts'] for row in history] == [['expected_result'], ['expected_result'], []]


def test_the_second_person_finds_it_already_made(c):
    first, second = version_data(c), version_data(c, change_note='Otra razón.')
    new_version(c, **first)

    with pytest.raises(DeliveryConflict) as late:
        versions.create(c.admin, second, c.proposal)

    assert late.value.detail['code'] == 'version_exists'
    assert str(late.value.detail['detail']).startswith('Ya se creó la versión 2')


def test_a_double_click_makes_only_one(c):
    data = version_data(c)
    with pytest.raises(cases.ConfirmationRequired) as asked:
        versions.create(c.admin, data, c.proposal)
    sent = {**data, 'confirm': True, 'preview_hash': str(asked.value.detail['preview_hash'])}

    assert versions.create(c.admin, sent, c.proposal) == versions.create(c.admin, sent, c.proposal)
    assert RequirementCaseVersion.objects.filter(case__code='REQ-002').count() == 2


# ── La nota interna no sale del equipo: test_delivery_case_privacy.py la busca en todo lo que recibe el cliente ──

def test_the_team_reads_the_note_apart(c):
    new_version(c)

    assert versions.history(c.admin, c.proposal, 'REQ-002')['versions'][0]['change_note'] == NOTE
    assert NOTE not in json.dumps(outline.for_proposal(c.proposal), ensure_ascii=False, default=str)


def test_a_client_does_not_read_the_versions(c):
    with pytest.raises(PermissionDenied):
        versions.history(c.client, c.proposal, 'REQ-002')
