"""The panel lists read only what they show, however many rows they have."""
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta

import pytest
from accounts.models import Deliverable, Project
from accounts.services.proposal_client_service import get_or_create_client_for_proposal
from django.db import connection
from django.db.models.signals import post_init
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from content.mcp.communication_tools import list_threads as assistant_list_threads
from content.mcp.proposal_tools import list_proposals as assistant_list_proposals
from content.models import (
    BusinessProposal,
    CommunicationAttachment,
    CommunicationMessage,
    CommunicationMessageDateCorrection,
    CommunicationMessageRevision,
    CommunicationThread,
    DiagnosticSection,
)
from content.services.diagnostic_service import create_diagnostic

pytestmark = pytest.mark.django_db

ANSWER = 'Aprobación confirmada. ' * 20
MESSAGE_DETAIL_TABLES = [
    model._meta.db_table
    for model in (CommunicationAttachment, CommunicationMessageDateCorrection, CommunicationMessageRevision)
]


def client_profile(number):
    return get_or_create_client_for_proposal(
        name=f'Cliente {number}', email=f'cliente-{number}@test.com', phone='', company=f'Empresa {number}',
    )


def approved_proposal(number, actor):
    """A proposal whose client and project no other proposal shares."""
    client = client_profile(number)
    project = Project.objects.create(name=f'Proyecto {number}', client=client.user)
    package = Deliverable.objects.create(project=project, title='Propuesta aprobada', uploaded_by=actor)
    return BusinessProposal.objects.create(
        title=f'Propuesta {number}', client=client, client_name=client.company_name, total_investment=1_000_000,
        status=BusinessProposal.Status.ACCEPTED, deliverable=package,
    )


def panel_rows(admin_client):
    return admin_client.get(reverse('list-proposals')).data


def assistant_rows(_admin_client):
    return assistant_list_proposals({})['results']


@pytest.mark.parametrize('read_rows', [panel_rows, assistant_rows])
def test_more_proposals_do_not_add_queries(admin_client, admin_user, read_rows):
    # Bug caught: each proposal adds some 25 queries, for client counts that the list does not show.
    approved_proposal(1, admin_user)
    read_rows(admin_client)  # Warms up what the first request caches.
    with CaptureQueriesContext(connection) as with_one:
        read_rows(admin_client)
    approved_proposal(2, admin_user)
    approved_proposal(3, admin_user)

    with CaptureQueriesContext(connection) as with_three:
        rows = read_rows(admin_client)

    assert len(with_three) == len(with_one)
    assert {row['client']['company'] for row in rows} == {'Empresa 1', 'Empresa 2', 'Empresa 3'}
    assert {row['linked_project']['name'] for row in rows} == {'Proyecto 1', 'Proyecto 2', 'Proyecto 3'}


def test_the_diagnostic_list_does_not_load_the_sections(admin_client):
    # Bug caught: the list brings the whole content of every section of every diagnostic.
    create_diagnostic(client=client_profile(1))

    with CaptureQueriesContext(connection) as captured:
        rows = admin_client.get(reverse('list-diagnostics')).data

    assert [row['client']['company'] for row in rows] == ['Empresa 1']
    assert not [query for query in captured if DiagnosticSection._meta.db_table in query['sql']]


def answered_conversation(client):
    """An email, its long answer with the same date, and a later WhatsApp message that was voided."""
    thread = CommunicationThread.objects.create(client=client, title='Alcance')
    answered_at = datetime(2026, 12, 1, 15, tzinfo=UTC)
    question = CommunicationMessage.objects.create(
        thread=thread, channel=CommunicationMessage.Channel.EMAIL,
        direction=CommunicationMessage.Direction.OUTGOING, status=CommunicationMessage.Status.SENT,
        content='¿Aprobamos el alcance?', occurred_at=answered_at,
    )
    CommunicationMessage.objects.create(
        thread=thread, channel=CommunicationMessage.Channel.EMAIL, reply_to=question,
        direction=CommunicationMessage.Direction.INCOMING, status=CommunicationMessage.Status.RECEIVED,
        content=ANSWER, occurred_at=answered_at,
    )
    CommunicationMessage.objects.create(
        thread=thread, channel=CommunicationMessage.Channel.WHATSAPP,
        direction=CommunicationMessage.Direction.OUTGOING, status=CommunicationMessage.Status.SENT,
        content='Este era para otra persona', occurred_at=answered_at + timedelta(hours=1),
        voided_at=answered_at + timedelta(hours=2),
    )


def panel_conversations(admin_client):
    return admin_client.get(reverse('communication-threads')).data['results']


def assistant_conversations(_admin_client):
    return assistant_list_threads({})['results']


@contextmanager
def messages_loaded():
    """The messages that the database returns inside the block."""
    loaded = []

    def remember(sender, instance, **kwargs):
        loaded.append(instance)

    post_init.connect(remember, sender=CommunicationMessage, weak=False)
    try:
        yield loaded
    finally:
        post_init.disconnect(remember, sender=CommunicationMessage)


@pytest.mark.parametrize('read_rows', [panel_conversations, assistant_conversations])
def test_the_conversation_list_reads_only_the_start_of_each_message(admin_client, read_rows):
    # Bug caught: the list brings the whole text, the documents and the history of every message.
    answered_conversation(client_profile(1))

    with CaptureQueriesContext(connection) as captured, messages_loaded() as messages:
        [row] = read_rows(admin_client)

    assert row['latest_message']['content'] == ANSWER[:180]
    assert row['channels'] == ['email', 'whatsapp']
    assert row['messages_count'] == 3
    assert ['content' in message.get_deferred_fields() for message in messages] == [True, True, True]
    assert not [query for query in captured if any(table in query['sql'] for table in MESSAGE_DETAIL_TABLES)]
