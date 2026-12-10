"""Prepare or verify one QA profile in a reserved, isolated DevQA copy."""

import json
import os
import secrets

from django.contrib.auth import get_user_model
from django.contrib.auth.hashers import check_password
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError

from content.fake_data import DEFAULT_COUNT, add_seed_arguments, seed_context
from content.fake_data_files import fake_data_transaction
from content.fake_qa_copy import (
    MANIFEST_NAME, RECIPE_VERSION, SETTINGS_MODULE, configured_copy as _configured_copy,
    copy_lock as _copy_lock, read_private_json as _read_private_json,
    write_private_json as _write_manifest,
)
from content.fake_qa_profiles import (
    PROFILE_ACTORS, check_b04_actor_catalog, profile_actors, profile_baseline, seed_profile,
)
from content.management.commands.create_fake_data import Command as BaseSeedCommand
from content.models import ExpenseRecord, HostingRecord, IncomeRecord


def _install_credentials(path, actors):
    passwords = {email: secrets.token_urlsafe(32) for email in actors}
    # Exclusive file creation keeps any existing access material intact.
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    except FileExistsError:
        raise CommandError('Ya existe un archivo de acceso QA. Conserva la copia para revisión.') from None
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as output:
            json.dump(passwords, output)
        for email, actor in actors.items():
            actor.set_password(passwords[email])
            actor.save(update_fields=['password'])
    except BaseException:
        path.unlink(missing_ok=True)
        raise


def _validate_credentials(path, actors):
    passwords = _read_private_json(path)
    for email, actor in actors.items():
        password = passwords.get(email)
        if not isinstance(password, str) or not check_password(password, actor.password):
            raise CommandError(f'El actor {email} no tiene acceso local utilizable.')


def _verify_empty_copy():
    populated_model = BaseSeedCommand._first_populated_business_model()
    if populated_model:
        raise CommandError(f'La base contiene {populated_model} sin un manifiesto compatible.')
    for model in (get_user_model(), IncomeRecord, ExpenseRecord, HostingRecord):
        if model.objects.exists():
            raise CommandError(f'La base contiene {model._meta.label} sin un manifiesto compatible.')


def _generate(profile, context, count, credentials, mail_path):
    _verify_empty_copy()
    installed = False
    try:
        with fake_data_transaction():
            call_command('create_fake_data', count=count, seed=context.seed, anchor_date=context.anchor_date)
            seed_profile(profile, context)
            actors = profile_actors(profile)
            _install_credentials(credentials, actors)
            installed = True
            _validate_credentials(credentials, actors)
            return profile_baseline(profile, actors, context, mail_path)
    except BaseException:
        if installed:
            credentials.unlink(missing_ok=True)
        raise


class Command(BaseCommand):
    help = 'Prepare or verify a role-based corpus for one disposable ProjectApp DevQA copy.'

    def add_arguments(self, parser):
        add_seed_arguments(parser, count_default=DEFAULT_COUNT)
        parser.add_argument('--profile', choices=PROFILE_ACTORS, required=True)
        parser.add_argument('--expected-sha', required=True)

    def handle(self, *args, **options):
        root, copy = _configured_copy(options['expected_sha'])
        profile = options['profile']
        context = seed_context(options, f'qa-profile:{profile}')
        count = options['count']
        if options['anchor_date'] is None or count < 1:
            raise CommandError('Indica una --anchor-date explícita y un --count positivo.')

        manifest_path = root / MANIFEST_NAME
        credentials = root / 'private' / f'{profile}-access.json'
        recipe = {
            'profile': profile, 'sha': options['expected_sha'], 'settings': SETTINGS_MODULE,
            'count': count, 'seed': context.seed, 'anchor_date': context.anchor_date.isoformat(),
        }

        with _copy_lock(root):
            if os.path.lexists(manifest_path):
                previous = _read_private_json(manifest_path)
                for key, expected in (('schema_version', RECIPE_VERSION), ('recipe', recipe), ('copy', copy)):
                    if previous.get(key) != expected:
                        raise CommandError(f'El manifiesto no coincide en {key}. Conserva el corpus existente.')
                check_b04_actor_catalog(previous)
                actors = profile_actors(profile)
                _validate_credentials(credentials, actors)
                baseline = profile_baseline(profile, actors, context, root / 'mail')
                original = previous.get('baseline')
                if not isinstance(original, dict):
                    raise CommandError('El manifiesto carece de línea base.')
                changed = sorted(key for key in baseline.keys() | original.keys() if baseline.get(key) != original.get(key))
                if changed:
                    raise CommandError(f'La línea base cambió en {", ".join(changed)}. Usa otra copia aislada autorizada.')
                mode = 'reutilizado'
            else:
                if os.path.lexists(credentials):
                    raise CommandError('Existe acceso QA sin manifiesto. Conserva la copia para revisión.')
                baseline = _generate(profile, context, count, credentials, root / 'mail')
                mode = 'generado'

            _write_manifest(manifest_path, {
                'schema_version': RECIPE_VERSION, 'mode': mode,
                'recipe': recipe, 'copy': copy, 'baseline': baseline,
            })

        self.stdout.write(f'Corpus {profile} {mode}. Manifiesto: {manifest_path}')
