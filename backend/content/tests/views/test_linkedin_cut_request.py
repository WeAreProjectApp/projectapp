"""
Requests that the server cuts while LinkedIn answers: what was written before sending has to stay.

These cases need real transactions. The one that wraps an ordinary test never ends, so there a
mark that the cut undoes looks as if it had been kept.
"""
from unittest.mock import patch

import pytest
from django.urls import reverse
from django.utils import timezone

from content.models import BlogPost, LinkedInPost

pytestmark = pytest.mark.django_db(transaction=True)

SEND_POST = 'content.services.linkedin_post_service.publish_post_to_linkedin'
SEND_BLOG = 'content.views.linkedin.publish_blog_to_linkedin'
SEND_ON_SAVE = 'content.services.linkedin_service.publish_blog_to_linkedin'
REBUILD = 'content.services.blog_service.schedule_rebuild_after_publish'


@pytest.fixture
def blog_post(db):
    return BlogPost.objects.create(
        title_es='Título', title_en='Title', slug='envio-cortado',
        excerpt_es='Extracto.', excerpt_en='Excerpt.',
        linkedin_summary_en='Summary.', is_published=True, published_at=timezone.now(),
    )


def test_a_post_published_from_the_panel_stays_on_its_way(admin_client):
    """Fails if the cut takes the post back to a draft, with no word of a publication that may be out."""
    post = LinkedInPost.objects.create(commentary='Hola')

    with patch(SEND_POST, side_effect=SystemExit(1)), pytest.raises(SystemExit):
        admin_client.post(reverse('publish-linkedin-post', args=[post.pk]))

    post.refresh_from_db()
    assert post.status == LinkedInPost.STATUS_PUBLISHED
    assert post.published_at is None


def test_a_blog_post_published_from_the_panel_keeps_when_it_was_sent(admin_client, blog_post):
    """Fails if the cut undoes the date: the post reads as never sent and can be sent again at once."""
    url = reverse('publish-to-linkedin', kwargs={'post_id': blog_post.pk})

    with patch(SEND_BLOG, side_effect=SystemExit(1)), pytest.raises(SystemExit):
        admin_client.post(url, {'lang': 'en'}, format='json')

    blog_post.refresh_from_db()
    assert blog_post.linkedin_published_at is not None
    assert blog_post.linkedin_post_id == ''


def test_a_blog_post_cut_while_it_is_published_stays_saved_and_is_sent_once(admin_client, blog_post):
    """Fails if the cut undoes the save: saving again sends the post to LinkedIn a second time."""
    BlogPost.objects.filter(pk=blog_post.pk).update(is_published=False)
    url = reverse('update-blog-post', kwargs={'post_id': blog_post.pk})

    with patch(REBUILD) as rebuild, patch(SEND_ON_SAVE, side_effect=SystemExit(1)) as send:
        with pytest.raises(SystemExit):
            admin_client.patch(url, {'is_published': True}, format='json')
        rebuild.assert_called_once_with(reason='blog')
        again = admin_client.patch(url, {'is_published': True}, format='json')

    blog_post.refresh_from_db()
    assert again.status_code == 200
    assert blog_post.is_published is True
    assert blog_post.linkedin_published_at is not None
    assert send.call_count == 1
