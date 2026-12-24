"""An email that the team turned off stays off, and whoever sends it by hand is told why it did not leave."""
from decimal import Decimal

import pytest
from django.urls import reverse
from django.utils import timezone

from content.models import BusinessProposal, EmailLog, EmailTemplateConfig

pytestmark = pytest.mark.django_db

KEY = 'proposal_urgency'
SAVED = {'subject': 'Asunto propio', 'greeting': 'Buen día'}
FORMATS = {'/content_overrides/greeting': 'plain'}


@pytest.fixture
def switched_off():
    return EmailTemplateConfig.objects.create(
        template_key=KEY, content_overrides=dict(SAVED), is_active=False, text_formats=dict(FORMATS),
    )


@pytest.fixture
def discounted_proposal():
    return BusinessProposal.objects.create(
        title='Sitio web', client_name='Ana Cliente', client_email='ana@example.com', language='es',
        total_investment=Decimal('5000000'), currency='COP', status='sent', discount_percent=15,
        expires_at=timezone.now() + timezone.timedelta(days=10),
    )


@pytest.mark.parametrize(('sent', 'texts', 'is_active'), [
    ({'content_overrides': {'subject': 'Otro asunto'}}, {**SAVED, 'subject': 'Otro asunto'}, False),
    ({'is_active': True}, SAVED, True),
], ids=['one-text', 'only-the-switch'])
def test_what_does_not_come_stays_as_it_was_saved(admin_client, switched_off, sent, texts, is_active):
    """Fails if changing one text turns the email back on, or if the switch alone deletes the saved texts."""
    response = admin_client.put(f'/api/email-templates/{KEY}/', sent, format='json')

    assert response.status_code == 200
    switched_off.refresh_from_db()
    assert switched_off.content_overrides == texts
    assert switched_off.is_active is is_active
    assert switched_off.text_formats == FORMATS


def test_an_empty_text_goes_back_to_the_original_with_its_format(admin_client, switched_off):
    """Fails if a text that has a format cannot be emptied: the format pointed at nothing, and saving was refused."""
    sent = {'content_overrides': {'greeting': ''}, 'text_formats': FORMATS}

    response = admin_client.put(f'/api/email-templates/{KEY}/', sent, format='json')

    assert response.status_code == 200
    switched_off.refresh_from_db()
    assert switched_off.content_overrides == {'subject': 'Asunto propio'}
    assert switched_off.text_formats == {}
    assert switched_off.is_active is False


def test_restoring_the_texts_does_not_turn_the_email_back_on(admin_client, switched_off):
    """Fails if «Restaurar» starts sending again an email that the team had turned off."""
    response = admin_client.post(f'/api/email-templates/{KEY}/reset/')

    assert response.json() == {'status': 'reset', 'deleted': True, 'template_key': KEY, 'is_active': False}
    switched_off.refresh_from_db()
    assert switched_off.is_active is False
    assert switched_off.content_overrides == {}
    assert switched_off.text_formats == {}


@pytest.mark.parametrize(('template_key', 'view', 'sent', 'what'), [
    ('proposal_urgency', 'send-discount-offer', {}, 'El correo de la oferta de descuento'),
    ('proposal_documents_sent', 'send-documents-to-client', {'documents': ['commercial']}, 'El correo con documentos'),
], ids=['discount-offer', 'documents'])
def test_a_manual_send_says_that_its_email_is_off(
    admin_client, discounted_proposal, mailoutbox, template_key, view, sent, what,
):
    """Fails if the seller is told to try again when the email cannot leave until somebody turns it on."""
    EmailTemplateConfig.objects.create(template_key=template_key, is_active=False)

    response = admin_client.post(reverse(view, kwargs={'proposal_id': discounted_proposal.pk}), sent, format='json')

    assert response.status_code == 400
    assert response.json() == {
        'error': f'{what} está apagado en «Plantillas de Email». Enciéndelo ahí y vuelve a enviar.',
        'code': 'template_disabled',
    }
    assert mailoutbox == []
    assert not EmailLog.objects.exists()
