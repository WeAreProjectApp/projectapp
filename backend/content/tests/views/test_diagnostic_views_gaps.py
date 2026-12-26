"""Gap tests for content/views/diagnostic.py — targeting uncovered branches."""

import json

import pytest
from accounts.models import UserProfile
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone
from freezegun import freeze_time

from content.models import WebAppDiagnostic
from content.models.diagnostic_attachment import DiagnosticAttachment

User = get_user_model()

pytestmark = pytest.mark.django_db


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _client_profile(db, username, email):
    user = User.objects.create_user(username=username, email=email, password='x')
    return UserProfile.objects.create(user=user, role=UserProfile.ROLE_CLIENT)


# ---------------------------------------------------------------------------
# list_diagnostics — filter params
# ---------------------------------------------------------------------------

def test_list_diagnostics_with_status_filter_returns_matching_only(admin_client, diagnostic):
    diagnostic.status = WebAppDiagnostic.Status.SENT
    diagnostic.initial_sent_at = diagnostic.created_at
    diagnostic.save(update_fields=['status', 'initial_sent_at'])

    response = admin_client.get('/api/diagnostics/?status=sent')
    assert response.status_code == 200
    ids = [d['id'] for d in response.json()]
    assert diagnostic.id in ids


def test_list_diagnostics_with_client_id_filter_returns_matching_only(
    admin_client, diagnostic,
):
    response = admin_client.get(f'/api/diagnostics/?client={diagnostic.client_id}')
    assert response.status_code == 200
    ids = [d['id'] for d in response.json()]
    assert diagnostic.id in ids


def test_list_diagnostics_with_nonmatching_client_returns_empty(admin_client, diagnostic):
    response = admin_client.get('/api/diagnostics/?client=99999')
    assert response.status_code == 200
    assert response.json() == []


# ---------------------------------------------------------------------------
# create_diagnostic — validation error branches
# ---------------------------------------------------------------------------

def test_create_diagnostic_returns_400_when_no_client_id(admin_client):
    response = admin_client.post('/api/diagnostics/create/', data={}, format='json')
    assert response.status_code == 400
    assert response.json()['code'] == 'client_id_required'


def test_create_diagnostic_returns_404_when_client_not_found(admin_client):
    response = admin_client.post('/api/diagnostics/create/', data={'client_id': 99999}, format='json')
    assert response.status_code == 404
    assert response.json()['code'] == 'client_not_found'


def test_create_diagnostic_returns_404_when_user_is_not_client_role(admin_client, admin_user):
    admin_profile = UserProfile.objects.filter(user=admin_user).first()
    if admin_profile is None:
        admin_profile = UserProfile.objects.create(user=admin_user, role=UserProfile.ROLE_ADMIN)
    response = admin_client.post(
        '/api/diagnostics/create/',
        data={'client_id': admin_profile.pk},
        format='json',
    )
    assert response.status_code == 404
    assert response.json()['code'] == 'client_not_found'


# ---------------------------------------------------------------------------
# update_diagnostic — client reassignment (drag-and-drop between clients)
# ---------------------------------------------------------------------------

def test_update_diagnostic_with_client_id_reassigns_and_resyncs_snapshot(
    admin_client, diagnostic,
):
    target_user = User.objects.create_user(
        username='nuevo@cliente.com', email='nuevo@cliente.com', password='x',
        first_name='Nueva', last_name='Clienta',
    )
    target = UserProfile.objects.create(
        user=target_user, role=UserProfile.ROLE_CLIENT,
        phone='+57 300 1111', company_name='NuevaCo',
    )

    response = admin_client.patch(
        f'/api/diagnostics/{diagnostic.id}/update/',
        data={'client_id': target.pk},
        format='json',
    )

    assert response.status_code == 200
    diagnostic.refresh_from_db()
    assert diagnostic.client_id == target.pk
    # Snapshot rebuilt from the new profile, not left stale.
    assert diagnostic.client_name == 'Nueva Clienta'
    assert diagnostic.client_company == 'NuevaCo'
    assert diagnostic.client_phone == '+57 300 1111'
    assert diagnostic.client_email == 'nuevo@cliente.com'


def test_moving_a_diagnostic_to_a_client_without_email_drops_the_previous_one(
    admin_client, diagnostic,
):
    """Falla si el diagnóstico de un cliente sin correo sigue mostrando el del anterior."""
    diagnostic.client_email = 'anterior@cliente.com'
    diagnostic.save(update_fields=['client_email'])
    target = _client_profile(None, 'pendiente', 'cliente_9@temp.example.com')

    response = admin_client.patch(
        f'/api/diagnostics/{diagnostic.id}/update/',
        data={'client_id': target.pk},
        format='json',
    )

    assert response.status_code == 200
    diagnostic.refresh_from_db()
    assert diagnostic.client_id == target.pk
    assert diagnostic.client_email == ''


def test_update_diagnostic_rejects_non_client_profile_as_client_id(
    admin_client, diagnostic, admin_user,
):
    admin_profile = UserProfile.objects.filter(user=admin_user).first()
    if admin_profile is None:
        admin_profile = UserProfile.objects.create(user=admin_user, role=UserProfile.ROLE_ADMIN)
    original_client_id = diagnostic.client_id

    response = admin_client.patch(
        f'/api/diagnostics/{diagnostic.id}/update/',
        data={'client_id': admin_profile.pk},
        format='json',
    )

    assert response.status_code == 400
    diagnostic.refresh_from_db()
    assert diagnostic.client_id == original_client_id


# ---------------------------------------------------------------------------
# bulk_update_diagnostic_sections — error and edge-case branches
# ---------------------------------------------------------------------------

def test_bulk_update_returns_400_when_sections_is_not_list(admin_client, diagnostic):
    response = admin_client.post(
        f'/api/diagnostics/{diagnostic.id}/sections/bulk-update/',
        data={'sections': 'not_a_list'},
        format='json',
    )
    assert response.status_code == 400
    assert response.json()['code'] == 'sections_must_be_list'


def test_bulk_update_with_empty_list_returns_200(admin_client, diagnostic):
    response = admin_client.post(
        f'/api/diagnostics/{diagnostic.id}/sections/bulk-update/',
        data={'sections': []},
        format='json',
    )
    assert response.status_code == 200


def test_bulk_update_skips_entries_without_id(admin_client, diagnostic):
    response = admin_client.post(
        f'/api/diagnostics/{diagnostic.id}/sections/bulk-update/',
        data={'sections': [{'title': 'No ID entry'}]},
        format='json',
    )
    assert response.status_code == 200


def test_bulk_update_skips_non_dict_entries(admin_client, diagnostic):
    response = admin_client.post(
        f'/api/diagnostics/{diagnostic.id}/sections/bulk-update/',
        data={'sections': ['string_entry', None]},
        format='json',
    )
    assert response.status_code == 200


# ---------------------------------------------------------------------------
# create_diagnostic_activity — validation branches
# ---------------------------------------------------------------------------

def test_create_diagnostic_activity_returns_400_for_invalid_change_type(
    admin_client, diagnostic,
):
    response = admin_client.post(
        f'/api/diagnostics/{diagnostic.id}/activity/create/',
        data={'change_type': 'not_a_valid_type', 'description': 'Some note'},
        format='json',
    )
    assert response.status_code == 400
    assert response.json()['code'] == 'invalid_change_type'


def test_create_diagnostic_activity_returns_400_for_empty_description(
    admin_client, diagnostic,
):
    response = admin_client.post(
        f'/api/diagnostics/{diagnostic.id}/activity/create/',
        data={'change_type': 'note', 'description': ''},
        format='json',
    )
    assert response.status_code == 400
    assert response.json()['code'] == 'description_required'


def test_create_diagnostic_activity_returns_400_for_whitespace_description(
    admin_client, diagnostic,
):
    response = admin_client.post(
        f'/api/diagnostics/{diagnostic.id}/activity/create/',
        data={'change_type': 'note', 'description': '   '},
        format='json',
    )
    assert response.status_code == 400
    assert response.json()['code'] == 'description_required'


# ---------------------------------------------------------------------------
# respond_public_diagnostic — validation and conflict branches
# ---------------------------------------------------------------------------

def test_respond_public_diagnostic_returns_400_for_invalid_decision(diagnostic):
    from rest_framework.test import APIClient
    client = APIClient()
    response = client.post(
        f'/api/diagnostics/public/{diagnostic.uuid}/respond/',
        data={'decision': 'maybe'},
        format='json',
    )
    assert response.status_code == 400
    assert response.json()['code'] == 'invalid_decision'


def test_respond_public_diagnostic_returns_409_for_invalid_transition(diagnostic):
    from rest_framework.test import APIClient
    # diagnostic is in DRAFT — cannot accept from DRAFT
    client = APIClient()
    response = client.post(
        f'/api/diagnostics/public/{diagnostic.uuid}/respond/',
        data={'decision': 'accept'},
        format='json',
    )
    assert response.status_code == 409


# ---------------------------------------------------------------------------
# delete_diagnostic_attachment — generated doc guard
# ---------------------------------------------------------------------------

def test_delete_diagnostic_attachment_returns_400_for_generated_attachment(
    admin_client, diagnostic,
):
    attachment = DiagnosticAttachment.objects.create(
        diagnostic=diagnostic,
        document_type=DiagnosticAttachment.DOC_TYPE_CONFIDENTIALITY,
        title='Auto-generated PDF',
        is_generated=True,
    )
    response = admin_client.delete(
        f'/api/diagnostics/{diagnostic.id}/attachments/{attachment.id}/delete/',
    )
    assert response.status_code == 400
    assert 'error' in response.json()


def test_delete_diagnostic_attachment_with_no_file_returns_204(admin_client, diagnostic):
    attachment = DiagnosticAttachment.objects.create(
        diagnostic=diagnostic,
        document_type=DiagnosticAttachment.DOC_TYPE_OTHER,
        title='No file attachment',
        is_generated=False,
    )
    response = admin_client.delete(
        f'/api/diagnostics/{diagnostic.id}/attachments/{attachment.id}/delete/',
    )
    assert response.status_code == 204


# ---------------------------------------------------------------------------
# upload_diagnostic_attachment — validation branches
# ---------------------------------------------------------------------------

def test_upload_attachment_returns_400_for_invalid_document_type(admin_client, diagnostic):
    pdf_file = SimpleUploadedFile('test.pdf', b'%PDF-1.4', content_type='application/pdf')
    response = admin_client.post(
        f'/api/diagnostics/{diagnostic.id}/attachments/upload/',
        data={'file': pdf_file, 'document_type': 'not_a_valid_type'},
        format='multipart',
    )
    assert response.status_code == 400
    assert 'Tipo de documento no válido' in response.json()['error']


def test_upload_attachment_with_custom_type_label_stores_label(admin_client, diagnostic):
    pdf_file = SimpleUploadedFile('test.pdf', b'%PDF-1.4', content_type='application/pdf')
    response = admin_client.post(
        f'/api/diagnostics/{diagnostic.id}/attachments/upload/',
        data={
            'file': pdf_file,
            'document_type': DiagnosticAttachment.DOC_TYPE_OTHER,
            'custom_type_label': 'My Custom Label',
        },
        format='multipart',
    )
    assert response.status_code == 201
    assert response.json()['custom_type_label'] == 'My Custom Label'


def test_upload_attachment_clears_custom_label_for_non_other_type(admin_client, diagnostic):
    pdf_file = SimpleUploadedFile('test.pdf', b'%PDF-1.4', content_type='application/pdf')
    response = admin_client.post(
        f'/api/diagnostics/{diagnostic.id}/attachments/upload/',
        data={
            'file': pdf_file,
            'document_type': DiagnosticAttachment.DOC_TYPE_LEGAL_ANNEX,
            'custom_type_label': 'Should be cleared',
        },
        format='multipart',
    )
    assert response.status_code == 201
    assert response.json().get('custom_type_label', '') == ''


# ---------------------------------------------------------------------------
# diagnostic_analytics — device detection from user agent strings
# ---------------------------------------------------------------------------

class TestDiagnosticAnalyticsDeviceDetection:
    def test_tablet_ua_counted_as_tablet(self, admin_client, diagnostic):
        from content.models.diagnostic_view_event import DiagnosticViewEvent

        DiagnosticViewEvent.objects.create(
            diagnostic=diagnostic,
            session_id='sess-tablet',
            ip_address='10.0.0.1',
            user_agent='Mozilla/5.0 (Linux; Android 11; Tablet Build) AppleWebKit/537.36',
        )

        response = admin_client.get(f'/api/diagnostics/{diagnostic.id}/analytics/')

        assert response.status_code == 200
        assert response.json()['device_breakdown']['tablet'] == 1

    def test_ipad_ua_counted_as_tablet(self, admin_client, diagnostic):
        from content.models.diagnostic_view_event import DiagnosticViewEvent

        DiagnosticViewEvent.objects.create(
            diagnostic=diagnostic,
            session_id='sess-ipad',
            ip_address='10.0.0.2',
            user_agent='Mozilla/5.0 (iPad; CPU OS 15_0 like Mac OS X) Mobile/15E148',
        )

        response = admin_client.get(f'/api/diagnostics/{diagnostic.id}/analytics/')

        assert response.status_code == 200
        assert response.json()['device_breakdown']['tablet'] == 1

    def test_mobile_ua_counted_as_mobile(self, admin_client, diagnostic):
        from content.models.diagnostic_view_event import DiagnosticViewEvent

        DiagnosticViewEvent.objects.create(
            diagnostic=diagnostic,
            session_id='sess-mobile',
            ip_address='10.0.0.3',
            user_agent='Mozilla/5.0 (iPhone; CPU iPhone OS 15_0) Mobile/19A346',
        )

        response = admin_client.get(f'/api/diagnostics/{diagnostic.id}/analytics/')

        assert response.status_code == 200
        assert response.json()['device_breakdown']['mobile'] == 1

    def test_android_ua_without_tablet_counted_as_mobile(self, admin_client, diagnostic):
        from content.models.diagnostic_view_event import DiagnosticViewEvent

        DiagnosticViewEvent.objects.create(
            diagnostic=diagnostic,
            session_id='sess-android',
            ip_address='10.0.0.4',
            user_agent='Mozilla/5.0 (Linux; Android 12; Pixel 6) Chrome/96.0',
        )

        response = admin_client.get(f'/api/diagnostics/{diagnostic.id}/analytics/')

        assert response.status_code == 200
        assert response.json()['device_breakdown']['mobile'] == 1

    def test_desktop_ua_counted_as_desktop(self, admin_client, diagnostic):
        from content.models.diagnostic_view_event import DiagnosticViewEvent

        DiagnosticViewEvent.objects.create(
            diagnostic=diagnostic,
            session_id='sess-desktop',
            ip_address='10.0.0.5',
            user_agent='Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/96.0',
        )

        response = admin_client.get(f'/api/diagnostics/{diagnostic.id}/analytics/')

        assert response.status_code == 200
        assert response.json()['device_breakdown']['desktop'] == 1

    def test_no_view_events_returns_empty_device_breakdown(self, admin_client, diagnostic):
        response = admin_client.get(f'/api/diagnostics/{diagnostic.id}/analytics/')

        assert response.status_code == 200
        breakdown = response.json()['device_breakdown']
        assert breakdown == {'desktop': 0, 'mobile': 0, 'tablet': 0}


# ---------------------------------------------------------------------------
# _parse_diagnostic_email — validation branches (via send_diagnostic_email)
# ---------------------------------------------------------------------------

class TestParseDiagnosticEmail:
    @freeze_time('2026-01-15 12:00:00')
    def test_rate_limit_returns_429(self, admin_client, diagnostic):
        from content.models.email_log import EmailLog
        from content.services.diagnostic_email_service import DiagnosticEmailService

        EmailLog.objects.create(
            template_key=DiagnosticEmailService.TEMPLATE_CUSTOM,
            recipient=diagnostic.client_email or 'c@example.com',
            subject='Test',
            status='sent',
            metadata={'diagnostic_uuid': str(diagnostic.uuid)},
            sent_at=timezone.now(),
        )

        response = admin_client.post(
            f'/api/diagnostics/{diagnostic.id}/email/send/',
            data={
                'recipient_email': 'c@example.com',
                'subject': 'Test Subject',
                'sections': json.dumps(['Hello']),
            },
            format='json',
        )

        assert response.status_code == 429

    def test_missing_recipient_email_returns_400(self, admin_client, diagnostic):
        response = admin_client.post(
            f'/api/diagnostics/{diagnostic.id}/email/send/',
            data={
                'recipient_email': '',
                'subject': 'Test',
                'sections': json.dumps(['Hello']),
            },
            format='json',
        )

        assert response.status_code == 400
        assert 'destinatario' in response.json()['error']

    def test_invalid_recipient_email_format_returns_400(self, admin_client, diagnostic):
        response = admin_client.post(
            f'/api/diagnostics/{diagnostic.id}/email/send/',
            data={
                'recipient_email': 'not-an-email',
                'subject': 'Test',
                'sections': json.dumps(['Hello']),
            },
            format='json',
        )

        assert response.status_code == 400
        assert 'destinatario' in response.json()['error']

    def test_empty_subject_returns_400(self, admin_client, diagnostic):
        response = admin_client.post(
            f'/api/diagnostics/{diagnostic.id}/email/send/',
            data={
                'recipient_email': 'client@example.com',
                'subject': '',
                'sections': json.dumps(['Hello']),
            },
            format='json',
        )

        assert response.status_code == 400
        assert 'asunto' in response.json()['error']

    def test_invalid_sections_json_returns_400(self, admin_client, diagnostic):
        response = admin_client.post(
            f'/api/diagnostics/{diagnostic.id}/email/send/',
            data={
                'recipient_email': 'client@example.com',
                'subject': 'Valid Subject',
                'sections': '{not valid json}',
            },
            format='json',
        )

        assert response.status_code == 400
        assert 'secciones' in response.json()['error']


# ---------------------------------------------------------------------------
# Public endpoints — visibility gate + throttling
# ---------------------------------------------------------------------------

class TestPublicVisibilityGate:
    def test_public_retrieve_hides_draft(self, api_client, diagnostic):
        response = api_client.get(f'/api/diagnostics/public/{diagnostic.uuid}/')
        assert response.status_code == 404
        assert response.json()['code'] == 'not_available'

    def test_public_retrieve_by_slug_hides_draft(self, api_client, diagnostic):
        diagnostic.slug = 'draft-hidden-slug'
        diagnostic.save(update_fields=['slug'])
        response = api_client.get(
            '/api/diagnostics/public/by-slug/draft-hidden-slug/',
        )
        assert response.status_code == 404
        assert response.json()['code'] == 'not_available'

    def test_public_retrieve_serves_sent(self, api_client, diagnostic):
        diagnostic.status = WebAppDiagnostic.Status.SENT
        diagnostic.save(update_fields=['status'])
        response = api_client.get(f'/api/diagnostics/public/{diagnostic.uuid}/')
        assert response.status_code == 200
        assert response.json()['client_name']


class TestPublicThrottling:
    """The mutating/expensive public endpoints must carry the anon throttle."""

    def test_respond_public_has_tracking_throttle(self):
        from content.throttles import TrackingAnonThrottle
        from content.views.diagnostic import respond_public_diagnostic

        assert TrackingAnonThrottle in respond_public_diagnostic.cls.throttle_classes

    def test_public_pdf_has_tracking_throttle(self):
        from content.throttles import TrackingAnonThrottle
        from content.views.diagnostic import download_public_diagnostic_pdf

        assert TrackingAnonThrottle in download_public_diagnostic_pdf.cls.throttle_classes


# ---------------------------------------------------------------------------
# bulk_diagnostic_action
# ---------------------------------------------------------------------------

class TestBulkDiagnosticAction:
    URL = '/api/diagnostics/bulk-action/'

    def test_delete_removes_selected(self, admin_client, diagnostic):
        response = admin_client.post(
            self.URL, {'ids': [diagnostic.id], 'action': 'delete'}, format='json',
        )
        assert response.status_code == 200
        assert response.json() == {'affected': 1, 'action': 'delete'}
        assert not WebAppDiagnostic.objects.filter(pk=diagnostic.id).exists()

    def test_finish_transitions_accepted_only(self, admin_client, diagnostic):
        diagnostic.status = WebAppDiagnostic.Status.ACCEPTED
        diagnostic.save(update_fields=['status'])
        response = admin_client.post(
            self.URL, {'ids': [diagnostic.id], 'action': 'finish'}, format='json',
        )
        assert response.status_code == 200
        assert response.json()['affected'] == 1
        diagnostic.refresh_from_db()
        assert diagnostic.status == WebAppDiagnostic.Status.FINISHED

    def test_finish_skips_draft(self, admin_client, diagnostic):
        response = admin_client.post(
            self.URL, {'ids': [diagnostic.id], 'action': 'finish'}, format='json',
        )
        assert response.status_code == 200
        assert response.json()['affected'] == 0
        diagnostic.refresh_from_db()
        assert diagnostic.status == WebAppDiagnostic.Status.DRAFT

    def test_requires_non_empty_ids_list(self, admin_client):
        response = admin_client.post(
            self.URL, {'ids': [], 'action': 'delete'}, format='json',
        )
        assert response.status_code == 400
        assert response.json()['code'] == 'ids_required'

    def test_rejects_unknown_action(self, admin_client, diagnostic):
        response = admin_client.post(
            self.URL, {'ids': [diagnostic.id], 'action': 'resend'}, format='json',
        )
        assert response.status_code == 400
        assert response.json()['code'] == 'invalid_bulk_action'

    def test_requires_admin(self, api_client, diagnostic):
        response = api_client.post(
            self.URL, {'ids': [diagnostic.id], 'action': 'delete'}, format='json',
        )
        assert response.status_code in (401, 403)


# ---------------------------------------------------------------------------
# Expiration
# ---------------------------------------------------------------------------

class TestDiagnosticExpiration:
    @freeze_time('2026-01-15 12:00:00')
    def test_initial_send_stamps_expires_at(self, admin_client, diagnostic):
        assert diagnostic.expires_at is None
        resp = admin_client.post(f'/api/diagnostics/{diagnostic.id}/send-initial/')
        assert resp.status_code == 200
        diagnostic.refresh_from_db()
        assert diagnostic.expires_at is not None
        assert diagnostic.expires_at > timezone.now()

    def test_list_serializer_exposes_expiry_fields(self, admin_client, diagnostic):
        resp = admin_client.get('/api/diagnostics/')
        assert resp.status_code == 200
        row = next(d for d in resp.json() if d['id'] == diagnostic.id)
        assert 'expires_at' in row
        assert 'is_expired' in row
        assert 'days_remaining' in row

    def test_public_view_serves_expired_without_sections(self, api_client, diagnostic):
        from django.utils import timezone as _tz
        from datetime import timedelta
        diagnostic.status = WebAppDiagnostic.Status.SENT
        diagnostic.expires_at = _tz.now() - timedelta(days=1)
        diagnostic.save(update_fields=['status', 'expires_at'])

        resp = api_client.get(f'/api/diagnostics/public/{diagnostic.uuid}/')
        assert resp.status_code == 200
        body = resp.json()
        assert body['status'] == 'expired'
        assert body['sections'] == []
        # on-read persistence flipped the stored status
        diagnostic.refresh_from_db()
        assert diagnostic.status == WebAppDiagnostic.Status.EXPIRED
