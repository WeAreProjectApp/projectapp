"""The link of a new proposal ends in random letters, and no edit or change of status gives it another one."""

import re

import pytest
from django.urls import reverse

from content import utils
from content.mcp import proposal_tools
from content.models import BusinessProposal, WebAppDiagnostic
from content.services.proposal_status_service import change_status
from content.tests.proposal_links import name_in_link

pytestmark = pytest.mark.django_db


def _payload():
    return {'title': 'Tienda', 'client_name': 'Ana Vega', 'sections': {'general': {'clientName': 'Ana Vega'}}}


def _by_panel(panel, _source):
    return panel.post(reverse('create-proposal'), {'title': 'Tienda', 'client_name': 'Ana Vega'}, format='json').data


def _by_json(panel, _source):
    return panel.post(reverse('create-proposal-from-json'), _payload(), format='json').data


def _by_copy(panel, source):
    return panel.post(reverse('duplicate-proposal', args=[source.pk])).data


def _by_connector(_panel, _source):
    return proposal_tools.create_proposal(_payload())


def _by_connector_copy(_panel, source):
    return proposal_tools.duplicate_proposal({'proposal_id': source.pk})


@pytest.mark.parametrize('create', [_by_panel, _by_json, _by_copy, _by_connector, _by_connector_copy])
def test_a_new_proposal_gets_a_link_with_letters(admin_client, create):
    """Fails if one way to create a proposal leaves its link with the name alone or a number."""
    source = BusinessProposal.objects.create(title='Tienda', client_name='Ana Vega', slug='ana-vega')

    created = create(admin_client, source)

    assert name_in_link(created['slug']) == 'ana-vega'
    assert BusinessProposal.objects.get(pk=created['id']).slug == created['slug']


def test_a_link_the_team_writes_stays_as_written(admin_client):
    """Fails if a link somebody typed gets letters added, when the proposal is created or later."""
    created = admin_client.post(
        reverse('create-proposal'),
        {'title': 'Tienda', 'client_name': 'Ana Vega', 'slug': 'tienda-navidad'}, format='json',
    )
    assert (created.status_code, created.data['slug']) == (201, 'tienda-navidad')

    edited = admin_client.patch(
        reverse('update-proposal', args=[created.data['id']]), {'slug': 'tienda-de-regalos'}, format='json',
    )
    assert (edited.status_code, edited.data['slug']) == (200, 'tienda-de-regalos')


@pytest.mark.parametrize('change', [
    {'title': 'Otra tienda'}, {'client_name': 'Ana Vega Ruiz'}, {'project_type': 'ecommerce'}, {'slug': ''},
], ids=['title', 'name', 'kind', 'emptied-link'])
@pytest.mark.parametrize('link', ['ana-vega', 'tienda-navidad'], ids=['older', 'written'])
def test_an_edit_keeps_the_link(admin_client, link, change):
    """Fails if saving a proposal gives it another link, and the one its client has stops opening."""
    proposal = BusinessProposal.objects.create(title='Tienda', client_name='Ana Vega', slug=link)

    response = admin_client.patch(reverse('update-proposal', args=[proposal.pk]), change, format='json')

    assert (response.status_code, response.data['slug']) == (200, link)
    assert BusinessProposal.objects.get(pk=proposal.pk).slug == link


@pytest.mark.parametrize('status', ['draft', 'sent', 'negotiating', 'rejected', 'expired', 'finished'])
def test_a_change_of_status_keeps_the_link(viewed_proposal, status):
    """Fails if moving a proposal through its stages gives it another link."""
    link = viewed_proposal.slug

    change_status(viewed_proposal, status)

    assert BusinessProposal.objects.values_list('status', 'slug').get(pk=viewed_proposal.pk) == (status, link)


def test_a_taken_link_gets_other_letters(monkeypatch):
    """Fails if a repeated link gets a number instead of new letters, or if the save asks for one already taken."""
    letters = iter(['kdtrmwbz', 'kdtrmwbz', 'pqnvxcgh'])
    monkeypatch.setattr(utils, '_random_slug_letters', lambda: next(letters))

    links = [BusinessProposal.objects.create(title='Tienda', client_name='Ana Vega').slug for _ in range(2)]

    assert links == ['ana-vega-kdtrmwbz', 'ana-vega-pqnvxcgh']


def test_the_letters_are_consonants_drawn_each_time():
    """Fails if a vowel, a «y» or an «l» gets into the letters, or if every link ends in the same ones."""
    drawn = [utils._random_slug_letters() for _ in range(100)]

    assert [letters for letters in drawn if not re.fullmatch('[bcdfghjkmnpqrstvwxz]{8}', letters)] == []
    assert len(set(drawn)) == 100


def test_the_letters_are_ready_for_a_diagnostic():
    """Fails if the same rule could not be given to the link of a diagnostic without another change."""
    assert name_in_link(utils.resolve_slug_with_letters('ana-vega', WebAppDiagnostic)) == 'ana-vega'
