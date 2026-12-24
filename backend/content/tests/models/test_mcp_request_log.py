"""The activity of a connector keeps two trails: its credentials' and the rejected requests'."""
import pytest

from content.models import McpConnector, McpRequestLog

pytestmark = pytest.mark.django_db

KEPT = 200
KEPT_REJECTED = 50


@pytest.fixture
def connector():
    return McpConnector.objects.get_or_create(slug='blog', defaults={'name': 'Blog Publisher'})[0]


def fill(connector, event, count):
    McpRequestLog.objects.bulk_create([
        McpRequestLog(connector=connector, event=event, detail=f'{event}-{number}') for number in range(count)
    ])


def details(*events):
    return list(McpRequestLog.objects.filter(event__in=events).values_list('detail', flat=True))


@pytest.mark.parametrize(('headers', 'event'), [
    ({}, 'auth_error'), ({'HTTP_ORIGIN': 'https://other.example'}, 'origin_rejected'),
])
def test_a_rejected_request_leaves_what_a_credential_did(api_client, connector, headers, event):
    """Fails if a request without a valid credential removes a recorded operation."""
    fill(connector, 'tool_call', KEPT)

    response = api_client.post(
        '/api/mcp/blog/not-a-credential/', {'jsonrpc': '2.0', 'id': 1, 'method': 'ping'}, format='json', **headers,
    )

    assert response.status_code in (403, 404)
    assert len(details('tool_call')) == KEPT
    assert len(details(event)) == 1


def test_rejected_requests_keep_only_the_newest(connector):
    """Fails if the rejected requests grow without limit, or lose the last ones."""
    fill(connector, 'auth_error', KEPT_REJECTED - 1)

    McpRequestLog.record(connector, 'origin_rejected', ok=False, detail='last but one')
    McpRequestLog.record(connector, 'auth_error', ok=False, detail='last')

    kept = details('auth_error', 'origin_rejected')
    assert (len(kept), kept[:2]) == (KEPT_REJECTED, ['last', 'last but one'])
    assert 'auth_error-0' not in kept


def test_operations_keep_their_own_limit_next_to_the_rejected_ones(connector):
    """Fails if the rejected requests take part of the room of the operations."""
    fill(connector, 'auth_error', KEPT_REJECTED)
    fill(connector, 'tool_call', KEPT)

    McpRequestLog.record(connector, 'handshake', detail='initialize OK')

    kept = details('tool_call', 'handshake')
    assert (len(kept), kept[0]) == (KEPT, 'initialize OK')
    assert 'tool_call-0' not in kept
    assert len(details('auth_error')) == KEPT_REJECTED
