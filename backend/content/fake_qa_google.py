"""Local Google provider double for the disposable ProjectApp QA server."""

import json
import os
from hashlib import sha256
from types import SimpleNamespace

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import CommandError
from django.db import transaction
from django.utils import timezone

from accounts.access_models import AccessEvent, GoogleIdentity, LoginChallenge
from accounts.models import UserProfile
from content.fake_qa_admission import backend_runtime
from content.fake_qa_copy import SETTINGS_MODULE, copy_lock, read_private_json, write_private_json
from content.fake_qa_login import prepared_context
from content.fake_qa_profiles import STAFF_ACTOR, profile_actors


CLIENT_ID = 'projectapp-qa-simulated.invalid'
KEY_ID = 'projectapp-qa-dev'
CERTS_URL = 'https://www.googleapis.com/oauth2/v1/certs'
CASE_ID = 'PA-315-C02'
INACTIVE_EMAIL = 'qa-google-inactive@example.test'
ABSENT_EMAIL = 'qa-google-absent@example.test'
SUBJECTS = {
    'staff': 'qa-c02-staff',
    'inactive': 'qa-c02-inactive',
    'absent': 'qa-c02-absent',
}


def _context():
    if (
        settings.SETTINGS_MODULE != SETTINGS_MODULE
        or settings.IS_PRODUCTION
        or os.environ.get('DJANGO_ENV') == 'production'
        or os.environ.get('QA_GOOGLE_SIMULATION') != '1'
        or settings.GOOGLE_OAUTH_CLIENT_ID != CLIENT_ID
    ):
        raise CommandError('Google simulado requiere habilitación expresa y la configuración aislada de QA DEV.')
    runtime = backend_runtime()
    root, manifest, _ = prepared_context(runtime['sha'])
    if manifest['recipe']['profile'] != 'staff':
        raise CommandError('Google simulado requiere la receta ficticia de staff.')
    path = root / 'private' / ("qa-google-" + runtime['launch_id'] + ".json")
    identity = {key: runtime[key] for key in ('copy_id', 'sha', 'origin', 'api_origin', 'launch_id', 'boot_id')}
    return root, manifest['recipe'], path, identity


def _people():
    actors = profile_actors('staff')
    staff = actors[STAFF_ACTOR]
    User = get_user_model()
    inactive, created = User.objects.get_or_create(
        username=INACTIVE_EMAIL,
        defaults={'email': INACTIVE_EMAIL, 'is_active': False, 'is_staff': True},
    )
    if created:
        inactive.set_unusable_password()
        inactive.save(update_fields=['password'])
        UserProfile.objects.create(user=inactive, role=staff.profile.role)
    if (inactive.email != INACTIVE_EMAIL or inactive.is_active or not inactive.is_staff
            or inactive.is_superuser or inactive.profile.role != staff.profile.role):
        raise CommandError('La cuenta ficticia inactiva no conserva los permisos de staff previstos.')
    if User.objects.filter(email__iexact=ABSENT_EMAIL).exists() or GoogleIdentity.objects.filter(subject=SUBJECTS['absent']).exists():
        raise CommandError('La identidad ficticia ausente ya pertenece a la copia.')
    for variant, actor in (('staff', staff), ('inactive', inactive)):
        subject = SUBJECTS[variant]
        if GoogleIdentity.objects.filter(subject=subject).exclude(user=actor).exists():
            raise CommandError('El vínculo sintético pertenece a otro actor.')
        link, _ = GoogleIdentity.objects.get_or_create(user=actor, defaults={'subject': subject})
        if link.subject != subject:
            raise CommandError('El vínculo existente difiere de la receta de Google simulada.')
    return {
        'staff': {'email': staff.email, 'subject': SUBJECTS['staff'], 'id': staff.pk},
        'inactive': {'email': inactive.email, 'subject': SUBJECTS['inactive'], 'id': inactive.pk},
        'absent': {'email': ABSENT_EMAIL, 'subject': SUBJECTS['absent']},
    }


def prepare_provider():
    root, recipe, path, identity = _context()
    with copy_lock(root):
        if path.exists() or path.is_symlink():
            raise CommandError('Este arranque ya tiene un proveedor simulado.')
        private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        private_pem = private_key.private_bytes(
            serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption(),
        ).decode()
        public_pem = private_key.public_key().public_bytes(
            serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo,
        ).decode()
        with transaction.atomic():
            cases = _people()
        write_private_json(path, {
            'schema_version': 1, 'mode': 'GOOGLE SIMULADO', 'case_id': CASE_ID,
            'identity': identity, 'client_id': CLIENT_ID, 'key_id': KEY_ID,
            'seed': recipe['seed'], 'anchor_date': recipe['anchor_date'], 'cases': cases,
            'private_pem': private_pem, 'public_pem': public_pem,
        })
    return path


def load_provider():
    _, _, path, identity = _context()
    fixture = read_private_json(path)
    if (
        fixture.get('schema_version') != 1 or fixture.get('mode') != 'GOOGLE SIMULADO'
        or fixture.get('identity') != identity or fixture.get('client_id') != CLIENT_ID
        or fixture.get('key_id') != KEY_ID
    ):
        raise CommandError('El proveedor simulado no pertenece al arranque de esta copia.')
    return fixture


def certificate_transport(fixture):
    """Respond only to the Google verifier's certificate read in this process."""
    certificates = json.dumps({KEY_ID: fixture['public_pem']}).encode()

    def request(url, method='GET', **kwargs):
        if url != CERTS_URL or method != 'GET':
            raise RuntimeError('El doble de Google sólo admite la lectura del certificado.')
        return SimpleNamespace(status=200, data=certificates)

    return request


def identity_snapshot():
    fixture = load_provider()
    users = list(get_user_model().objects.order_by('id').values_list('id', 'email', 'is_active', 'is_staff', 'is_superuser'))
    links = list(GoogleIdentity.objects.order_by('id').values_list('id', 'user_id', 'subject'))
    digest = sha256(json.dumps([users, links], ensure_ascii=True).encode()).hexdigest()
    logins = AccessEvent.objects.filter(action='login', method='google', surface='panel')
    open_challenges = LoginChallenge.objects.filter(
        surface='panel', identity_digest='', closed=False, expires_at__gt=timezone.now(),
    )
    return {
        'mode': fixture['mode'], 'sha': fixture['identity']['sha'], 'origin': fixture['identity']['origin'],
        'seed': fixture['seed'], 'anchor_date': fixture['anchor_date'],
        'users': len(users), 'links': len(links), 'identity_digest': digest,
        'google_panel_logins': logins.count(),
        'staff_google_panel_logins': logins.filter(user_id=fixture['cases']['staff']['id']).count(),
        'open_google_panel_challenges': open_challenges.count(),
    }
