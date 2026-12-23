"""Tests for contact API views.

Covers: POST /api/new-contact/ (happy path, validation errors, hourly limits)
and that the contact inbox is not exposed at GET /api/contacts/.
"""
from unittest.mock import patch

import pytest
from django.db import OperationalError, connection
from django.urls import resolve, reverse
from django.utils import timezone

from accounts.models import AccessRateBucket
from content.models import Contact
from content.services import contact_limits
from content.services.contact_limits import MESSAGES_PER_VISITOR

pytestmark = pytest.mark.django_db


class TestContactInboxIsNotExposed:
    def test_contacts_path_is_not_routed_to_a_data_view(self, api_client, contact):
        """Fails if a view that lists Contact messages is mounted at /api/contacts/ again."""
        match = resolve('/api/contacts/')
        response = api_client.get('/api/contacts/')

        assert match.url_name == 'nuxt-page'
        assert contact.email.encode() not in response.content


class TestNewContactView:
    @patch('content.views.contact.send_email_notification')
    def test_creates_contact_returns_201(self, mock_email, api_client):
        payload = {
            'email': 'new@example.com',
            'phone_number': '+573009999999',
            'subject': 'New project',
            'message': 'I want a website.',
            'budget': '10-20K',
        }
        response = api_client.post(reverse('new-contact'), payload, format='json')
        assert response.status_code == 201
        assert Contact.objects.count() == 1
        assert Contact.objects.first().email == 'new@example.com'
        mock_email.assert_called_once()

    @patch('content.views.contact.send_email_notification')
    def test_creates_contact_without_optional_fields(self, mock_email, api_client):
        payload = {
            'email': 'min@example.com',
            'phone_number': '123',
            'subject': 'Quick question',
        }
        response = api_client.post(reverse('new-contact'), payload, format='json')
        assert response.status_code == 201

    @pytest.mark.parametrize(
        'phone', [{}, {'phone_number': ''}, {'phone_number': None}], ids=['missing', 'empty', 'null'],
    )
    @patch('content.views.contact.send_email_notification')
    def test_creates_contact_without_a_phone_number(self, mock_email, api_client, phone):
        """Fails if a visitor who leaves the phone empty cannot reach the team."""
        payload = {'email': 'nophone@example.com', 'subject': 'Ana', 'message': 'I want a website.', **phone}

        response = api_client.post(reverse('new-contact'), payload, format='json')

        assert response.status_code == 201
        assert Contact.objects.get(email='nophone@example.com').phone_number == ''
        assert 'Teléfono: No proporcionado' in mock_email.call_args[0][1]

    def test_returns_400_with_missing_email(self, api_client):
        payload = {
            'phone_number': '123',
            'subject': 'Test',
        }
        response = api_client.post(reverse('new-contact'), payload, format='json')
        assert response.status_code == 400
        assert 'email' in response.data

    def test_returns_400_with_invalid_email(self, api_client):
        payload = {
            'email': 'not-an-email',
            'phone_number': '123',
            'subject': 'Test',
        }
        response = api_client.post(reverse('new-contact'), payload, format='json')
        assert response.status_code == 400

    @patch('content.views.contact.send_email_notification')
    def test_email_notification_contains_subject(self, mock_email, api_client):
        payload = {
            'email': 'test@test.com',
            'phone_number': '123',
            'subject': 'Important Project',
            'message': 'Details here.',
        }
        api_client.post(reverse('new-contact'), payload, format='json')
        call_args = mock_email.call_args
        assert 'Important Project' in call_args[0][0]


VISITOR = '203.0.113.7'
OTHER_VISITOR = '198.51.100.4'


def _send(client, forwarded_for, **changes):
    """Post a message the way nginx passes it on: the address it saw goes last."""
    payload = {'email': 'ana@example.com', 'subject': 'Ana', 'message': 'I want a website.', **changes}
    return client.post(reverse('new-contact'), payload, format='json', HTTP_X_FORWARDED_FOR=forwarded_for)


class TestContactFormLimits:
    @pytest.fixture
    def mailed(self):
        with patch('content.views.contact.send_email_notification') as send:
            yield send

    def test_asks_a_visitor_over_the_limit_to_wait(self, mailed, api_client):
        """Fails if one visitor can fill the inbox of the team without end."""
        accepted = [_send(api_client, VISITOR).status_code for _ in range(MESSAGES_PER_VISITOR)]

        refused = _send(api_client, VISITOR)

        assert accepted == [201] * MESSAGES_PER_VISITOR
        assert (refused.status_code, refused.data['code']) == (429, 'contact_limit')
        assert 0 < int(refused['Retry-After']) <= 3600
        assert Contact.objects.count() == MESSAGES_PER_VISITOR
        assert mailed.call_count == MESSAGES_PER_VISITOR
        assert VISITOR not in str(list(AccessRateBucket.objects.values()))

    def test_only_the_address_added_by_the_web_server_counts(self, mailed, api_client):
        """Fails if writing another address in front avoids the limit, or uses up the one of somebody else."""
        for number in range(MESSAGES_PER_VISITOR):
            _send(api_client, f'10.0.0.{number}, {VISITOR}')

        refused = _send(api_client, f'10.0.0.99, {VISITOR}')
        somebody_else = _send(api_client, f'{VISITOR}, {OTHER_VISITOR}')

        assert refused.status_code == 429
        assert somebody_else.status_code == 201

    def test_a_message_with_wrong_data_does_not_count(self, mailed, api_client):
        """Fails if correcting the email a few times leaves the visitor without a turn."""
        for _ in range(MESSAGES_PER_VISITOR):
            _send(api_client, VISITOR, email='not-an-email')

        assert _send(api_client, VISITOR).status_code == 201

    def test_the_visitor_can_write_again_after_the_hour(self, mailed, api_client):
        """Fails if the limit does not free up."""
        for _ in range(MESSAGES_PER_VISITOR + 1):
            _send(api_client, VISITOR)
        over_an_hour_ago = timezone.now().timestamp() - 3601
        AccessRateBucket.objects.update(requests=[over_an_hour_ago] * MESSAGES_PER_VISITOR)

        assert _send(api_client, VISITOR).status_code == 201

    def test_without_an_address_visitors_are_not_counted_together(self, mailed, api_client):
        """Fails if losing the proxy header leaves one limit for all the visitors."""
        payload = {'email': 'ana@example.com', 'subject': 'Ana'}
        answers = [
            api_client.post(reverse('new-contact'), payload, format='json', REMOTE_ADDR='').status_code
            for _ in range(MESSAGES_PER_VISITOR + 1)
        ]

        assert answers == [201] * (MESSAGES_PER_VISITOR + 1)

    def test_past_the_limit_of_the_form_messages_are_saved_and_the_team_is_told(
        self, mailed, api_client, monkeypatch,
    ):
        """Fails if a flood closes the form, or if a message is saved and nobody finds out."""
        monkeypatch.setattr(contact_limits, 'EMAILS_PER_HOUR', 2)

        answers = [
            _send(api_client, f'198.51.100.{number}', email=f'visitor{number}@example.com').status_code
            for number in range(1, 6)
        ]

        subjects = [call.args[0] for call in mailed.call_args_list]
        notice = mailed.call_args_list[-1].args[1]
        assert answers == [201] * 5
        assert Contact.objects.count() == 5
        assert subjects[:2] == ['Nuevo mensaje de contacto: Ana'] * 2
        assert subjects[2:] == ['Contacto: hay mensajes nuevos que se guardan sin correo']
        assert 'visitor3@example.com' in notice
        assert '/admin/content/contact/' in notice

    def test_keeps_receiving_messages_when_the_counter_fails(self, mailed, api_client):
        """Fails if the form stops working together with its counter."""
        broken = OperationalError('counter unavailable')
        with patch.object(AccessRateBucket.objects, 'select_for_update', side_effect=broken):
            response = _send(api_client, VISITOR)

        assert response.status_code == 201
        assert Contact.objects.count() == 1
        mailed.assert_called_once()

    @pytest.mark.django_db(transaction=True)
    def test_the_message_is_stored_before_its_email_leaves(self, mailed, api_client):
        """Fails if a mail server that hangs can undo the message, or hold the counters of everybody."""
        open_transactions = []
        mailed.side_effect = lambda *message: open_transactions.append(connection.in_atomic_block)

        response = _send(api_client, VISITOR)

        assert response.status_code == 201
        assert open_transactions == [False]
