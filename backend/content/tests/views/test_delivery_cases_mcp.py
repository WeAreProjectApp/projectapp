"""The assistant prepares, publishes and replaces with the same rules as the screen, and always says what is going to happen."""
import json
from uuid import uuid4

import pytest
from django.db import transaction
from django.urls import reverse

from accounts.models import Requirement, RequirementCaseVersion
from accounts.services import requirement_cases as cases
from accounts.tests.delivery_helpers import version
from accounts.tests.requirement_delivery_helpers import (
    NOTE, answer, change, client_reading, confirmed, library_project, place, prepare, published, saved, swap,
)
from accounts.tests.requirement_test_data_helpers import SECRET, add, case, write
from content.services.proposal_requirements_discovery import document
from content.tests.views.test_pa401_requirements_mcp import Connector
from content.views.mcp_blog import McpEndpointThrottle

pytestmark = pytest.mark.django_db


@pytest.fixture
def c(api_client, monkeypatch):
    monkeypatch.setattr(McpEndpointThrottle, 'THROTTLE_RATES', {'mcp': '240/min'})
    with transaction.atomic():
        context = library_project()
    context.admin.is_staff = True
    context.admin.save(update_fields=['is_staff'])
    context.api = api_client
    context.commercial = Connector(api_client, 'commercial', context.admin)
    context.projects = Connector(api_client, 'projects', context.admin)
    return context


def ask(c, name, **arguments):
    return c.projects.call(name, project_id=c.project.pk, expected_version=version(c), **arguments)


def replace(c, **extra):
    return {'proposal_id': c.proposal.pk, 'request_id': 'reemplazo', 'code': 'REQ-002', 'if_match': cases.etag(saved(c, 'REQ-002')),
            'change_note': NOTE, 'content': {'expected_result': 'Queda en la fila dos días.'}, **extra}


def test_one_call_prepares_the_delivery(c):
    result = ask(c, 'prepare_delivery_from_discovery', request_id=uuid4().hex)

    assert result['result']['added'] == ['REQ-001', 'REQ-002', 'REQ-003']


def test_publishing_says_first_how_much_the_client_receives(c):
    stage = prepare(c)['id']

    preview = ask(c, 'publish_delivery_stage', stage_id=stage, request_id=uuid4().hex)

    assert preview['confirmation_id']
    assert {name: preview['impact'][name] for name in ('requirements', 'test_data', 'passwords')} == {'requirements': 3, 'test_data': 4, 'passwords': 2}
    assert place(c).review_status == 'pending'


def test_several_cases_leave_a_draft_at_once(c):
    prepare(c)
    ids = [place(c, code).pk for code in ('REQ-001', 'REQ-002')]

    preview = ask(c, 'delete_delivery_requirement', requirement_ids=ids, request_id=uuid4().hex)
    c.projects.confirm(preview)

    assert list(Requirement.objects.values_list('key', flat=True)) == ['REQ-003']


def test_what_leaves_the_draft_is_named_before_confirming(c):
    prepare(c)

    preview = ask(c, 'delete_delivery_requirement', requirement_ids=[place(c, code).pk for code in ('REQ-001', 'REQ-002')])

    assert preview['impact']['summary'] == 'Quita del borrador: REQ-001 · Buscar un libro, REQ-002 · Reservar un libro prestado.'


# Lo que no se puede hacer se dice en la vista previa, no después de confirmar.
@pytest.mark.parametrize('chosen', [('node_id', 'requirement_ids'), ()], ids=['both', 'neither'])
def test_one_or_several_is_settled_before_confirming(c, chosen):
    prepare(c)
    arguments = {'node_id': place(c).pk, 'requirement_ids': [place(c).pk]}

    refused = ask(c, 'delete_delivery_requirement', rejected=True, **{name: arguments[name] for name in chosen})

    assert refused['error']['message'] == 'Usa node_id para uno o requirement_ids para varios, no los dos.'


def test_a_published_case_is_refused_before_confirming(c):
    published(c)

    refused = ask(c, 'delete_delivery_requirement', rejected=True, node_id=place(c).pk)

    assert refused['error']['message'] == 'REQ-002 ya está publicado. Si ya no aplica, retíralo en el levantamiento.'


def test_a_change_that_the_client_would_read_is_told_before_saving(c):
    published(c)
    change = {'proposal_id': c.proposal.pk, 'request_id': 'cambio', 'changes': [
        {'mode': 'update', 'code': 'REQ-002', 'if_match': cases.etag(saved(c, 'REQ-002')), 'expected_result': 'Queda en la fila dos días.'}]}

    asked = c.commercial.call('set_requirement_discovery_cases', **change)
    done = c.commercial.call('set_requirement_discovery_cases', **change, confirm=True, preview_hash=asked['preview_hash'])

    assert (asked['saved'], 'El cliente verá lo nuevo en REQ-002' in asked['detail'], done['changed']) == (False, True, ['REQ-002'])


def test_an_approved_case_is_refused_with_its_way_out(c):
    published(c)
    answer(c)

    refused = c.commercial.call('set_requirement_discovery_cases', rejected=True, proposal_id=c.proposal.pk, request_id='cambio', changes=[
        {'mode': 'update', 'code': 'REQ-002', 'if_match': cases.etag(saved(c, 'REQ-002')), 'title': 'Apartar un libro'}])

    assert 'crea una versión nueva' in json.dumps(refused, ensure_ascii=False)
    assert saved(c, 'REQ-002')['title'] == 'Reservar un libro prestado'


def test_a_new_version_takes_two_calls(c):
    published(c)
    answer(c)

    asked = c.commercial.call('create_requirement_discovery_version', **replace(c))
    assert (asked['saved'], RequirementCaseVersion.objects.filter(case__code='REQ-002').count()) == (False, 1)

    done = c.commercial.call('create_requirement_discovery_version', **replace(c), confirm=True, preview_hash=asked['preview_hash'])
    assert (done['version'], place(c).review_status) == (2, 'in_review')


def test_the_team_reads_every_version_with_its_note(c):
    write(c.admin, c.proposal, add({'req_id': 'REQ-002'}, {'label': 'Cuenta', 'value': 'sara@example.test', 'password': SECRET}))
    published(c)
    answer(c)
    asked = c.commercial.call('create_requirement_discovery_version', **replace(c))
    c.commercial.call('create_requirement_discovery_version', **replace(c), confirm=True, preview_hash=asked['preview_hash'])

    history = c.commercial.call('list_requirement_discovery_versions', proposal_id=c.proposal.pk, code='REQ-002')

    assert [(row['number'], row['change_note']) for row in history['versions']] == [(2, NOTE), (1, '')]
    # Each version keeps its own account. The password is announced and never said.
    assert [[entry['has_password'] for entry in row['test_data']] for row in history['versions']] == [[False, True]] * 2
    assert SECRET not in json.dumps(history)


def test_the_reading_says_where_each_case_is(c):
    published(c)
    answer(c)

    result = c.commercial.call('read_requirement_discovery_outline', proposal_id=c.proposal.pk)

    place_of = {row['id']: row['delivery'] for row in result['requirements']}
    assert (place_of['REQ-002']['status'], place_of['REQ-002']['locked'], place_of['REQ-001']['locked']) == ('approved', True, False)


# ── Un documento trae de vuelta un caso retirado ──

def by_screen(c, body):
    c.api.force_authenticate(c.admin)
    answered = c.api.patch(reverse('proposal-requirements-discovery', args=[c.proposal.pk]), body, format='json')
    return answered.status_code, answered.data


def by_json(c, body):
    c.api.force_authenticate(c.admin)
    answered = c.api.put(reverse('update-proposal-from-json', args=[c.proposal.pk]), {
        'title': c.proposal.title, 'client_name': c.proposal.client_name,
        'sections': {'general': {'clientName': c.proposal.client_name}, 'requirementsDiscovery': body}}, format='json')
    return answered.status_code, answered.data


def by_assistant(c, body):
    result = c.commercial.rpc('tools/call', {'name': 'update_proposal_requirements_discovery', 'arguments': {'proposal_id': c.proposal.pk, **body}})
    return (409, result['structuredContent']['error']['details']) if result['isError'] else (200, result['structuredContent'])


# El cliente lo leería en el mismo instante: por ninguna puerta entra sin que quien lo envía lo sepa.
@pytest.mark.parametrize('expected', ['Queda en la fila tres días.', 'Queda en la fila dos días.'], ids=['same text', 'another text'])
@pytest.mark.parametrize('send', [by_screen, by_json, by_assistant], ids=['screen', 'json', 'assistant'])
def test_a_published_case_comes_back_only_when_confirmed(c, send, expected):
    published(c)
    text = swap(document(c.proposal)['markdown'], 'Queda en la fila tres días.', expected)
    confirmed(change, c, {'mode': 'withdraw', 'code': 'REQ-002'})
    body = {'schema_version': 1, 'markdown': text, 'revision': document(c.proposal)['revision']}

    asked, told = send(c, body)
    unseen = [row['id'] for row in client_reading(c)['requirements']]
    done, _ = send(c, {**body, 'confirm': True, 'preview_hash': told['preview_hash']})

    assert (asked, unseen) == (409, ['REQ-001', 'REQ-003'])
    assert 'Vuelve REQ-002, en revisión: el cliente lo verá al guardar.' in str(told['detail'])
    assert (done, case(client_reading(c), 'REQ-002')['expected_result']) == (200, expected)
