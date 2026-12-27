"""Tests for the bulk_action endpoint.

Covers: delete, expire, resend actions, validation errors,
permission checks, and edge cases.
"""
from unittest.mock import patch

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone
from freezegun import freeze_time

from accounts.models import Project, ProjectPhase
from accounts.tests.delivery_helpers import RECORDED_AT
from content.models import BusinessProposal

pytestmark = pytest.mark.django_db

BULK_URL = reverse('bulk-action')


@pytest.fixture
def proposals_in_use(db):
    """Four proposals that a project still uses, one per phase."""
    owner = get_user_model().objects.create_user(username='cliente-en-marcha', password='pass12345')
    project = Project.objects.create(name='Proyecto en marcha', client=owner)
    phases = [
        ProjectPhase.objects.create(
            project=project, order=order,
            business_proposal=BusinessProposal.objects.create(title=f'En uso {order}', client_name='Cliente'),
        )
        for order in range(1, 5)
    ]
    return [phase.business_proposal for phase in phases]


@pytest.fixture
def project_proposal(django_user_model):
    """A proposal that a project uses."""
    proposal = BusinessProposal.objects.create(title='Con proyecto', client_name='Biblioteca ficticia')
    project = Project.objects.create(name='Biblioteca', client=django_user_model.objects.create_user('nora@example.test'))
    ProjectPhase.objects.create(project=project, business_proposal=proposal, order=1)
    return proposal


class TestBulkActionDelete:
    """POST /api/proposals/bulk-action/ with action=delete."""

    @freeze_time('2026-03-01 12:00:00')
    def test_deletes_selected_proposals(self, admin_client, db):
        """Bulk delete removes selected proposals and returns affected count."""
        p1 = BusinessProposal.objects.create(
            title='Delete Me 1', client_name='A', client_email='a@test.com',
            status='draft', expires_at=timezone.now() + timezone.timedelta(days=30),
        )
        p2 = BusinessProposal.objects.create(
            title='Delete Me 2', client_name='B', client_email='b@test.com',
            status='draft', expires_at=timezone.now() + timezone.timedelta(days=30),
        )
        response = admin_client.post(BULK_URL, {
            'ids': [p1.id, p2.id],
            'action': 'delete',
        }, format='json')
        assert response.status_code == 200
        assert response.data['affected'] == 2
        assert response.data['action'] == 'delete'
        assert not BusinessProposal.objects.filter(pk__in=[p1.id, p2.id]).exists()

    def test_delete_nonexistent_ids_returns_zero_affected(self, admin_client):
        response = admin_client.post(BULK_URL, {
            'ids': [999998, 999999],
            'action': 'delete',
        }, format='json')
        assert response.status_code == 200
        assert response.data['affected'] == 0

    def test_a_proposal_in_use_is_named_and_none_is_deleted(self, admin_client, proposals_in_use):
        """Fails if the team is not told which proposal keeps the selection, or if part of it is deleted."""
        free = BusinessProposal.objects.create(title='Libre', client_name='Cliente')
        in_use = proposals_in_use[0]

        response = admin_client.post(BULK_URL, {
            'ids': [free.id, in_use.id],
            'action': 'delete',
        }, format='json')

        assert response.status_code == 409
        assert response.data['code'] == 'proposals_in_use'
        assert '«En uso 1»' in response.data['error']
        assert 'Libre' not in response.data['error']
        assert BusinessProposal.objects.filter(pk__in=[free.id, in_use.id]).count() == 2

    def test_a_long_refusal_names_three_and_counts_the_rest(self, admin_client, proposals_in_use):
        """Fails if a big selection turns the notice into a list nobody reads."""
        response = admin_client.post(BULK_URL, {
            'ids': [proposal.id for proposal in proposals_in_use],
            'action': 'delete',
        }, format='json')

        assert response.status_code == 409
        assert response.data['error'].count('«') == 3
        assert 'y 1 más' in response.data['error']

    def test_a_protected_proposal_keeps_the_whole_group(self, admin_client, project_proposal):
        """A group is deleted whole or not at all, and the answer names who holds it and why."""
        free, signed = (BusinessProposal.objects.create(title=title, client_name='Biblioteca ficticia') for title in ('Libre', 'Firmada'))
        signed.requirement_signed_copies.create(signed_at=RECORDED_AT, schema_version=1, markdown='Texto', revision='a' * 64)

        response = admin_client.post(BULK_URL, {'ids': [free.pk, signed.pk, project_proposal.pk], 'action': 'delete'}, format='json')

        assert (response.status_code, response.data['code']) == (409, 'protected_proposals')
        assert [(row['title'], row['code']) for row in response.data['protected']] == [
            (project_proposal.title, 'proposal_in_project'), ('Firmada', 'signed_discovery_protected')]
        assert '«Firmada» conserva la copia exacta de un levantamiento firmado.' in response.data['hint']
        assert BusinessProposal.objects.count() == 3


class TestDeleteOne:
    """DELETE /api/proposals/<id>/delete/ tells the reason that really holds the proposal."""

    def test_names_the_project_when_there_is_one(self, admin_client, project_proposal):
        response = admin_client.delete(reverse('delete-proposal', args=[project_proposal.pk]))

        assert (response.status_code, response.data['code']) == (409, 'proposal_in_project')
        assert response.data['error'].endswith('Biblioteca (fase 1). Desvincula el proyecto antes de eliminarla.')

    def test_names_the_signed_copy_without_blaming_a_project(self, admin_client):
        signed = BusinessProposal.objects.create(title='Firmada', client_name='Biblioteca ficticia')
        signed.requirement_signed_copies.create(signed_at=RECORDED_AT, schema_version=1, markdown='Texto', revision='a' * 64)

        response = admin_client.delete(reverse('delete-proposal', args=[signed.pk]))

        assert response.status_code == 409
        assert response.data == {
            'error': 'No se puede eliminar esta propuesta porque conserva la copia exacta de un levantamiento firmado.',
            'code': 'signed_discovery_protected'}


class TestBulkActionExpire:
    """POST /api/proposals/bulk-action/ with action=expire."""

    @freeze_time('2026-03-01 12:00:00')
    def test_expires_non_expired_proposals(self, admin_client, db):
        p1 = BusinessProposal.objects.create(
            title='Expire Me', client_name='C', client_email='c@test.com',
            status='sent', sent_at=timezone.now(),
            expires_at=timezone.now() + timezone.timedelta(days=30),
        )
        response = admin_client.post(BULK_URL, {
            'ids': [p1.id],
            'action': 'expire',
        }, format='json')
        assert response.status_code == 200
        assert response.data['affected'] == 1
        p1.refresh_from_db()
        assert p1.status == 'expired'

    def test_skips_already_expired_proposals(self, admin_client, expired_proposal):
        response = admin_client.post(BULK_URL, {
            'ids': [expired_proposal.id],
            'action': 'expire',
        }, format='json')
        assert response.status_code == 200
        assert response.data['affected'] == 0


class TestBulkActionResend:
    """POST /api/proposals/bulk-action/ with action=resend."""

    @patch('content.services.proposal_service.ProposalService.resend_proposal')
    def test_resends_sent_proposals(self, mock_resend, admin_client, sent_proposal):
        response = admin_client.post(BULK_URL, {
            'ids': [sent_proposal.id],
            'action': 'resend',
        }, format='json')
        assert response.status_code == 200
        assert response.data['affected'] == 1
        mock_resend.assert_called_once_with(
            sent_proposal, acting_user=response.wsgi_request.user,
        )

    @patch('content.services.proposal_service.ProposalService.resend_proposal')
    def test_skips_draft_proposals_on_resend(self, mock_resend, admin_client, proposal):
        response = admin_client.post(BULK_URL, {
            'ids': [proposal.id],
            'action': 'resend',
        }, format='json')
        assert response.status_code == 200
        assert response.data['affected'] == 0
        mock_resend.assert_not_called()

    @freeze_time('2026-03-01 12:00:00')
    @patch('content.services.proposal_service.ProposalService.resend_proposal')
    def test_skips_proposals_without_email(self, mock_resend, admin_client, db):
        p = BusinessProposal.objects.create(
            title='No Email', client_name='X', client_email='',
            status='sent', sent_at=timezone.now(),
            expires_at=timezone.now() + timezone.timedelta(days=30),
        )
        response = admin_client.post(BULK_URL, {
            'ids': [p.id],
            'action': 'resend',
        }, format='json')
        assert response.status_code == 200
        assert response.data['affected'] == 0
        mock_resend.assert_not_called()

    @patch('content.services.proposal_service.ProposalService.resend_proposal')
    def test_missing_message_prevents_bulk_resend_side_effects(
        self, mock_resend, admin_client, db,
    ):
        proposal = BusinessProposal.objects.create(
            title='Sin mensaje',
            client_name='Client',
            client_email='client@example.com',
            email_intro=' ',
            status='sent',
        )

        response = admin_client.post(BULK_URL, {
            'ids': [proposal.id],
            'action': 'resend',
        }, format='json')

        assert response.status_code == 400
        assert response.data['code'] == 'missing_email_intro'
        assert 'Correos' in response.data['hint']
        mock_resend.assert_not_called()

    @patch('content.services.proposal_service.ProposalService.resend_proposal', side_effect=Exception('SMTP error'))
    def test_resend_failure_does_not_crash(self, mock_resend, admin_client, sent_proposal):
        response = admin_client.post(BULK_URL, {
            'ids': [sent_proposal.id],
            'action': 'resend',
        }, format='json')
        assert response.status_code == 200
        assert response.data['affected'] == 0


class TestBulkActionValidation:
    """Validation and permission checks for bulk_action."""

    def test_empty_ids_returns_400(self, admin_client):
        response = admin_client.post(BULK_URL, {
            'ids': [],
            'action': 'delete',
        }, format='json')
        assert response.status_code == 400

    def test_missing_ids_returns_400(self, admin_client):
        response = admin_client.post(BULK_URL, {
            'action': 'delete',
        }, format='json')
        assert response.status_code == 400

    def test_invalid_action_returns_400(self, admin_client, sent_proposal):
        response = admin_client.post(BULK_URL, {
            'ids': [sent_proposal.id],
            'action': 'invalid_action',
        }, format='json')
        assert response.status_code == 400

    def test_unauthenticated_returns_403(self, api_client, sent_proposal):
        response = api_client.post(BULK_URL, {
            'ids': [sent_proposal.id],
            'action': 'delete',
        }, format='json')
        assert response.status_code in (401, 403)

    def test_non_staff_user_returns_403(self, api_client, db, sent_proposal):
        from django.contrib.auth import get_user_model
        User = get_user_model()
        regular_user = User.objects.create_user(
            username='regular_bulk', password='pass123', is_staff=False,
        )
        api_client.force_authenticate(user=regular_user)
        response = api_client.post(BULK_URL, {
            'ids': [sent_proposal.id],
            'action': 'delete',
        }, format='json')
        assert response.status_code == 403
