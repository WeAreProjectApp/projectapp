"""What happens in the cases comes in bursts: one email and one line in the bell, and none of them says more than it should."""
from datetime import timedelta
from unittest.mock import patch
from uuid import uuid4

import pytest
from django.core import mail
from django.db import transaction
from django.utils import timezone

from accounts.models import Notification
from accounts.models_delivery_notifications import DeliveryNotificationEvent
from accounts.services import delivery_notifications as notices
from accounts.services import delivery_workflow as delivery
from accounts.tests.delivery_helpers import version
from accounts.tests.requirement_delivery_helpers import (
    answer, library_project, new_version, place, prepare, publish, published, shelves,
)

pytestmark = pytest.mark.django_db


@pytest.fixture
def c():
    with transaction.atomic():
        return published(library_project())


def waiting(event_type):
    return DeliveryNotificationEvent.objects.filter(event_type=event_type, send_after__isnull=False)


def bell(user):
    return list(Notification.objects.filter(user=user, is_read=False).exclude(related_object_type='').order_by('pk').values_list('title', flat=True))


def reply(c, code='REQ-002', message='Quedó en tres días.', *, internal=False, actor=None):
    return delivery.add_message(c.project.pk, actor or c.admin, {
        'expected_version': version(c), 'request_id': uuid4().hex, 'level': 'requirement', 'target_id': place(c, code).pk,
        'message': message, 'is_internal': internal})


def dispatch(minutes):
    """Pass the clerk of the mail as if that time had gone by."""
    later = timezone.now() + timedelta(minutes=minutes)
    with patch.object(notices.timezone, 'now', return_value=later), patch.object(notices, '_queue', side_effect=notices.send_attempt):
        notices.dispatch_pending()


def test_several_answers_are_one_email_that_names_each_case(c):
    for code in ('REQ-001', 'REQ-002', 'REQ-003'):
        answer(c, code, 'objected', f'Falta algo en {code}.')

    event, = waiting('delivery_reviewed_team')
    assert event.subject == '3 casos por corregir · Catálogo y préstamos'
    assert [name in event.text_body for name in ('Buscar un libro', 'Reservar un libro prestado', 'Registrar una devolución')] == [True] * 3


def test_a_single_case_gives_its_name_to_the_email(c):
    answer(c, decision='objected')

    assert waiting('delivery_reviewed_team').get().subject == 'Con observaciones: Reservar un libro prestado'


# Dos fases pueden repetir un código. Son dos casos, y el enlace no puede llevar sólo a uno.
def test_the_same_code_in_two_phases_is_two_cases(c):
    answer(c, 'REQ-001', 'objected', 'Falta algo.')
    c.proposal = shelves(c, title='Multas', order=2, data=False)
    prepare(c, proposal_id=c.proposal.pk)
    publish(c)

    answer(c, 'REQ-001', 'objected', 'Falta algo.')

    event = waiting('delivery_reviewed_team').get()
    assert event.subject == f'2 casos por corregir · {c.project.name}'
    assert event.public_context['url'].endswith('/delivery')


def test_the_bell_has_one_line_that_grows(c):
    answer(c, 'REQ-001', 'objected', 'Falta algo.')
    answer(c, 'REQ-002', 'rejected', 'No funciona.')

    assert [title for title in bell(c.admin) if 'corregir' in title or 'observaciones' in title] == ['2 casos por corregir · Catálogo y préstamos']


def test_a_line_that_was_read_does_not_grow(c):
    answer(c, 'REQ-001', 'objected', 'Falta algo.')
    Notification.objects.filter(user=c.admin).update(is_read=True)

    answer(c, 'REQ-002', 'objected', 'Falta algo.')

    assert [title for title in bell(c.admin) if 'observaciones' in title] == ['Con observaciones: Reservar un libro prestado']


def test_an_approval_is_only_told_in_the_bell(c):
    before = DeliveryNotificationEvent.objects.count()

    answer(c)

    assert DeliveryNotificationEvent.objects.count() == before
    assert 'Nora Díaz aprobó: Reservar un libro prestado' in bell(c.admin)


def test_it_waits_for_him_to_stop(c):
    answer(c, decision='objected')

    dispatch(minutes=4)
    early = [message.subject for message in mail.outbox]
    dispatch(minutes=6)

    # The one that told the publication does not wait, so it is the only one that left before.
    assert [message.subject for message in mail.outbox][len(early):] == ['Con observaciones: Reservar un libro prestado']
    assert not any('observaciones' in subject for subject in early)


def test_it_never_waits_more_than_half_an_hour(c):
    answer(c, 'REQ-001', 'objected', 'Falta algo.')
    event = waiting('delivery_reviewed_team').get()
    DeliveryNotificationEvent.objects.filter(pk=event.pk).update(created_at=timezone.now() - timedelta(minutes=28))

    answer(c, 'REQ-002', 'objected', 'Falta algo.')

    event.refresh_from_db()
    assert event.send_after <= event.created_at + timedelta(minutes=30)


def test_what_comes_after_it_left_opens_another(c):
    answer(c, 'REQ-001', 'objected', 'Falta algo.')
    dispatch(minutes=6)

    answer(c, 'REQ-002', 'objected', 'Falta algo.')

    assert [event.subject for event in waiting('delivery_reviewed_team').order_by('created_at')] == [
        'Con observaciones: Buscar un libro', 'Con observaciones: Reservar un libro prestado']


def test_the_reply_of_the_team_reaches_the_client(c):
    answer(c, decision='objected')

    reply(c)

    event = waiting('delivery_message_client').get()
    assert (event.recipients, event.subject) == ([c.client.email], 'Respuesta del equipo: Reservar un libro prestado')
    assert event.public_context['url'].endswith(f'/delivery?caso={c.proposal.pk}-REQ-002')


def test_an_internal_message_tells_nobody_outside(c):
    before = DeliveryNotificationEvent.objects.count(), bell(c.client)

    reply(c, internal=True)

    assert (DeliveryNotificationEvent.objects.count(), bell(c.client)) == before


# Lo que un aviso no puede decir, la nota y los datos, lo mira test_delivery_case_privacy.py en todos.
def test_a_new_version_is_told_to_the_client(c):
    answer(c)

    new_version(c)

    assert waiting('delivery_published_client').get().subject == 'Versión nueva: Reservar un libro prestado'
    assert 'Versión nueva: Reservar un libro prestado' in bell(c.client)


def test_publishing_is_told_at_once(c):
    assert DeliveryNotificationEvent.objects.get(event_type='delivery_published_client').send_after is None
