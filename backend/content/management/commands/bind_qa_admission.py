"""Bind an existing private role reference to the titular browser for an attempt."""

import json

from django.core.management.base import BaseCommand

from content.fake_qa_binding import bind_browser
from content.fake_qa_login import role_fixture
from content.management.commands.qa_login_fixture import REFERENCE_FIELDS, add_reference_arguments


class Command(BaseCommand):
    help = 'Bind a resolved QA DEV role reference to a single browser instance.'

    def add_arguments(self, parser):
        add_reference_arguments(parser)
        parser.add_argument('--attempt', required=True)
        parser.add_argument('--browser', required=True)
        parser.add_argument('--browser-instance', required=True)
        parser.add_argument('--prepare-proof-sha256')
        parser.add_argument('--require', dest='capabilities', action='append', default=[])

    def handle(self, *args, **options):
        fixture = role_fixture('resolve', **{key: options[key] for key in REFERENCE_FIELDS})
        return json.dumps(bind_browser(
            fixture, attempt=options['attempt'], browser=options['browser'],
            instance=options['browser_instance'], capabilities=options['capabilities'],
            prepare_proof_sha256=options['prepare_proof_sha256'],
        ), ensure_ascii=False)
