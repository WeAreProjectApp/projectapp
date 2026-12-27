"""The link of a proposal or a diagnostic names the client it is for."""

from datetime import datetime, timezone

import pytest
from django.urls import reverse

from content.models import BusinessProposal, ProposalDefaultConfig, WebAppDiagnostic
from content.services import diagnostic_service
from content.services.proposal_service import duplicate_proposal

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


def _hand_over(admin_client, proposal, client, **changes):
    """The link the panel shows after the change of client."""
    response = admin_client.patch(
        reverse('update-proposal', args=[proposal.pk]), {'client_id': client.pk, **changes}, format='json',
    )
    assert response.status_code == 200
    return response.data['slug']


def test_a_copy_made_for_another_client_takes_their_link(admin_client, ana, beto):
    """Fails if the next client opens a link with the name of the one the proposal was written for."""
    copied = duplicate_proposal(_proposal(ana, status='sent', sent_at=SENT_AT))
    assert copied.slug == 'ana-vega-2'

    assert _hand_over(admin_client, copied, beto) == 'beto-gil'


@pytest.mark.parametrize('shared', [
    {'status': 'sent', 'sent_at': SENT_AT},
    {'status': 'negotiating'},
    {'status': 'expired', 'view_count': 1},
], ids=['sent', 'taken-out-of-draft', 'opened'])
def test_a_link_somebody_may_have_keeps_working(admin_client, ana, beto, shared):
    """Fails if a change of client breaks a link that already left."""
    assert _hand_over(admin_client, _proposal(ana, **shared), beto) == 'ana-vega'


def test_a_link_the_team_wrote_stays(admin_client, ana, beto):
    """Fails if a handle written on purpose, before or in the same save, gives way to the client name."""
    assert _hand_over(admin_client, _proposal(ana, slug='tienda-navidad'), beto) == 'tienda-navidad'
    assert _hand_over(admin_client, _proposal(ana), beto, slug='tienda-de-regalos') == 'tienda-de-regalos'


def test_the_next_link_is_made_like_any_other(admin_client, ana, beto):
    """Fails if it skips the pattern the team configured, or takes the link of another proposal."""
    ProposalDefaultConfig.objects.create(language='es', default_slug_pattern='propuesta-{client_name}')
    BusinessProposal.objects.create(title='Otra', client=beto, client_name='Beto Gil')

    assert _hand_over(admin_client, _proposal(ana), beto) == 'propuesta-beto-gil-2'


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
    assert (proposal.client_id, proposal.slug) == (beto.pk, 'beto-gil')


@pytest.mark.parametrize(('values', 'link'), [
    ({'status': 'draft'}, 'beto-gil'),
    ({'status': 'sent', 'initial_sent_at': SENT_AT}, 'ana-vega'),
], ids=['draft', 'sent'])
def test_a_diagnostic_follows_the_same_rule(admin_client, ana, beto, values, link):
    """Fails if the link of a diagnostic keeps the previous name, or changes after it was sent."""
    diagnostic = diagnostic_service.create_diagnostic(client=ana, language='es')
    WebAppDiagnostic.objects.filter(pk=diagnostic.pk).update(**values)
    assert diagnostic.slug == 'ana-vega'

    response = admin_client.patch(
        reverse('update-diagnostic', args=[diagnostic.pk]), {'client_id': beto.pk}, format='json',
    )

    assert (response.status_code, response.data['slug']) == (200, link)
