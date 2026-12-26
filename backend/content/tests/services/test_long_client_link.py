"""A link holds 120 letters, and the name of a client may be longer than that."""

import pytest
from django.urls import reverse

from content.models import BusinessProposal, DiagnosticDefaultConfig, ProposalDefaultConfig
from content.services import diagnostic_service
from content.tests.proposal_links import name_in_link
from content.utils import validate_editable_slug

pytestmark = pytest.mark.django_db

WORD = 'consorcio'
REST_OF_THE_NAME = ' '.join([WORD] * 13)
# 111 letters of the name stay, to make room for a hyphen and the eight random ones.
ITS_NAME = '-'.join([WORD] * 11) + '-c'
# Before them twelve whole words stayed, or fewer letters when the link was repeated and took a number.
OLDER_LINKS = ['-'.join([WORD] * 12), '-'.join([WORD] * 11) + '-conso-2']


@pytest.fixture
def consortium(make_client_profile):
    return make_client_profile(
        company='', first_name=WORD, last_name=REST_OF_THE_NAME, email='consorcio@example.com',
    )


@pytest.fixture
def beto(make_client_profile):
    return make_client_profile(company='', first_name='Beto', last_name='Gil', email='beto@example.com')


def _proposal(client):
    return BusinessProposal.objects.create(title='Obra', client=client, client_name=client.user.get_full_name())


def _diagnostic(client):
    return diagnostic_service.create_diagnostic(client=client, language='es')


def _hand_over(admin_client, record, client):
    """The link the panel shows after the change of client."""
    route = 'update-proposal' if isinstance(record, BusinessProposal) else 'update-diagnostic'
    response = admin_client.patch(reverse(route, args=[record.pk]), {'client_id': client.pk}, format='json')
    assert response.status_code == 200
    return response.data['slug']


@pytest.mark.parametrize('make', [_proposal, _diagnostic], ids=['proposal', 'diagnostic'])
@pytest.mark.parametrize(('first_name', 'last_name', 'name'), [
    (WORD, REST_OF_THE_NAME, ITS_NAME),
    ('a' * 110, 'obra', 'a' * 110),
], ids=['cut-inside-a-word', 'cut-after-a-word'])
def test_a_long_name_gives_a_link_the_form_accepts(make_client_profile, make, first_name, last_name, name):
    """Fails if the letters fall outside the column, or the cut leaves two hyphens the form rejects on the next save."""
    record = make(make_client_profile(company='', first_name=first_name, last_name=last_name))

    assert name_in_link(record.slug) == name
    assert len(record.slug) <= 120
    assert validate_editable_slug(record.slug, type(record), record) == record.slug


@pytest.mark.parametrize('make', [_proposal, _diagnostic], ids=['proposal', 'diagnostic'])
def test_it_can_be_handed_to_a_client_with_a_long_name(admin_client, consortium, beto, make):
    """Fails if the change of client asks for a link that does not fit in the column."""
    assert name_in_link(_hand_over(admin_client, make(beto), consortium)) == ITS_NAME


@pytest.mark.parametrize(('make', 'config'), [
    (_proposal, ProposalDefaultConfig), (_diagnostic, DiagnosticDefaultConfig),
], ids=['proposal', 'diagnostic'])
@pytest.mark.parametrize(('pattern', 'link'), [
    ('{client_name}', 'beto-gil'),
    ('obra-{client_name}', 'obra-beto-gil'),
], ids=['name', 'pattern'])
def test_the_next_client_does_not_get_the_long_name(admin_client, consortium, beto, make, config, pattern, link):
    """Fails if a link with only the beginning of the previous name goes to the next client."""
    config.objects.update_or_create(language='es', defaults={'default_slug_pattern': pattern})

    assert name_in_link(_hand_over(admin_client, make(consortium), beto)) == link


@pytest.mark.parametrize('make', [_proposal, _diagnostic], ids=['proposal', 'diagnostic'])
@pytest.mark.parametrize('older', OLDER_LINKS, ids=['whole-words', 'cut-and-numbered'])
def test_a_long_link_from_before_the_letters_is_still_recognised(admin_client, consortium, beto, make, older):
    """Fails if the next client opens an older link, which only carries the beginning of the previous name."""
    record = make(consortium)
    type(record).objects.filter(pk=record.pk).update(slug=older)

    assert name_in_link(_hand_over(admin_client, record, beto)) == 'beto-gil'
