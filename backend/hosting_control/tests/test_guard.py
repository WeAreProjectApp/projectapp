"""Document rendering consumes local state; production is never contacted."""
import hashlib
import json

import pytest
from django.http import HttpResponse
from django.test import RequestFactory, override_settings

from hosting_guard.middleware import HostingControlMiddleware


@pytest.fixture
def local_state(tmp_path):
    value = {'schema': 1, 'target_key': 'fixture', 'environment': 'production', 'origins': ['https://fixture.example'], 'version': 1,
             'mode': 'suspended', 'message': {'title': '<script>prueba</script>', 'text': 'Aviso de prueba'}}
    def save(**changes):
        value.update(changes)
        raw = {key: item for key, item in value.items() if key != 'digest'}
        value['digest'] = hashlib.sha256(json.dumps(raw, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
        path = tmp_path / 'state.json'
        path.write_text(json.dumps(value))
        return path
    return save


def render(path, local_state, *, url='/deep/link', **settings):
    with override_settings(DEBUG=False, HOSTING_CONTROL_ENABLED=True, HOSTING_CONTROL_TARGET='fixture', HOSTING_CONTROL_STATE_FILE=path,
                           HOSTING_CONTROL_EXEMPT_PATHS=('/api/', '/panel/'), ALLOWED_HOSTS=['fixture.example'], **settings):
        adapter = HostingControlMiddleware(lambda request: HttpResponse('<html><head></head><body>Producto</body></html>'))
        request = RequestFactory().get(url, HTTP_HOST='fixture.example', HTTP_ACCEPT='text/html')
        return adapter(request)


def test_direct_link_returns_suspension(local_state):
    result = render(local_state(), local_state)
    assert result.status_code == 503
    assert b'Producto' not in result.content
    assert result['Cache-Control'] == 'no-store'


def test_message_is_escaped(local_state):
    result = render(local_state(), local_state)
    assert b'&lt;script&gt;prueba&lt;/script&gt;' in result.content
    assert b'<script>prueba</script>' not in result.content


@pytest.mark.parametrize('url', ['/panel/projects', '/es-co/panel/login', '/api/payments/'])
def test_recovery_routes_remain_reachable(local_state, url):
    result = render(local_state(), local_state, url=url)
    assert result.status_code == 200
    assert b'Producto' in result.content


def test_banner_keeps_document(local_state):
    result = render(local_state(mode='banner'), local_state)
    assert result.status_code == 200
    assert b'Producto' in result.content
    assert b'/__hosting/notice.js' in result.content


def test_normal_document_includes_live_updates(local_state):
    result = render(local_state(mode='normal', message={'title': '', 'text': ''}), local_state)
    assert result.status_code == 200
    assert b'/__hosting/notice.js' in result.content


def test_foreign_environment_is_ignored(local_state):
    result = render(local_state(environment='staging'), local_state)
    assert result.status_code == 200
    assert b'/__hosting/notice.js' not in result.content


def test_unknown_adapter_path_never_serves_product(local_state):
    result = render(local_state(), local_state, url='/__hosting/unknown')
    assert result.status_code == 404
    assert result.content == b''


@pytest.fixture
def suspended_site(client, settings, local_state, tmp_path, monkeypatch):
    """The whole site with its hosting suspended, asked as a browser does."""
    (tmp_path / '200.html').write_text('<html><head></head><body>Producto</body></html>')
    monkeypatch.setattr('projectapp.views.FRONTEND_DIR', str(tmp_path))
    settings.HOSTING_CONTROL_ENABLED = True
    settings.HOSTING_CONTROL_TARGET = 'fixture'
    settings.HOSTING_CONTROL_STATE_FILE = local_state()
    settings.ALLOWED_HOSTS = ['fixture.example']
    return lambda url: client.get(url, HTTP_HOST='fixture.example', HTTP_ACCEPT='text/html')


@pytest.mark.parametrize('url', ['/platform/projects', '/es-co/platform/projects'])
def test_suspension_does_not_depend_on_the_language(suspended_site, url):
    """Fails if a link without a language is redirected instead of showing the notice."""
    assert suspended_site(url).status_code == 503


def test_exempt_link_without_language_reaches_its_page(suspended_site):
    result = suspended_site('/panel/projects')
    assert (result.status_code, result['Location']) == (302, '/es-co/panel/projects')
    assert b'Producto' in b''.join(suspended_site(result['Location']))


def test_nuxt_document_consumes_banner(local_state, tmp_path, monkeypatch):
    from projectapp import views
    path = local_state(mode='banner')
    directory = tmp_path / 'frontend' / 'es-co'
    directory.mkdir(parents=True)
    (directory / 'index.html').write_text('<html><head></head><body>Nuxt prerenderizado</body></html>')
    monkeypatch.setattr(views, 'FRONTEND_DIR', str(tmp_path / 'frontend'))
    with override_settings(DEBUG=False, HOSTING_CONTROL_ENABLED=True, HOSTING_CONTROL_TARGET='fixture', HOSTING_CONTROL_STATE_FILE=path,
                           ALLOWED_HOSTS=['fixture.example']):
        adapter = HostingControlMiddleware(lambda request: views.serve_nuxt(request, path='es-co'))
        result = adapter(RequestFactory().get('/es-co', HTTP_HOST='fixture.example', HTTP_ACCEPT='text/html'))
    assert not result.streaming
    assert b'Nuxt prerenderizado' in result.content
    assert b'/__hosting/notice.js' in result.content
    assert result['X-Hosting-Version'] == '1'
