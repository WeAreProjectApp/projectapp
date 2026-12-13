"""Prepare the private launch marker used by QA DEV's admission probes."""

from django.core.management.base import BaseCommand

from content.fake_qa_admission import prepare_runtime


class Command(BaseCommand):
    help = 'Prepare a private launch marker for the current isolated QA copy.'

    def add_arguments(self, parser):
        parser.add_argument('--expected-sha', required=True)
        parser.add_argument('--origin', required=True)
        parser.add_argument('--api-origin', required=True)

    def handle(self, *args, **options):
        return str(prepare_runtime(options['expected_sha'], options['origin'], options['api_origin']))
