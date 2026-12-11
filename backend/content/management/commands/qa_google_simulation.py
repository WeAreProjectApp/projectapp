"""Run the Google boundary double only in an explicitly prepared QA copy."""

import json
from unittest.mock import patch
from urllib.parse import urlsplit

from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError

from content.fake_qa_google import certificate_transport, identity_snapshot, load_provider, prepare_provider


class Command(BaseCommand):
    help = 'Prepare, serve or inspect the disposable Google simulation.'

    def add_arguments(self, parser):
        parser.add_argument('action', choices=('prepare', 'serve', 'snapshot'))
        parser.add_argument('--listen')

    def handle(self, *args, **options):
        if options['action'] == 'prepare':
            return str(prepare_provider())
        if options['action'] == 'snapshot':
            return json.dumps(identity_snapshot())

        fixture = load_provider()
        expected = urlsplit(fixture['identity']['api_origin']).netloc
        if options['listen'] != expected:
            raise CommandError('El doble sólo puede servir el destino de API de su copia.')
        with patch('accounts.services.google_access._verification_request', return_value=certificate_transport(fixture)):
            call_command('runserver', expected, use_reloader=False)
