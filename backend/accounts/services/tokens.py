import json
from datetime import timedelta

from django.utils.crypto import constant_time_compare, salted_hmac
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import AccessToken, RefreshToken


def _get_profile(user):
    """Read current authority before issuing account-bound tokens."""
    from accounts.models import UserProfile

    profile = UserProfile.objects.filter(
        user_id=user.pk,
    ).first()
    if profile is None:
        raise ValueError('A platform profile is required to issue this token.')
    return profile


def _get_access_version(user) -> int:
    return _get_profile(user).access_version


def get_tokens_for_user(user):
    """Generate JWT access + refresh tokens with custom claims."""
    profile = _get_profile(user)
    refresh = RefreshToken.for_user(user)

    refresh['access_version'] = profile.access_version
    refresh['role'] = profile.role
    refresh['is_onboarded'] = profile.is_onboarded
    refresh['email'] = user.email

    return {
        'access': str(refresh.access_token),
        'refresh': str(refresh),
    }


def get_verification_token_for_user(user):
    """
    Generate a short-lived signed token used during the verification step.
    This is NOT a full access token — just proves the user passed step 1 (temp password).
    """
    refresh = RefreshToken.for_user(user)
    refresh['purpose'] = 'verification'
    refresh['access_version'] = _get_access_version(user)
    refresh['email'] = user.email
    return str(refresh.access_token)


# ==========================================================================
# Password recovery — state-machine tokens
# ==========================================================================

PASSWORD_RESET_REQUEST_PURPOSE = 'password_reset_request'
PASSWORD_RESET_VERIFIED_PURPOSE = 'password_reset_verified'

REQUEST_TOKEN_LIFETIME = timedelta(minutes=10)
VERIFIED_TOKEN_LIFETIME = timedelta(minutes=5)


def get_password_reset_request_token(email: str, user) -> str:
    """Token of step 1: the address as it was typed and a seal of its account.

    Every address gets the same claims; ``user`` is None when there is no
    account. The seal is different in each token and only means something to
    ``password_reset_request_matches``.
    """
    token = AccessToken()
    token.set_exp(lifetime=REQUEST_TOKEN_LIFETIME)
    token['purpose'] = PASSWORD_RESET_REQUEST_PURPOSE
    token['email'] = email
    token['seal'] = _password_reset_seal(token['jti'], user)
    return str(token)


def password_reset_request_matches(payload: dict, user) -> bool:
    """Whether the request was made for this account and the access it still has."""
    return user is not None and constant_time_compare(
        payload.get('seal', ''), _password_reset_seal(payload.get('jti'), user),
    )


def _password_reset_seal(token_id: str, user) -> str:
    account = [user.pk, user.profile.access_version] if user else []
    return salted_hmac(
        'accounts.password-reset-request-v1',
        json.dumps([token_id, *account]),
        algorithm='sha256',
    ).hexdigest()


def get_password_reset_verified_token(user) -> str:
    token = AccessToken.for_user(user)
    token.set_exp(lifetime=VERIFIED_TOKEN_LIFETIME)
    token['purpose'] = PASSWORD_RESET_VERIFIED_PURPOSE
    token['password_version'] = get_password_reset_password_version(user)
    return str(token)


def get_password_reset_password_version(user) -> str:
    """Bind verified tokens to the current password without exposing its hash."""
    return salted_hmac(
        'accounts.password-reset-verified-v1',
        json.dumps([user.pk, user.password, _get_access_version(user)]),
        algorithm='sha256',
    ).hexdigest()


def decode_password_reset_token(token_str: str, expected_purpose: str) -> dict:
    """Decode a password-reset token. Raises ``rest_framework_simplejwt.TokenError``
    when the signature is invalid, the token is expired, or the ``purpose`` claim
    does not match ``expected_purpose``."""
    token = AccessToken(token_str)
    if token.get('purpose') != expected_purpose:
        raise TokenError('Token purpose mismatch.')
    return token.payload
