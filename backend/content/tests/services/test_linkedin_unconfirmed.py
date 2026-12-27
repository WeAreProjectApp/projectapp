"""A LinkedIn publication without an answer: nobody knows whether it is out (all HTTP mocked)."""
from types import SimpleNamespace
from unittest.mock import patch

import pytest
import requests

from content.services import linkedin_service

MOD = 'content.services.linkedin_service'
IMAGE = 'https://projectapp.co/media/x.jpg'


def _publish_blog():
    return linkedin_service.publish_blog_to_linkedin(
        summary='Resumen', blog_url='https://projectapp.co/blog/x', title='Título', cover_image_url=IMAGE,
    )


def _publish_post():
    return linkedin_service.publish_post_to_linkedin('Hola', image_url=IMAGE)


@pytest.fixture(autouse=True)
def _connected():
    with (
        patch(f'{MOD}.get_access_token', return_value='tok'),
        patch(f'{MOD}.get_member_urn', return_value='urn:li:person:abc'),
    ):
        yield


@pytest.fixture(params=[_publish_blog, _publish_post], ids=['blog', 'post'])
def publish(request):
    return request.param


@pytest.mark.parametrize('cut', [requests.ReadTimeout, requests.ConnectionError])
def test_a_cut_while_linkedin_answers_may_be_a_publication(publish, cut):
    """Fails if the cut escapes, or if it is told as a post that was not published."""
    with (
        patch(f'{MOD}._upload_image_to_linkedin', return_value='urn:li:image:1'),
        patch(f'{MOD}.requests.post', side_effect=cut),
    ):
        result = publish()

    assert result['success'] is False
    assert result['unconfirmed'] is True
    assert 'no sabemos si se publicó' in result['message']


def test_an_error_of_linkedin_itself_may_be_a_publication(publish):
    """Fails if a 504, which can come after the post was created, is told as a rejection."""
    with (
        patch(f'{MOD}._upload_image_to_linkedin', return_value='urn:li:image:1'),
        patch(f'{MOD}.requests.post', return_value=SimpleNamespace(status_code=504, text='Gateway Timeout')),
    ):
        result = publish()

    assert result['unconfirmed'] is True
    assert '504' in result['message']
    assert 'no sabemos si se publicó' in result['message']


def test_a_cut_before_sending_published_nothing(publish):
    """Fails if a cut while the image uploads escapes, or asks to look for a post that never left."""
    with (
        patch(f'{MOD}._upload_image_to_linkedin', side_effect=requests.ConnectionError),
        patch(f'{MOD}.requests.post') as send,
    ):
        result = publish()

    send.assert_not_called()
    assert result == {
        'success': False,
        'post_id': '',
        'message': 'No se pudo enviar a LinkedIn y no se publicó nada. Intenta de nuevo.',
    }
