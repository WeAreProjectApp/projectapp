"""The automatic publication of a blog post on LinkedIn: sent once, and never repeated blindly."""
from unittest.mock import patch

import pytest
from django.utils import timezone

from content.models import BlogPost
from content.services.blog_service import auto_publish_blog_to_linkedin

pytestmark = pytest.mark.django_db

PUBLISH = 'content.services.linkedin_service.publish_blog_to_linkedin'


@pytest.fixture
def blog_post():
    return BlogPost.objects.create(
        title_es='Título', title_en='Title', slug='un-solo-envio',
        excerpt_es='Extracto.', excerpt_en='Excerpt.',
        linkedin_summary_en='Summary.', is_published=True, published_at=timezone.now(),
    )


def test_two_people_publishing_at_once_send_it_once(blog_post):
    """Fails if a post read before the first one sent it is sent to LinkedIn again."""
    read_before = BlogPost.objects.get(pk=blog_post.pk)

    def sending(**_):
        if publish.call_count == 1:
            auto_publish_blog_to_linkedin(read_before)
        return {'success': True, 'post_id': 'urn:li:share:1', 'message': 'OK'}

    with patch(PUBLISH, side_effect=sending) as publish:
        auto_publish_blog_to_linkedin(blog_post)

    stored = BlogPost.objects.get(pk=blog_post.pk)
    assert publish.call_count == 1
    assert stored.linkedin_post_id == 'urn:li:share:1'


def test_a_post_that_linkedin_never_confirmed_is_not_sent_again(blog_post):
    """Fails if taking the post down and publishing it again repeats a publication that may be out."""
    unconfirmed = {'success': False, 'post_id': '', 'unconfirmed': True, 'message': 'LinkedIn no contestó.'}

    with patch(PUBLISH, return_value=unconfirmed) as publish:
        auto_publish_blog_to_linkedin(blog_post)
        auto_publish_blog_to_linkedin(BlogPost.objects.get(pk=blog_post.pk))

    stored = BlogPost.objects.get(pk=blog_post.pk)
    assert publish.call_count == 1
    assert stored.linkedin_published_at is not None
    assert stored.linkedin_post_id == ''


def test_a_rejected_post_is_sent_the_next_time(blog_post):
    """Fails if a rejection of LinkedIn keeps the mark of a post that was sent."""
    rejected = {'success': False, 'post_id': '', 'message': 'LinkedIn API error (422): no'}
    accepted = {'success': True, 'post_id': 'urn:li:share:2', 'message': 'OK'}

    with patch(PUBLISH, side_effect=[rejected, accepted]):
        auto_publish_blog_to_linkedin(blog_post)
        auto_publish_blog_to_linkedin(BlogPost.objects.get(pk=blog_post.pk))

    assert BlogPost.objects.get(pk=blog_post.pk).linkedin_post_id == 'urn:li:share:2'
