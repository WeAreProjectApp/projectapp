"""A proposal that changes hands lets go of who signed for its previous client."""

import uuid

import pytest
from django.urls import reverse

from content.models import (
    BusinessProposal,
    EmailAttachmentSnapshot,
    EmailBody,
    EmailDeliverySnapshot,
    EmailLog,
    EntityHistory,
    ProposalContractSnapshot,
)

pytestmark = pytest.mark.django_db

SIGNER = {'client_full_name': 'Ana Vega', 'client_cedula': '52.111.222', 'client_email': 'ana@example.com'}
COMPANY = {'contractor_full_name': 'Project App S.A.S.', 'contract_city': 'Medellín'}


@pytest.fixture
def ana(make_client_profile):
    return make_client_profile(company='', first_name='Ana', last_name='Vega', email='ana@example.com')


@pytest.fixture
def beto(make_client_profile):
    return make_client_profile(company='', first_name='Beto', last_name='Gil', email='beto@example.com')


@pytest.fixture
def ana_proposal(ana):
    return BusinessProposal.objects.create(
        title='Tienda', client=ana, client_name='Ana Vega', client_email='ana@example.com',
        status='negotiating', contract_params={**SIGNER, **COMPANY},
    )


def _move(admin_client, proposal, client):
    return admin_client.patch(reverse('update-proposal', args=[proposal.pk]), {'client_id': client.pk}, format='json')


def _outcome(admin_client, proposal):
    """What the panel is told before anybody saves another client."""
    return admin_client.get(reverse('retrieve-proposal', args=[proposal.pk])).data['contract_signer_on_client_change']


def _email_with(proposal, filename, kind, **log):
    """An email of the proposal and its attachment, as the delivery gateway records them."""
    snapshot = EmailDeliverySnapshot.objects.create(
        delivery_id=uuid.uuid4(), template_key='proposal_documents_sent', classification='client',
        body=EmailBody.objects.create(text='Documentos'),
    )
    EmailAttachmentSnapshot.objects.create(
        snapshot=snapshot, file=filename, filename=filename, sha256='0' * 64, business_kind=kind,
    )
    EmailLog.objects.create(
        proposal=proposal, template_key='proposal_documents_sent', recipient='ana@example.com',
        snapshot=snapshot, **log,
    )


def test_the_next_client_is_asked_for_their_own_data(admin_client, ana_proposal, beto):
    """Fails if the contract of the new client can be printed with the ID of the previous one."""
    assert _outcome(admin_client, ana_proposal) == 'ask_again'

    response = _move(admin_client, ana_proposal, beto)

    assert response.status_code == 200
    assert response.data['contract_params'] == COMPANY
    assert response.data['contract_signer_on_client_change'] == ''
    ana_proposal.refresh_from_db()
    assert ana_proposal.client_id == beto.pk
    assert ana_proposal.contract_params == COMPANY


def test_content_from_json_for_another_client_asks_too(admin_client, ana_proposal, beto):
    """Fails if pasting the content of another client keeps who signed for the previous one."""
    payload = {
        'title': 'Tienda', 'client_name': 'Beto Gil', 'client_email': 'beto@example.com',
        'sections': {'general': {'clientName': 'Beto Gil'}},
    }

    response = admin_client.put(reverse('update-proposal-from-json', args=[ana_proposal.pk]), payload, format='json')

    assert response.status_code == 200
    ana_proposal.refresh_from_db()
    assert ana_proposal.client_id == beto.pk
    assert ana_proposal.contract_params == COMPANY


def test_the_history_keeps_what_left_the_contract(admin_client, ana_proposal, beto):
    """Fails if the data is gone for good, or if the log of the proposal repeats it."""
    _move(admin_client, ana_proposal, beto)

    revision = EntityHistory.objects.get(entity_type='proposal', object_id=ana_proposal.pk).entries.first()
    before = {row['field']: row['old'] for row in revision.changes if row['field'].startswith('contract_params.')}
    assert before == {f'contract_params.{key}': value for key, value in SIGNER.items()}
    entry = ana_proposal.change_logs.get(field_name='contract_params')
    assert entry.description.startswith('Contrato: se sacaron')
    assert (entry.old_value, entry.new_value) == ('', '')


@pytest.mark.parametrize(('filename', 'kind'), [
    ('Contrato_Desarrollo_Software_Tienda.pdf', 'contract'),
    ('Contrato_Producto_Software_Tienda.pdf', 'formalization_contract_product'),
], ids=['by-hand', 'formalization'])
def test_a_contract_that_was_sent_keeps_who_signs(admin_client, ana_proposal, beto, filename, kind):
    """Fails if a change of client rewrites a contract the previous one already received."""
    _email_with(ana_proposal, filename, kind)
    assert _outcome(admin_client, ana_proposal) == 'kept'

    _move(admin_client, ana_proposal, beto)

    ana_proposal.refresh_from_db()
    assert ana_proposal.client_id == beto.pk
    assert ana_proposal.contract_params == {**SIGNER, **COMPANY}
    assert not ana_proposal.change_logs.filter(field_name='contract_params').exists()


@pytest.mark.parametrize('email', [
    {'filename': 'Borrador_Contrato_Tienda.pdf', 'kind': 'contract'},
    {'filename': 'Propuesta_Comercial_Tienda.pdf', 'kind': 'proposal'},
    {'filename': 'Contrato_Desarrollo_Software_Tienda.pdf', 'kind': 'contract', 'status': 'failed'},
], ids=['draft', 'proposal', 'failed'])
def test_an_email_without_a_final_contract_does_not_keep_the_signer(admin_client, ana_proposal, email):
    """Fails if a draft, which goes out with its data blank, ties the next contract to the previous client."""
    _email_with(ana_proposal, **email)

    assert _outcome(admin_client, ana_proposal) == 'ask_again'


@pytest.mark.parametrize('email', [
    {'template_key': 'proposal_documents_sent'},
    {'template_key': 'proposal_formalization', 'status': 'failed', 'metadata': {'delivery_status': 'unknown'}},
], ids=['attachments-not-recorded', 'delivery-unknown'])
def test_a_contract_that_may_have_been_received_keeps_the_signer(admin_client, ana_proposal, email):
    """Fails if a delivery nobody can rule out counts as a contract that never left."""
    EmailLog.objects.create(proposal=ana_proposal, recipient='ana@example.com', **email)

    assert _outcome(admin_client, ana_proposal) == 'kept'


@pytest.mark.parametrize('status', ['accepted', 'finished'])
def test_a_closed_deal_keeps_who_signed(admin_client, ana_proposal, beto, status):
    """Fails if a proposal that was already agreed loses who signed it."""
    BusinessProposal.objects.filter(pk=ana_proposal.pk).update(status=status)

    _move(admin_client, ana_proposal, beto)

    ana_proposal.refresh_from_db()
    assert ana_proposal.client_id == beto.pk
    assert ana_proposal.contract_params == {**SIGNER, **COMPANY}


def test_the_first_client_of_a_proposal_keeps_what_was_typed(admin_client, ana):
    """Fails if an old proposal loses its contract data when its own client is registered."""
    proposal = BusinessProposal.objects.create(
        title='Tienda', client_name='Ana Vega', client_email='ana@example.com',
        contract_params={**SIGNER, **COMPANY},
    )

    _move(admin_client, proposal, ana)

    proposal.refresh_from_db()
    assert proposal.client_id == ana.pk
    assert proposal.contract_params == {**SIGNER, **COMPANY}


def test_a_saved_contract_of_the_previous_client_does_not_come_back(admin_client, ana_proposal, beto):
    """Fails if restoring an older version puts the previous client's ID on the new one's contract."""
    saved = ProposalContractSnapshot.objects.create(
        proposal=ana_proposal, payload={'contract_params': {**SIGNER, **COMPANY}, 'documents': []},
        actor_label='Admin', source='panel', change_note='Separar', from_modality='single', to_modality='split',
    )
    _move(admin_client, ana_proposal, beto)

    response = admin_client.post(reverse('preview-contract-change', args=[ana_proposal.pk]), {
        'snapshot_id': saved.pk, 'change_note': 'Volver a la versión anterior',
    }, format='json')

    assert response.status_code == 409
    assert response.data['code'] == 'PREVIOUS_CLIENT_SNAPSHOT'


def test_the_proposals_of_a_client_say_it_in_their_rows(admin_client, ana, ana_proposal):
    """Fails if moving a proposal from the clients page cannot say what happens to its contract."""
    BusinessProposal.objects.create(title='Sin contrato', client=ana, client_name='Ana Vega')

    rows = admin_client.get(reverse('retrieve-proposal-client', args=[ana.pk])).data['proposals']

    assert {row['title']: row['contract_signer_on_client_change'] for row in rows} == {
        'Tienda': 'ask_again', 'Sin contrato': '',
    }


def test_the_public_page_does_not_say_it(api_client, ana_proposal):
    response = api_client.get(reverse('retrieve-public-proposal', args=[ana_proposal.uuid]))

    assert response.data['title'] == 'Tienda'
    assert 'contract_signer_on_client_change' not in response.data
