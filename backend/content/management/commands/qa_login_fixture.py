"""Create or resolve a protected child of ProjectApp's reusable QA login recipe."""

import json

from django.core.management.base import BaseCommand

from content.fake_qa_login import DEFAULT_TTL, MODES, role_fixture


class Command(BaseCommand):
    help = 'Issue or resolve a short-lived, role-based login fixture for isolated QA DEV.'

    def add_arguments(self, parser):
        parser.add_argument('action', choices=('issue', 'resolve'))
        parser.add_argument('--expected-sha', required=True)
        parser.add_argument('--case', required=True)
        parser.add_argument('--actor', required=True)
        parser.add_argument('--origin', required=True)
        parser.add_argument('--route', required=True)
        parser.add_argument('--mode', choices=MODES, default='prepare')
        parser.add_argument('--project-id', type=int)
        parser.add_argument('--workspace-id', type=int)
        parser.add_argument('--ttl', type=int, default=DEFAULT_TTL, help='Issuance lifetime in seconds.')

    def handle(self, *args, **options):
        keys = ('expected_sha', 'case', 'actor', 'origin', 'route', 'mode', 'project_id', 'workspace_id', 'ttl')
        metadata = role_fixture(options['action'], **{key: options[key] for key in keys})
        return json.dumps(metadata, ensure_ascii=False)
