"""The private address of a connector never reaches a log."""

import logging

import pytest

from projectapp.log_privacy import hide_private_addresses

KEY = 'clave-inventada-0123456789'
ADDRESS = f'/api/mcp/blog/{KEY}/'


@pytest.mark.django_db
@pytest.mark.parametrize(('method', 'status', 'message'), [
    ('post', 404, 'Not Found: /api/mcp/blog/[oculto]'),
    ('get', 405, 'Method Not Allowed: /api/mcp/blog/[oculto]'),
], ids=['404', '405'])
def test_a_refused_request_names_the_connector_without_its_key(
    api_client, caplog, method, status, message,
):
    """Fails if Django writes the whole address of a connector when it refuses a request."""
    response = getattr(api_client, method)(ADDRESS)

    assert response.status_code == status
    assert message in caplog.text
    assert KEY not in caplog.text


@pytest.mark.django_db
def test_a_server_error_names_the_connector_without_its_key(api_client, caplog, monkeypatch):
    """Fails if Django writes the whole address of a connector when a request breaks."""
    def fail(*args):
        raise RuntimeError('lectura fallida')

    monkeypatch.setattr('content.views.mcp_blog._request_token', fail)
    api_client.raise_request_exception = False

    response = api_client.post(ADDRESS)

    assert response.status_code == 500
    assert 'Internal Server Error: /api/mcp/blog/[oculto]' in caplog.text
    assert KEY not in caplog.text


@pytest.mark.parametrize('logger_name', ['gunicorn.error', 'cualquier.modulo'])
def test_a_traceback_hides_the_address_whatever_its_logger(caplog, logger_name):
    """Fails if an exception that mentions an address leaves its key in the log."""
    error = RuntimeError(f'Sin respuesta de https://projectapp.example{ADDRESS}')

    logging.getLogger(logger_name).error('Error handling request %s', ADDRESS, exc_info=error)

    assert 'Error handling request /api/mcp/blog/[oculto]' in caplog.text
    assert 'RuntimeError: Sin respuesta de https://projectapp.example/api/mcp/blog/[oculto]' in caplog.text
    assert KEY not in caplog.text


@pytest.mark.parametrize(('text', 'expected'), [
    (f'"GET {ADDRESS} HTTP/1.1" 405 41', '"GET /api/mcp/blog/[oculto] HTTP/1.1" 405 41'),
    (f"<WSGIRequest: GET '{ADDRESS}'>", "<WSGIRequest: GET '/api/mcp/blog/[oculto]'>"),
    (f'Not Found: /api//mcp/blog/{KEY}?x=1', 'Not Found: /api//mcp/blog/[oculto]'),
    (f'Not Found: /api/mcp/blog/<{KEY}>/', 'Not Found: /api/mcp/blog/[oculto]>/'),
    (f'/api/mcp-uploads/7f0c/{KEY}/', '/api/mcp-uploads/7f0c/[oculto]'),
    (f'/api/mcp-assets/7f0c/{KEY}/', '/api/mcp-assets/7f0c/[oculto]'),
    ('Unauthorized: /api/mcp/blog/', 'Unauthorized: /api/mcp/blog/'),
    ('/api/mcp-connectors/blog/generate-token/', '/api/mcp-connectors/blog/generate-token/'),
], ids=[
    'access-line', 'request-repr', 'copied-badly', 'copied-with-brackets',
    'upload', 'asset', 'without-key', 'panel-route',
])
def test_only_what_follows_the_connector_is_hidden(text, expected):
    """Fails if a form of the address keeps its key, or a line loses its connector or its code."""
    assert hide_private_addresses(text) == expected
