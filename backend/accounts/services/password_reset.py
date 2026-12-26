"""Business logic for the platform forgot-password flow.

State between the three HTTP steps is carried in short-lived JWTs (see
``accounts.services.tokens``). The OTP itself lives in ``VerificationCode``.
"""
import hashlib
import logging
from datetime import timedelta

from content.services.email_delivery_service import (
    DeliveryClassification,
    EmailDeliveryGateway,
)
from django.conf import settings
from django.contrib.auth import get_user_model, password_validation
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import F
from django.template.loader import render_to_string
from django.utils import timezone
from django.utils.crypto import constant_time_compare
from rest_framework_simplejwt.exceptions import TokenError

from accounts.models import VerificationCode
from accounts.services.tokens import (
    PASSWORD_RESET_REQUEST_PURPOSE,
    PASSWORD_RESET_VERIFIED_PURPOSE,
    decode_password_reset_token,
    get_password_reset_password_version,
    get_password_reset_request_token,
    get_password_reset_verified_token,
    get_tokens_for_user,
    password_reset_request_matches,
)
from accounts.services.verification import send_otp

logger = logging.getLogger('accounts.services.password_reset')
User = get_user_model()

COOLDOWN_SECONDS = 60
MAX_CODES_PER_HOUR = 5


class PasswordResetError(Exception):
    """Service-level error with a stable code + optional payload extras.

    Views map this to HTTP responses.
    """

    def __init__(self, code: str, http_status: int = 400, extra: dict | None = None):
        self.code = code
        self.http_status = http_status
        self.extra = extra or {}
        super().__init__(code)


def _email_hash(email: str) -> str:
    return hashlib.sha256(email.encode('utf-8')).hexdigest()[:12]


def _recoverable_accounts():
    return User.objects.filter(is_active=True, profile__isnull=False).select_related('profile')


def _issue_reset_code(user) -> VerificationCode | None:
    """Store the account's next code, or return None while it has to wait.

    The account row serializes simultaneous requests, so two of them cannot
    both take the last code of the hour. It is released before any email leaves:
    the code is stored as spent and ``_enable_reset_code`` makes it valid.
    """
    with transaction.atomic():
        User.objects.select_for_update().get(pk=user.pk)
        now = timezone.now()
        codes = VerificationCode.objects.filter(
            user=user, purpose=VerificationCode.PURPOSE_PASSWORD_RESET,
        )
        if codes.filter(created_at__gte=now - timedelta(seconds=COOLDOWN_SECONDS)).exists():
            return None
        if codes.filter(created_at__gte=now - timedelta(hours=1)).count() >= MAX_CODES_PER_HOUR:
            return None
        return VerificationCode.objects.create(
            user=user,
            code=VerificationCode.generate_code(),
            purpose=VerificationCode.PURPOSE_PASSWORD_RESET,
            expires_at=now + timedelta(minutes=VerificationCode.EXPIRY_MINUTES),
            is_used=True,
        )


def _enable_reset_code(otp: VerificationCode) -> None:
    """Make the code that was just emailed the only valid one of its account."""
    codes = VerificationCode.objects.filter(user_id=otp.user_id, purpose=otp.purpose)
    with transaction.atomic():
        codes.filter(is_used=False).update(is_used=True)
        codes.filter(pk=otp.pk).update(is_used=False)


def request_password_reset(email: str) -> str:
    """Step 1. Any address takes the same path: one lookup, one task, one token.

    ``send_reset_code`` does the rest in the worker, so nothing that only an
    account has (its limits, its email, a mail server that fails) shows here.
    """
    from accounts.tasks_access import deliver_password_reset_code

    email_lower = (email or '').lower().strip()
    user = _recoverable_accounts().filter(email__iexact=email_lower).first()
    deliver_password_reset_code(user.pk if user else None)
    logger.info(
        'password_reset_requested',
        extra={'email_hash': _email_hash(email_lower), 'user_found': user is not None},
    )
    return get_password_reset_request_token(email_lower, user)


def send_reset_code(user_id: int) -> None:
    """Email the account its next code, unless it still has to wait for one."""
    user = _recoverable_accounts().filter(pk=user_id).first()
    otp = _issue_reset_code(user) if user else None
    if otp is None:
        logger.info('password_reset_code_not_issued', extra={'user_id': user_id})
        return
    try:
        send_otp(user, otp)
    except Exception as exc:  # noqa: BLE001 — the email history already has the failed delivery
        # A code that never left must not use up the wait or the hourly limit.
        otp.delete()
        logger.warning(
            'password_reset_email_failure',
            extra={'user_id': user_id, 'reason': type(exc).__name__},
        )
        return
    _enable_reset_code(otp)


def verify_reset_code(request_token: str, code: str) -> str:
    """Step 2. Validates the OTP and returns a verified token.

    A code that does not work has one answer, whatever the reason: it is wrong,
    it expired, it was used, it ran out of attempts, or it never existed.
    """
    try:
        payload = decode_password_reset_token(request_token, expected_purpose=PASSWORD_RESET_REQUEST_PURPOSE)
    except TokenError:
        raise PasswordResetError('invalid_or_expired_token', http_status=401)

    user = _recoverable_accounts().filter(email__iexact=payload.get('email', '')).first()
    # 0 is nobody: an address without account runs the same queries and finds nothing.
    account_id = user.pk if password_reset_request_matches(payload, user) else 0
    latest = (
        VerificationCode.objects
        .filter(user_id=account_id, purpose=VerificationCode.PURPOSE_PASSWORD_RESET, is_used=False)
        .order_by('-created_at')
        .first()
    )

    # Conditional writes: simultaneous requests each use up one attempt, and
    # only one of them can spend the code.
    usable = VerificationCode.objects.filter(
        pk=latest.pk if latest else 0, is_used=False, attempts__lt=VerificationCode.MAX_ATTEMPTS,
    )
    if latest is None or latest.is_expired or latest.code != code:
        usable.update(attempts=F('attempts') + 1)
        raise PasswordResetError('invalid_code')

    if not usable.update(is_used=True):
        raise PasswordResetError('invalid_code')
    logger.info('password_reset_code_verified', extra={'user_id': user.pk})
    return get_password_reset_verified_token(user)


def confirm_password_reset(verified_token: str, new_password: str, *, request=None) -> dict:
    """Step 3. Sets the new password, fires the confirmation email, and returns
    a session payload identical in shape to a successful /login/ response.

    An account that had never signed in finishes its first access here: the
    emailed code already proved its address, so nobody asks it for another one."""
    try:
        payload = decode_password_reset_token(verified_token, expected_purpose=PASSWORD_RESET_VERIFIED_PURPOSE)
    except TokenError:
        raise PasswordResetError('invalid_or_expired_token', http_status=401)

    user_id = payload.get('user_id')
    if not user_id:
        raise PasswordResetError('invalid_or_expired_token', http_status=401)

    user = User.objects.filter(
        pk=user_id,
        is_active=True,
        profile__isnull=False,
    ).select_related('profile').first()
    if not user:
        raise PasswordResetError('invalid_or_expired_token', http_status=401)

    password_version = payload.get('password_version')
    if not isinstance(password_version, str) or not constant_time_compare(
        password_version, get_password_reset_password_version(user),
    ):
        raise PasswordResetError('invalid_or_expired_token', http_status=401)

    original_password = user.password
    try:
        validate_password(new_password, user=user)
    except ValidationError as exc:
        raise PasswordResetError('weak_password', extra={'errors': list(exc.messages)})

    user.set_password(new_password)
    # A password change after the token check must win over this stale reset.
    with transaction.atomic():
        updated = User.objects.filter(
            pk=user.pk, password=original_password,
        ).update(password=user.password)
        if updated == 1:
            from accounts.services.access import complete_access, revoke
            revoke(user)
            user.profile.refresh_from_db()
            if not user.profile.is_onboarded:
                user = complete_access(
                    user, method='code', surface='platform', request=request, keep_password=True,
                )
    if updated != 1:
        raise PasswordResetError('invalid_or_expired_token', http_status=401)

    password_validation.password_changed(new_password, user)

    try:
        send_password_changed_notification(user)
    except Exception as exc:  # noqa: BLE001 — email failures must not roll back password change
        logger.warning(
            'password_reset_email_failure',
            extra={'user_id': user.pk, 'reason': str(exc)},
        )

    logger.info('password_reset_completed', extra={'user_id': user.pk})

    tokens = get_tokens_for_user(user)
    profile = getattr(user, 'profile', None)
    # Lazy import: serializer pulls models we want to keep out of the
    # service module's import graph for testability.
    from accounts.serializers import UserProfileSerializer
    return {
        'access': tokens['access'],
        'refresh': tokens['refresh'],
        'user': UserProfileSerializer(profile).data if profile else None,
    }


def send_password_changed_notification(user) -> None:
    """Renders and sends the post-reset confirmation email. Best-effort:
    callers are responsible for swallowing exceptions."""
    context = {
        'user': user,
        'changed_at': timezone.now(),
        'support_email': 'team@projectapp.co',
    }
    html_message = render_to_string('emails/password_reset_completed.html', context)
    text_message = render_to_string('emails/password_reset_completed.txt', context)
    EmailDeliveryGateway.send_plain(
        subject='Se restableció la contraseña de tu cuenta — ProjectApp',
        body=text_message,
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipients=[user.email],
        html_body=html_message,
        template_key='password_changed',
        classification=DeliveryClassification.SECURITY,
        fail_silently=False,
    )
