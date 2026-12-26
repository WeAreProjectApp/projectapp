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
    return BusinessProposal.objects.create(**{
        'title': 'Tienda', 'client': client,
        'client_name': client.user.get_full_name(), 'client_email': client.user.email, **values,
    })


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


@pytest.mark.parametrize('make', [_proposal, _diagnostic], ids=['proposal', 'diagnostic'])
@pytest.mark.parametrize('draft', [
    {}, {'slug': 'ana-vega'}, {'slug': 'ana-vega-2'}, {'status': 'expired'},
], ids=['new', 'from-before-the-letters', 'numbered', 'expired-without-leaving'])
def test_a_link_nobody_has_is_made_again_for_the_next_client(admin_client, ana, beto, make, draft):
    """Fails if the next client opens a link with the name of the one it was written for."""
    assert name_in_link(_hand_over(admin_client, make(ana, **draft), beto)) == 'beto-gil'


def test_a_copy_made_for_another_client_takes_their_link(admin_client, ana, beto):
    """Fails if a copy shares the link of its original, or reaches the next client under the previous name."""
    original = _proposal(ana, status='sent', sent_at=SENT_AT)
    copied = duplicate_proposal(original)

    assert (name_in_link(copied.slug), copied.slug == original.slug) == ('ana-vega', False)
    assert name_in_link(_hand_over(admin_client, copied, beto)) == 'beto-gil'


@pytest.mark.parametrize(('make', 'shared'), [
    (_proposal, {'status': 'sent', 'sent_at': SENT_AT}),
    (_proposal, {'status': 'negotiating'}),
    (_proposal, {'status': 'expired', 'view_count': 1}),
    (_diagnostic, {'status': 'sent', 'initial_sent_at': SENT_AT}),
    (_diagnostic, {'status': 'negotiating'}),
    (_diagnostic, {'status': 'expired', 'view_count': 1}),
], ids=[
    'proposal-sent', 'proposal-taken-out-of-draft', 'proposal-opened',
    'diagnostic-sent', 'diagnostic-taken-out-of-draft', 'diagnostic-opened',
])
def test_a_link_somebody_may_have_keeps_working(admin_client, ana, beto, make, shared):
    """Fails if a change of client breaks a link that already left."""
    record = make(ana, **shared)

    assert name_in_link(record.slug) == 'ana-vega'
    assert _hand_over(admin_client, record, beto) == record.slug


@pytest.mark.parametrize('make', [_proposal, _diagnostic], ids=['proposal', 'diagnostic'])
def test_a_link_the_team_wrote_stays(admin_client, ana, beto, make):
    """Fails if a handle written on purpose, before or in the same save, gives way to the client name."""
    assert _hand_over(admin_client, make(ana, slug='tienda-navidad'), beto) == 'tienda-navidad'
    assert _hand_over(admin_client, make(ana), beto, slug='tienda-de-regalos') == 'tienda-de-regalos'


@pytest.mark.parametrize(('make', 'config'), [
    (_proposal, ProposalDefaultConfig), (_diagnostic, DiagnosticDefaultConfig),
], ids=['proposal', 'diagnostic'])
def test_the_next_link_is_made_like_any_other(admin_client, ana, beto, monkeypatch, make, config):
    """Fails if it skips the pattern of the team, keeps the old letters, or takes the link of another record."""
    config.objects.update_or_create(language='es', defaults={'default_slug_pattern': 'obra-{client_name}'})
    letters = iter(['kdtrmwbz', 'pqnvxcgh', 'kdtrmwbz', 'bcdfghjk'])
    monkeypatch.setattr(utils, '_random_slug_letters', lambda: next(letters))
    make(beto)
    record = make(ana)

    assert record.slug == 'obra-ana-vega-pqnvxcgh'
    assert _hand_over(admin_client, record, beto) == 'obra-beto-gil-bcdfghjk'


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


def _renamed_in_the_proposal(admin_client, ana):
    proposal = _proposal(ana)
    admin_client.patch(
        reverse('update-proposal', args=[proposal.pk]), {'client_name': 'Ana María Vega'}, format='json',
    )
    return proposal


def _renamed_in_clients(admin_client, ana):
    proposal = _proposal(ana)
    admin_client.patch(
        reverse('update-proposal-client', args=[ana.pk]), {'name': 'Ana María Vega'}, format='json',
    )
    return proposal


def _imported_under_another_name(admin_client, _ana):
    created = admin_client.post(reverse('create-proposal-from-json'), {
        'title': 'Tienda', 'client_name': 'Tienda Central', 'client_email': 'ana@example.com',
        'sections': {'general': {'clientName': 'Tienda Central'}},
    }, format='json')
    return BusinessProposal.objects.get(pk=created.data['id'])


def _regenerated_from_a_name_with_dots(_admin_client, ana):
    return _proposal(ana, client_name='Ana Vega S.A.S.', slug='ana-vega-s-a-s-kdtrmwbz')


def _made_without_a_name(_admin_client, _ana):
    return BusinessProposal.objects.create(title='Tienda')


@pytest.mark.parametrize(('make', 'link', 'name'), [
    (_renamed_in_the_proposal, 'ana-vega', 'Ana María Vega'),
    (_renamed_in_clients, 'ana-vega', 'Ana María Vega'),
    (_imported_under_another_name, 'tienda-central', 'Ana Vega'),
    (_regenerated_from_a_name_with_dots, 'ana-vega-s-a-s', 'Ana Vega S.A.S.'),
    (_made_without_a_name, 'propuesta', ''),
], ids=['renamed-in-the-proposal', 'renamed-in-clients', 'imported', 'name-with-dots', 'without-a-name'])
def test_a_link_with_letters_does_not_need_the_saved_name(admin_client, ana, beto, make, link, name):
    """Fails if the next client opens a link with another name, because the saved one no longer matches it."""
    proposal = make(admin_client, ana)
    proposal.refresh_from_db()
    assert (name_in_link(proposal.slug), proposal.client_name) == (link, name)

    assert name_in_link(_hand_over(admin_client, proposal, beto)) == 'beto-gil'


@pytest.mark.parametrize(('link', 'name'), [
    ('ana-vega-kdtrmwbz', 'Ana María Vega'), ('ana-vega-s-a-s-kdtrmwbz', 'Ana Vega S.A.S.'),
], ids=['renamed', 'name-with-dots'])
def test_a_diagnostic_with_letters_does_not_need_the_saved_name(admin_client, ana, beto, link, name):
    """Fails if the next client opens a diagnostic under another name, because the saved one no longer matches it."""
    diagnostic = _diagnostic(ana, slug=link, client_name=name)

    assert name_in_link(_hand_over(admin_client, diagnostic, beto)) == 'beto-gil'


@pytest.mark.parametrize('make', [_proposal, _diagnostic], ids=['proposal', 'diagnostic'])
def test_a_last_word_of_eight_letters_is_not_taken_for_random_ones(admin_client, ana, beto, make):
    """Fails if a link the team wrote is lost because its last word is as long as the letters of a new one."""
    assert _hand_over(admin_client, make(ana, slug='tienda-juguetes'), beto) == 'tienda-juguetes'


@pytest.mark.parametrize('make', [_proposal, _diagnostic], ids=['proposal', 'diagnostic'])
@pytest.mark.parametrize('link', ['ana-vega', 'ana-vega-kdtrmwbz'], ids=['written-by-the-team', 'with-letters'])
def test_a_client_with_the_same_name_keeps_the_link(admin_client, ana, make_client_profile, make, link):
    """Fails if a link that already names the next client gives way to another one."""
    namesake = make_client_profile(company='', first_name='Ana', last_name='Vega', email='ana.vega@example.com')

    assert _hand_over(admin_client, make(ana, slug=link), namesake) == link
