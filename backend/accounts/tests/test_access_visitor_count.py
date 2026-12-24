"""Each visitor has a count of its own, taken from the address that our web server saw."""
import pytest
from django.test import RequestFactory

from accounts.models import LoginChallenge
from accounts.services import access
from secure_links.throttles import SecureLinkAccessThrottle

pytestmark = pytest.mark.django_db

VISITOR = '203.0.113.7'
OTHER_VISITOR = '198.51.100.4'
REQUESTS_PER_VISITOR = 30


def request_from(forwarded_for):
    """A request the way it arrives: through the local socket, with the address nginx saw at the end."""
    return RequestFactory().post('/', REMOTE_ADDR='', HTTP_X_FORWARDED_FOR=forwarded_for)


def ask_for_code(email, visitor):
    """Return whether the code was issued: a refused request answers the same, with nothing behind it."""
    answer = access.request_code(email=email, surface='platform', browser='browser', request=request_from(visitor))
    return LoginChallenge.objects.filter(pk=answer['challenge_id']).exists()


def test_the_requests_of_a_visitor_leave_those_of_the_rest_alone():
    """Fails if a visitor does not have a count of its own."""
    issued = [ask_for_code(f'visitor{number}@example.com', VISITOR) for number in range(REQUESTS_PER_VISITOR)]

    assert issued == [True] * REQUESTS_PER_VISITOR
    assert ask_for_code('ana@example.com', VISITOR) is False
    assert ask_for_code('beto@example.com', OTHER_VISITOR) is True


def test_an_access_is_recorded_with_the_address_of_the_visitor():
    """Fails if the activity of an account does not say from where each access came."""
    event = access.record_event(None, 'login', request=request_from(f'{OTHER_VISITOR}, {VISITOR}'))

    assert event.ip == VISITOR


def test_the_limits_of_the_public_pages_count_the_same_address():
    """Fails if the public pages and the sign-in disagree on who the visitor is."""
    request = request_from(f'{OTHER_VISITOR}, {VISITOR}')

    assert SecureLinkAccessThrottle().get_ident(request) == VISITOR
