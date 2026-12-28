"""When the application loads its routes: with it, or with the first request of each worker."""
import importlib

import pytest
from django.urls import clear_url_caches, get_resolver


@pytest.fixture
def start(monkeypatch):
    """Load the entry point as the server does, with this value in WSGI_LOAD_ROUTES, and say whether the routes are loaded."""
    def _start(value):
        if value is None:
            monkeypatch.delenv('WSGI_LOAD_ROUTES', raising=False)
        else:
            monkeypatch.setenv('WSGI_LOAD_ROUTES', value)
        module = importlib.import_module('projectapp.wsgi')
        clear_url_caches()
        importlib.reload(module)
        return 'url_patterns' in vars(get_resolver())

    return _start


def test_the_routes_are_loaded_before_the_first_request_when_the_server_asks(start):
    # Fails if the first request of each worker has to load them, with people waiting.
    assert start('1') is True


@pytest.mark.parametrize('value', [None, '', '0'])
def test_the_routes_wait_for_the_first_request_when_the_server_does_not_ask(start, value):
    # Fails if a server that loads the application in each worker has to load the routes too: both at once do not answer in time.
    assert start(value) is False
