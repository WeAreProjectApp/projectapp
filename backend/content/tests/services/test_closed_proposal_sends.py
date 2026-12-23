"""A proposal that its client already answered is never sent again as if it were still open."""
from datetime import timedelta
from unittest.mock import patch

import pytest
from django.urls import reverse
from django.utils import timezone

from content.api_errors import ProposalActionError
from content.models import BusinessProposal, Document
from content.services.proposal_service import ProposalService

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def _stub_pdf_and_reminders():
    with (
        patch('content.services.proposal_pdf_service.ProposalPdfService.generate', return_value=b'%PDF proposal'),
        patch.object(ProposalService, '_schedule_email_tasks'),
    ):
        yield


def make(title, status, **extra):
    return BusinessProposal.objects.create(
        title=title, status=status, client_name='Acme', client_email='ana@acme.co',
        email_intro='Esta propuesta ordena la atención de Acme.', **extra,
    )


@pytest.mark.parametrize('status', ['accepted', 'rejected', 'finished', 'negotiating'])
@pytest.mark.parametrize('send', [ProposalService.send_proposal, ProposalService.resend_proposal])
def test_a_single_send_never_takes_a_proposal_back_to_sent(mailoutbox, send, status):
    # Bug caught: the assistant sends an accepted proposal again, and the panel shows it as waiting for an answer.
    proposal = make('Portal', status)

    with pytest.raises(ProposalActionError, match='ya no se envía al cliente'):
        send(proposal)

    proposal.refresh_from_db()
    assert proposal.status == status
    assert not Document.objects.filter(source_proposal=proposal).exists()
    assert mailoutbox == []


def send_with_a_draft(proposal):
    return ProposalService.send_multi_proposals([proposal, make('App', 'draft')])


@pytest.mark.parametrize('send', [ProposalService.send_proposal, ProposalService.resend_proposal, send_with_a_draft])
def test_a_proposal_closed_after_it_was_read_is_not_sent(mailoutbox, send):
    # Bug caught: the client rejects it while the seller sends, and the older reading sends it as still open.
    proposal = make('Portal', 'viewed')
    BusinessProposal.objects.filter(pk=proposal.pk).update(status='rejected')

    with pytest.raises(ProposalActionError, match='ya no se envía al cliente'):
        send(proposal)

    proposal.refresh_from_db()
    assert proposal.status == 'rejected'
    assert not Document.objects.filter(source_proposal=proposal).exists()
    assert mailoutbox == []


@pytest.mark.parametrize('status', ['accepted', 'rejected', 'finished'])
def test_a_joint_send_is_rejected_whole_when_one_proposal_is_closed(mailoutbox, status):
    # Bug caught: started from an accepted proposal past its date, the joint send takes it back to "viewed".
    closed = make('Portal', status, expires_at=timezone.now() - timedelta(days=1), view_count=3)
    draft = make('App', 'draft')

    with pytest.raises(ProposalActionError, match='La propuesta «Portal»'):
        ProposalService.send_multi_proposals([closed, draft])

    closed.refresh_from_db()
    draft.refresh_from_db()
    assert (closed.status, draft.status) == (status, 'draft')
    assert mailoutbox == []


def test_a_negotiation_past_its_date_goes_in_a_joint_send_without_changing(mailoutbox):
    # Bug caught: its old date takes it back to "viewed", and the negotiation is lost.
    deadline = timezone.now() - timedelta(days=1)
    negotiation = make('Portal', 'negotiating', expires_at=deadline, view_count=3)
    draft = make('App', 'draft')

    result = ProposalService.send_multi_proposals([negotiation, draft])

    negotiation.refresh_from_db()
    assert (negotiation.status, negotiation.expires_at) == ('negotiating', deadline)
    assert result['transitions'] == {negotiation.pk: 'resent', draft.pk: 'sent'}
    assert len(mailoutbox) == 1


def test_a_joint_send_keeps_a_status_that_changed_after_it_was_read(mailoutbox):
    # Bug caught: the client starts negotiating while the seller sends, and the older reading overwrites it.
    proposal = make('Portal', 'viewed', expires_at=timezone.now() - timedelta(days=1), view_count=3)
    draft = make('App', 'draft')
    BusinessProposal.objects.filter(pk=proposal.pk).update(status='negotiating')

    ProposalService.send_multi_proposals([proposal, draft])

    proposal.refresh_from_db()
    assert proposal.status == 'negotiating'
    assert len(mailoutbox) == 1


@pytest.mark.parametrize(('status', 'label'), [('accepted', 'Aceptada'), ('rejected', 'Rechazada')])
def test_a_closed_proposal_receives_no_discount_offer(admin_client, mailoutbox, status, label):
    # Bug caught: a client that already accepted is told that the proposal is about to expire.
    closed = make('Portal', status, discount_percent=15)

    response = admin_client.post(reverse('send-discount-offer', args=[closed.pk]), format='json')

    assert response.status_code == 400
    assert response.data['error'] == f'La propuesta está en estado «{label}» y ya no recibe ofertas.'
    assert mailoutbox == []
