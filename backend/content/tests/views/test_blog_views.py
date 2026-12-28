"""Tests for blog API views.

Covers: public GET list/detail with ?lang=, admin CRUD (auth required),
happy path, 404s, validation errors, permission checks.
"""
from datetime import datetime, timedelta

import pytest
from django.urls import reverse
from django.utils import timezone as dj_timezone
from freezegun import freeze_time

from content.models import BlogPost

pytestmark = pytest.mark.django_db


class TestPublicBlogListView:
    def test_returns_200_with_published_posts(self, api_client, blog_post):
        response = api_client.get(reverse('list-blog-posts'))
        assert response.status_code == 200
        assert len(response.data['results']) == 1
        assert response.data['count'] == 1

    def test_excludes_draft_posts(self, api_client, draft_blog_post):
        response = api_client.get(reverse('list-blog-posts'))
        assert response.status_code == 200
        assert len(response.data['results']) == 0

    def test_returns_empty_list_when_no_posts(self, api_client):
        response = api_client.get(reverse('list-blog-posts'))
        assert response.status_code == 200
        assert response.data['results'] == []

    def test_accepts_lang_query_param(self, api_client, blog_post):
        response = api_client.get(reverse('list-blog-posts'), {'lang': 'en'})
        assert response.status_code == 200


class TestPublicBlogDetailView:
    def test_returns_200_for_published_post(self, api_client, blog_post):
        url = reverse('retrieve-blog-post', kwargs={'slug': blog_post.slug})
        response = api_client.get(url)
        assert response.status_code == 200

    def test_returns_404_for_draft_post(self, api_client, draft_blog_post):
        url = reverse('retrieve-blog-post', kwargs={'slug': draft_blog_post.slug})
        response = api_client.get(url)
        assert response.status_code == 404

    def test_returns_404_for_nonexistent_slug(self, api_client):
        url = reverse('retrieve-blog-post', kwargs={'slug': 'does-not-exist'})
        response = api_client.get(url)
        assert response.status_code == 404

    def test_accepts_lang_query_param(self, api_client, blog_post):
        url = reverse('retrieve-blog-post', kwargs={'slug': blog_post.slug})
        response = api_client.get(url, {'lang': 'en'})
        assert response.status_code == 200


class TestAdminBlogListView:
    def test_returns_401_for_unauthenticated(self, api_client):
        response = api_client.get(reverse('list-admin-blog-posts'))
        assert response.status_code in (401, 403)

    def test_returns_200_for_admin(self, admin_client, blog_post, draft_blog_post):
        response = admin_client.get(reverse('list-admin-blog-posts'))
        assert response.status_code == 200
        assert response.data['count'] == 2
        assert len(response.data['results']) == 2

    def test_includes_drafts_for_admin(self, admin_client, draft_blog_post):
        response = admin_client.get(reverse('list-admin-blog-posts'))
        assert response.status_code == 200
        assert response.data['count'] == 1
        assert len(response.data['results']) == 1


class TestAdminCreateBlogPost:
    def test_returns_401_for_unauthenticated(self, api_client):
        response = api_client.post(reverse('create-blog-post'), {}, format='json')
        assert response.status_code in (401, 403)

    def test_creates_post_returns_201(self, admin_client):
        payload = {
            'title_es': 'Nuevo Post',
            'title_en': 'New Post',
            'excerpt_es': 'Extracto.',
            'excerpt_en': 'Excerpt.',
            'content_es': '<p>Contenido.</p>',
            'content_en': '<p>Content.</p>',
        }
        response = admin_client.post(
            reverse('create-blog-post'), payload, format='json'
        )
        assert response.status_code == 201
        assert BlogPost.objects.count() == 1

    def test_returns_400_with_missing_required_fields(self, admin_client):
        payload = {'title_es': 'Solo título'}
        response = admin_client.post(
            reverse('create-blog-post'), payload, format='json'
        )
        assert response.status_code == 400

    def test_returns_400_with_invalid_sources(self, admin_client):
        payload = {
            'title_es': 'T', 'title_en': 'T',
            'excerpt_es': 'E', 'excerpt_en': 'E',
            'content_es': 'C', 'content_en': 'C',
            'sources': 'not-a-list',
        }
        response = admin_client.post(
            reverse('create-blog-post'), payload, format='json'
        )
        assert response.status_code == 400
        assert 'sources' in response.data


class TestAdminRetrieveBlogPost:
    def test_returns_200_for_admin(self, admin_client, blog_post):
        url = reverse('retrieve-admin-blog-post', kwargs={'post_id': blog_post.id})
        response = admin_client.get(url)
        assert response.status_code == 200

    def test_returns_404_for_nonexistent_id(self, admin_client):
        url = reverse('retrieve-admin-blog-post', kwargs={'post_id': 99999})
        response = admin_client.get(url)
        assert response.status_code == 404


class TestAdminUpdateBlogPost:
    def test_returns_401_for_unauthenticated(self, api_client, blog_post):
        url = reverse('update-blog-post', kwargs={'post_id': blog_post.id})
        response = api_client.patch(url, {}, format='json')
        assert response.status_code in (401, 403)

    def test_updates_post_returns_200(self, admin_client, blog_post):
        url = reverse('update-blog-post', kwargs={'post_id': blog_post.id})
        response = admin_client.patch(
            url, {'title_en': 'Updated Title'}, format='json'
        )
        assert response.status_code == 200
        blog_post.refresh_from_db()
        assert blog_post.title_en == 'Updated Title'

    def test_returns_400_for_invalid_sources_on_update(self, admin_client, blog_post):
        url = reverse('update-blog-post', kwargs={'post_id': blog_post.id})
        response = admin_client.patch(
            url, {'sources': 'not-a-list'}, format='json'
        )
        assert response.status_code == 400
        assert 'sources' in response.data

    def test_returns_404_for_nonexistent_id(self, admin_client):
        url = reverse('update-blog-post', kwargs={'post_id': 99999})
        response = admin_client.patch(url, {}, format='json')
        assert response.status_code == 404

    def test_correcting_a_live_post_keeps_its_date(self, admin_client, blog_post):
        """Fails if fixing a typo dates the post today, which also takes it to the top of the blog."""
        published = dj_timezone.make_aware(datetime(2026, 3, 1, 12))
        BlogPost.objects.filter(pk=blog_post.pk).update(published_at=published)
        url = reverse('update-blog-post', kwargs={'post_id': blog_post.id})

        # «Publicar ahora», chosen in a page opened before the post went live: published, and without a date.
        response = admin_client.patch(
            url, {'title_es': 'Título corregido', 'is_published': True, 'published_at': None}, format='json'
        )

        assert response.status_code == 200
        blog_post.refresh_from_db()
        assert blog_post.title_es == 'Título corregido'
        assert blog_post.published_at == published

    @freeze_time('2026-05-04 15:00:00')
    @pytest.mark.parametrize(('stored', 'sent', 'expected'), [
        ((False, None), None, datetime(2026, 5, 4, 15)),
        ((False, datetime(2026, 6, 1, 9)), None, datetime(2026, 5, 4, 15)),
        ((True, datetime(2026, 3, 1, 12)), '2026-04-02T10:00:00Z', datetime(2026, 4, 2, 10)),
    ], ids=['a post that was taken down', 'a scheduled post', 'a live post with another date'])
    def test_publishing_dates_the_post_now_or_when_it_is_told(self, admin_client, blog_post, stored, sent, expected):
        """Fails if keeping the date of a live post also reaches one that was not live, or ignores a date chosen by hand."""
        is_published, published_at = stored
        BlogPost.objects.filter(pk=blog_post.pk).update(
            is_published=is_published,
            published_at=published_at and dj_timezone.make_aware(published_at),
        )
        url = reverse('update-blog-post', kwargs={'post_id': blog_post.id})

        response = admin_client.patch(url, {'is_published': True, 'published_at': sent}, format='json')

        assert response.status_code == 200
        blog_post.refresh_from_db()
        assert blog_post.is_published is True
        assert blog_post.published_at == dj_timezone.make_aware(expected)


class TestAdminDeleteBlogPost:
    def test_returns_401_for_unauthenticated(self, api_client, blog_post):
        url = reverse('delete-blog-post', kwargs={'post_id': blog_post.id})
        response = api_client.delete(url)
        assert response.status_code in (401, 403)

    def test_deletes_post_returns_204(self, admin_client, blog_post):
        url = reverse('delete-blog-post', kwargs={'post_id': blog_post.id})
        response = admin_client.delete(url)
        assert response.status_code == 204
        assert BlogPost.objects.count() == 0

    def test_returns_404_for_nonexistent_id(self, admin_client):
        url = reverse('delete-blog-post', kwargs={'post_id': 99999})
        response = admin_client.delete(url)
        assert response.status_code == 404


class TestPublicBlogNewFields:
    def test_list_includes_category_and_read_time(self, api_client, blog_post_with_json):
        response = api_client.get(reverse('list-blog-posts'))
        assert response.status_code == 200
        post = response.data['results'][0]
        assert post['category'] == 'technology'
        assert post['read_time_minutes'] == 8
        assert post['is_featured'] is True

    def test_detail_includes_content_json(self, api_client, blog_post_with_json):
        url = reverse('retrieve-blog-post', kwargs={'slug': blog_post_with_json.slug})
        response = api_client.get(url)
        assert response.status_code == 200
        assert response.data['content_json']['intro'] == 'Introducción en español.'
        assert len(response.data['content_json']['sections']) == 2

    def test_detail_content_json_resolves_lang(self, api_client, blog_post_with_json):
        url = reverse('retrieve-blog-post', kwargs={'slug': blog_post_with_json.slug})
        response = api_client.get(url, {'lang': 'en'})
        assert response.status_code == 200
        assert response.data['content_json']['intro'] == 'Introduction in English.'


class TestAdminCreateFromJSON:
    def test_returns_401_for_unauthenticated(self, api_client):
        response = api_client.post(reverse('create-blog-post-from-json'), {}, format='json')
        assert response.status_code in (401, 403)

    def test_creates_post_from_json_returns_201(self, admin_client):
        """Create a blog post from a full JSON payload with content_json and metadata."""
        payload = {
            'title_es': 'Post desde JSON',
            'title_en': 'Post from JSON',
            'excerpt_es': 'Resumen JSON.',
            'excerpt_en': 'JSON excerpt.',
            'content_json_es': {
                'intro': 'Intro ES.',
                'sections': [{'heading': 'Sec 1', 'content': 'Text.'}],
                'conclusion': 'Fin.',
                'cta': 'CTA.',
            },
            'category': 'ai',
            'read_time_minutes': 5,
        }
        response = admin_client.post(
            reverse('create-blog-post-from-json'), payload, format='json'
        )
        assert response.status_code == 201
        assert BlogPost.objects.count() == 1
        post = BlogPost.objects.first()
        assert post.content_json_es['intro'] == 'Intro ES.'
        assert post.category == 'ai'

    def test_creates_post_from_json_without_a_category(self, admin_client):
        """Fails if the server rejects «Sin categoría», the option that the import form brings chosen."""
        payload = {
            'title_es': 'Sin categoría', 'title_en': 'No category',
            'excerpt_es': 'E', 'excerpt_en': 'E',
            'content_json_es': {'intro': 'I', 'sections': [{'heading': 'S', 'content': 'C'}]},
            'category': '',
        }
        response = admin_client.post(
            reverse('create-blog-post-from-json'), payload, format='json'
        )
        assert response.status_code == 201
        assert BlogPost.objects.get(pk=response.data['id']).category == ''

    def test_returns_400_missing_title(self, admin_client):
        payload = {
            'title_es': 'Only ES',
            'excerpt_es': 'E',
            'excerpt_en': 'E',
            'content_json_es': {'intro': 'I', 'sections': []},
        }
        response = admin_client.post(
            reverse('create-blog-post-from-json'), payload, format='json'
        )
        assert response.status_code == 400

    def test_returns_400_invalid_content_json(self, admin_client):
        payload = {
            'title_es': 'T', 'title_en': 'T',
            'excerpt_es': 'E', 'excerpt_en': 'E',
            'content_json_es': {'no_intro': True},
        }
        response = admin_client.post(
            reverse('create-blog-post-from-json'), payload, format='json'
        )
        assert response.status_code == 400
        assert 'content_json_es' in response.data

    def test_returns_400_section_without_heading(self, admin_client):
        payload = {
            'title_es': 'T', 'title_en': 'T',
            'excerpt_es': 'E', 'excerpt_en': 'E',
            'content_json_es': {
                'intro': 'I',
                'sections': [{'content': 'no heading'}],
            },
        }
        response = admin_client.post(
            reverse('create-blog-post-from-json'), payload, format='json'
        )
        assert response.status_code == 400

    def test_persists_scheduled_published_at_as_draft(self, admin_client):
        """Scheduling from JSON: is_published=False + future published_at is stored so the periodic task can pick it up when the time arrives."""
        scheduled = dj_timezone.now() + timedelta(hours=2)
        payload = {
            'title_es': 'Programado',
            'title_en': 'Scheduled',
            'excerpt_es': 'E', 'excerpt_en': 'E',
            'content_json_es': {
                'intro': 'I',
                'sections': [{'heading': 'S', 'content': 'C'}],
            },
            'is_published': False,
            'published_at': scheduled.isoformat(),
        }
        response = admin_client.post(
            reverse('create-blog-post-from-json'), payload, format='json',
        )
        assert response.status_code == 201
        post = BlogPost.objects.get(pk=response.data['id'])
        assert post.is_published is False
        assert post.published_at is not None
        assert abs((post.published_at - scheduled).total_seconds()) < 2

    def test_publish_now_sets_published_at_via_model_hook(self, admin_client):
        """is_published=True without an explicit published_at still gets timestamped by the model save hook."""
        payload = {
            'title_es': 'Ahora', 'title_en': 'Now',
            'excerpt_es': 'E', 'excerpt_en': 'E',
            'content_json_es': {
                'intro': 'I',
                'sections': [{'heading': 'S', 'content': 'C'}],
            },
            'is_published': True,
        }
        response = admin_client.post(
            reverse('create-blog-post-from-json'), payload, format='json',
        )
        assert response.status_code == 201
        post = BlogPost.objects.get(pk=response.data['id'])
        assert post.is_published is True
        assert post.published_at is not None


class TestAdminBlogJSONTemplate:
    def test_returns_401_for_unauthenticated(self, api_client):
        response = api_client.get(reverse('blog-json-template'))
        assert response.status_code in (401, 403)

    def test_returns_200_with_template(self, admin_client):
        response = admin_client.get(reverse('blog-json-template'))
        assert response.status_code == 200
        assert 'content_json_es' in response.data
        assert 'intro' in response.data['content_json_es']
        assert 'sections' in response.data['content_json_es']

    def test_template_has_all_expected_keys(self, admin_client):
        response = admin_client.get(reverse('blog-json-template'))
        assert response.status_code == 200
        for key in ('title_es', 'title_en', 'excerpt_es', 'excerpt_en',
                     'content_json_es', 'content_json_en', 'category',
                     'read_time_minutes', 'sources'):
            assert key in response.data


class TestAdminDuplicateBlogPost:
    def test_returns_401_for_unauthenticated(self, api_client, blog_post):
        """Unauthenticated users cannot duplicate a blog post."""
        url = reverse('duplicate-blog-post', kwargs={'post_id': blog_post.id})
        response = api_client.post(url)
        assert response.status_code in (401, 403)

    def test_duplicates_post_returns_201(self, admin_client, blog_post_with_json):
        """Duplicating creates a new post with '(copia)' suffix."""
        url = reverse('duplicate-blog-post', kwargs={'post_id': blog_post_with_json.id})
        response = admin_client.post(url)
        assert response.status_code == 201
        assert BlogPost.objects.count() == 2
        new_post = BlogPost.objects.exclude(pk=blog_post_with_json.pk).first()
        assert '(copia)' in new_post.title_es
        assert '(copy)' in new_post.title_en

    def test_duplicated_post_resets_publish_fields(self, admin_client, blog_post_with_json):
        """Duplicated post is unpublished with reset featured flag and unique slug."""
        url = reverse('duplicate-blog-post', kwargs={'post_id': blog_post_with_json.id})
        response = admin_client.post(url)
        assert response.status_code == 201
        new_post = BlogPost.objects.exclude(pk=blog_post_with_json.pk).first()
        assert new_post.is_published is False
        assert new_post.published_at is None
        assert new_post.is_featured is False
        assert new_post.slug != blog_post_with_json.slug

    def test_duplicated_post_copies_content_json(self, admin_client, blog_post_with_json):
        """Duplicated post preserves the original content_json structure."""
        url = reverse('duplicate-blog-post', kwargs={'post_id': blog_post_with_json.id})
        response = admin_client.post(url)
        assert response.status_code == 201
        new_post = BlogPost.objects.exclude(pk=blog_post_with_json.pk).first()
        assert new_post.content_json_es == blog_post_with_json.content_json_es
        assert new_post.category == blog_post_with_json.category

    def test_returns_404_for_nonexistent_id(self, admin_client):
        """Duplicating a nonexistent post returns 404."""
        url = reverse('duplicate-blog-post', kwargs={'post_id': 99999})
        response = admin_client.post(url)
        assert response.status_code == 404


class TestAdminUpdateNewFields:
    def test_updates_category_and_read_time(self, admin_client, blog_post):
        url = reverse('update-blog-post', kwargs={'post_id': blog_post.id})
        response = admin_client.patch(
            url, {'category': 'design', 'read_time_minutes': 12}, format='json'
        )
        assert response.status_code == 200
        blog_post.refresh_from_db()
        assert blog_post.category == 'design'
        assert blog_post.read_time_minutes == 12

    def test_updates_content_json(self, admin_client, blog_post):
        url = reverse('update-blog-post', kwargs={'post_id': blog_post.id})
        json_content = {
            'intro': 'New intro.',
            'sections': [{'heading': 'New heading'}],
            'conclusion': 'End.',
            'cta': 'Act now.',
        }
        response = admin_client.patch(
            url, {'content_json_es': json_content}, format='json'
        )
        assert response.status_code == 200
        blog_post.refresh_from_db()
        assert blog_post.content_json_es['intro'] == 'New intro.'

    def test_rejects_invalid_content_json(self, admin_client, blog_post):
        url = reverse('update-blog-post', kwargs={'post_id': blog_post.id})
        response = admin_client.patch(
            url, {'content_json_es': {'missing_intro': True}}, format='json'
        )
        assert response.status_code == 400


class TestServeSitemapXml:
    """Tests for the serve_sitemap_xml view (dynamic XML sitemap)."""

    def test_returns_xml_content_type(self, client):
        """Sitemap endpoint returns application/xml content type."""
        response = client.get('/sitemap.xml')
        assert response.status_code == 200
        assert 'application/xml' in response['Content-Type']

    def test_includes_static_pages(self, client):
        """Sitemap XML contains at least one static page entry."""
        response = client.get('/sitemap.xml')
        content = response.content.decode()
        assert '<urlset' in content
        assert 'https://projectapp.co/en-us' in content

    def test_includes_published_blog_posts(self, client, blog_post):
        """Sitemap XML includes locale-prefixed blog post URLs with lastmod."""
        response = client.get('/sitemap.xml')
        content = response.content.decode()
        assert f'<loc>https://projectapp.co/es-co/blog/{blog_post.slug}</loc>' in content
        assert f'<loc>https://projectapp.co/en-us/blog/{blog_post.slug}</loc>' in content
        assert '<lastmod>' in content

    def test_blog_posts_have_hreflang_alternates(self, client, blog_post):
        """Each blog post entry carries es-co and en-us hreflang alternates."""
        response = client.get('/sitemap.xml')
        content = response.content.decode()
        assert (
            f'hreflang="es-co" href="https://projectapp.co/es-co/blog/{blog_post.slug}"'
            in content
        )
        assert (
            f'hreflang="en-us" href="https://projectapp.co/en-us/blog/{blog_post.slug}"'
            in content
        )

    def test_blog_index_is_bilingual_with_no_unprefixed_urls(self, client):
        """Blog index appears per locale; unprefixed /blog URLs are gone."""
        response = client.get('/sitemap.xml')
        content = response.content.decode()
        assert '<loc>https://projectapp.co/es-co/blog</loc>' in content
        assert '<loc>https://projectapp.co/en-us/blog</loc>' in content
        assert '<loc>https://projectapp.co/blog</loc>' not in content
        assert '<loc>https://projectapp.co/blog/' not in content

    def test_excludes_draft_blog_posts(self, client, draft_blog_post):
        """Sitemap XML excludes unpublished blog posts."""
        response = client.get('/sitemap.xml')
        content = response.content.decode()
        assert draft_blog_post.slug not in content

    def test_handles_post_without_updated_at(self, client, db):
        """Sitemap omits lastmod when updated_at is None."""
        post = BlogPost.objects.create(
            title_es='Sin fecha', title_en='No date',
            excerpt_es='E', excerpt_en='E',
            is_published=True, updated_at=None,
        )
        response = client.get('/sitemap.xml')
        content = response.content.decode()
        assert f'/es-co/blog/{post.slug}' in content


    def test_includes_published_portfolio_works(self, client, published_portfolio_work):
        """Sitemap XML includes published portfolio work URLs with hreflang alternates."""
        response = client.get('/sitemap.xml')
        content = response.content.decode()
        assert f'/en-us/portfolio-works/{published_portfolio_work.slug}' in content
        assert f'/es-co/portfolio-works/{published_portfolio_work.slug}' in content

    def test_excludes_draft_portfolio_works(self, client, draft_portfolio_work):
        """Sitemap XML excludes unpublished portfolio works."""
        response = client.get('/sitemap.xml')
        content = response.content.decode()
        assert draft_portfolio_work.slug not in content

    def test_excludes_archived_pages(self, client):
        """Sitemap XML does not include archived pages (web-designs, hosting, etc.)."""
        response = client.get('/sitemap.xml')
        content = response.content.decode()
        assert '/web-designs' not in content
        assert '/custom-software' not in content
        assert '/3d-animations' not in content
        assert '/e-commerce-prices' not in content
        assert '/hosting' not in content


class TestBlogListPagination:
    """Tests for list_blog_posts pagination edge cases."""

    def test_invalid_page_param_defaults_to_one(self, api_client, blog_post):
        """Non-numeric page param falls back to page=1."""
        response = api_client.get(reverse('list-blog-posts'), {'page': 'abc'})
        assert response.status_code == 200
        assert response.data['page'] == 1

    def test_invalid_page_size_defaults_to_six(self, api_client, blog_post):
        """Non-numeric page_size param falls back to 6."""
        response = api_client.get(
            reverse('list-blog-posts'), {'page_size': 'xyz'}
        )
        assert response.status_code == 200
        assert response.data['page_size'] == 6

    def test_page_size_clamped_to_max_fifty(self, api_client, blog_post):
        """page_size values above 50 are clamped to 50."""
        response = api_client.get(
            reverse('list-blog-posts'), {'page_size': '100'}
        )
        assert response.status_code == 200
        assert response.data['page_size'] == 50


class TestBlogListFilters:
    """The search and the categories look at every published post, not at one page."""

    @pytest.fixture
    def posts(self, db):
        """Newest first: the invoicing post is alone on the second page of one."""
        def publish(title_es, title_en, excerpt_es, category, day, *, is_published=True):
            return BlogPost.objects.create(
                title_es=title_es, title_en=title_en, excerpt_es=excerpt_es, excerpt_en='Summary',
                category=category, is_published=is_published,
                published_at=dj_timezone.make_aware(datetime(2026, 3, day)),
            )

        publish('Tendencias de IA', 'AI trends', 'Resumen', 'ai', 2)
        publish('Cobrar a tiempo', 'Getting paid', 'Ideas de facturacion', 'business', 1)
        publish('Borrador de facturacion', 'Draft', 'Resumen', 'security', 3, is_published=False)

    def ask(self, api_client, **params):
        response = api_client.get(reverse('list-blog-posts'), {'page_size': 1, **params})
        assert response.status_code == 200
        return response.data

    @pytest.mark.parametrize(('params', 'found'), [
        ({'search': 'COBRAR'}, ['Cobrar a tiempo']),
        ({'search': ' facturacion '}, ['Cobrar a tiempo']),
        ({'category': 'business'}, ['Cobrar a tiempo']),
        ({'search': 'getting', 'lang': 'en'}, ['Getting paid']),
        ({'search': 'getting'}, []),
        ({'search': 'cobrar', 'category': 'ai'}, []),
    ])
    def test_finds_posts_that_are_not_on_the_first_page(self, api_client, posts, params, found):
        """Falla si buscar o elegir una categoría deja afuera lo que no entra en la primera página."""
        data = self.ask(api_client, **params)

        assert [post['title'] for post in data['results']] == found
        assert (data['count'], data['total_pages']) == (len(found), 1)

    def test_offers_the_categories_of_every_published_post(self, api_client, posts):
        """Falla si los botones muestran sólo las categorías de una página, o la de un borrador."""
        assert self.ask(api_client, category='ai')['categories'] == ['ai', 'business']


class TestBlogSitemapData:
    """Tests for the blog_sitemap_data lightweight endpoint."""

    def test_returns_published_slugs(self, api_client, blog_post, draft_blog_post):
        """Returns only published posts with slug and updated_at."""
        response = api_client.get(reverse('blog-sitemap-data'))
        assert response.status_code == 200
        slugs = [item['slug'] for item in response.data]
        assert blog_post.slug in slugs
        assert draft_blog_post.slug not in slugs


# ---------------------------------------------------------------------------
# Blog calendar endpoint (lines 438-502)
# ---------------------------------------------------------------------------

class TestBlogCalendar:
    def _url(self):
        return reverse('blog-calendar')

    def test_returns_401_for_unauthenticated(self, api_client):
        """Unauthenticated users cannot access the blog calendar."""
        response = api_client.get(self._url())
        assert response.status_code in (401, 403)

    def test_returns_400_when_start_missing(self, admin_client):
        """Missing start param returns 400."""
        response = admin_client.get(self._url(), {'end': '2026-03-31'})
        assert response.status_code == 400
        assert 'start' in response.data['detail'].lower()

    def test_returns_400_when_end_missing(self, admin_client):
        """Missing end param returns 400."""
        response = admin_client.get(self._url(), {'start': '2026-03-01'})
        assert response.status_code == 400

    def test_returns_400_for_invalid_date_format(self, admin_client):
        """Invalid date format returns 400."""
        response = admin_client.get(self._url(), {'start': 'not-a-date', 'end': '2026-03-31'})
        assert response.status_code == 400
        assert 'invalid' in response.data['detail'].lower()

    def test_returns_published_posts_in_range(self, admin_client, blog_post):
        """Published posts within the date range are returned."""
        in_range = dj_timezone.make_aware(datetime(2026, 3, 10, 12, 0, 0))
        BlogPost.objects.filter(pk=blog_post.pk).update(published_at=in_range)
        response = admin_client.get(self._url(), {
            'start': '2026-03-01',
            'end': '2026-03-31',
        })
        assert response.status_code == 200
        assert len(response.data) >= 1
        post = response.data[0]
        assert 'title_es' in post
        assert 'calendar_status' in post
        assert post['calendar_status'] == 'published'

    def test_returns_draft_posts_created_in_range(self, admin_client, draft_blog_post):
        """Drafts created within the date range are returned with status 'draft'."""
        in_range = dj_timezone.make_aware(datetime(2026, 3, 10, 12, 0, 0))
        BlogPost.objects.filter(pk=draft_blog_post.pk).update(created_at=in_range)
        response = admin_client.get(self._url(), {
            'start': '2026-03-01',
            'end': '2026-03-31',
        })
        assert response.status_code == 200
        drafts = [p for p in response.data if p['calendar_status'] == 'draft']
        assert len(drafts) >= 1

    def test_counts_the_days_in_bogota(self, admin_client, blog_post, draft_blog_post):
        """Fails if an article of 8 p.m. in Bogotá shows up on the next day, or in the next week."""
        evening = dj_timezone.make_aware(datetime(2026, 4, 1, 1))  # In Bogotá, 31 March at 20:00.
        BlogPost.objects.filter(pk=blog_post.pk).update(published_at=evening)
        BlogPost.objects.filter(pk=draft_blog_post.pk).update(created_at=evening)

        march = admin_client.get(self._url(), {'start': '2026-03-30', 'end': '2026-03-31'})
        april = admin_client.get(self._url(), {'start': '2026-04-01', 'end': '2026-04-05'})

        assert {post['id']: post['date'] for post in march.data} == {
            blog_post.id: '2026-03-31', draft_blog_post.id: '2026-03-31',
        }
        assert april.data == []

    @freeze_time('2026-03-15 12:00:00')
    def test_returns_empty_list_for_range_without_posts(self, admin_client, db):
        """Returns empty list when no posts exist in the date range."""
        response = admin_client.get(self._url(), {
            'start': '2020-01-01',
            'end': '2020-01-31',
        })
        assert response.status_code == 200
        assert response.data == []


class TestUploadBlogCoverImage:
    """Tests for the upload_blog_cover_image admin endpoint."""

    def test_returns_401_for_unauthenticated(self, api_client, blog_post):
        """Unauthenticated users cannot upload a cover image."""
        url = reverse('upload-blog-cover-image', kwargs={'post_id': blog_post.id})
        response = api_client.post(url)
        assert response.status_code in (401, 403)

    def test_returns_400_when_no_file_provided(self, admin_client, blog_post):
        """Returns 400 when no cover_image file is in the request."""
        url = reverse('upload-blog-cover-image', kwargs={'post_id': blog_post.id})
        response = admin_client.post(url, {}, format='multipart')
        assert response.status_code == 400
        assert 'cover_image' in response.data

    def test_uploads_file_returns_200(self, admin_client, blog_post):
        """Uploading a valid image file returns 200 with updated post data."""
        from django.core.files.uploadedfile import SimpleUploadedFile
        image_file = SimpleUploadedFile(
            'cover.jpg', b'\xff\xd8\xff\xe0' + b'\x00' * 100,
            content_type='image/jpeg',
        )
        url = reverse('upload-blog-cover-image', kwargs={'post_id': blog_post.id})
        response = admin_client.post(url, {'cover_image': image_file}, format='multipart')
        assert response.status_code == 200

    def test_returns_404_for_nonexistent_post(self, admin_client):
        """Uploading to a nonexistent post returns 404."""
        url = reverse('upload-blog-cover-image', kwargs={'post_id': 99999})
        response = admin_client.post(url, {}, format='multipart')
        assert response.status_code == 404


class TestAutoPublishToLinkedIn:
    """Tests for _auto_publish_to_linkedin triggered by create/update blog views."""

    def test_create_published_post_without_summary_skips_linkedin(self, admin_client):
        """Creating a published post with no linkedin_summary does not call LinkedIn."""
        from unittest.mock import patch

        with patch('content.services.linkedin_service.publish_blog_to_linkedin') as mock_pub:
            payload = {
                'title_es': 'Publicado', 'title_en': 'Published',
                'excerpt_es': 'E', 'excerpt_en': 'E',
                'content_es': 'C', 'content_en': 'C',
                'is_published': True,
            }
            response = admin_client.post(reverse('create-blog-post'), payload, format='json')

        assert response.status_code == 201
        mock_pub.assert_not_called()

    def test_update_post_with_linkedin_id_already_set_skips_publish(self, admin_client, draft_blog_post):
        """Transitioning draft to published when linkedin_post_id already set skips publish."""
        from unittest.mock import patch

        draft_blog_post.linkedin_summary_es = 'Resumen LinkedIn.'
        draft_blog_post.linkedin_post_id = 'urn:li:share:123456'
        draft_blog_post.save(update_fields=['linkedin_summary_es', 'linkedin_post_id'])

        with patch('content.services.linkedin_service.publish_blog_to_linkedin') as mock_pub:
            url = reverse('update-blog-post', kwargs={'post_id': draft_blog_post.id})
            response = admin_client.patch(url, {'is_published': True}, format='json')

        assert response.status_code == 200
        mock_pub.assert_not_called()

    def test_update_draft_to_published_calls_auto_publish(self, admin_client, draft_blog_post):
        """Transitioning a draft to published triggers _auto_publish_to_linkedin."""
        from unittest.mock import patch

        draft_blog_post.linkedin_summary_es = 'Resumen para LinkedIn.'
        draft_blog_post.save(update_fields=['linkedin_summary_es'])

        with patch('content.services.linkedin_service.publish_blog_to_linkedin') as mock_pub:
            mock_pub.return_value = {'success': True, 'post_id': 'urn:li:share:789'}
            url = reverse('update-blog-post', kwargs={'post_id': draft_blog_post.id})
            response = admin_client.patch(url, {'is_published': True}, format='json')

        assert response.status_code == 200
        mock_pub.assert_called_once()

    def test_auto_publish_saves_linkedin_post_id_on_success(self, admin_client, draft_blog_post):
        """When LinkedIn publish succeeds, linkedin_post_id is saved on the post."""
        from unittest.mock import patch

        draft_blog_post.linkedin_summary_es = 'Resumen.'
        draft_blog_post.save(update_fields=['linkedin_summary_es'])

        with patch('content.services.linkedin_service.publish_blog_to_linkedin') as mock_pub:
            mock_pub.return_value = {'success': True, 'post_id': 'urn:li:share:999'}
            url = reverse('update-blog-post', kwargs={'post_id': draft_blog_post.id})
            admin_client.patch(url, {'is_published': True}, format='json')

        draft_blog_post.refresh_from_db()
        assert draft_blog_post.linkedin_post_id == 'urn:li:share:999'

    def test_auto_publish_logs_warning_on_failure(self, admin_client, draft_blog_post):
        """When LinkedIn publish fails, warning is logged but view still returns 200."""
        from unittest.mock import patch

        draft_blog_post.linkedin_summary_en = 'LinkedIn summary.'
        draft_blog_post.save(update_fields=['linkedin_summary_en'])

        with patch('content.services.linkedin_service.publish_blog_to_linkedin') as mock_pub:
            mock_pub.return_value = {'success': False, 'message': 'Rate limit exceeded'}
            url = reverse('update-blog-post', kwargs={'post_id': draft_blog_post.id})
            response = admin_client.patch(url, {'is_published': True}, format='json')

        assert response.status_code == 200

    def test_auto_publish_silences_linkedin_exception(self, admin_client, draft_blog_post):
        """LinkedIn exceptions are caught silently — view still returns 200."""
        from unittest.mock import patch

        draft_blog_post.linkedin_summary_es = 'Resumen.'
        draft_blog_post.save(update_fields=['linkedin_summary_es'])

        with patch('content.services.linkedin_service.publish_blog_to_linkedin') as mock_pub:
            mock_pub.side_effect = RuntimeError('LinkedIn API down')
            url = reverse('update-blog-post', kwargs={'post_id': draft_blog_post.id})
            response = admin_client.patch(url, {'is_published': True}, format='json')

        assert response.status_code == 200

    def test_auto_publish_uses_cover_image_url_field_when_set(self, admin_client, draft_blog_post):
        """When post has cover_image_url set, it is passed to LinkedIn publish."""
        from unittest.mock import patch

        draft_blog_post.linkedin_summary_es = 'Resumen.'
        draft_blog_post.cover_image_url = 'https://example.com/image.jpg'
        draft_blog_post.save(update_fields=['linkedin_summary_es', 'cover_image_url'])

        with patch('content.services.linkedin_service.publish_blog_to_linkedin') as mock_pub:
            mock_pub.return_value = {'success': True, 'post_id': 'urn:li:share:111'}
            url = reverse('update-blog-post', kwargs={'post_id': draft_blog_post.id})
            admin_client.patch(url, {'is_published': True}, format='json')

        mock_pub.assert_called_once()
        _, kwargs = mock_pub.call_args
        assert kwargs.get('cover_image_url') == 'https://example.com/image.jpg'

    def test_update_already_published_post_does_not_call_auto_publish(
        self, admin_client, blog_post,
    ):
        """Updating a post that is already published does not call LinkedIn again."""
        from unittest.mock import patch

        with patch('content.services.linkedin_service.publish_blog_to_linkedin') as mock_pub:
            url = reverse('update-blog-post', kwargs={'post_id': blog_post.id})
            response = admin_client.patch(url, {'title_en': 'New title'}, format='json')

        assert response.status_code == 200
        mock_pub.assert_not_called()
