"""Updating a proposal from JSON leaves its client and its contact alone unless the JSON asks."""

import pytest
from django.urls import reverse

from accounts.models import Deliverable, Project, UserProfile
from content.mcp import proposal_tools
from content.mcp.protocol import ToolError
from content.models import BusinessProposal, ProposalSection

pytestmark = pytest.mark.django_db

OWN_CONTACT = {'client_email': 'compras@example.com', 'client_phone': '+57 300 111 1111'}


@pytest.fixture
def ana(make_client_profile):
    return make_client_profile(
        company='', first_name='Ana', last_name='Vega', email='ana@example.com', phone='+57 300 999 9999',
    )


@pytest.fixture
def beto(make_client_profile):
    return make_client_profile(company='', first_name='Beto', last_name='Gil', email='beto@example.com')


@pytest.fixture
def ana_proposal(ana):
    """Ana's proposal with a contact the team wrote for this proposal only."""
    proposal = BusinessProposal.objects.create(
        title='Tienda', client=ana, client_name='Ana Vega, Compras', **OWN_CONTACT,
    )
    ProposalSection.objects.create(
        proposal=proposal, section_type='greeting', title='Saludo', order=0,
        content_json={'clientName': 'Equipo de compras'},
    )
    return proposal


@pytest.fixture
def running_proposal(ana_proposal, ana):
    """The same proposal once it became a project."""
    project = Project.objects.create(name='Tienda', client=ana.user)
    ana_proposal.deliverable = Deliverable.objects.create(
        project=project, title='Tienda', category=Deliverable.CATEGORY_OTHER, uploaded_by=ana.user,
    )
    ana_proposal.save(update_fields=['deliverable'])
    return ana_proposal


def _payload(name='Beto Gil', **fields):
    return {'title': 'Tienda nueva', 'client_name': name, 'sections': {'general': {'clientName': name}}, **fields}


def _by_panel(admin_client, proposal, payload):
    url = reverse('update-proposal-from-json', args=[proposal.pk])
    return admin_client.put(url, payload, format='json').data


def _by_assistant(admin_client, proposal, payload):
    return proposal_tools.update_proposal({'proposal_id': proposal.pk, **payload})


@pytest.mark.parametrize('update', [_by_panel, _by_assistant], ids=['panel', 'assistant'])
@pytest.mark.parametrize('sent', [OWN_CONTACT, {}], ids=['repeated', 'left-out'])
def test_contact_written_on_the_proposal_stays(admin_client, ana_proposal, ana, update, sent):
    """Fails if new content sends the proposal to another address, or to a client made up from it."""
    clients = UserProfile.objects.count()

    update(admin_client, ana_proposal, _payload(**sent))

    ana_proposal.refresh_from_db()
    assert ana_proposal.title == 'Tienda nueva'
    assert ana_proposal.client_id == ana.pk
    assert ana_proposal.client_name == 'Ana Vega, Compras'
    assert ana_proposal.client_email == 'compras@example.com'
    assert ana_proposal.client_phone == '+57 300 111 1111'
    assert UserProfile.objects.count() == clients


def test_address_of_a_client_without_one_is_not_erased(admin_client, make_client_profile):
    """Fails if the only address the proposal had is lost with the first new content."""
    client = make_client_profile(email='cliente_9@temp.example.com')
    proposal = BusinessProposal.objects.create(
        title='Tienda', client=client, client_name='Ana', client_email='compras@example.com',
    )

    _by_assistant(admin_client, proposal, _payload())

    proposal.refresh_from_db()
    assert proposal.title == 'Tienda nueva'
    assert proposal.client_email == 'compras@example.com'


def test_repeating_the_address_with_another_name_says_who_keeps_it(admin_client, ana_proposal):
    """Fails if the JSON of another client is applied over a copy without a word."""
    data = _by_panel(admin_client, ana_proposal, _payload('Beto Gil', client_email='COMPRAS@example.com'))

    assert data['warnings'] == [
        'La propuesta sigue a nombre de Ana Vega. Para pasarla a Beto Gil, cámbiale el cliente en la edición.',
    ]
    ana_proposal.refresh_from_db()
    assert ana_proposal.client_email == 'compras@example.com'


@pytest.mark.parametrize(
    'name', ['ana  vega', 'Ana Vega, Compras', 'equipo de compras'], ids=['client', 'proposal', 'greeting'],
)
def test_a_name_the_proposal_already_uses_gives_no_warning(admin_client, ana_proposal, name):
    """Fails if importing back the proposal's own export warns, or drops the name written on it."""
    data = _by_panel(admin_client, ana_proposal, _payload(name, **OWN_CONTACT))

    assert data['title'] == 'Tienda nueva'
    assert data['client_name'] == 'Ana Vega, Compras'
    assert 'warnings' not in data


def test_address_of_another_client_moves_a_proposal_without_project(admin_client, ana_proposal, beto):
    data = _by_panel(admin_client, ana_proposal, _payload(client_email='beto@example.com'))

    ana_proposal.refresh_from_db()
    assert ana_proposal.client_id == beto.pk
    assert ana_proposal.client_name == 'Beto Gil'
    assert ana_proposal.client_email == 'beto@example.com'
    assert 'warnings' not in data


def test_the_client_a_proposal_moves_to_keeps_its_own_name(admin_client, ana_proposal, make_client_profile):
    """Fails if the contact named in the JSON changes how the team and the client see that record."""
    acme = make_client_profile(company='', first_name='Acme', last_name='', email='info@example.com')

    _by_panel(admin_client, ana_proposal, _payload('Laura Gómez', client_email='info@example.com'))

    acme.user.refresh_from_db()
    ana_proposal.refresh_from_db()
    assert ana_proposal.client_id == acme.pk
    assert acme.user.get_full_name() == 'Acme'
    assert ana_proposal.client_name == 'Acme'


@pytest.mark.parametrize('address', ['beto@example.com', 'nuevo@example.com'], ids=['known', 'new'])
def test_the_next_client_does_not_get_the_phone_of_the_previous_one(admin_client, ana_proposal, beto, address):
    """Fails if the phone the JSON tab fills in ends up on the record of somebody else."""
    phone_from_the_proposal = ana_proposal.client_phone

    _by_panel(admin_client, ana_proposal, _payload(client_email=address, client_phone=phone_from_the_proposal))

    ana_proposal.refresh_from_db()
    assert ana_proposal.client.user.email == address
    assert ana_proposal.client.phone == ''
    assert ana_proposal.client_phone == ''


def test_the_next_client_gets_the_phone_the_json_brings(admin_client, ana_proposal, beto):
    _by_panel(admin_client, ana_proposal, _payload(client_email='beto@example.com', client_phone='+57 311 222 2222'))

    beto.refresh_from_db()
    assert beto.phone == '+57 311 222 2222'
    ana_proposal.refresh_from_db()
    assert ana_proposal.client_phone == '+57 311 222 2222'


def test_the_phone_still_completes_the_record_of_the_same_client(admin_client, ana_proposal, ana):
    """Fails if the address on the client's own record is taken for somebody else's."""
    ana.phone = ''
    ana.save(update_fields=['phone'])

    _by_panel(
        admin_client, ana_proposal, _payload(client_email='ana@example.com', client_phone=ana_proposal.client_phone),
    )

    ana.refresh_from_db()
    assert ana.phone == '+57 300 111 1111'
    ana_proposal.refresh_from_db()
    assert ana_proposal.client_id == ana.pk
    assert ana_proposal.client_phone == '+57 300 111 1111'


def test_a_proposal_without_a_client_hands_its_phone_to_the_one_it_takes(admin_client):
    """Fails if an old proposal loses the only phone it had when its client is created."""
    proposal = BusinessProposal.objects.create(title='Tienda', client_name='Ana Vega', **OWN_CONTACT)

    _by_panel(admin_client, proposal, _payload('Ana Vega', **OWN_CONTACT))

    proposal.refresh_from_db()
    assert proposal.client.user.email == 'compras@example.com'
    assert proposal.client.phone == '+57 300 111 1111'


@pytest.mark.parametrize('asks_for', ['known-address', 'new-address', 'client-id'])
def test_a_proposal_with_a_project_refuses_another_client(admin_client, running_proposal, ana, beto, asks_for):
    """Fails if the proposal leaves its project, or if the refused address becomes a client."""
    sent = {
        'known-address': {'client_email': 'beto@example.com'},
        'new-address': {'client_email': 'nuevo@example.com'},
        'client-id': {'client_id': beto.pk},
    }[asks_for]
    clients = UserProfile.objects.count()

    data = _by_panel(admin_client, running_proposal, _payload(**sent))

    assert data['code'] == 'proposal_has_project'
    assert 'Cambiar cliente en Proyectos' in data['error']
    running_proposal.refresh_from_db()
    assert running_proposal.client_id == ana.pk
    assert running_proposal.title == 'Tienda'
    assert UserProfile.objects.count() == clients


def test_the_assistant_gets_the_same_refusal(admin_client, running_proposal, ana, beto):
    with pytest.raises(ToolError, match='Cambiar cliente en Proyectos'):
        _by_assistant(admin_client, running_proposal, _payload(client_id=beto.pk))

    running_proposal.refresh_from_db()
    assert running_proposal.client_id == ana.pk
    assert running_proposal.title == 'Tienda'


def test_a_proposal_with_a_project_still_takes_new_content(admin_client, running_proposal, ana):
    """Fails if the freeze also stops an import that keeps the client."""
    data = _by_panel(admin_client, running_proposal, _payload(**OWN_CONTACT))

    assert data['title'] == 'Tienda nueva'
    running_proposal.refresh_from_db()
    assert running_proposal.client_id == ana.pk
    assert running_proposal.client_email == 'compras@example.com'
