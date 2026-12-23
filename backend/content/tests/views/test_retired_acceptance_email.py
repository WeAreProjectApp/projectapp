"""The acceptance confirmation is retired: the panel stops offering it, and its past sends keep their name."""
import pytest
from django.urls import reverse

from content.models import EmailLog

pytestmark = pytest.mark.django_db

RETIRED = 'proposal_accepted_client'
NAME = 'Confirmación de Aceptación'


@pytest.fixture
def past_send(make_client_profile):
    """A confirmation that a client received while the app still sent it."""
    return EmailLog.objects.create(
        template_key=RETIRED,
        recipient='ana@example.com',
        subject='Ana, tu propuesta ha sido aceptada',
        status=EmailLog.Status.SENT,
        audience=EmailLog.Audience.CLIENT,
        client=make_client_profile(),
    )


def test_the_history_of_a_client_names_a_past_confirmation(admin_client, past_send):
    """Fails if the history of a client shows the internal key instead of the name."""
    response = admin_client.get(reverse('list-client-emails', args=[past_send.client_id]))

    assert [row['template_label'] for row in response.data['results']] == [NAME]


def test_the_emails_page_names_a_past_confirmation(admin_client, past_send):
    """Fails if Emails shows the internal key instead of the name, or loses its family."""
    response = admin_client.get(reverse('list-standalone-emails'), {'scope': 'all'})

    assert [row['id'] for row in response.data['results']] == [past_send.pk]
    assert response.data['results'][0]['template_label'] == NAME
    assert response.data['results'][0]['family_label'] == 'Propuestas'


def test_the_panel_no_longer_offers_it_for_editing(admin_client):
    """Fails if the team can still edit an email that nothing sends."""
    response = admin_client.get(reverse('email-template-list'))

    offered = {template['template_key'] for template in response.data}
    assert 'proposal_finished_client' in offered
    assert RETIRED not in offered


def test_the_preview_of_a_proposal_refuses_it(admin_client, sent_proposal):
    """Fails if a proposal still draws a preview of an email that nothing sends."""
    response = admin_client.post(
        reverse('preview-proposal-email', args=[sent_proposal.pk]), {'template_key': RETIRED}, format='json',
    )

    assert response.status_code == 400
    assert response.data['error'] == f'template_key inválido: {RETIRED}'
