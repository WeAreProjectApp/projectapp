"""Scheduling and publishing helpers for freeform LinkedIn posts.

Mirrors the blog pattern: per-post Huey ETA task enqueued on save plus a
periodic sweep, with an atomic status transition as the double-publish
guard.
"""
import logging
from datetime import timedelta

from django.utils import timezone

from content.services.linkedin_service import (
    NOT_SENT_MESSAGE,
    publish_post_to_linkedin,
    unconfirmed_message,
)

logger = logging.getLogger(__name__)

LINKEDIN_MEDIA_BASE = 'https://projectapp.co'

# A publication that waits its whole timeout at every step takes 145 seconds. Later than this,
# nobody is sending the post anymore: the process that claimed it was killed or restarted.
ABANDONED_AFTER = timedelta(minutes=5)


def publish_linkedin_post_now(post) -> dict:
    """
    Publish a freeform post with an atomic double-publish guard.

    Claims the post by flipping status to 'published' first (0 rows updated
    means that it is published or that someone else is sending it). The claim
    has no publication date: that comes with the answer of LinkedIn. Any
    other end leaves it 'failed', with a message that says what to do.
    """
    from content.models import LinkedInPost

    row = LinkedInPost.objects.filter(pk=post.id)
    claimed = row.exclude(status=LinkedInPost.STATUS_PUBLISHED).update(
        status=LinkedInPost.STATUS_PUBLISHED,
        published_at=None,
        linkedin_post_id='',
        updated_at=timezone.now(),
    )
    if not claimed:
        return {'success': False, 'already': True,
                'message': 'Este post ya se publicó en LinkedIn o se está enviando.'}

    def fail(message):
        row.update(status=LinkedInPost.STATUS_FAILED, error_message=message)

    image_url = ''
    if post.image:
        image_url = f'{LINKEDIN_MEDIA_BASE}{post.image.url}'

    try:
        result = publish_post_to_linkedin(post.commentary, image_url=image_url)
    except ValueError as exc:
        fail(str(exc))
        return {'success': False, 'not_connected': True, 'message': str(exc)}
    except Exception:
        # Raised before the post left: once it is on its way, the service always answers.
        fail(NOT_SENT_MESSAGE)
        raise

    if result['success']:
        row.update(
            status=LinkedInPost.STATUS_PUBLISHED,
            linkedin_post_id=result['post_id'],
            published_at=timezone.now(),
            error_message='',
        )
    else:
        fail(result['message'])
    return result


def release_abandoned_posts():
    """
    Stop showing as published the posts whose publication was cut halfway.

    Nobody knows whether LinkedIn got them, so they fail with that warning
    and are not sent again on their own.
    """
    from content.models import LinkedInPost

    released = LinkedInPost.objects.filter(
        status=LinkedInPost.STATUS_PUBLISHED,
        published_at__isnull=True,
        linkedin_post_id='',
        updated_at__lt=timezone.now() - ABANDONED_AFTER,
    ).update(
        status=LinkedInPost.STATUS_FAILED,
        error_message=unconfirmed_message('El envío a LinkedIn se cortó'),
    )
    if released:
        logger.warning('%d LinkedIn post(s) were cut halfway and may be published', released)


def schedule_linkedin_post_eta(post):
    """Enqueue the per-post ETA publish task (Huey)."""
    from content.tasks import publish_single_scheduled_linkedin_post
    publish_single_scheduled_linkedin_post.schedule(
        args=(post.id,), eta=post.scheduled_at,
    )
    logger.info(
        'Encolado publish_single_scheduled_linkedin_post para post %s a %s',
        post.id, post.scheduled_at,
    )


def apply_schedule_transition(post):
    """Sync status with scheduled_at after create/update and enqueue ETA.

    Shared by the panel views and the MCP handlers so scheduling rules
    live in one place.
    """
    from content.models import LinkedInPost

    if post.status == LinkedInPost.STATUS_PUBLISHED:
        return
    if post.scheduled_at:
        post.status = LinkedInPost.STATUS_SCHEDULED
        post.save(update_fields=['status', 'updated_at'])
        schedule_linkedin_post_eta(post)
    elif post.status == LinkedInPost.STATUS_SCHEDULED:
        post.status = LinkedInPost.STATUS_DRAFT
        post.save(update_fields=['status', 'updated_at'])
