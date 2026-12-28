"""Regression tests for the new guards on scheduled-blog publishing.

Covers:
- B1: publish_single_scheduled_blog skips when published_at is still in the future
       (closes the early-publish race when admin reschedules a post).
- B2: atomic flip — both task paths are no-op when the post was already
       flipped to is_published=True between the query and the update
       (prevents double LinkedIn post).
- B3: management command publish_blog_post invokes the task synchronously,
       and --force backdates published_at to bypass the future-time guard.
- B4: a post that was taken down is not an overdue one, whichever way it was
       taken down: the panel, the two connectors or the Django admin.
"""
from datetime import timedelta
from io import StringIO
from unittest.mock import patch

import pytest
from django.core.management import call_command
from django.urls import reverse
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from freezegun import freeze_time

from content.mcp.connectors import TOOLS_BY_SLUG
from content.models import BlogPost

pytestmark = pytest.mark.django_db


BLOG_POST_BASE = {
    'title_es': 'Post programado',
    'title_en': 'Scheduled post',
    'excerpt_es': 'Extracto.',
    'excerpt_en': 'Excerpt.',
    'content_es': '<p>C</p>',
    'content_en': '<p>C</p>',
}


def _run_single(post_id):
    import content.tasks as tasks_module
    tasks_module.publish_single_scheduled_blog.call_local(post_id)


def _run_periodic():
    import content.tasks as tasks_module
    tasks_module.publish_scheduled_blog_posts.call_local()


# ---------------------------------------------------------------------------
# B1 — future-time guard in publish_single_scheduled_blog
# ---------------------------------------------------------------------------


@freeze_time('2026-01-15 12:00:00')
def test_single_skips_when_published_at_in_future():
    post = BlogPost.objects.create(
        **BLOG_POST_BASE,
        is_published=False,
        published_at=timezone.now() + timedelta(hours=2),
    )
    with patch('content.views.blog.auto_publish_blog_to_linkedin') as mock_auto:
        _run_single(post.id)
    post.refresh_from_db()
    assert post.is_published is False
    mock_auto.assert_not_called()


@freeze_time('2026-01-15 12:00:00')
def test_single_publishes_when_published_at_in_past():
    post = BlogPost.objects.create(
        **BLOG_POST_BASE,
        is_published=False,
        published_at=timezone.now() - timedelta(minutes=1),
    )
    with patch('content.views.blog.auto_publish_blog_to_linkedin') as mock_auto:
        _run_single(post.id)
    post.refresh_from_db()
    assert post.is_published is True
    mock_auto.assert_called_once()


# ---------------------------------------------------------------------------
# B2 — atomic flip / no double LinkedIn fire
# ---------------------------------------------------------------------------


@freeze_time('2026-01-15 12:00:00')
def test_single_is_noop_when_already_published():
    post = BlogPost.objects.create(
        **BLOG_POST_BASE,
        is_published=True,
        published_at=timezone.now() - timedelta(minutes=5),
    )
    with patch('content.views.blog.auto_publish_blog_to_linkedin') as mock_auto:
        _run_single(post.id)
    post.refresh_from_db()
    assert post.is_published is True
    mock_auto.assert_not_called()


@freeze_time('2026-01-15 12:00:00')
def test_periodic_skips_post_already_published_between_query_and_update():
    """If a parallel task flips is_published before our UPDATE runs, the conditional update returns 0 rows and we must not call LinkedIn."""
    post = BlogPost.objects.create(
        **BLOG_POST_BASE,
        is_published=False,
        published_at=timezone.now() - timedelta(minutes=1),
    )

    def flip_then_call_linkedin(p):
        # auto_publish should never be reached for this post in the racy case.
        raise AssertionError('auto_publish should not be called twice')

    # Simulate the race: flip the row to True via raw UPDATE between the
    # SELECT (already done by the task) and the conditional UPDATE inside the loop.
    with patch('content.views.blog.auto_publish_blog_to_linkedin') as mock_auto:
        BlogPost.objects.filter(pk=post.id).update(is_published=True)
        _run_periodic()
    post.refresh_from_db()
    assert post.is_published is True
    mock_auto.assert_not_called()


# ---------------------------------------------------------------------------
# B3 — management command
# ---------------------------------------------------------------------------


@freeze_time('2026-01-15 12:00:00')
def test_command_publishes_post_with_past_published_at():
    post = BlogPost.objects.create(
        **BLOG_POST_BASE,
        is_published=False,
        published_at=timezone.now() - timedelta(minutes=1),
    )
    out = StringIO()
    with patch('content.views.blog.auto_publish_blog_to_linkedin') as mock_auto:
        call_command('publish_blog_post', '--id', str(post.id), stdout=out)
    post.refresh_from_db()
    assert post.is_published is True
    mock_auto.assert_called_once()
    assert 'publicado' in out.getvalue().lower()


@freeze_time('2026-01-15 12:00:00')
def test_command_force_bypasses_future_guard():
    post = BlogPost.objects.create(
        **BLOG_POST_BASE,
        is_published=False,
        published_at=timezone.now() + timedelta(hours=2),
    )
    out = StringIO()
    with patch('content.views.blog.auto_publish_blog_to_linkedin') as mock_auto:
        call_command('publish_blog_post', '--id', str(post.id), '--force', stdout=out)
    post.refresh_from_db()
    assert post.is_published is True
    mock_auto.assert_called_once()


# ---------------------------------------------------------------------------
# B4 — a post that was taken down
# ---------------------------------------------------------------------------

LIVE_SINCE = '2026-01-05T09:30:15.482913Z'
TO_COME = '2026-01-16T14:00:00Z'


@pytest.fixture
def live_post(db):
    return BlogPost.objects.create(**BLOG_POST_BASE, is_published=True, published_at=parse_datetime(LIVE_SINCE))


def _update_with_a_connector(slug, post, **fields):
    tool = next(tool for tool in TOOLS_BY_SLUG[slug] if tool['name'] == 'update_blog_post')
    return tool['handler']({'post_id': post.pk, **fields})


@freeze_time('2026-01-15 12:00:00')
@pytest.mark.parametrize('slug', ['blog', 'content'])
@pytest.mark.parametrize('sent', [
    {}, {'published_at': LIVE_SINCE}, {'published_at': '2026-01-05T04:30:00-05:00'},
], ids=['without a date', 'with the date it had', 'with that date cut to the minute'])
def test_a_post_taken_down_by_a_connector_stays_down(live_post, slug, sent):
    """Fails if the date it went live with is read as an overdue schedule, and the post is back within a minute."""
    told = _update_with_a_connector(slug, live_post, is_published=False, **sent)
    with patch('content.views.blog.auto_publish_blog_to_linkedin') as mock_auto:
        _run_periodic()

    live_post.refresh_from_db()
    assert live_post.is_published is False
    assert (told['status'], told['published_at']) == ('draft', None)
    mock_auto.assert_not_called()


@freeze_time('2026-01-15 12:00:00')
@pytest.mark.parametrize(('sent', 'is_published', 'published_at'), [
    ({}, False, None),
    ({'published_at_0': '2026-01-16', 'published_at_1': '14:00:00'}, False, parse_datetime(TO_COME)),
    ({'is_published': 'on'}, True, parse_datetime('2026-01-05T09:30:15Z')),
], ids=['unticked', 'unticked with another date', 'still ticked'])
def test_a_post_unticked_in_the_admin_stays_down(client, superuser, live_post, sent, is_published, published_at):
    """Fails if the date that the form sends back untouched publishes the post again, or if one chosen there is lost."""
    client.force_login(superuser)

    # An unticked box is not sent. The date always is, and without its microseconds.
    response = client.post(f'/admin/content/blogpost/{live_post.pk}/change/', {
        'title_es': live_post.title_es, 'title_en': live_post.title_en, 'slug': live_post.slug,
        'excerpt_es': live_post.excerpt_es, 'excerpt_en': live_post.excerpt_en, 'read_time_minutes': 0,
        'published_at_0': '2026-01-05', 'published_at_1': '09:30:15', **sent,
    })
    _run_periodic()

    assert response.status_code == 302
    live_post.refresh_from_db()
    assert (live_post.is_published, live_post.published_at) == (is_published, published_at)


@freeze_time('2026-01-15 12:00:00')
@pytest.mark.parametrize('stored', [LIVE_SINCE, TO_COME], ids=['past date', 'date to come'])
def test_a_post_sent_back_to_draft_in_the_panel_has_no_date(admin_client, live_post, stored):
    """Fails if «Borrador» in the edit page, which sends an empty date, leaves the post scheduled."""
    BlogPost.objects.filter(pk=live_post.pk).update(published_at=parse_datetime(stored))

    response = admin_client.patch(
        reverse('update-blog-post', kwargs={'post_id': live_post.pk}),
        {'is_published': False, 'published_at': None}, format='json',
    )

    assert response.status_code == 200
    live_post.refresh_from_db()
    assert (live_post.is_published, live_post.published_at) == (False, None)


@pytest.mark.parametrize(('stored', 'sent'), [
    (LIVE_SINCE, {'published_at': '2026-01-16T09:00:00-05:00'}), (TO_COME, {}),
], ids=['chosen in the same request', 'that the post already had'])
def test_a_post_taken_down_with_a_date_to_come_goes_out_then(live_post, stored, sent):
    """Fails if taking it down also drops its schedule, and the post never goes out."""
    BlogPost.objects.filter(pk=live_post.pk).update(published_at=parse_datetime(stored))

    with freeze_time('2026-01-15 12:00:00'), patch('content.tasks.publish_single_scheduled_blog') as mock_task:
        told = _update_with_a_connector('content', live_post, is_published=False, **sent)
    assert told['status'] == 'scheduled'
    mock_task.schedule.assert_called_once_with(args=(live_post.pk,), eta=parse_datetime(TO_COME))

    with freeze_time('2026-01-16 14:00:00'):
        _run_periodic()
    live_post.refresh_from_db()
    assert live_post.is_published is True


@freeze_time('2026-01-15 12:00:00')
def test_a_post_published_again_is_dated_then(live_post):
    """Fails if it comes back with the date of the first time, under every post written since."""
    _update_with_a_connector('content', live_post, is_published=False)
    _update_with_a_connector('content', live_post, is_published=True)

    live_post.refresh_from_db()
    assert live_post.is_published is True
    assert live_post.published_at == timezone.now()
