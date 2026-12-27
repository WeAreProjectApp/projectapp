"""A short refusal in the panel still accounts for every protected proposal."""
import pytest
from django.urls import reverse

from accounts.models import Project, ProjectPhase
from accounts.tests.delivery_helpers import RECORDED_AT
from content.models import BusinessProposal

pytestmark = pytest.mark.django_db

BULK_URL = reverse('bulk-action')


@pytest.fixture
def project(django_user_model):
    owner = django_user_model.objects.create_user(username='library-owner')
    return Project.objects.create(name='Biblioteca', client=owner)


def proposal(title):
    return BusinessProposal.objects.create(title=title, client_name='Biblioteca ficticia')


def in_use(project, title, order):
    linked = proposal(title)
    ProjectPhase.objects.create(project=project, business_proposal=linked, order=order)
    return linked


def project_reason(linked, order):
    return {
        'id': linked.pk, 'title': linked.title, 'code': 'proposal_in_project',
        'reason': f'está vinculada a un proyecto lanzado a la plataforma: Biblioteca (fase {order})',
    }


def test_mixed_refusal_limits_only_the_notice_to_three_proposals(admin_client, admin_user, project):
    """Falla si el panel borra parte del grupo o recorta los motivos junto con el aviso."""
    first = in_use(project, 'Catálogo', 1)
    signed = proposal('Reservas')
    signed.requirement_signed_copies.create(
        signed_at=RECORDED_AT, schema_version=1, markdown='Texto', revision='a' * 64,
    )
    saved = proposal('Préstamos')
    saved.contract_snapshots.create(actor_label='Equipo', source='panel', from_modality='single', to_modality='split')
    approved = proposal('Devoluciones')
    approved.approval_packages.create(
        number=1, request_id='approval', payload_hash='b' * 64, source_hash='c' * 64, created_by=admin_user,
    )
    last = in_use(project, 'Multas', 2)
    ids = [first.pk, signed.pk, saved.pk, approved.pk, last.pk]

    response = admin_client.post(BULK_URL, {'ids': ids[::-1], 'action': 'delete'}, format='json')

    assert response.status_code == 409
    assert response.data == {
        'code': 'protected_proposals',
        'error': 'No se eliminó ninguna propuesta: hay algunas que no se pueden eliminar.',
        'hint': (
            '«Catálogo» está vinculada a un proyecto lanzado a la plataforma: Biblioteca (fase 1). '
            '«Reservas» conserva la copia exacta de un levantamiento firmado. '
            '«Préstamos» conserva instantáneas permanentes de sus contratos y 2 más.'
        ),
        'protected': [
            project_reason(first, 1),
            {'id': signed.pk, 'title': 'Reservas', 'code': 'signed_discovery_protected',
             'reason': 'conserva la copia exacta de un levantamiento firmado'},
            {'id': saved.pk, 'title': 'Préstamos', 'code': 'contract_history_protected',
             'reason': 'conserva instantáneas permanentes de sus contratos'},
            {'id': approved.pk, 'title': 'Devoluciones', 'code': 'protected_history',
             'reason': 'conserva aprobaciones o constancias que no se pueden perder'},
            project_reason(last, 2),
        ],
    }
    assert list(BusinessProposal.objects.filter(pk__in=ids).order_by('pk').values_list('pk', flat=True)) == ids


def test_project_only_refusal_preserves_proposals_in_use(admin_client, project):
    """Falla si el panel pierde el aviso específico cuando el proyecto retiene todo el grupo."""
    first = in_use(project, 'Catálogo', 1)
    second = in_use(project, 'Multas', 2)
    ids = [first.pk, second.pk]

    response = admin_client.post(BULK_URL, {'ids': ids, 'action': 'delete'}, format='json')

    assert response.status_code == 409
    assert response.data == {
        'code': 'proposals_in_use',
        'error': (
            'No se eliminó ninguna propuesta. En uso por un proyecto: «Catálogo», «Multas». '
            'Vuelve a intentarlo sin incluir lo que está en uso.'
        ),
        'protected': [project_reason(first, 1), project_reason(second, 2)],
    }
    assert list(BusinessProposal.objects.filter(pk__in=ids).order_by('pk').values_list('pk', flat=True)) == ids
