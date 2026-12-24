"""Guards on scheduled LinkedIn-post publishing (mirrors blog guards).

- L1: ETA task skips when scheduled_at is still in the future (reschedule race).
- L2: task is a no-op when the post was already published (atomic claim).
- L3: periodic sweep publishes due scheduled posts and skips drafts.
- L4: a publication cut halfway is neither left as published nor sent again.
"""
from datetime import timedelta
from unittest.mock import patch

import pytest
from freezegun import freeze_time
from django.utils import timezone

from content.models import LinkedInPost

pytestmark = pytest.mark.django_db

SVC = 'content.services.linkedin_post_service.publish_post_to_linkedin'


def _run_single(post_id):
    import content.tasks as tasks_module
    tasks_module.publish_single_scheduled_linkedin_post.call_local(post_id)


def _run_periodic():
    import content.tasks as tasks_module
    tasks_module.publish_scheduled_linkedin_posts.call_local()


@freeze_time('2026-01-15 12:00:00')
@patch(SVC)
def test_eta_task_skips_future_schedule(mock_pub):
    post = LinkedInPost.objects.create(
        commentary='pronto', status=LinkedInPost.STATUS_SCHEDULED,
        scheduled_at=timezone.now() + timedelta(hours=3),
    )
    _run_single(post.id)
    mock_pub.assert_not_called()
    post.refresh_from_db()
    assert post.status == LinkedInPost.STATUS_SCHEDULED


@freeze_time('2026-01-15 12:00:00')
@patch(SVC)
def test_eta_task_noop_when_already_published(mock_pub):
    post = LinkedInPost.objects.create(
        commentary='ya', status=LinkedInPost.STATUS_PUBLISHED,
        scheduled_at=timezone.now() - timedelta(minutes=5),
    )
    _run_single(post.id)
    mock_pub.assert_not_called()
    post.refresh_from_db()
    assert post.status == LinkedInPost.STATUS_PUBLISHED


@freeze_time('2026-01-15 12:00:00')
@patch(SVC, return_value={'success': True, 'post_id': 'urn:li:share:7', 'message': 'ok'})
def test_eta_task_publishes_due_post(mock_pub):
    post = LinkedInPost.objects.create(
        commentary='ahora', status=LinkedInPost.STATUS_SCHEDULED,
        scheduled_at=timezone.now() - timedelta(minutes=1),
    )
    _run_single(post.id)
    post.refresh_from_db()
    assert post.status == LinkedInPost.STATUS_PUBLISHED
    assert post.linkedin_post_id == 'urn:li:share:7'


@freeze_time('2026-01-15 12:00:00')
@patch(SVC, return_value={'success': True, 'post_id': 'urn:li:share:8', 'message': 'ok'})
def test_sweep_publishes_due_and_skips_drafts(mock_pub):
    due = LinkedInPost.objects.create(
        commentary='due', status=LinkedInPost.STATUS_SCHEDULED,
        scheduled_at=timezone.now() - timedelta(minutes=2),
    )
    draft = LinkedInPost.objects.create(commentary='draft')
    _run_periodic()
    due.refresh_from_db()
    draft.refresh_from_db()
    assert due.status == LinkedInPost.STATUS_PUBLISHED
    assert draft.status == LinkedInPost.STATUS_DRAFT
    assert mock_pub.call_count == 1


@freeze_time('2026-01-15 12:00:00')
@patch(SVC, return_value={'success': False, 'post_id': '', 'message': 'err 500'})
def test_failed_publish_marks_failed_and_sweep_does_not_retry(mock_pub):
    post = LinkedInPost.objects.create(
        commentary='falla', status=LinkedInPost.STATUS_SCHEDULED,
        scheduled_at=timezone.now() - timedelta(minutes=2),
    )
    _run_periodic()
    post.refresh_from_db()
    assert post.status == LinkedInPost.STATUS_FAILED
    _run_periodic()
    assert mock_pub.call_count == 1  # failed posts require manual retry


@patch(SVC, side_effect=SystemExit(1))
def test_publication_cut_halfway_ends_as_unknown_and_is_not_sent_again(mock_pub):
    """Fails if a post stays published for good when the server is killed while LinkedIn answers."""
    with freeze_time('2026-01-15 12:00:00') as clock:
        post = LinkedInPost.objects.create(
            commentary='a medias', status=LinkedInPost.STATUS_SCHEDULED,
            scheduled_at=timezone.now() - timedelta(minutes=1),
        )
        with pytest.raises(SystemExit):
            _run_single(post.id)

        clock.tick(timedelta(minutes=4))
        _run_periodic()
        post.refresh_from_db()
        still_on_its_way = (post.status, post.published_at)

        clock.tick(timedelta(minutes=2))
        _run_periodic()
        post.refresh_from_db()

    assert still_on_its_way == (LinkedInPost.STATUS_PUBLISHED, None)
    assert post.status == LinkedInPost.STATUS_FAILED
    assert 'no sabemos si se publicó' in post.error_message
    assert mock_pub.call_count == 1


@freeze_time('2026-01-15 12:00:00')
@patch(SVC)
def test_sweep_leaves_a_confirmed_publication_alone(mock_pub):
    """Fails if an old post that LinkedIn did confirm is taken for one that was cut halfway."""
    post = LinkedInPost.objects.create(
        commentary='ya salió', status=LinkedInPost.STATUS_PUBLISHED,
        published_at=timezone.now() - timedelta(days=30), linkedin_post_id='urn:li:share:5',
    )
    LinkedInPost.objects.filter(pk=post.pk).update(updated_at=timezone.now() - timedelta(days=30))

    _run_periodic()

    post.refresh_from_db()
    assert post.status == LinkedInPost.STATUS_PUBLISHED
    mock_pub.assert_not_called()
