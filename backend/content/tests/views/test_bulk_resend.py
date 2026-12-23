"""A bulk resend counts what left, and says which proposals did not leave and why."""
from unittest.mock import patch

import pytest
from django.urls import reverse

from content.models import BusinessProposal, ProposalChangeLog
from content.services.proposal_service import ProposalService

pytestmark = pytest.mark.django_db

SMTP = 'content.services.email_delivery_service.EmailMessage.send'
PDF = 'content.services.proposal_pdf_service.ProposalPdfService.generate'


@pytest.fixture
def viewed(db):
    return BusinessProposal.objects.create(
        title='Portal', client_name='Ana', client_email='ana@acme.co', status='viewed',
        email_intro='Esta propuesta ordena la atención de Acme.',
    )


def resend(client, *proposals):
    payload = {'ids': [proposal.pk for proposal in proposals], 'action': 'resend'}
    return client.post(reverse('bulk-action'), payload, format='json').data


@patch.object(ProposalService, '_schedule_email_tasks')
@patch(PDF, return_value=b'%PDF proposal')
def test_an_email_that_failed_is_not_counted_as_sent(_pdf, _reminders, admin_client, viewed):
    # Bug caught: the failed one counts as done, and nobody writes to that client again.
    stayed = BusinessProposal.objects.create(
        title='App', client_name='Beto', client_email='beto@acme.co', status='sent',
        email_intro='Esta propuesta ordena la agenda de Beto.',
    )

    def transport(message, *args, **kwargs):
        if message.to == ['beto@acme.co']:
            raise ConnectionError('mail server down')
        return 1

    with patch(SMTP, autospec=True, side_effect=transport):
        result = resend(admin_client, viewed, stayed)

    assert result['affected'] == 1
    assert [(row['id'], row['title']) for row in result['not_sent']] == [(stayed.pk, 'App')]
    assert result['not_sent'][0]['detail'].startswith('No se pudo enviar el correo al cliente.')


@pytest.mark.parametrize(('changes', 'detail'), [
    ({'status': 'accepted'}, 'Está en estado «Aceptada»; en grupo sólo se re-envían las enviadas o vistas.'),
    ({'client_email': ''}, 'Falta el correo del cliente.'),
])
def test_a_proposal_left_out_is_named_with_the_reason(admin_client, viewed, mailoutbox, changes, detail):
    # Bug caught: the team selects it, nothing leaves, and nothing says so.
    BusinessProposal.objects.filter(pk=viewed.pk).update(**changes)

    result = resend(admin_client, viewed)

    assert result == {
        'affected': 0, 'action': 'resend', 'not_sent': [{'id': viewed.pk, 'title': 'Portal', 'detail': detail}],
    }
    assert mailoutbox == []


def test_an_unexpected_failure_asks_to_check_before_repeating(admin_client, viewed):
    # Bug caught: it fails with the email already delivered, the team repeats it, and the client gets it twice.
    with patch.object(ProposalService, 'resend_proposal', side_effect=RuntimeError('broken after the email')):
        result = resend(admin_client, viewed)

    assert result['affected'] == 0
    assert result['not_sent'][0]['detail'] == (
        'Falló el re-envío. Antes de repetirlo, revisa en su pestaña Correos si alcanzó a salir.'
    )


def test_a_bulk_resend_stays_in_the_activity_of_each_proposal(admin_client, viewed):
    # Bug caught: the activity shows a resend made one by one, but no trace of one made in a group.
    with patch.object(ProposalService, 'resend_proposal', return_value={'ok': True}):
        resend(admin_client, viewed)

    resent = ProposalChangeLog.objects.filter(proposal=viewed, change_type='resent')
    assert [entry.description for entry in resent] == ['Proposal re-sent to ana@acme.co.']
