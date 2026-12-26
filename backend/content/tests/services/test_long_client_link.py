"""A link holds 120 letters, and the name of a client may be longer than that."""

import pytest
from django.urls import reverse

from content.models import BusinessProposal, ProposalDefaultConfig
from content.services import diagnostic_service
from content.utils import validate_editable_slug

pytestmark = pytest.mark.django_db

WORD = 'consorcio'
LONG_NAME = ' '.join([WORD] * 14)
# Twelve whole words, 119 letters: the hyphen before the next word would be the last one.
ITS_LINK = '-'.join([WORD] * 12)
# A repeated one gives up its last letters, 115 stay, to make room for the number.
ITS_START = '-'.join([WORD] * 11) + '-conso'


@pytest.fixture
def consortium(make_client_profile):
    return make_client_profile(
        company='', first_name=WORD, last_name=' '.join([WORD] * 13), email='consorcio@example.com',
    )


@pytest.fixture
def beto(make_client_profile):
    return make_client_profile(company='', first_name='Beto', last_name='Gil', email='beto@example.com')


def _proposal(client, name=LONG_NAME):
    return BusinessProposal.objects.create(title='Obra', client=client, client_name=name)


def _hand_over(admin_client, proposal, client):
    """The link the panel shows after the change of client."""
    response = admin_client.patch(
        reverse('update-proposal', args=[proposal.pk]), {'client_id': client.pk}, format='json',
    )
    assert response.status_code == 200
    return response.data['slug']


def test_a_long_name_gives_a_link_the_form_accepts(consortium):
    """Fails if the link does not fit in its column, or ends in a hyphen the form rejects on the next save."""
    proposal = _proposal(consortium)

    assert proposal.slug == ITS_LINK
    assert validate_editable_slug(proposal.slug, BusinessProposal, proposal) == ITS_LINK


def test_the_number_of_a_repeated_link_fits_too(consortium):
    """Fails if the number falls outside the column, or two proposals end up with the same one."""
    links = [_proposal(consortium).slug for _ in range(3)]

    assert links == [ITS_LINK, f'{ITS_START}-2', f'{ITS_START}-3']


def test_a_proposal_can_be_handed_to_a_client_with_a_long_name(admin_client, consortium, beto):
    """Fails if the change of client asks for a link that does not fit in the column."""
    assert _hand_over(admin_client, _proposal(beto, 'Beto Gil'), consortium) == ITS_LINK


@pytest.mark.parametrize(('pattern', 'link'), [
    ('{client_name}', 'beto-gil'),
    ('propuesta-{client_name}', 'propuesta-beto-gil'),
], ids=['name', 'pattern'])
def test_the_next_client_does_not_get_the_long_name(admin_client, consortium, beto, pattern, link):
    """Fails if a link with only the beginning of the previous name, numbered or not, goes to the next client."""
    ProposalDefaultConfig.objects.create(language='es', default_slug_pattern=pattern)
    first, second = _proposal(consortium), _proposal(consortium)

    assert [_hand_over(admin_client, first, beto), _hand_over(admin_client, second, beto)] == [link, f'{link}-2']


def test_a_diagnostic_follows_the_same_rule(consortium):
    """Fails if the diagnostic of a client with a long name gets a link that does not fit in the column."""
    links = [diagnostic_service.create_diagnostic(client=consortium, language='es').slug for _ in range(2)]

    assert links == [ITS_LINK, f'{ITS_START}-2']
