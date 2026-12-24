"""What the assistant sends to a client is saved before it leaves, and one confirmation never sends it twice."""
from unittest.mock import patch

import pytest
from accounts.services import proposal_client_service
from django.core.files.base import ContentFile
from django.db import connection

from content.api_errors import ProposalActionError
from content.mcp.proposal_document_review import with_document_review
from content.models import (
    BusinessProposal,
    DiagnosticAttachment,
    Document,
    DocumentType,
    EmailLog,
    McpConnector,
    ProposalChangeLog,
    WebAppDiagnostic,
)
from content.services import diagnostic_documents_service, diagnostic_service
from content.services.document_type_codes import COMMERCIAL_PROPOSAL
from content.services.proposal_service import ProposalService

pytestmark = pytest.mark.django_db(transaction=True)

SMTP = 'content.services.email_delivery_service.EmailMessage.send'
PDF = 'content.services.proposal_pdf_service.ProposalPdfService.generate'
MESSAGE = 'Esta propuesta ordena la atención de Acme.'
PROPOSAL_SENDS = [
    ('send_proposal', {}, 'draft'),
    ('update_proposal_status', {'status': 'sent'}, 'draft'),
    ('resend_proposal', {}, 'viewed'),
]


@pytest.fixture(autouse=True)
def _stub_pdf_and_reminders():
    with patch(PDF, return_value=b'%PDF proposal'), patch.object(ProposalService, '_schedule_email_tasks'):
        yield


@pytest.fixture
def acme(db):
    return proposal_client_service.get_or_create_client_for_proposal(
        name='Ana Ruiz', email='ana@acme.co', phone='', company='Acme',
    )


@pytest.fixture
def proposal(acme):
    # A transactional test may start without the rows that migrations create.
    DocumentType.objects.get_or_create(code=COMMERCIAL_PROPOSAL, defaults={'name': 'Propuesta comercial'})
    return BusinessProposal.objects.create(
        title='Portal Acme', client=acme, client_name='Acme', client_email='ana@acme.co', email_intro=MESSAGE,
    )


@pytest.fixture
def second_proposal(proposal):
    return BusinessProposal.objects.create(
        title='App Acme', client=proposal.client, client_name='Acme', client_email='ana@acme.co', email_intro=MESSAGE,
    )


@pytest.fixture
def diagnostic(acme):
    """A draft with everything it needs to be sent."""
    draft = diagnostic_service.create_diagnostic(client=acme, title='Diagnóstico Acme')
    draft.investment_amount = 1_000_000
    draft.radiography = {'stack': {'backend': {'name': 'Django'}}}
    draft.save(update_fields=['investment_amount', 'radiography'])
    return draft


@pytest.fixture
def call(api_client, db):
    """Call a tool through the public address of the commercial connector."""
    connector, _ = McpConnector.objects.get_or_create(slug='commercial', defaults={'name': 'Comercial'})
    connector.is_active = True
    connector.save(update_fields=['is_active'])
    url = f'/api/mcp/commercial/{connector.generate_token()}/'

    def _call(name, arguments):
        response = api_client.post(url, {
            'jsonrpc': '2.0', 'id': 1, 'method': 'tools/call',
            'params': {'name': name, 'arguments': arguments},
        }, format='json')
        return response.data['result']['structuredContent']

    return _call


def confirmation_of(call, name, arguments):
    return {'confirmation_id': call(name, arguments)['confirmation_id']}


@pytest.mark.parametrize(('tool', 'extra', 'status'), PROPOSAL_SENDS)
def test_a_proposal_is_already_saved_as_sent_when_its_email_leaves(call, proposal, tool, extra, status):
    # Bug caught: the email goes out first, and a later failure leaves the proposal as if it had never been sent.
    proposal.status = status
    proposal.save(update_fields=['status'])
    observed = {}

    def transport_boundary(*args, **kwargs):
        observed['inside_transaction'] = connection.in_atomic_block
        observed['status'] = BusinessProposal.objects.get(pk=proposal.pk).status
        observed['archived'] = Document.objects.filter(source_proposal=proposal, source_version=1).exists()
        return 1

    with patch(SMTP, side_effect=transport_boundary):
        confirmed = call('confirm_action', confirmation_of(call, tool, {'proposal_id': proposal.pk, **extra}))

    assert observed == {'inside_transaction': False, 'status': 'sent', 'archived': True}
    assert confirmed['result']['status'] == 'sent'


@pytest.mark.parametrize(('tool', 'extra', 'status'), PROPOSAL_SENDS)
def test_the_assistant_learns_that_the_proposal_email_did_not_leave(call, proposal, tool, extra, status):
    # Bug caught: the assistant answers that the proposal was sent, although the client received nothing.
    proposal.status = status
    proposal.save(update_fields=['status'])

    with patch(SMTP, side_effect=ConnectionError('mail server down')):
        confirmed = call('confirm_action', confirmation_of(call, tool, {'proposal_id': proposal.pk, **extra}))

    delivery = confirmed['result']['email_delivery']
    assert (delivery['ok'], delivery['reason']) == (False, 'send_failed')


@pytest.mark.parametrize(('tool', 'extra', 'hint'), [
    ('send_proposal', {}, 'Para escribirle sin cambiar su estado, usa un correo de la propuesta.'),
    ('resend_proposal', {}, 'Para escribirle sin cambiar su estado, usa un correo de la propuesta.'),
    ('update_proposal_status', {'status': 'accepted'}, 'Usa review_proposal_approval.'),
])
def test_a_rejection_tells_the_assistant_what_to_do_instead(call, proposal, mailoutbox, tool, extra, hint):
    # Bug caught: it only reads that the proposal is not sent, so it moves the status by hand and sends it anyway.
    proposal.status = 'rejected'
    proposal.save(update_fields=['status'])

    rejected = call('confirm_action', confirmation_of(call, tool, {'proposal_id': proposal.pk, **extra}))

    proposal.refresh_from_db()
    assert rejected['error']['message'].endswith(hint)
    assert proposal.status == 'rejected'
    assert mailoutbox == []


def test_a_resend_from_the_assistant_stays_in_the_activity(call, proposal):
    # Bug caught: the activity of the proposal shows no trace of a resend made by the assistant.
    proposal.status = 'viewed'
    proposal.save(update_fields=['status'])

    call('confirm_action', confirmation_of(call, 'resend_proposal', {'proposal_id': proposal.pk}))

    resent = ProposalChangeLog.objects.filter(proposal=proposal, change_type='resent')
    assert [entry.description for entry in resent] == ['Proposal re-sent to ana@acme.co (vía MCP).']


def test_a_failure_after_the_email_keeps_the_proposal_sent_and_never_sends_it_twice(call, proposal, mailoutbox):
    # Bug caught: the proposal goes back to draft, and the same confirmation sends the client a second email.
    confirmation = confirmation_of(call, 'send_proposal', {'proposal_id': proposal.pk})

    with patch('content.mcp.proposal_tools._detail', side_effect=RuntimeError('broken after the email')):
        failed = call('confirm_action', confirmation)
    repeated = call('confirm_action', confirmation)

    proposal.refresh_from_db()
    assert failed['error']['code'] == 'INTERNAL_ERROR'
    assert repeated['result']['status'] == 'unknown'
    assert repeated['result']['proposal_id'] == proposal.pk
    assert proposal.status == 'sent'
    assert [message.to for message in mailoutbox] == [['ana@acme.co']]


@pytest.mark.parametrize('send', [ProposalService.send_proposal, ProposalService.resend_proposal])
def test_two_sends_of_the_same_reading_deliver_one_email(proposal, mailoutbox, send):
    # Bug caught: the panel and the assistant send it at the same time and the client receives it twice.
    overtaken = BusinessProposal.objects.get(pk=proposal.pk)
    send(proposal)

    with pytest.raises(ProposalActionError, match='se acaba de enviar'):
        send(overtaken)

    assert len(mailoutbox) == 1
    assert Document.objects.filter(source_proposal=proposal).count() == 1


def test_joint_proposals_are_already_saved_as_sent_when_their_email_leaves(call, proposal, second_proposal):
    # Bug caught: the joint email goes out first, and a later failure leaves every proposal as a draft.
    ids = [proposal.pk, second_proposal.pk]
    observed = {}

    def transport_boundary(*args, **kwargs):
        observed['inside_transaction'] = connection.in_atomic_block
        observed['statuses'] = list(BusinessProposal.objects.filter(pk__in=ids).values_list('status', flat=True))
        observed['archived'] = Document.objects.filter(source_proposal__in=ids, source_version=1).count()
        return 1

    with patch(SMTP, side_effect=transport_boundary):
        confirmed = call('confirm_action', confirmation_of(
            call, 'send_multi_proposal', {'proposal_id': proposal.pk, 'proposal_ids': ids},
        ))

    assert observed == {'inside_transaction': False, 'statuses': ['sent', 'sent'], 'archived': 2}
    assert confirmed['result']['email_delivery']['transitions'] == {str(pk): 'sent' for pk in ids}


def test_a_joint_send_stops_when_one_of_its_proposals_was_just_sent(proposal, second_proposal, mailoutbox):
    # Bug caught: a proposal leaves on its own and in a joint email at once, and the client receives it twice.
    overtaken = [BusinessProposal.objects.get(pk=row.pk) for row in (proposal, second_proposal)]
    ProposalService.send_proposal(second_proposal)

    with pytest.raises(ProposalActionError, match='La propuesta «App Acme» se acaba de enviar'):
        ProposalService.send_multi_proposals(overtaken)

    proposal.refresh_from_db()
    assert proposal.status == 'draft'
    assert not Document.objects.filter(source_proposal=proposal).exists()
    assert len(mailoutbox) == 1


def test_a_bulk_resend_saves_each_proposal_before_its_email(call, proposal, second_proposal):
    # Bug caught: every email leaves inside one transaction, and a failure at the end undoes what the client received.
    ids = [proposal.pk, second_proposal.pk]
    BusinessProposal.objects.filter(pk__in=ids).update(status='viewed')
    observed = set()

    def transport_boundary(*args, **kwargs):
        observed.add((
            connection.in_atomic_block, BusinessProposal.objects.filter(pk__in=ids, status='sent').count(),
        ))
        return 1

    with patch(SMTP, side_effect=transport_boundary):
        confirmed = call('confirm_action', confirmation_of(
            call, 'bulk_action_proposals', {'ids': ids, 'action': 'resend'},
        ))

    assert observed == {(False, 1), (False, 2)}
    assert confirmed['result'] == {'affected': 2, 'action': 'resend', 'not_sent': []}


@pytest.mark.parametrize(('tool', 'extra', 'template'), [
    ('send_proposal_documents', {'documents': ['commercial']}, 'proposal_documents_sent'),
    ('send_proposal_discount_offer', {}, 'proposal_urgency'),
])
def test_an_offer_or_documents_email_that_fails_stays_on_record(call, proposal, tool, extra, template):
    # Bug caught: the failed attempt is undone with the rejection and nobody sees it in Emails.
    proposal.discount_percent = 10
    proposal.save(update_fields=['discount_percent'])

    with patch(SMTP, side_effect=ConnectionError('mail server down')):
        rejected = call('confirm_action', confirmation_of(call, tool, {'proposal_id': proposal.pk, **extra}))

    attempts = EmailLog.objects.filter(template_key=template)
    assert 'Error al enviar el correo' in rejected['error']['message']
    assert list(attempts.values_list('status', flat=True)) == [EmailLog.Status.FAILED]


def test_a_discount_offer_that_left_is_never_reported_as_failed(call, proposal, mailoutbox):
    # Bug caught: its date is not saved, the assistant is told to try again, and the client gets a second offer.
    proposal.discount_percent = 10
    proposal.save(update_fields=['discount_percent'])
    confirmation = confirmation_of(call, 'send_proposal_discount_offer', {'proposal_id': proposal.pk})

    with patch.object(BusinessProposal, 'save', side_effect=RuntimeError('date not saved')):
        confirmed = call('confirm_action', confirmation)

    assert confirmed['result']['message'] == 'Oferta de descuento enviada a ana@acme.co.'
    assert EmailLog.objects.get(template_key='proposal_urgency').status == EmailLog.Status.SENT
    assert len(mailoutbox) == 1


def test_a_resend_without_its_pdf_keeps_the_previous_message(call, proposal, mailoutbox):
    # Bug caught: without the outer transaction, the new message stays saved although the resend was rejected.
    proposal.status = 'viewed'
    proposal.save(update_fields=['status'])
    arguments = {'proposal_id': proposal.pk, 'email_intro': 'Un mensaje nuevo que no llegó a salir.'}

    with patch(PDF, side_effect=RuntimeError('render failed')):
        rejected = call('confirm_action', confirmation_of(call, 'resend_proposal', arguments))

    proposal.refresh_from_db()
    assert 'No se pudo generar el PDF' in rejected['error']['message']
    assert proposal.email_intro == MESSAGE
    assert not ProposalChangeLog.objects.filter(proposal=proposal, field_name='email_intro').exists()
    assert mailoutbox == []


def test_a_send_that_cannot_save_the_status_leaves_no_archived_pdf(call, proposal, mailoutbox):
    # Bug caught: the archived version, or its file on disk, survives a send that never happened.
    # Ask the file, not its field: the name decides which storage keeps it.
    storage = Document(generated_file='private/proposal.pdf').generated_file.storage
    save_file, stored = storage.save, []

    def remember(name, content, **kwargs):
        stored.append(save_file(name, content, **kwargs))
        return stored[-1]

    with (
        patch.object(storage, 'save', side_effect=remember),
        patch.object(BusinessProposal, 'save', side_effect=RuntimeError('status not saved')),
    ):
        call('confirm_action', confirmation_of(call, 'send_proposal', {'proposal_id': proposal.pk}))

    assert len(stored) == 1
    assert not storage.exists(stored[0])
    assert not Document.objects.filter(source_proposal=proposal).exists()
    assert mailoutbox == []


def test_the_notice_of_changed_documents_survives_outside_the_transaction(proposal):
    # Bug caught: taking the send out of the transaction also drops the notice of what changed in the documents.
    def rename(arguments):
        proposal.title = 'Portal Acme 2'
        proposal.save(update_fields=['title'])
        return {'inside_transaction': connection.in_atomic_block}

    tool = with_document_review({
        'name': 'update_proposal_status', 'description': 'Cambia el estado.', 'handler': rename,
        'durable_execution': True,
    })
    result = tool['handler']({'proposal_id': proposal.pk})

    assert result['inside_transaction'] is False
    assert result['document_review']['changes'][0]['changed_components'] == ['title']


@pytest.mark.parametrize('tool', ['send_initial', 'send_final'])
def test_a_diagnostic_is_already_saved_as_sent_when_its_email_leaves(call, diagnostic, tool):
    # Bug caught: the email goes out first, and a later failure leaves the diagnostic as a draft.
    observed = {}

    def transport_boundary(*args, **kwargs):
        observed['inside_transaction'] = connection.in_atomic_block
        observed['status'] = WebAppDiagnostic.objects.get(pk=diagnostic.pk).status
        return 1

    with patch(SMTP, side_effect=transport_boundary):
        confirmed = call('confirm_action', confirmation_of(call, tool, {'diagnostic_id': diagnostic.pk}))

    assert observed == {'inside_transaction': False, 'status': 'sent'}
    assert confirmed['result']['email_ok'] is True


def test_a_diagnostic_email_that_fails_stays_on_record(call, diagnostic):
    # Bug caught: the failed attempt is undone with the rejection and nobody sees it in Emails.
    arguments = {'diagnostic_id': diagnostic.pk, 'data': {
        'recipient_emails': ['ana@acme.co'], 'subject': 'Avance', 'sections': ['Primer bloque del correo.'],
    }}

    with patch(SMTP, side_effect=ConnectionError('mail server down')):
        rejected = call('confirm_action', confirmation_of(call, 'send_diagnostic_email', arguments))

    attempts = EmailLog.objects.filter(template_key='diagnostic_custom_email')
    assert 'Error al enviar el correo' in rejected['error']['message']
    assert list(attempts.values_list('status', flat=True)) == [EmailLog.Status.FAILED]


def test_diagnostic_documents_are_not_sent_twice_with_one_confirmation(call, diagnostic, mailoutbox):
    # Bug caught: a failure after the email undoes its record, and the same confirmation sends the documents again.
    annex = DiagnosticAttachment.objects.create(
        diagnostic=diagnostic, title='Anexo', document_type='other', file=ContentFile(b'%PDF annex', name='anexo.pdf'),
    )
    arguments = {'diagnostic_id': diagnostic.pk, 'data': {'attachment_ids': [annex.pk]}}
    confirmation = confirmation_of(call, 'send_diagnostic_attachments', arguments)
    deliver = diagnostic_documents_service.send_attachments_to_client

    def break_after_the_email(*args, **kwargs):
        deliver(*args, **kwargs)
        raise RuntimeError('broken after the email')

    with patch.object(diagnostic_documents_service, 'send_attachments_to_client', side_effect=break_after_the_email):
        call('confirm_action', confirmation)
    repeated = call('confirm_action', confirmation)

    assert repeated['result']['status'] == 'unknown'
    assert repeated['result']['diagnostic_id'] == diagnostic.pk
    assert EmailLog.objects.filter(template_key='diagnostic_documents_sent', status='sent').count() == 1
    assert len(mailoutbox) == 1
