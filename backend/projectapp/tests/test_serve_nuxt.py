"""Tests for the serve_nuxt catch-all view.

Verifies that SPA routes like /panel are served correctly via the
200.html fallback, and that missing fallback files produce actionable
log warnings instead of silent 404s.
"""
import os
import shutil
import tempfile
from pathlib import Path

import pytest
from django.test import RequestFactory, override_settings

from projectapp.views import serve_nuxt


@pytest.fixture
def frontend_dir(tmp_path):
    """Create a temporary frontend directory with a 200.html fallback."""
    spa_html = tmp_path / '200.html'
    spa_html.write_text('<html><body>SPA Shell</body></html>')
    return str(tmp_path)


@pytest.fixture
def frontend_dir_with_prerendered(frontend_dir):
    """Frontend dir that also has a pre-rendered /en-us/index.html."""
    locale_dir = os.path.join(frontend_dir, 'en-us')
    os.makedirs(locale_dir, exist_ok=True)
    with open(os.path.join(locale_dir, 'index.html'), 'w') as f:
        f.write('<html><body>EN-US Home</body></html>')
    return frontend_dir


@pytest.fixture
def frontend_dir_no_fallback(tmp_path):
    """Frontend directory without any fallback HTML files."""
    return str(tmp_path)


@pytest.fixture
def rf():
    """Django RequestFactory."""
    return RequestFactory()


class TestServeNuxtPanelRoute:
    """Tests that the SPA routes of the panel resolve correctly."""

    def test_panel_route_serves_spa_fallback(self, rf, frontend_dir, settings):
        settings.BASE_DIR = os.path.dirname(frontend_dir)
        # Patch FRONTEND_DIR at module level
        import projectapp.views as views_mod
        original = views_mod.FRONTEND_DIR
        views_mod.FRONTEND_DIR = frontend_dir
        try:
            request = rf.get('/es-co/panel')
            response = serve_nuxt(request, path='es-co/panel')
            content = b''.join(response.streaming_content).decode()
            assert response.status_code == 200
            assert 'SPA Shell' in content
            assert response['Cache-Control'] == 'no-cache'
        finally:
            views_mod.FRONTEND_DIR = original

    def test_panel_subpath_serves_spa_fallback(self, rf, frontend_dir):
        import projectapp.views as views_mod
        original = views_mod.FRONTEND_DIR
        views_mod.FRONTEND_DIR = frontend_dir
        try:
            request = rf.get('/es-co/panel/proposals')
            response = serve_nuxt(request, path='es-co/panel/proposals')
            content = b''.join(response.streaming_content).decode()
            assert response.status_code == 200
            assert 'SPA Shell' in content
        finally:
            views_mod.FRONTEND_DIR = original

    def test_panel_nested_subpath_serves_spa_fallback(self, rf, frontend_dir):
        import projectapp.views as views_mod
        original = views_mod.FRONTEND_DIR
        views_mod.FRONTEND_DIR = frontend_dir
        try:
            request = rf.get('/es-co/panel/proposals/42/edit')
            response = serve_nuxt(request, path='es-co/panel/proposals/42/edit')
            content = b''.join(response.streaming_content).decode()
            assert response.status_code == 200
            assert 'SPA Shell' in content
        finally:
            views_mod.FRONTEND_DIR = original


class TestServeNuxtPrerenderedRoutes:
    """Tests that pre-rendered pages are served directly."""

    def test_prerendered_route_serves_index_html(self, rf, frontend_dir_with_prerendered):
        import projectapp.views as views_mod
        original = views_mod.FRONTEND_DIR
        views_mod.FRONTEND_DIR = frontend_dir_with_prerendered
        try:
            request = rf.get('/en-us/')
            response = serve_nuxt(request, path='en-us')
            content = b''.join(response.streaming_content).decode()
            assert response.status_code == 200
            assert 'EN-US Home' in content
        finally:
            views_mod.FRONTEND_DIR = original

    def test_exact_file_match_serves_asset(self, rf, frontend_dir):
        import projectapp.views as views_mod
        original = views_mod.FRONTEND_DIR
        views_mod.FRONTEND_DIR = frontend_dir
        asset_path = os.path.join(frontend_dir, 'logo.txt')
        with open(asset_path, 'w') as f:
            f.write('plain asset')
        try:
            request = rf.get('/logo.txt')
            response = serve_nuxt(request, path='logo.txt')
            content = b''.join(response.streaming_content).decode()
            assert response.status_code == 200
            assert content == 'plain asset'
        finally:
            views_mod.FRONTEND_DIR = original

    def test_root_index_is_last_resort_when_fallback_missing(self, rf, frontend_dir_no_fallback):
        import projectapp.views as views_mod
        original = views_mod.FRONTEND_DIR
        views_mod.FRONTEND_DIR = frontend_dir_no_fallback
        with open(os.path.join(frontend_dir_no_fallback, 'index.html'), 'w') as f:
            f.write('<html><body>Root Index</body></html>')
        try:
            request = rf.get('/marketing/path')
            response = serve_nuxt(request, path='marketing/path')
            content = b''.join(response.streaming_content).decode()
            assert response.status_code == 200
            assert 'Root Index' in content
            assert response['Cache-Control'] == 'no-cache'
        finally:
            views_mod.FRONTEND_DIR = original


class TestServeNuxtMissingFallback:
    """Tests behavior when 200.html is missing."""

    def test_panel_route_returns_404_when_fallback_missing(self, rf, frontend_dir_no_fallback):
        import projectapp.views as views_mod
        original = views_mod.FRONTEND_DIR
        views_mod.FRONTEND_DIR = frontend_dir_no_fallback
        try:
            request = rf.get('/es-co/panel')
            with pytest.raises(Exception) as exc_info:
                serve_nuxt(request, path='es-co/panel')
            assert '404' in str(type(exc_info.value).__name__) or 'Http404' in str(type(exc_info.value))
        finally:
            views_mod.FRONTEND_DIR = original

    @pytest.mark.parametrize('path', [
        'es-co/panel', 'en-us/panel/proposals', 'es-co/platform/login',
        'es-co/proposal/nora-diaz', 'proposal/nora-diaz',
    ])
    def test_spa_route_logs_warning_when_fallback_missing(self, rf, frontend_dir_no_fallback, caplog, path):
        import logging
        import projectapp.views as views_mod
        original = views_mod.FRONTEND_DIR
        views_mod.FRONTEND_DIR = frontend_dir_no_fallback
        try:
            request = rf.get(f'/{path}')
            with caplog.at_level(logging.WARNING, logger='projectapp.views'):
                with pytest.raises(Exception):
                    serve_nuxt(request, path=path)
            assert 'SPA fallback missing' in caplog.text
            assert '200.html' in caplog.text
        finally:
            views_mod.FRONTEND_DIR = original

    def test_link_without_language_still_raises_the_warning(
        self, client, frontend_dir_no_fallback, monkeypatch, caplog,
    ):
        """Fails if a build without 200.html goes unnoticed because the link is redirected first."""
        monkeypatch.setattr('projectapp.views.FRONTEND_DIR', frontend_dir_no_fallback)

        response = client.get('/panel', follow=True)

        assert response.status_code == 404
        assert 'SPA fallback missing for route /es-co/panel' in caplog.text

    @pytest.mark.parametrize('path', ['some-random-path', 'es-co/some-random-path', 'es-co'])
    def test_unknown_route_no_warning_when_fallback_missing(self, rf, frontend_dir_no_fallback, caplog, path):
        """Non-SPA routes should not produce the SPA-specific warning."""
        import logging
        import projectapp.views as views_mod
        original = views_mod.FRONTEND_DIR
        views_mod.FRONTEND_DIR = frontend_dir_no_fallback
        try:
            request = rf.get(f'/{path}')
            with caplog.at_level(logging.WARNING, logger='projectapp.views'):
                with pytest.raises(Exception):
                    serve_nuxt(request, path=path)
            assert 'SPA fallback missing' not in caplog.text
        finally:
            views_mod.FRONTEND_DIR = original


class TestServeNuxtLegacyBlogRedirect:
    """Unprefixed /blog URLs 301 to the es-co canonical (i18n strategy 'prefix')."""

    def test_blog_post_redirects_permanently_to_es_co(self, rf):
        request = rf.get('/blog/my-post-slug')
        response = serve_nuxt(request, path='blog/my-post-slug')
        assert response.status_code == 301
        assert response['Location'] == '/es-co/blog/my-post-slug'

    def test_blog_index_redirects_permanently_to_es_co(self, rf):
        request = rf.get('/blog')
        response = serve_nuxt(request, path='blog')
        assert response.status_code == 301
        assert response['Location'] == '/es-co/blog'

    def test_prefixed_blog_path_is_not_redirected(self, rf, frontend_dir):
        import projectapp.views as views_mod
        original = views_mod.FRONTEND_DIR
        views_mod.FRONTEND_DIR = frontend_dir
        try:
            request = rf.get('/es-co/blog/my-post-slug')
            response = serve_nuxt(request, path='es-co/blog/my-post-slug')
            assert response.status_code == 200  # SPA fallback, not a redirect
        finally:
            views_mod.FRONTEND_DIR = original

    def test_blog_prefix_of_longer_word_is_not_redirected(self, rf, frontend_dir):
        import projectapp.views as views_mod
        original = views_mod.FRONTEND_DIR
        views_mod.FRONTEND_DIR = frontend_dir
        try:
            request = rf.get('/blogging-tips')
            response = serve_nuxt(request, path='blogging-tips')
            assert response.status_code == 200  # falls through to SPA fallback
        finally:
            views_mod.FRONTEND_DIR = original


class TestServeNuxtRenamedFinancingRedirect:
    """/financing became /partnership-program (Programa de Alianza): old links 301."""

    @pytest.mark.parametrize(('path', 'location'), [
        ('es-co/financing', '/es-co/partnership-program'),
        ('en-us/financing/', '/en-us/partnership-program'),
        ('es-co/financing/_payload.json', '/es-co/partnership-program/_payload.json'),
        ('financing', '/es-co/partnership-program'),
    ])
    def test_legacy_financing_path_redirects_permanently(self, rf, path, location):
        response = serve_nuxt(rf.get(f'/{path}'), path=path)

        assert response.status_code == 301
        assert response['Location'] == location

    def test_redirect_keeps_the_query_string(self, rf):
        request = rf.get('/es-co/financing', {'utm_source': 'whatsapp'})

        response = serve_nuxt(request, path='es-co/financing')

        assert response['Location'] == '/es-co/partnership-program?utm_source=whatsapp'

    def test_stale_prerendered_financing_page_still_redirects(
        self, rf, frontend_dir, monkeypatch,
    ):
        """Fails if a leftover build file answers the old URL instead of the 301."""
        import projectapp.views as views_mod
        stale_dir = Path(frontend_dir, 'es-co', 'financing')
        stale_dir.mkdir(parents=True)
        (stale_dir / 'index.html').write_text('<html><body>Módulo de financiación</body></html>')
        monkeypatch.setattr(views_mod, 'FRONTEND_DIR', frontend_dir)

        response = serve_nuxt(rf.get('/es-co/financing'), path='es-co/financing')

        assert response.status_code == 301

    @pytest.mark.parametrize('path', [
        'es-co/panel/financing-guide',
        'es-co/financing-guide',
    ])
    def test_similar_paths_are_not_redirected(self, rf, frontend_dir, monkeypatch, path):
        import projectapp.views as views_mod
        monkeypatch.setattr(views_mod, 'FRONTEND_DIR', frontend_dir)

        response = serve_nuxt(rf.get(f'/{path}'), path=path)

        assert response.status_code == 200  # SPA fallback, not a redirect


class TestServeNuxtWaiterShortAliases:
    """Short Spanish URLs of the Waiter legal pages 301 to their es-co route."""

    @pytest.mark.parametrize(('path', 'location'), [
        ('privacidad', '/es-co/waiter/privacy'),
        ('terminos/', '/es-co/waiter/terms'),
        ('eliminacion-de-datos', '/es-co/waiter/data-deletion'),
        ('contacto', '/es-co/contact'),
        ('waiter', '/es-co/waiter'),
        ('waiter/privacy', '/es-co/waiter/privacy'),
    ])
    def test_short_alias_redirects_permanently(self, rf, path, location):
        response = serve_nuxt(rf.get(f'/{path}'), path=path)

        assert response.status_code == 301
        assert response['Location'] == location

    def test_alias_redirect_keeps_the_query_string(self, rf):
        request = rf.get('/privacidad', {'utm_source': 'meta'})

        response = serve_nuxt(request, path='privacidad')

        assert response['Location'] == '/es-co/waiter/privacy?utm_source=meta'

    @pytest.mark.parametrize('path', [
        'es-co/waiter/privacy',
        'en-us/waiter',
        'privacidad-extra',
        'waiters',
    ])
    def test_prefixed_or_similar_paths_are_not_redirected(
        self, rf, frontend_dir, monkeypatch, path,
    ):
        import projectapp.views as views_mod
        monkeypatch.setattr(views_mod, 'FRONTEND_DIR', frontend_dir)

        response = serve_nuxt(rf.get(f'/{path}'), path=path)

        assert response.status_code == 200  # SPA fallback, not a redirect


class TestServeNuxtPrivatePagesWithoutLanguage:
    """A link to the portal or to the panel without a language opens the same address in Spanish."""

    @pytest.fixture(autouse=True)
    def published_site(self, frontend_dir, monkeypatch):
        monkeypatch.setattr('projectapp.views.FRONTEND_DIR', frontend_dir)

    @pytest.mark.parametrize('address', [
        '/platform',
        '/panel/',
        '/panel/financing-guide',
        '/platform/projects/7/deliveries?case=LIB-01&phase=2',
        # The way back from a payment: our number and what the gateway adds.
        '/platform/projects/7/payments?payment=31&id=1234-1610641025-49201&env=prod',
        # The entry as a client: a code that works once.
        '/platform/admin-login?code=aZ_-09&redirect=%2Fplatform%2Fprojects%2F7',
        '/platform/library/Nora%20D%C3%ADaz?search=A%26B&search=ni%C3%B1o',
    ])
    def test_opens_the_same_address_in_spanish(self, client, address):
        response = client.get(address)

        assert response.status_code == 302
        assert response['Location'] == f'/es-co{address}'

    def test_link_checker_gets_the_same_address(self, client):
        response = client.head('/platform/projects')

        assert response.status_code == 302
        assert response['Location'] == '/es-co/platform/projects'

    def test_browser_does_not_keep_the_answer(self, client):
        """Fails if the day an account works in English its links still open in Spanish."""
        response = client.get('/platform')

        assert response['Cache-Control'] == 'no-store'

    @pytest.mark.parametrize('address', ['/platform/projects', '/panel/'])
    def test_chosen_language_does_not_decide(self, client, address):
        """Fails if the public language switch sends a private link to English."""
        client.cookies['chosen_locale'] = 'en-us'

        response = client.get(address)

        assert response['Location'] == f'/es-co{address}'

    def test_browser_language_does_not_decide(self, client):
        response = client.get('/platform/projects', headers={'accept-language': 'en-US,en;q=0.9'})

        assert response['Location'] == '/es-co/platform/projects'

    def test_page_is_one_hop_away(self, client):
        response = client.get('/platform/projects?status=active', follow=True)

        assert response.redirect_chain == [('/es-co/platform/projects?status=active', 302)]
        assert 'SPA Shell' in b''.join(response.streaming_content).decode()

    @pytest.mark.parametrize('address', [
        '/es-co/platform/projects', '/en-us/platform/projects', '/en-us/panel',
        '/platforms', '/panels/7', '/proposal/nora-diaz',
    ])
    def test_any_other_page_stays_where_it_is(self, client, address):
        response = client.get(address)

        assert response.status_code == 200

    def test_api_answers_from_its_own_address(self, client):
        response = client.get('/api/platform/help/videos/')

        assert response.status_code == 401

    def test_admin_asks_to_sign_in_at_its_own_address(self, client):
        response = client.get('/admin/platform/')

        assert response['Location'] == '/admin/login/?next=/admin/platform/'

    def test_file_is_delivered_from_its_own_address(self, client, frontend_dir):
        Path(frontend_dir, 'panel').mkdir()
        Path(frontend_dir, 'panel', 'guide.txt').write_text('Library guide')

        response = client.get('/panel/guide.txt')

        assert b''.join(response.streaming_content) == b'Library guide'

    @pytest.mark.parametrize(('path', 'destination'), [
        ('//', '/en-us/'),
        ('//other.example', None),
        ('/platform\\other.example', None),
        # What /platform/%2F%2Fother.example becomes when it reaches Django.
        ('/platform///other.example', '/es-co/platform///other.example'),
    ])
    def test_no_address_leads_to_another_site(self, client, path, destination):
        response = client.get('/', PATH_INFO=path)

        assert response.headers.get('Location') == destination

    def test_form_is_not_sent_elsewhere(self, client):
        response = client.post('/platform/projects', {'name': 'Library'})

        assert response.status_code == 200


class TestServeNuxtRootRedirect:
    """Tests root path redirect behavior."""

    def test_home_defaults_to_english(self, client):
        """Fails if a visit without any language or country loses the English default."""
        response = client.get('/')

        assert response.status_code == 302
        assert response['Location'] == '/en-us/'

    @pytest.mark.parametrize(('headers', 'home'), [
        ({'x-country': 'CO'}, '/es-co/'),
        ({'x-country': 'CO', 'accept-language': ''}, '/es-co/'),
        ({'x-country': 'CO', 'accept-language': '*'}, '/es-co/'),
        ({'x-country': 'US'}, '/en-us/'),
    ])
    def test_country_decides_without_a_specific_language(self, client, headers, home):
        """Fails if Django's default language overrides the country for an unspecified language."""
        response = client.get('/', headers=headers)

        assert response.status_code == 302
        assert response['Location'] == home

    @pytest.mark.parametrize('visitor', [{'x-country': 'CO'}, {'accept-language': 'es'}])
    def test_root_redirect_is_not_cached(self, rf, visitor):
        request = rf.get('/', headers=visitor)
        response = serve_nuxt(request, path='')
        assert response.status_code == 302
        assert response['Cache-Control'] == 'no-store'

    @pytest.mark.parametrize(('chosen', 'languages', 'country'), [
        ('en-us', 'es-CO', 'CO'),
        ('es-co', 'en-US', 'US'),
    ])
    def test_chosen_locale_overrides_other_signals(self, client, chosen, languages, country):
        """Fails if a returning visitor has to click the same language button again."""
        client.cookies['chosen_locale'] = chosen

        response = client.get('/', headers={'accept-language': languages, 'x-country': country})

        assert response.status_code == 302
        assert response['Location'] == f'/{chosen}/'

    def test_invalid_choice_falls_back_to_the_browser(self, client):
        """Fails if an unsupported cookie bypasses the browser's Spanish preference."""
        client.cookies['chosen_locale'] = 'fr-fr'

        response = client.get('/', headers={'accept-language': 'es', 'x-country': 'US'})

        assert response['Location'] == '/es-co/'

    @pytest.mark.parametrize(('visited', 'languages', 'home'), [
        ('en-us', 'es', '/es-co/'),
        ('es-co', 'en', '/en-us/'),
    ])
    def test_last_visit_does_not_choose_the_home(self, client, visited, languages, home):
        """Fails if a cookie left by an older page visit counts as a choice."""
        client.cookies['preferred_locale'] = visited

        response = client.get('/', headers={'accept-language': languages})

        assert response['Location'] == home

    @pytest.mark.parametrize('languages', [
        'es-CO,es;q=0.9,en;q=0.8', 'es-419', 'pt-BR,es;q=0.5', 'en;q=0.7,es',
    ])
    def test_browser_in_spanish_opens_the_spanish_home(self, client, languages):
        """Fails if whoever arrives without a country reads in English a site that speaks their language."""
        response = client.get('/', headers={'accept-language': languages})

        assert response['Location'] == '/es-co/'

    @pytest.mark.parametrize('languages', [
        'en-US,en;q=0.9,es;q=0.8', 'pt-BR,pt;q=0.9', 'español', 'es_CO', 'es;q=high',
        pytest.param('es' * 4000, id='endless'),
    ])
    def test_any_other_browser_opens_the_english_home(self, client, languages):
        """Fails if an unsupported or malformed language selects Spanish."""
        response = client.get('/', headers={'accept-language': languages})

        assert response['Location'] == '/en-us/'

    @pytest.mark.parametrize(('country', 'languages', 'home'), [
        ('CO', 'en-US,en;q=0.9', '/en-us/'),
        ('US', 'es-CO,es;q=0.9', '/es-co/'),
        ('CO', 'fr', '/en-us/'),
        ('US', 'fr, es;q=0.8, en;q=0.7', '/es-co/'),
    ])
    def test_browser_decides_before_the_country(self, client, country, languages, home):
        """Fails if geography overrides negotiation, even when the first language is unsupported."""
        response = client.get('/', headers={'x-country': country, 'accept-language': languages})

        assert response['Location'] == home

    @pytest.mark.parametrize('query', [
        'gclid=Cj0KCQiA_-aBcD',
        'utm_source=meta&utm_source=google',
        'q=ni%C3%B1o%20%26%20m%C3%A1s&empty=&flag',
    ])
    def test_home_keeps_the_parameters_of_the_link(self, client, query):
        """Fails if a campaign cannot be told from a visit that came by itself."""
        response = client.get(f'/?{query}')

        assert response['Location'] == f'/en-us/?{query}'

    @pytest.mark.parametrize(('sent', 'travels'), [
        ('a' * 1998, 'a' * 1998),
        ('{' * 666, '%7B' * 666),
    ], ids=['plain', 'encoded'])
    def test_home_keeps_a_query_of_two_thousand_characters(self, client, sent, travels):
        """A browser sends { as it is, and the redirect writes it with three characters."""
        response = client.get(f'/?q={sent}')

        assert response['Location'] == f'/en-us/?q={travels}'

    @pytest.mark.parametrize('sent', ['a' * 1999, '{' * 667], ids=['plain', 'encoded'])
    def test_home_opens_without_a_longer_query(self, client, sent):
        """Fails if a link too long for nginx gives an error where it used to open."""
        response = client.get(f'/?q={sent}')

        assert response['Location'] == '/en-us/'

    def test_browser_language_only_decides_the_home(self, client, frontend_dir, monkeypatch):
        monkeypatch.setattr('projectapp.views.FRONTEND_DIR', frontend_dir)

        response = client.get('/about-us', headers={'accept-language': 'es-CO,es;q=0.9'})

        assert response.status_code == 200


class TestServeNuxtPathSecurity:
    def test_path_traversal_raises_404(self, rf, frontend_dir):
        import projectapp.views as views_mod
        original = views_mod.FRONTEND_DIR
        views_mod.FRONTEND_DIR = frontend_dir
        try:
            request = rf.get('/../../etc/passwd')
            with pytest.raises(Exception) as exc_info:
                serve_nuxt(request, path='../../etc/passwd')
            assert 'Http404' in str(type(exc_info.value))
        finally:
            views_mod.FRONTEND_DIR = original
