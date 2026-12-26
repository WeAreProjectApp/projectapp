"""The link of a proposal or a diagnostic names the client it is for."""

from datetime import datetime, timezone

import pytest
from django.urls import reverse

from content import utils
from content.models import BusinessProposal, DiagnosticDefaultConfig, ProposalDefaultConfig
from content.services import diagnostic_service
from content.services.proposal_service import duplicate_proposal
from content.tests.proposal_links import name_in_link

pytestmark = pytest.mark.django_db

SENT_AT = datetime(2026, 12, 1, 15, 0, tzinfo=timezone.utc)


@pytest.fixture
def ana(make_client_profile):
    return make_client_profile(company='', first_name='Ana', last_name='Vega', email='ana@example.com')


@pytest.fixture
def beto(make_client_profile):
    return make_client_profile(company='', first_name='Beto', last_name='Gil', email='beto@example.com')


def _proposal(client, **values):
    return BusinessProposal.objects.create(
        title='Tienda', client=client, client_name='Ana Vega', client_email='ana@example.com', **values,
    )


def _diagnostic(client, **values):
    diagnostic = diagnostic_service.create_diagnostic(client=client, language='es')
    for name, value in values.items():
        setattr(diagnostic, name, value)
    diagnostic.save()
    return diagnostic


def _hand_over(admin_client, record, client, **changes):
    """The link the panel shows after the change of client."""
    route = 'update-proposal' if isinstance(record, BusinessProposal) else 'update-diagnostic'
    response = admin_client.patch(
        reverse(route, args=[record.pk]), {'client_id': client.pk, **changes}, format='json',
    )
    assert response.status_code == 200
    return response.data['slug']


@pytest.mark.parametrize('draft', [
    {}, {'slug': 'ana-vega'}, {'slug': 'ana-vega-2'}, {'status': 'expired'},
], ids=['new', 'from-before-the-letters', 'numbered', 'expired-without-leaving'])
def test_a_link_nobody_has_is_made_again_for_the_next_client(admin_client, ana, beto, draft):
    """Fails if the next client opens a link with the name of the one the proposal was written for."""
    assert name_in_link(_hand_over(admin_client, _proposal(ana, **draft), beto)) == 'beto-gil'


def test_a_copy_made_for_another_client_takes_their_link(admin_client, ana, beto):
    """Fails if a copy shares the link of its original, or reaches the next client under the previous name."""
    original = _proposal(ana, status='sent', sent_at=SENT_AT)
    copied = duplicate_proposal(original)

    assert (name_in_link(copied.slug), copied.slug == original.slug) == ('ana-vega', False)
    assert name_in_link(_hand_over(admin_client, copied, beto)) == 'beto-gil'


@pytest.mark.parametrize('shared', [
    {'status': 'sent', 'sent_at': SENT_AT},
    {'status': 'negotiating'},
    {'status': 'expired', 'view_count': 1},
], ids=['sent', 'taken-out-of-draft', 'opened'])
def test_a_link_somebody_may_have_keeps_working(admin_client, ana, beto, shared):
    """Fails if a change of client breaks a link that already left."""
    proposal = _proposal(ana, **shared)

    assert name_in_link(proposal.slug) == 'ana-vega'
    assert _hand_over(admin_client, proposal, beto) == proposal.slug


def test_a_link_the_team_wrote_stays(admin_client, ana, beto):
    """Fails if a handle written on purpose, before or in the same save, gives way to the client name."""
    assert _hand_over(admin_client, _proposal(ana, slug='tienda-navidad'), beto) == 'tienda-navidad'
    assert _hand_over(admin_client, _proposal(ana), beto, slug='tienda-de-regalos') == 'tienda-de-regalos'


def test_the_next_link_is_made_like_any_other(admin_client, ana, beto, monkeypatch):
    """Fails if it skips the pattern of the team, keeps the old letters, or takes the link of another proposal."""
    ProposalDefaultConfig.objects.create(language='es', default_slug_pattern='propuesta-{client_name}')
    letters = iter(['kdtrmwbz', 'pqnvxcgh', 'kdtrmwbz', 'bcdfghjk'])
    monkeypatch.setattr(utils, '_random_slug_letters', lambda: next(letters))
    BusinessProposal.objects.create(title='Otra', client=beto, client_name='Beto Gil')
    proposal = _proposal(ana)

    assert proposal.slug == 'propuesta-ana-vega-pqnvxcgh'
    assert _hand_over(admin_client, proposal, beto) == 'propuesta-beto-gil-bcdfghjk'


def test_the_json_of_another_client_changes_the_link(admin_client, ana, beto):
    """Fails if the content of another client goes out under the link of the previous one."""
    proposal = _proposal(ana)
    payload = {
        'title': 'Tienda', 'client_name': 'Beto Gil', 'client_email': 'beto@example.com',
        'sections': {'general': {'clientName': 'Beto Gil'}},
    }

    response = admin_client.put(reverse('update-proposal-from-json', args=[proposal.pk]), payload, format='json')

    assert response.status_code == 200
    proposal.refresh_from_db()
    assert (proposal.client_id, name_in_link(proposal.slug)) == (beto.pk, 'beto-gil')


@pytest.mark.parametrize(('state', 'link'), [
    ({}, 'beto-gil'),
    ({'status': 'sent', 'initial_sent_at': SENT_AT}, 'ana-vega'),
    ({'status': 'negotiating'}, 'ana-vega'),
    ({'status': 'expired', 'view_count': 1}, 'ana-vega'),
    ({'slug': 'revision-de-navidad'}, 'revision-de-navidad'),
], ids=['draft', 'sent', 'taken-out-of-draft', 'opened', 'written-by-the-team'])
def test_a_diagnostic_takes_the_link_of_its_client_until_somebody_has_it(admin_client, ana, beto, state, link):
    """Fails if the link of a diagnostic keeps the previous name, or changes after it left or was written on purpose."""
    assert _hand_over(admin_client, _diagnostic(ana, **state), beto) == link


def test_the_next_link_of_a_diagnostic_is_made_like_any_other(admin_client, ana, beto):
    """Fails if it skips the pattern the team configured, or takes the link of another diagnostic."""
    DiagnosticDefaultConfig.objects.update_or_create(
        language='es', defaults={'default_slug_pattern': 'diagnostico-{client_name}'},
    )
    assert _diagnostic(beto).slug == 'diagnostico-beto-gil'

    assert _hand_over(admin_client, _diagnostic(ana), beto) == 'diagnostico-beto-gil-2'
