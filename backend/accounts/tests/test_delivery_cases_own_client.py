"""A project can change hands while its discovery stays with the previous client."""
import pytest
from django.db import transaction

from accounts.models import DeliveryPublication, DeliveryStage, Requirement
from accounts.tests.delivery_helpers import version
from accounts.tests.requirement_delivery_helpers import LOANS, library_project, prepare, published, shelves
from accounts.tests.test_project_handover_privacy import hand_over, read, send
from content.models import Document

pytestmark = pytest.mark.django_db

CASES = ['REQ-001', 'REQ-002', 'REQ-003']


@pytest.fixture
def c():
    with transaction.atomic():
        context = library_project()
    context.url = f'/api/accounts/projects/{context.project.pk}/delivery/'
    return context


def request_draft(c):
    return send(c.admin, f'{c.url}prepare/', {
        'expected_version': version(c), 'request_id': 'prepare', 'proposal_id': c.proposal.pk,
    })


def reach(c, stage_id):
    return read(c.admin, f'{c.url}stages/{stage_id}/reach/')


def publish(c, stage_id):
    return send(c.admin, f'{c.url}stages/{stage_id}/publish/', {
        'expected_version': version(c), 'request_id': 'publish',
    })


def test_handover_excludes_the_only_proposal_from_delivery(c):
    """Falla si la única propuesta sigue disponible para entregar después del pase."""
    hand_over(c)

    workspace = read(c.admin, c.url)
    refused = request_draft(c)

    assert (workspace.status_code, workspace.json()['undelivered']) == (200, [])
    assert (refused.status_code, refused.json()['code']) == (400, 'discovery_required')
    assert not DeliveryStage.objects.exists()
    assert not Requirement.objects.exists()


def test_the_previous_proposal_cannot_be_selected_by_id(c):
    """Falla si indicar la propuesta anterior permite elegirla en lugar de la del nuevo cliente."""
    hand_over(c)
    c.project.refresh_from_db()
    current = shelves(c, title='Multas', text=LOANS, order=2, data=False)

    workspace = read(c.admin, c.url)
    refused = request_draft(c)

    assert workspace.status_code == 200
    assert workspace.json()['undelivered'] == [{'proposal_id': current.pk, 'title': 'Multas', 'count': 3}]
    assert refused.status_code == 400
    assert refused.json() == {
        'code': 'delivery_phase_choice',
        'detail': f'Ese dato no es de este proyecto: proposal_id={c.proposal.pk}.',
    }
    assert not DeliveryStage.objects.exists()
    assert not Requirement.objects.exists()


@pytest.mark.parametrize('action', [reach, publish])
def test_handover_blocks_the_existing_draft(c, action):
    """Falla si un borrador anterior al pase revela su alcance o llega a publicarse."""
    stage_id = prepare(c)['id']
    receiver = hand_over(c)
    # The new client has a valid signed contract. Only the discovery still belongs to the previous one.
    Document.objects.filter(pk=c.document.pk).update(client_user=receiver, signed_by=receiver)

    response = action(c, stage_id)

    assert response.status_code == 400
    assert response.json() == {
        'code': 'proposal_of_another_client',
        'detail': 'El levantamiento no pertenece al cliente de este proyecto. Revisa la propuesta antes de publicar.',
    }
    stage = DeliveryStage.objects.get(pk=stage_id)
    assert stage.editorial_status == 'draft'
    assert list(stage.requirements.values_list('key', 'review_status')) == [(code, 'pending') for code in CASES]
    assert not DeliveryPublication.objects.exists()


def test_only_the_team_keeps_the_published_cases_after_handover(c):
    """Falla si el nuevo cliente lee algo del levantamiento o el equipo pierde parte de él."""
    published(c)
    url = f'{c.url}discovery/'
    before = read(c.admin, url)
    assert before.status_code == 200
    assert [row['id'] for row in before.json()['requirements']] == CASES
    receiver = hand_over(c)

    client = read(receiver, url)
    team = read(c.admin, url)

    assert client.status_code == 200
    assert client.json() == {'phases': [], 'count': 0, 'general': [], 'dimensions': [], 'requirements': []}
    assert (team.status_code, team.json()) == (200, before.json())
    assert DeliveryPublication.objects.count() == 1


def test_the_original_client_receives_every_case_without_a_handover(c):
    """Falla si el control de titularidad impide entregar al cliente su propio levantamiento."""
    workspace = read(c.admin, c.url)
    assert workspace.status_code == 200
    assert workspace.json()['undelivered'] == [{'proposal_id': c.proposal.pk, 'title': c.proposal.title, 'count': 3}]
    draft = request_draft(c)
    assert draft.status_code == 201
    assert draft.json()['result']['added'] == CASES
    stage_id = draft.json()['result']['id']

    preview = reach(c, stage_id)
    sent = publish(c, stage_id)
    client = read(c.client, f'{c.url}discovery/')

    assert preview.status_code == 200
    assert preview.json() == {
        'requirements': 3, 'new': 3, 'approved': 0, 'test_data': 4, 'passwords': 2, 'incomplete': [],
    }
    assert sent.status_code == 200
    publication = DeliveryPublication.objects.get(stage_id=stage_id)
    assert sent.json()['result'] == {'kind': 'publications', 'id': publication.pk}
    assert [row['key'] for row in publication.payload['requirements']] == CASES
    assert client.status_code == 200
    assert [row['id'] for row in client.json()['requirements']] == CASES
