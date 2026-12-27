"""What the team keeps for itself: the note of a version everywhere, and the test data outside the reading of the cases.

Each place is read the way it leaves the server, and first it has to speak of the case with a word that was only
written for this file. A place that came back empty would prove nothing about what it hides.
"""
import json
from datetime import timedelta
from unittest.mock import patch
from uuid import uuid4

import pytest
from django.core import mail
from django.db import transaction
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import DeliveryOperation, DeliveryPublication, IssueContext, RequirementReview
from accounts.models_delivery_email import DeliveryEvidenceEmail
from accounts.services import appi_sources
from accounts.services import delivery_closure_email as closure
from accounts.services import delivery_notifications as notices
from accounts.services import requirement_versions as versions
from accounts.services.platform_ai_jobs import report_context
from accounts.services.tokens import get_tokens_for_user
from accounts.tests.delivery_helpers import version
from accounts.tests.requirement_delivery_helpers import answer, approved, client_reading, library_project, new_version, place
from accounts.tests.requirement_test_data_helpers import SECRET, case, places_with
from accounts.tests.test_delivery_categories import mcp
from content.services.proposal_requirements_discovery import document

pytestmark = pytest.mark.django_db
NOTE, FRESH, COMMENT, TITLE = 'Zarzamora', 'Frambuesa', 'Arandano', 'Reservar un libro prestado'
READING = 'the reading of the cases'
DATA = {'LIB-0102', 'ana@example.test', 'https://pruebas.example.test', SECRET}
# What each place says of the case. The others carry its whole text, with the word of the new version.
SPEAKS = {'the answer': COMMENT, 'a report': TITLE, 'the bell': TITLE, 'the emails': TITLE, 'the chat': TITLE, 'the voice': TITLE,
          'the receipts': '"version": 2'}


def said(value):
    return json.dumps(value, ensure_ascii=False, default=str)


@pytest.fixture
def c():
    """An approved case that was replaced, with a word of its own in the note and another one in the new text."""
    with transaction.atomic():
        context = approved(library_project())
    new_version(context, change_note=f'{NOTE}: lo pidió la biblioteca.',
                content={'expected_result': f'Queda en la fila dos días, en la sala {FRESH}.'})
    return context


def portal(c):
    """Every address that a client opens or writes to about that case, with his own session."""
    api, base, row = APIClient(), f'/api/accounts/projects/{c.project.pk}/', place(c)
    api.credentials(HTTP_AUTHORIZATION=f'Bearer {get_tokens_for_user(c.client)["access"]}')
    seen = case(client_reading(c), 'REQ-002')['delivery']

    def got(method, path, data=None):
        response = getattr(api, method)(path, data, format='json')
        assert response.status_code in (200, 201), (path, response.data)
        return response.content.decode()

    return {
        'the workspace': got('get', f'{base}delivery/'), READING: got('get', f'{base}delivery/discovery/'),
        'the search': got('post', f'{base}delivery/categories/', {'action': 'query'}),
        'what a report can cite': got('get', f'{base}requirements/'),
        'the form of a report': got('get', f'{base}issue-reports/context-options/'),
        'the bell': got('get', '/api/accounts/notifications/'),
        'a report': got('post', f'{base}bug-reports/', {'title': 'Algo falla', 'source_requirement_id': row.pk}),
        'the answer': got('post', f'{base}delivery/stages/{row.stage_id}/review/', {
            'expected_version': 0, 'request_id': uuid4().hex, 'decisions': [{
                'requirement_id': row.pk, 'version': seen['version'], 'edition': seen['edition'], 'decision': 'approved', 'message': COMMENT}]}),
    }


def emails(c):
    """What already left and what is still waiting, as if its time had come."""
    later = timezone.now() + timedelta(hours=1)
    with patch.object(notices.timezone, 'now', return_value=later), patch.object(notices, '_queue', side_effect=notices.send_attempt):
        notices.dispatch_pending()
    return said([[message.subject, message.body, *(part[0] for part in message.alternatives)] for message in mail.outbox])


def closing(c):
    """The email that closes a stage and the history that its PDF is written with."""
    for code in ('REQ-001', 'REQ-003'):
        answer(c, code)
    closure.prepare_stage_email(c.project.pk, c.admin, place(c).stage_id, {
        'expected_version': version(c), 'request_id': uuid4().hex, 'message': 'Gracias por revisarlo.'})
    return said(list(DeliveryEvidenceEmail.objects.values('subject', 'html_body', 'text_body', 'snapshot_payload', 'closure_history')))


@pytest.fixture
def places(c):
    return {
        **portal(c),
        'the emails': emails(c),
        'the chat': said(appi_sources.snapshot(c.client, c.project.pk, {'scenario': 'phase_status', 'topic': 'general', 'explain': False}, 'es')),
        'the voice': said(report_context(c.project, c.client, {'scenario': 'bug', 'source_requirement_id': place(c).pk})),
        'the assistant of the client': said(mcp(c)),
        'the document': said(document(c.proposal)),
        'the publications': said(list(DeliveryPublication.objects.values('payload'))),
        'the answers': said(list(RequirementReview.objects.values('content_snapshot', 'message'))),
        'the receipts': said(list(DeliveryOperation.objects.values('response'))),
        'the context of a report': said(list(IssueContext.objects.values('snapshot'))),
        'the closing email': closing(c),
    }


# Sin esto, las otras dos pasarían aunque un sitio volviera vacío.
def test_every_place_speaks_of_the_case(places):
    assert [name for name, text in places.items() if SPEAKS.get(name, FRESH) not in text] == []


def test_the_note_of_a_version_never_leaves_the_team(places):
    assert [name for name, text in places.items() if NOTE in text] == []


def test_test_data_are_only_in_the_reading(places):
    assert DATA - {SECRET} <= {value for value in DATA if value in places[READING]}
    assert {(name, value) for name, text in places.items() for value in DATA if value in text} == {
        (READING, value) for value in DATA - {SECRET}}


# Y en la base: cada cosa vive en una sola tabla, también después de publicar, responder, reportar, avisar y cerrar.
def test_the_note_and_the_data_are_kept_only_once(c, places):
    assert places_with(NOTE) == ['accounts.RequirementCaseVersion']
    assert {value: places_with(value) for value in DATA} == {
        **dict.fromkeys(DATA - {SECRET}, ['accounts.RequirementDatum']), SECRET: []}


def test_the_team_finds_the_note_in_the_versions(c):
    assert NOTE in said(versions.history(c.admin, c.proposal, 'REQ-002'))


# La misma dirección que abre el equipo en Entregas se cierra para el cliente, y no dice qué hay detrás.
@pytest.mark.parametrize(('person', 'status', 'finds'), [('admin', 200, True), ('client', 403, False)])
def test_only_the_team_opens_the_versions_in_the_delivery(c, person, status, finds):
    api = APIClient()
    api.credentials(HTTP_AUTHORIZATION=f'Bearer {get_tokens_for_user(getattr(c, person))["access"]}')

    response = api.get(f'/api/accounts/projects/{c.project.pk}/delivery/requirements/{place(c).pk}/versions/')

    assert (response.status_code, NOTE in response.content.decode()) == (status, finds)
