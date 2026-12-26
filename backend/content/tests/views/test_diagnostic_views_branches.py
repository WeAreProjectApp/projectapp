"""Branch tests for content/views/diagnostic.py — simple endpoints and error branches."""

from smtplib import SMTPRecipientsRefused, SMTPServerDisconnected
from unittest.mock import patch

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from accounts.models import UserProfile
from content.models import DiagnosticAttachment, EmailLog, EmailTemplateConfig, WebAppDiagnostic
from content.services import diagnostic_service

SMTP = 'content.services.email_delivery_service.EmailMessage.send'
# What the mail library raises when the server takes too long to say that it has the message.
UNANSWERED = SMTPServerDisconnected('Connection unexpectedly closed: The read operation timed out')

# -- send actions: saved before the email leaves, given back if it does not ----


@pytest.mark.django_db
@patch(
    'content.services.diagnostic_email_service.DiagnosticEmailService.send_initial_to_client',
    return_value=False,
)
def test_an_email_that_does_not_leave_keeps_the_status(
    _mock_send, admin_client, diagnostic,  # noqa: PT019
):
    response = admin_client.post(f'/api/diagnostics/{diagnostic.id}/send-initial/', {}, format='json')

    assert response.status_code == 200
    assert response.json()['email_ok'] is False
    diagnostic.refresh_from_db()
    assert diagnostic.status == WebAppDiagnostic.Status.DRAFT
    assert diagnostic.initial_sent_at is None


@pytest.mark.django_db
@patch(
    'content.services.diagnostic_email_service.DiagnosticEmailService.send_final_to_client',
    return_value=False,
)
def test_a_final_email_that_does_not_leave_gives_back_the_negotiation(
    _mock_send, admin_client, diagnostic,  # noqa: PT019
):
    # Bug caught: it stays as sent with a final date, and the button to send it is gone.
    diagnostic_service.transition_status(diagnostic, WebAppDiagnostic.Status.SENT)
    diagnostic_service.transition_status(diagnostic, WebAppDiagnostic.Status.NEGOTIATING)

    response = admin_client.post(f'/api/diagnostics/{diagnostic.id}/send-final/', {}, format='json')

    assert response.status_code == 200
    assert response.json()['email_delivery']['reason'] == 'send_failed'
    diagnostic.refresh_from_db()
    assert diagnostic.status == WebAppDiagnostic.Status.NEGOTIATING
    assert diagnostic.final_sent_at is None
    assert diagnostic.change_logs.filter(description__startswith='El correo no salió').count() == 1


@pytest.mark.django_db
@pytest.mark.parametrize(('kind', 'before'), [
    ('initial', []),
    ('final', [WebAppDiagnostic.Status.SENT, WebAppDiagnostic.Status.NEGOTIATING]),
], ids=['initial', 'final'])
def test_a_send_without_an_answer_stays_as_sent_and_says_that_nobody_knows(
    kind, before, admin_client, client, diagnostic,
):
    # Bug caught: the client may have the email, its link does not open, and the seller is told to send it again.
    for status in before:
        diagnostic_service.transition_status(diagnostic, status)

    with patch(SMTP, side_effect=UNANSWERED):
        response = admin_client.post(f'/api/diagnostics/{diagnostic.id}/send-{kind}/', {}, format='json')

    delivery = response.json()['email_delivery']
    assert (delivery['ok'], delivery['reason']) == (False, 'unconfirmed')
    assert 'no sabemos si el correo salió' in delivery['detail']
    diagnostic.refresh_from_db()
    assert diagnostic.status == WebAppDiagnostic.Status.SENT
    assert getattr(diagnostic, f'{kind}_sent_at') is not None
    assert client.get(f'/api/diagnostics/public/{diagnostic.uuid}/').status_code == 200


@pytest.mark.django_db
def test_a_resend_without_an_answer_does_not_ask_to_repeat_it(admin_client, diagnostic):
    # Bug caught: the notice says that it was not resent, and the client receives one more with every try.
    diagnostic_service.transition_status(diagnostic, WebAppDiagnostic.Status.SENT)

    with patch(SMTP, side_effect=UNANSWERED):
        response = admin_client.post(
            f'/api/diagnostics/{diagnostic.id}/send-initial/', {'resend': True}, format='json',
        )

    delivery = response.json()['email_delivery']
    assert delivery['reason'] == 'unconfirmed'
    assert 'Inténtalo de nuevo' not in delivery['detail']


@pytest.mark.django_db
def test_a_send_without_an_answer_is_recorded_as_unconfirmed(admin_client, diagnostic):
    # Bug caught: the activity or the emails say later that it did not leave, and someone else sends it again.
    with patch(SMTP, side_effect=UNANSWERED):
        admin_client.post(f'/api/diagnostics/{diagnostic.id}/send-initial/', {}, format='json')

    emails = admin_client.get(f'/api/diagnostics/{diagnostic.id}/email/history/').json()['results']
    activity = ' '.join(diagnostic.change_logs.values_list('description', flat=True))
    assert [recipient['error_message'] for email in emails for recipient in email['to_recipients']] == [
        'El servidor de correo no contestó: no sabemos si el correo salió.',
    ]
    assert 'no sabemos si el correo salió' in activity
    assert 'vuelve a como estaba' not in activity


@pytest.mark.django_db
@pytest.mark.parametrize('answer', [
    {'return_value': 0},
    # How a long wait ends while still connecting, before the message is handed over.
    {'side_effect': TimeoutError('timed out')},
    {'side_effect': ConnectionRefusedError('refused')},
    {'side_effect': SMTPRecipientsRefused({'diag@example.com': (550, b'unknown')})},
], ids=['nothing-taken', 'no-connection', 'server-down', 'address-refused'])
def test_a_send_that_did_not_leave_goes_back_to_draft(answer, admin_client, diagnostic):
    # Bug caught: the panel says that it was delivered, or to ask the client for an email that never left.
    with patch(SMTP, **answer):
        response = admin_client.post(f'/api/diagnostics/{diagnostic.id}/send-initial/', {}, format='json')

    delivery = response.json()['email_delivery']
    diagnostic.refresh_from_db()
    assert (delivery['ok'], delivery['reason']) == (False, 'send_failed')
    assert diagnostic.status == WebAppDiagnostic.Status.DRAFT
    assert EmailLog.objects.get().status == EmailLog.Status.FAILED


@pytest.mark.django_db
def test_a_client_without_an_address_is_left_as_sent_and_told_so(admin_client, diagnostic, mailoutbox):
    # Bug caught: the panel announces a delivery that never happened, or the link can never be shared.
    user = diagnostic.client.user
    user.email = f'cliente-1{UserProfile.PLACEHOLDER_EMAIL_DOMAIN}'
    user.save(update_fields=['email'])

    response = admin_client.post(f'/api/diagnostics/{diagnostic.id}/send-initial/', {}, format='json')

    assert response.status_code == 200
    assert response.json()['email_delivery'] == {
        'ok': False,
        'reason': 'placeholder_email',
        'detail': 'El cliente no tiene correo: compártele el enlace.',
    }
    diagnostic.refresh_from_db()
    assert diagnostic.status == WebAppDiagnostic.Status.SENT
    assert mailoutbox == []


@pytest.mark.django_db
def test_a_resend_repeats_the_email_without_touching_the_status(admin_client, diagnostic, mailoutbox):
    # Bug caught: «Re-enviar al cliente» always answers 400.
    diagnostic_service.transition_status(diagnostic, WebAppDiagnostic.Status.SENT)
    first_sent_at = diagnostic.initial_sent_at

    response = admin_client.post(
        f'/api/diagnostics/{diagnostic.id}/send-initial/', {'resend': True}, format='json',
    )

    assert response.status_code == 200
    assert response.json()['email_delivery']['ok'] is True
    assert [message.to for message in mailoutbox] == [['diag@example.com']]
    diagnostic.refresh_from_db()
    assert diagnostic.status == WebAppDiagnostic.Status.SENT
    assert diagnostic.initial_sent_at == first_sent_at


@pytest.mark.django_db
def test_a_resend_after_the_final_repeats_the_final(admin_client, diagnostic, mailoutbox):
    # Bug caught: a client who already has the price gets the first email again.
    for status in (
        WebAppDiagnostic.Status.SENT,
        WebAppDiagnostic.Status.NEGOTIATING,
        WebAppDiagnostic.Status.SENT,
    ):
        diagnostic_service.transition_status(diagnostic, status)
    url = f'/api/diagnostics/{diagnostic.id}'

    refused = admin_client.post(f'{url}/send-initial/', {'resend': True}, format='json')
    repeated = admin_client.post(f'{url}/send-final/', {'resend': True}, format='json')

    assert refused.status_code == 400
    assert repeated.json()['email_delivery']['ok'] is True
    assert len(mailoutbox) == 1
    assert 'tu diagnóstico está listo' in mailoutbox[0].subject


@pytest.mark.django_db
@pytest.mark.parametrize(('already_sent', 'body'), [
    (True, {}),
    (False, {'resend': True}),
], ids=['send-on-sent', 'resend-on-draft'])
def test_a_send_that_does_not_fit_the_status_is_refused(
    admin_client, diagnostic, mailoutbox, already_sent, body,
):
    # Bug caught: a second tab sends the same diagnostic again, or a resend sends one that never left.
    if already_sent:
        diagnostic_service.transition_status(diagnostic, WebAppDiagnostic.Status.SENT)

    response = admin_client.post(f'/api/diagnostics/{diagnostic.id}/send-initial/', body, format='json')

    assert response.status_code == 400
    assert response.json()['code'] == 'invalid_transition'
    assert mailoutbox == []


@pytest.mark.django_db
def test_a_switched_off_final_email_is_refused_and_nothing_changes(
    admin_client, diagnostic, mailoutbox,
):
    diagnostic_service.transition_status(diagnostic, WebAppDiagnostic.Status.SENT)
    diagnostic_service.transition_status(diagnostic, WebAppDiagnostic.Status.NEGOTIATING)
    EmailTemplateConfig.objects.create(template_key='diagnostic_final_sent', is_active=False)

    response = admin_client.post(f'/api/diagnostics/{diagnostic.id}/send-final/', {}, format='json')

    assert response.status_code == 400
    assert response.json()['code'] == 'template_disabled'
    diagnostic.refresh_from_db()
    assert diagnostic.status == WebAppDiagnostic.Status.NEGOTIATING
    assert len(mailoutbox) == 0


@pytest.mark.django_db
def test_the_final_email_uses_the_greeting_saved_in_the_panel(
    admin_client, diagnostic, mailoutbox,
):
    diagnostic_service.transition_status(diagnostic, WebAppDiagnostic.Status.SENT)
    diagnostic_service.transition_status(diagnostic, WebAppDiagnostic.Status.NEGOTIATING)
    EmailTemplateConfig.objects.create(
        template_key='diagnostic_final_sent', content_overrides={'greeting': 'Buen día'},
    )

    response = admin_client.post(f'/api/diagnostics/{diagnostic.id}/send-final/', {}, format='json')

    assert response.status_code == 200
    assert mailoutbox[0].body.startswith('Buen día,')
    assert "Inversión: $ 1'000.000 COP" in mailoutbox[0].body
    diagnostic.refresh_from_db()
    assert diagnostic.status == WebAppDiagnostic.Status.SENT


# -- list_diagnostic_sections ------------------------------------------------


@pytest.mark.django_db
def test_list_diagnostic_sections_returns_200(admin_client, diagnostic):
    response = admin_client.get(f'/api/diagnostics/{diagnostic.id}/sections/')
    assert response.status_code == 200
    assert isinstance(response.json(), list)


@pytest.mark.django_db
def test_list_diagnostic_sections_returns_eight_entries(admin_client, diagnostic):
    response = admin_client.get(f'/api/diagnostics/{diagnostic.id}/sections/')
    assert len(response.json()) == 8


# -- delete_diagnostic -------------------------------------------------------


@pytest.mark.django_db
def test_delete_diagnostic_returns_204(admin_client, diagnostic):
    diagnostic_id = diagnostic.id
    response = admin_client.delete(f'/api/diagnostics/{diagnostic_id}/delete/')
    assert response.status_code == 204
    assert not WebAppDiagnostic.objects.filter(pk=diagnostic_id).exists()


# -- list_diagnostic_activity ------------------------------------------------


@pytest.mark.django_db
def test_list_diagnostic_activity_returns_200(admin_client, diagnostic):
    response = admin_client.get(f'/api/diagnostics/{diagnostic.id}/activity/')
    assert response.status_code == 200
    assert isinstance(response.json(), list)


# -- list_diagnostic_attachments ---------------------------------------------


@pytest.mark.django_db
def test_list_diagnostic_attachments_returns_empty_list(admin_client, diagnostic):
    response = admin_client.get(f'/api/diagnostics/{diagnostic.id}/attachments/')
    assert response.status_code == 200
    assert response.json() == []


# -- get_diagnostic_email_defaults -------------------------------------------


@pytest.mark.django_db
@patch(
    'content.services.diagnostic_email_service.DiagnosticEmailService.get_defaults',
    return_value={'subject': 'Test', 'body': ''},
)
def test_get_diagnostic_email_defaults_returns_200(_mock_defaults, admin_client, diagnostic):  # noqa: PT019
    response = admin_client.get(f'/api/diagnostics/{diagnostic.id}/email/defaults/')
    assert response.status_code == 200
    assert 'subject' in response.json()


# -- list_diagnostic_emails --------------------------------------------------


@pytest.mark.django_db
@patch(
    'content.services.diagnostic_email_service.DiagnosticEmailService.list_emails',
    return_value={'results': [], 'total': 0},
)
def test_list_diagnostic_emails_returns_200(_mock_list, admin_client, diagnostic):  # noqa: PT019
    response = admin_client.get(f'/api/diagnostics/{diagnostic.id}/email/history/')
    assert response.status_code == 200


@pytest.mark.django_db
@patch(
    'content.services.diagnostic_email_service.DiagnosticEmailService.list_emails',
    return_value={'results': [], 'total': 0},
)
def test_list_diagnostic_emails_invalid_page_defaults_to_page_one(mock_list, admin_client, diagnostic):
    response = admin_client.get(
        f'/api/diagnostics/{diagnostic.id}/email/history/?page=notanumber',
    )
    assert response.status_code == 200
    mock_list.assert_called_once_with(diagnostic, page=1)


# -- retrieve_public_diagnostic_by_slug --------------------------------------


@pytest.mark.django_db
def test_retrieve_public_diagnostic_by_slug_returns_200(api_client, diagnostic):
    diagnostic.slug = 'test-diag-slug'
    diagnostic.status = WebAppDiagnostic.Status.SENT
    diagnostic.save(update_fields=['slug', 'status'])
    response = api_client.get('/api/diagnostics/public/by-slug/test-diag-slug/')
    assert response.status_code == 200


@pytest.mark.django_db
def test_retrieve_public_diagnostic_by_slug_returns_404_for_unknown_slug(api_client):
    response = api_client.get('/api/diagnostics/public/by-slug/this-slug-does-not-exist/')
    assert response.status_code == 404


# -- download_confidentiality_pdf --------------------------------------------


@pytest.mark.django_db
def test_download_confidentiality_pdf_returns_404_when_no_attachment(admin_client, diagnostic):
    response = admin_client.get(f'/api/diagnostics/{diagnostic.id}/confidentiality/pdf/')
    assert response.status_code == 404
    assert response.json()['error'] == 'El acuerdo aún no ha sido generado.'


@pytest.mark.django_db
def test_the_agreement_opens_in_the_panel_viewer(admin_client, diagnostic):
    """Falla si la vista previa del acuerdo queda en blanco porque el navegador no la deja abrir en un marco."""
    DiagnosticAttachment.objects.create(
        diagnostic=diagnostic, title='Acuerdo', is_generated=True,
        document_type=DiagnosticAttachment.DOC_TYPE_CONFIDENTIALITY,
        file=SimpleUploadedFile('acuerdo.pdf', b'%PDF agreement'),
    )

    response = admin_client.get(f'/api/diagnostics/{diagnostic.id}/confidentiality/pdf/')

    assert b''.join(response.streaming_content) == b'%PDF agreement'
    assert response['Content-Disposition'].startswith('inline;')
    assert response['X-Frame-Options'] == 'SAMEORIGIN'


# -- generate_confidentiality_pdf_view error path ----------------------------


@pytest.mark.django_db
@patch(
    'content.views.diagnostic._generate_and_save_confidentiality_pdf',
    return_value=None,
)
def test_generate_confidentiality_pdf_returns_500_when_generation_fails(
    _mock_gen, admin_client, diagnostic,  # noqa: PT019
):
    response = admin_client.post(f'/api/diagnostics/{diagnostic.id}/confidentiality/generate/')
    assert response.status_code == 500
    assert 'error' in response.json()


# -- download_draft_confidentiality_pdf error path ---------------------------


@pytest.mark.django_db
@patch(
    'content.services.confidentiality_pdf_service.generate_confidentiality_pdf',
    return_value=None,
)
def test_download_draft_confidentiality_pdf_returns_500_when_generation_fails(
    _mock_gen, admin_client, diagnostic,  # noqa: PT019
):
    response = admin_client.get(f'/api/diagnostics/{diagnostic.id}/confidentiality/draft-pdf/')
    assert response.status_code == 500
    assert 'error' in response.json()


# -- _send_and_transition error branches -------------------------------------


@pytest.mark.django_db
@patch(
    'content.views.diagnostic.diagnostic_service.transition_status',
    side_effect=ValueError('invalid_transition: diagnostic in wrong state'),
)
def test_send_initial_returns_400_when_status_transition_is_invalid(
    _mock_transition, admin_client, diagnostic,  # noqa: PT019
):
    response = admin_client.post(f'/api/diagnostics/{diagnostic.id}/send-initial/', {}, format='json')
    assert response.status_code == 400
    assert 'error' in response.json()


@pytest.mark.django_db
@patch(
    'content.services.diagnostic_email_service.DiagnosticEmailService.send_initial_to_client',
    side_effect=Exception('SMTP connection refused'),
)
def test_send_initial_returns_200_with_email_ok_false_when_email_raises(
    _mock_send, admin_client, diagnostic,  # noqa: PT019
):
    response = admin_client.post(f'/api/diagnostics/{diagnostic.id}/send-initial/', {}, format='json')
    assert response.status_code == 200
    assert response.json()['email_ok'] is False


# -- export_diagnostic_analytics_csv ----------------------------------------


@pytest.mark.django_db
def test_export_diagnostic_analytics_csv_returns_200(admin_client, diagnostic):
    response = admin_client.get(f'/api/diagnostics/{diagnostic.id}/analytics/csv/')
    assert response.status_code == 200
    assert 'text/csv' in response.get('Content-Type', '')
