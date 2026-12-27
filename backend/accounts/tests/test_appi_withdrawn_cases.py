"""The assistant distinguishes a past answer from work that still needs approval."""
import pytest
from django.db import transaction

from accounts.services import appi_sources, delivery_workflow
from accounts.tests.delivery_helpers import stage_data
from accounts.tests.requirement_delivery_helpers import answer, change, confirmed, library_project, place, published

pytestmark = pytest.mark.django_db


def test_only_the_objection_still_in_force_appears_as_pending():
    """Falla si el asistente cuenta el caso retirado o descarta también la objeción vigente."""
    with transaction.atomic():
        c = published(library_project())
    answer(c, 'REQ-001')
    answer(c, 'REQ-002', 'objected')
    answer(c, 'REQ-003', 'objected', 'Falta el comprobante de devolución.')
    confirmed(change, c, {'mode': 'withdraw', 'code': 'REQ-003'})
    withdrawn = place(c, 'REQ-003')
    assert withdrawn.case.withdrawn_at is not None
    assert withdrawn.reviews.get().decision == 'objected'
    stage = stage_data(delivery_workflow.overview(c.project.pk, c.client))
    assert [(row['key'], row['case']['withdrawn']) for row in stage['requirements']] == [
        ('REQ-001', False), ('REQ-002', False), ('REQ-003', True),
    ]

    result = appi_sources.snapshot(c.client, c.project.pk, {'scenario': 'phase_status', 'topic': 'general'}, 'es')

    assert result['basis']['phases'][0]['stages'][0]['requirements'] == [
        {'id': place(c, 'REQ-001').pk, 'title': 'Buscar un libro', 'status': 'approved'},
        {'id': place(c, 'REQ-002').pk, 'title': 'Reservar un libro prestado', 'status': 'objected'},
    ]
    assert [fact['text'] for fact in result['facts']] == [
        'Catálogo y préstamos: objected.',
        'Etapa Catálogo y préstamos: objected. Pendientes de aprobación: 1.',
        'Reservar un libro prestado',
    ]
