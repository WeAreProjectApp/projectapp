from decimal import Decimal
from hashlib import sha256
from io import BytesIO
from unittest.mock import patch

import pytest
from accounts.models import Project, UserProfile
from django.contrib.auth import get_user_model
from django.urls import reverse
from freezegun import freeze_time
from pypdf import PdfReader
from rest_framework.test import APIClient

from content.models import BusinessProposal, Document, EntityHistory, ProposalChangeLog, ProposalSection
from content.services.generated_document_filing_service import (
    move_proposal_snapshots_to_project,
)
from content.services.proposal_pdf_service import ProposalPdfService
from content.services.proposal_service import ProposalService
from content.services.proposal_snapshot_service import (
    ProposalSnapshotError,
    prepare_proposal_snapshots,
)
from content.storage import get_private_storage

pytestmark = pytest.mark.django_db
User = get_user_model()


@pytest.fixture
def client_profile():
    user = User.objects.create_user(
        username='proposal-snapshot@example.com',
        email='proposal-snapshot@example.com',
        first_name='Lina',
        last_name='Gómez',
    )
    return UserProfile.objects.create(
        user=user,
        role=UserProfile.ROLE_CLIENT,
        company_name='Nube SAS',
        nit='901234567',
    )


@pytest.fixture
def proposal(client_profile):
    return BusinessProposal.objects.create(
        title='Portal de clientes',
        client=client_profile,
        client_name='Nube SAS',
        client_email=client_profile.user.email,
        email_intro='Esta propuesta centraliza la atención de clientes de Nube SAS.',
    )


def delivery(ok=True):
    return {
        'ok': ok,
        'reason': 'sent' if ok else 'send_failed',
        'detail': '' if ok else 'SMTP timeout',
    }


def active_state_keys(document):
    return set(
        document.state_episodes.filter(closed_at__isnull=True)
        .values_list('state__system_key', flat=True)
    )


def folder_path(document):
    return [
        *(folder.name for folder in document.folder.get_ancestors()),
        document.folder.name,
    ]


IDENTITY_TITLE = 'Identidad Visual e Imagen Corporativa'
IDENTITY_REQUIREMENTS = ('Identidad Alfa', 'Identidad Bravo', 'Identidad Charlie', 'Identidad Delta', 'Identidad Eco')


def _module(group_id, title, selected=None, default_selected=False, visible=True, requirements=()):
    return {
        'id': group_id,
        'title': title,
        'is_calculator_module': True,
        'selected': selected,
        'default_selected': default_selected,
        'is_visible': visible,
        'items': [{'name': name, 'description': 'Alcance ficticio', 'is_required': True} for name in requirements],
    }


def _add_modules(proposal, *groups):
    return ProposalSection.objects.create(
        proposal=proposal,
        section_type='functional_requirements',
        title='Requerimientos funcionales',
        order=1,
        content_json={'title': 'Requerimientos funcionales', 'groups': list(groups)},
    )


def _pdf_text(pdf):
    return '\n'.join(page.extract_text() or '' for page in PdfReader(BytesIO(pdf)).pages)


def _assert_archived_attachment(document, pdf):
    with document.generated_file.open('rb') as stream:
        assert stream.read() == pdf
    assert document.metadata['sha256'] == sha256(pdf).hexdigest()


@pytest.fixture
def scoped_proposal(proposal, monkeypatch):
    proposal.total_investment = Decimal('1840000.00')
    proposal.save(update_fields=['total_investment'])
    _add_modules(
        proposal,
        _module('identity-pa378', IDENTITY_TITLE, selected=True, requirements=IDENTITY_REQUIREMENTS),
        _module('legacy-pa378', 'Alcance legado QA', default_selected=True, requirements=('Requisito legado QA',)),
        _module('client-pa378', 'Alcance del cliente QA', requirements=('Requisito confirmado QA',)),
        _module('hidden-pa378', 'Alcance invisible QA', selected=True, visible=False),
        _module('excluded-pa378', 'Alcance desactivado QA', selected=False, default_selected=True),
    )
    ProposalSection.objects.create(
        proposal=proposal, section_type='investment', order=2, title='Inversión',
        content_json={'title': 'Inversión', 'totalInvestment': '1.840.000 COP', 'currency': 'COP'},
    )
    monkeypatch.setattr(ProposalService, '_schedule_email_tasks', lambda proposal: None)
    return proposal


def test_initial_delivery_matches_current_pdf_scope(scoped_proposal, admin_client, mailoutbox):
    """A real email PDF failed to include the same scope as both downloads in PA-378."""
    proposal = scoped_proposal
    panel = admin_client.get(reverse('download-admin-proposal-pdf', args=[proposal.pk]))
    public = APIClient().get(reverse('download-proposal-pdf', args=[proposal.uuid]))
    sent = admin_client.post(reverse('send-proposal', args=[proposal.pk]), format='json')
    assert (panel.status_code, public.status_code, sent.status_code, len(mailoutbox)) == (200, 200, 200, 1)

    attachment, = mailoutbox[0].attachments
    snapshot = Document.objects.get(source_proposal=proposal, source_version=1)
    _assert_archived_attachment(snapshot, attachment.content)
    assert snapshot.language == proposal.language
    for origin, pdf in (('Panel', panel.content), ('public', public.content), ('email attachment', attachment.content)):
        text = _pdf_text(pdf)
        required_text = (IDENTITY_TITLE, *IDENTITY_REQUIREMENTS, 'Alcance legado QA', '1.840.000')
        missing = [marker for marker in required_text if marker not in text]
        assert not missing, f'{origin}: {missing}'
        assert 'Alcance del cliente QA' not in text
        assert 'Alcance invisible QA' not in text
        assert 'Alcance desactivado QA' not in text


@pytest.mark.parametrize(('confirmed', 'pinned', 'chosen', 'expected'), [
    (False, True, [], {'module-identity-pa378', 'module-legacy-pa378'}),
    (True, True, ['client-pa378', 'module-client-pa378'], {'module-identity-pa378', 'module-client-pa378'}),
    (True, True, [], {'module-identity-pa378'}),
    (True, False, [], set()),
], ids=['initial', 'confirmed', 'empty-with-pin', 'empty'])
def test_snapshot_uses_authoritative_module_selection(scoped_proposal, confirmed, pinned, chosen, expected):
    """Keep confirmed scope, including an empty selection, explicit at render time."""
    proposal = scoped_proposal
    section = proposal.sections.get(section_type='functional_requirements')
    section.content_json['groups'][0]['selected'] = pinned
    section.save(update_fields=['content_json'])
    proposal.selected_modules = chosen
    proposal.save(update_fields=['selected_modules'])
    if confirmed:
        ProposalChangeLog.objects.create(proposal=proposal, change_type='calc_confirmed', actor_type='client')

    with patch.object(ProposalPdfService, 'generate', wraps=ProposalPdfService.generate) as generate:
        snapshot, = prepare_proposal_snapshots([proposal])

    selected = generate.call_args.kwargs['selected_modules']
    assert set(selected) == expected
    assert len(selected) == len(expected)
    text = _pdf_text(snapshot.pdf_bytes)
    assert '1.840.000' in text
    for group_id, title, requirements in (
        ('identity-pa378', IDENTITY_TITLE, IDENTITY_REQUIREMENTS),
        ('legacy-pa378', 'Alcance legado QA', ('Requisito legado QA',)),
        ('client-pa378', 'Alcance del cliente QA', ('Requisito confirmado QA',)),
        ('hidden-pa378', 'Alcance invisible QA', ()),
        ('excluded-pa378', 'Alcance desactivado QA', ()),
    ):
        for marker in (title, *requirements):
            assert (marker in text) == (f'module-{group_id}' in expected), marker


def test_resend_preserves_archived_first_delivery(scoped_proposal, admin_client, mailoutbox):
    """Render current scope in v02 and still serve the original v01 through history."""
    proposal = scoped_proposal
    sent = admin_client.post(reverse('send-proposal', args=[proposal.pk]), format='json')
    assert (sent.status_code, len(mailoutbox)) == (200, 1)
    first_attachment, = mailoutbox[0].attachments
    first = Document.objects.get(source_proposal=proposal, source_version=1)
    first_bytes = first_attachment.content
    _assert_archived_attachment(first, first_bytes)
    revision = EntityHistory.objects.get(entity_type='proposal', object_id=proposal.pk).entries.get(
        source_key=f'proposal_pdf:{first.pk}',
    )

    section = proposal.sections.get(section_type='functional_requirements')
    section.content_json['groups'][0]['selected'] = False
    section.save(update_fields=['content_json'])
    response = admin_client.post(reverse('resend-proposal', args=[proposal.pk]), format='json')
    assert (response.status_code, len(mailoutbox)) == (200, 2)

    newest = Document.objects.get(source_proposal=proposal, source_version=2)
    new_attachment, = mailoutbox[1].attachments
    _assert_archived_attachment(newest, new_attachment.content)
    first_text, new_text = _pdf_text(first_bytes), _pdf_text(new_attachment.content)
    assert all(marker in first_text and marker not in new_text for marker in (IDENTITY_TITLE, *IDENTITY_REQUIREMENTS))
    assert '1.840.000' in first_text and '1.840.000' in new_text
    history_path = reverse('entity-history-file', args=['proposal', proposal.pk, revision.pk])
    archived = admin_client.get(history_path)
    assert (archived.status_code, archived['Cache-Control']) == (200, 'no-store')
    assert b''.join(archived.streaming_content) == first_bytes
    assert APIClient().get(history_path).status_code == 403


def test_joint_delivery_keeps_each_proposal_scope(scoped_proposal, admin_client, mailoutbox):
    """Attach each proposal's own PDF once and link it to that proposal's version."""
    primary = scoped_proposal
    second = BusinessProposal.objects.create(
        title='Segunda propuesta ficticia',
        client=primary.client,
        client_name=primary.client_name,
        client_email=primary.client_email,
        email_intro='Alcance de la segunda propuesta.',
        language='en',
    )
    _add_modules(second, _module('review-pa378', 'Second scope', selected=True, requirements=('Second requirement',)))
    response = admin_client.post(
        reverse('send-multi-proposal', args=[primary.pk]),
        {'proposal_ids': [primary.pk, second.pk]},
        format='json',
    )

    assert (response.status_code, len(mailoutbox)) == (200, 1)
    first_attachment, second_attachment = mailoutbox[0].attachments
    first = Document.objects.get(source_proposal=primary, source_version=1)
    other = Document.objects.get(source_proposal=second, source_version=1)
    _assert_archived_attachment(first, first_attachment.content)
    _assert_archived_attachment(other, second_attachment.content)
    first_text = _pdf_text(first_attachment.content)
    other_text = _pdf_text(second_attachment.content)
    assert (IDENTITY_REQUIREMENTS[0] in first_text, IDENTITY_REQUIREMENTS[0] in other_text) == (True, False)
    assert ('Second requirement' in first_text, 'Second requirement' in other_text) == (False, True)
    assert (first.language, other.language) == ('es', 'en')


def test_archive_failure_aborts_the_delivery(proposal):
    """Keep a draft when its PDF cannot be archived before delivery."""
    storage = get_private_storage()
    with (
        patch('content.services.proposal_pdf_service.ProposalPdfService.generate', return_value=b'%PDF file failure'),
        patch.object(storage, 'save', side_effect=OSError('test storage is unavailable')),
        patch('content.services.proposal_email_service.ProposalEmailService.send_proposal_to_client') as send,
        pytest.raises(ProposalSnapshotError, match='No se pudo guardar'),
    ):
        ProposalService.send_proposal(proposal)

    proposal.refresh_from_db()
    assert proposal.status == BusinessProposal.Status.DRAFT
    assert not Document.objects.filter(source_proposal=proposal).exists()
    send.assert_not_called()


def test_send_persists_attached_pdf_version(proposal, settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    captured = {}

    def fake_send(sent_proposal, snapshot=None):
        captured['snapshot'] = snapshot
        return delivery()

    with (
        patch(
            'content.services.proposal_pdf_service.ProposalPdfService.generate',
            return_value=b'%PDF exact-version',
        ),
        patch(
            'content.services.proposal_email_service.ProposalEmailService.send_proposal_to_client',
            side_effect=fake_send,
        ),
        patch.object(ProposalService, '_schedule_email_tasks'),
    ):
        ProposalService.send_proposal(proposal)

    snapshot = Document.objects.get(source_proposal=proposal, source_version=1)
    with snapshot.generated_file.open('rb') as stored_pdf:
        stored_bytes = stored_pdf.read()

    assert stored_bytes == b'%PDF exact-version'
    assert captured['snapshot'].pdf_bytes == stored_bytes
    assert active_state_keys(snapshot) == {'sent'}


@freeze_time('2026-08-14 15:00:00')
def test_send_files_proposal_under_client_month(proposal, settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    with (
        patch(
            'content.services.proposal_pdf_service.ProposalPdfService.generate',
            return_value=b'%PDF hierarchy',
        ),
        patch(
            'content.services.proposal_email_service.ProposalEmailService.send_proposal_to_client',
            return_value=delivery(),
        ),
        patch.object(ProposalService, '_schedule_email_tasks'),
    ):
        ProposalService.send_proposal(proposal)

    snapshot = Document.objects.get(source_proposal=proposal)
    assert folder_path(snapshot) == [
        'Clientes',
        'Lina Gómez',
        'Sin proyecto',
        'Propuestas comerciales',
        '2026',
        '08 - Agosto',
    ]


@freeze_time('2026-08-14 15:00:00')
def test_send_applies_proposal_version_title(proposal, settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    with (
        patch(
            'content.services.proposal_pdf_service.ProposalPdfService.generate',
            return_value=b'%PDF title',
        ),
        patch(
            'content.services.proposal_email_service.ProposalEmailService.send_proposal_to_client',
            return_value=delivery(),
        ),
        patch.object(ProposalService, '_schedule_email_tasks'),
    ):
        ProposalService.send_proposal(proposal)

    snapshot = Document.objects.get(source_proposal=proposal)
    assert snapshot.title == (
        '2026-08-14 · Propuesta comercial · Portal de clientes · v01'
    )


def test_resend_creates_next_version(proposal, settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    with (
        patch(
            'content.services.proposal_pdf_service.ProposalPdfService.generate',
            side_effect=(b'%PDF version-one', b'%PDF version-two'),
        ),
        patch(
            'content.services.proposal_email_service.ProposalEmailService.send_proposal_to_client',
            return_value=delivery(),
        ),
        patch.object(ProposalService, '_schedule_email_tasks'),
    ):
        ProposalService.send_proposal(proposal)
        ProposalService.resend_proposal(proposal)

    assert list(
        Document.objects.filter(source_proposal=proposal)
        .order_by('source_version')
        .values_list('source_version', flat=True)
    ) == [1, 2]


def test_pdf_failure_preserves_draft_status(proposal, settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    with (
        patch(
            'content.services.proposal_pdf_service.ProposalPdfService.generate',
            side_effect=RuntimeError('render failed'),
        ),
        patch(
            'content.services.proposal_email_service.ProposalEmailService.send_proposal_to_client',
        ) as mock_send,
        pytest.raises(ProposalSnapshotError, match='No se pudo generar'),
    ):
        ProposalService.send_proposal(proposal)

    proposal.refresh_from_db()
    assert proposal.status == BusinessProposal.Status.DRAFT
    assert not Document.objects.filter(source_proposal=proposal).exists()
    mock_send.assert_not_called()


def test_empty_pdf_aborts_send(proposal, settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    with (
        patch(
            'content.services.proposal_pdf_service.ProposalPdfService.generate',
            return_value=b'',
        ),
        patch(
            'content.services.proposal_email_service.ProposalEmailService.send_proposal_to_client',
        ) as mock_send,
        pytest.raises(ProposalSnapshotError, match='quedó vacío'),
    ):
        ProposalService.send_proposal(proposal)

    proposal.refresh_from_db()
    assert proposal.status == BusinessProposal.Status.DRAFT
    assert not Document.objects.filter(source_proposal=proposal).exists()
    mock_send.assert_not_called()


def test_email_failure_marks_snapshot_needs_fix(proposal, settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    with (
        patch(
            'content.services.proposal_pdf_service.ProposalPdfService.generate',
            return_value=b'%PDF failed-delivery',
        ),
        patch(
            'content.services.proposal_email_service.ProposalEmailService.send_proposal_to_client',
            return_value=delivery(ok=False),
        ),
        patch.object(ProposalService, '_schedule_email_tasks'),
    ):
        ProposalService.send_proposal(proposal)

    snapshot = Document.objects.get(source_proposal=proposal)
    assert active_state_keys(snapshot) == {'draft', 'needs_fix'}
    assert snapshot.metadata['delivery']['reason'] == 'send_failed'


def test_multi_generation_failure_saves_no_versions(
    proposal, client_profile, settings, tmp_path,
):
    settings.MEDIA_ROOT = tmp_path
    second = BusinessProposal.objects.create(
        title='Aplicación móvil',
        client=client_profile,
        client_name='Nube SAS',
        client_email=client_profile.user.email,
        email_intro='Esta propuesta extiende la atención de Nube SAS al canal móvil.',
    )
    with (
        patch(
            'content.services.proposal_pdf_service.ProposalPdfService.generate',
            side_effect=(b'%PDF first', RuntimeError('second failed')),
        ),
        patch(
            'content.services.proposal_email_service.ProposalEmailService.send_multi_proposal_to_client',
        ) as mock_send,
        pytest.raises(ProposalSnapshotError, match='Aplicación móvil'),
    ):
        ProposalService.send_multi_proposals([proposal, second])

    proposal.refresh_from_db()
    second.refresh_from_db()
    assert proposal.status == BusinessProposal.Status.DRAFT
    assert second.status == BusinessProposal.Status.DRAFT
    assert not Document.objects.filter(source_proposal__in=[proposal, second]).exists()
    mock_send.assert_not_called()


@freeze_time('2026-08-14 15:00:00')
def test_onboarding_moves_versions_to_project_branch(
    proposal, client_profile, settings, tmp_path,
):
    settings.MEDIA_ROOT = tmp_path
    with (
        patch(
            'content.services.proposal_pdf_service.ProposalPdfService.generate',
            side_effect=(b'%PDF one', b'%PDF two'),
        ),
        patch(
            'content.services.proposal_email_service.ProposalEmailService.send_proposal_to_client',
            return_value=delivery(),
        ),
        patch.object(ProposalService, '_schedule_email_tasks'),
    ):
        ProposalService.send_proposal(proposal)
        ProposalService.resend_proposal(proposal)
    project = Project.objects.create(
        name='Proyecto Nube', client=client_profile.user,
    )

    move_proposal_snapshots_to_project(proposal, project)

    snapshots = list(
        Document.objects.filter(source_proposal=proposal).order_by('source_version')
    )
    assert {snapshot.project_id for snapshot in snapshots} == {project.pk}
    assert folder_path(snapshots[0]) == [
        'Proyecto Nube',
        'Propuestas',
        snapshots[0].issue_date.strftime('%Y'),
        f'{snapshots[0].issue_date.month:02d} - Agosto',
    ]
