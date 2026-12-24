"""
LinkedIn OAuth 2.0 + Post Publishing Service.

Handles:
- OAuth 2.0 authorization code flow (3-legged)
- Encrypted token storage via LinkedInToken singleton model
- Automatic token refresh when access token expires
- Image upload via LinkedIn Images API
- Publishing blog post summaries with cover images to LinkedIn

LinkedIn API docs:
  - Auth: https://learn.microsoft.com/en-us/linkedin/shared/authentication/authorization-code-flow
  - Posts: https://learn.microsoft.com/en-us/linkedin/marketing/community-management/shares/posts-api?view=li-lms-2026-03
  - Images: https://learn.microsoft.com/en-us/linkedin/marketing/community-management/shares/images-api?view=li-lms-2026-03
"""

import logging
from datetime import timedelta
from functools import wraps
from urllib.parse import urlencode

import requests
from django.conf import settings
from django.utils import timezone

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

LINKEDIN_AUTH_URL = 'https://www.linkedin.com/oauth/v2/authorization'
LINKEDIN_TOKEN_URL = 'https://www.linkedin.com/oauth/v2/accessToken'
LINKEDIN_USERINFO_URL = 'https://api.linkedin.com/v2/userinfo'
LINKEDIN_POSTS_URL = 'https://api.linkedin.com/rest/posts'
LINKEDIN_IMAGES_URL = 'https://api.linkedin.com/rest/images'

LINKEDIN_SCOPES = 'openid profile email w_member_social'
LINKEDIN_API_VERSION = '202603'

# LinkedIn refresh tokens last 60 days
_REFRESH_TOKEN_LIFETIME_DAYS = 60

NOT_SENT_MESSAGE = 'No se pudo enviar a LinkedIn y no se publicó nada. Intenta de nuevo.'


def unconfirmed_message(reason: str) -> str:
    """What to say when nobody can tell whether a post is out: never that it was not published."""
    return f'{reason}, así que no sabemos si se publicó. Revisa tu perfil antes de volver a intentarlo.'


def _api_headers(access_token: str, content_type: str = 'application/json') -> dict:
    """Standard headers for LinkedIn REST API calls."""
    return {
        'Authorization': f'Bearer {access_token}',
        'Content-Type': content_type,
        'X-Restli-Protocol-Version': '2.0.0',
        'LinkedIn-Version': LINKEDIN_API_VERSION,
    }


# ---------------------------------------------------------------------------
# Token persistence (encrypted singleton model)
# ---------------------------------------------------------------------------

def _save_token(token_response: dict) -> None:
    """
    Persist token data from LinkedIn token endpoint to the encrypted model.

    Expects keys: access_token, expires_in, and optionally refresh_token.
    """
    from content.models import LinkedInToken

    token = LinkedInToken.load()
    now = timezone.now()

    token.set_access_token(token_response['access_token'])
    token.expires_at = now + timedelta(seconds=token_response.get('expires_in', 5_184_000))
    token.obtained_at = now

    refresh = token_response.get('refresh_token')
    if refresh:
        token.set_refresh_token(refresh)
        token.refresh_token_expires_at = now + timedelta(days=_REFRESH_TOKEN_LIFETIME_DAYS)

    token.save()
    logger.info('LinkedIn token saved (encrypted) — expires at %s.', token.expires_at)


def _clear_token() -> None:
    """Remove all stored token data."""
    from content.models import LinkedInToken

    token = LinkedInToken.load()
    token.clear()
    token.save()
    logger.info('LinkedIn token cleared.')


def _classify_refresh_failure(response) -> str:
    """Only explicit credential rejection permits clearing stored OAuth data."""
    if response.status_code == 429 or 500 <= response.status_code <= 599:
        return 'transient'
    if response.status_code not in (400, 401):
        return 'unclassified'

    rejected_errors = ('invalid_grant', 'invalid_token')
    try:
        body = response.json()
    except ValueError:
        return (
            'credential_rejected'
            if response.text in rejected_errors
            else 'unclassified'
        )

    if not isinstance(body, dict):
        return 'unclassified'
    error = body.get('error')
    if isinstance(error, str) and error in rejected_errors:
        return 'credential_rejected'
    description = body.get('error_description')
    if (
        error == 'invalid_request'
        and isinstance(description, str)
        and ' '.join(description.split()) == (
            'The provided authorization grant or refresh token is invalid, expired or revoked'
        )
    ):
        return 'credential_rejected'
    return 'unclassified'


def _refresh_access_token() -> str | None:
    """
    Attempt to refresh the access token using the stored refresh token.

    Returns the new access token on success, None on failure.
    """
    from content.models import LinkedInToken

    token = LinkedInToken.load()
    refresh_tok = token.get_refresh_token()

    if not refresh_tok or token.is_refresh_expired:
        logger.warning('No valid refresh token available — clearing token.')
        _clear_token()
        return None

    resp = requests.post(
        LINKEDIN_TOKEN_URL,
        data={
            'grant_type': 'refresh_token',
            'refresh_token': refresh_tok,
            'client_id': settings.LINKEDIN_CLIENT_ID,
            'client_secret': settings.LINKEDIN_CLIENT_SECRET,
        },
        headers={'Content-Type': 'application/x-www-form-urlencoded'},
        timeout=15,
    )

    if resp.status_code != 200:
        category = _classify_refresh_failure(resp)
        logger.error(
            'LinkedIn token refresh failed: status=%s category=%s',
            resp.status_code, category,
        )
        if category == 'credential_rejected':
            _clear_token()
        return None

    data = resp.json()
    now = timezone.now()

    token.set_access_token(data['access_token'])
    token.expires_at = now + timedelta(seconds=data.get('expires_in', 5_184_000))
    token.obtained_at = now
    token.save()

    logger.info('LinkedIn access token refreshed — new expiry %s.', token.expires_at)
    return data['access_token']


# ---------------------------------------------------------------------------
# OAuth 2.0 flow
# ---------------------------------------------------------------------------

def get_authorization_url(state: str = '') -> str:
    """Build the LinkedIn OAuth 2.0 authorization URL."""
    params = {
        'response_type': 'code',
        'client_id': settings.LINKEDIN_CLIENT_ID,
        'redirect_uri': settings.LINKEDIN_REDIRECT_URI,
        'scope': LINKEDIN_SCOPES,
    }
    if state:
        params['state'] = state
    return f'{LINKEDIN_AUTH_URL}?{urlencode(params)}'


def exchange_code_for_token(code: str) -> dict:
    """
    Exchange authorization code for access token.

    Saves the encrypted token to the database.
    Returns the raw token response dict.
    Raises ValueError on failure.
    """
    resp = requests.post(
        LINKEDIN_TOKEN_URL,
        data={
            'grant_type': 'authorization_code',
            'code': code,
            'redirect_uri': settings.LINKEDIN_REDIRECT_URI,
            'client_id': settings.LINKEDIN_CLIENT_ID,
            'client_secret': settings.LINKEDIN_CLIENT_SECRET,
        },
        headers={'Content-Type': 'application/x-www-form-urlencoded'},
        timeout=15,
    )
    if resp.status_code != 200:
        logger.error('LinkedIn token exchange failed: %s %s', resp.status_code, resp.text)
        raise ValueError(f'LinkedIn token exchange failed: {resp.text}')

    token_data = resp.json()
    _save_token(token_data)

    # Fetch and cache the user profile
    _cache_profile_info()

    logger.info('LinkedIn access token obtained and encrypted.')
    return token_data


def get_access_token() -> str | None:
    """
    Return the access token, refreshing automatically if expired.

    Returns None if not connected or refresh also failed.
    """
    from content.models import LinkedInToken

    token = LinkedInToken.load()
    access = token.get_access_token()

    if not access:
        return None

    if not token.is_expired:
        return access

    # Token expired — try refresh
    logger.info('LinkedIn access token expired, attempting refresh.')
    return _refresh_access_token()


# ---------------------------------------------------------------------------
# LinkedIn profile
# ---------------------------------------------------------------------------

def _fetch_profile_from_api(access_token: str) -> dict | None:
    """Call LinkedIn userinfo API and return the response dict."""
    resp = requests.get(
        LINKEDIN_USERINFO_URL,
        headers={'Authorization': f'Bearer {access_token}'},
        timeout=10,
    )
    if resp.status_code != 200:
        logger.error('LinkedIn profile fetch failed: %s', resp.text)
        return None
    return resp.json()


def _cache_profile_info() -> None:
    """Fetch profile from API and cache it on the token model."""
    from content.models import LinkedInToken

    token = LinkedInToken.load()
    access = token.get_access_token()
    if not access:
        return

    profile = _fetch_profile_from_api(access)
    if not profile:
        return

    token.member_sub = profile.get('sub', '')
    token.profile_name = profile.get('name', '')
    token.profile_picture = profile.get('picture', '')
    token.profile_email = profile.get('email', '')
    token.save(update_fields=[
        'member_sub', 'profile_name', 'profile_picture', 'profile_email',
    ])


def get_member_urn() -> str | None:
    """Return the LinkedIn member URN (urn:li:person:XXX)."""
    from content.models import LinkedInToken

    token = LinkedInToken.load()

    # Use cached sub if available
    if token.member_sub:
        return f'urn:li:person:{token.member_sub}'

    # Fallback: fetch from API
    access = get_access_token()
    if not access:
        return None

    profile = _fetch_profile_from_api(access)
    if not profile or not profile.get('sub'):
        return None

    # Cache for next time
    token.member_sub = profile['sub']
    token.profile_name = profile.get('name', '')
    token.save(update_fields=['member_sub', 'profile_name'])

    return f'urn:li:person:{profile["sub"]}'


# ---------------------------------------------------------------------------
# Image upload (LinkedIn Images API)
# ---------------------------------------------------------------------------

def _upload_image_to_linkedin(image_url: str) -> str | None:
    """
    Download an image from a URL and upload it to LinkedIn.

    Flow:
    1. Download image bytes from the given URL (e.g., Unsplash)
    2. Initialize upload via LinkedIn Images API
    3. Upload binary to the provided upload URL
    4. Return the image URN (urn:li:image:XXX)

    Returns the image URN string on success, None on failure.
    """
    access_token = get_access_token()
    if not access_token:
        logger.error('Cannot upload image — not connected to LinkedIn.')
        return None

    member_urn = get_member_urn()
    if not member_urn:
        logger.error('Cannot upload image — no member URN.')
        return None

    # Step 1: Download image from URL
    try:
        img_resp = requests.get(image_url, timeout=30, stream=True)
        img_resp.raise_for_status()
        image_bytes = img_resp.content
        content_type = img_resp.headers.get('Content-Type', 'image/jpeg')
    except requests.RequestException as exc:
        logger.error('Failed to download image from %s: %s', image_url, exc)
        return None

    # Step 2: Initialize upload with LinkedIn
    init_resp = requests.post(
        f'{LINKEDIN_IMAGES_URL}?action=initializeUpload',
        json={'initializeUploadRequest': {'owner': member_urn}},
        headers=_api_headers(access_token),
        timeout=15,
    )

    if init_resp.status_code != 200:
        logger.error('LinkedIn image init failed: %s %s', init_resp.status_code, init_resp.text)
        return None

    init_data = init_resp.json().get('value', {})
    upload_url = init_data.get('uploadUrl')
    image_urn = init_data.get('image')

    if not upload_url or not image_urn:
        logger.error('LinkedIn image init response missing uploadUrl or image URN.')
        return None

    # Step 3: Upload binary image
    upload_resp = requests.put(
        upload_url,
        data=image_bytes,
        headers={
            'Authorization': f'Bearer {access_token}',
            'Content-Type': content_type,
        },
        timeout=60,
    )

    if upload_resp.status_code not in (200, 201):
        logger.error('LinkedIn image upload failed: %s %s', upload_resp.status_code, upload_resp.text)
        return None

    logger.info('Image uploaded to LinkedIn: %s', image_urn)
    return image_urn


# ---------------------------------------------------------------------------
# Publishing
# ---------------------------------------------------------------------------

def _send_post(access_token: str, post_data: dict) -> dict:
    """
    Send the post: the last step of a publication, and the only one that can leave it out there.

    Only a 4xx says that LinkedIn did not publish it. Without an answer, or with an error of its
    own, the post may be on the profile: 'unconfirmed' asks the caller not to send it again blindly.
    """
    try:
        resp = requests.post(
            LINKEDIN_POSTS_URL,
            json=post_data,
            headers=_api_headers(access_token),
            timeout=15,
        )
    except requests.RequestException as exc:
        logger.error('LinkedIn publish got no answer: %s', type(exc).__name__)
        return {
            'success': False,
            'post_id': '',
            'unconfirmed': True,
            'message': unconfirmed_message('LinkedIn no contestó'),
        }

    if resp.status_code in (200, 201):
        post_id = resp.headers.get('x-restli-id', '')
        logger.info('LinkedIn post published: %s', post_id)
        return {
            'success': True,
            'post_id': post_id,
            'message': 'Post published to LinkedIn successfully.',
        }

    logger.error('LinkedIn publish failed: %s %s', resp.status_code, resp.text)
    if resp.status_code >= 500:
        return {
            'success': False,
            'post_id': '',
            'unconfirmed': True,
            'message': unconfirmed_message(f'LinkedIn respondió con un error suyo ({resp.status_code})'),
        }
    return {
        'success': False,
        'post_id': '',
        'message': f'LinkedIn API error ({resp.status_code}): {resp.text}',
    }


def _not_sent_without_connection(publish):
    """A network cut before `_send_post` is an ordinary failure: nothing was published."""

    @wraps(publish)
    def wrapper(*args, **kwargs):
        try:
            return publish(*args, **kwargs)
        except requests.RequestException as exc:
            logger.error('LinkedIn unreachable before publishing: %s', type(exc).__name__)
            return {'success': False, 'post_id': '', 'message': NOT_SENT_MESSAGE}

    return wrapper


@_not_sent_without_connection
def publish_blog_to_linkedin(
    summary: str,
    blog_url: str,
    title: str,
    cover_image_url: str = '',
    description: str = '',
) -> dict:
    """
    Publish a blog post summary to LinkedIn as an article share.

    Args:
        summary: The text content for the LinkedIn post (commentary).
        blog_url: Full URL to the blog post on projectapp.co.
        title: Title of the blog post (used in the article preview).
        cover_image_url: URL of the cover image (downloaded and uploaded to LinkedIn).
        description: Short description for the article preview.

    Returns:
        dict with 'success', 'post_id' (LinkedIn URN), and 'message'; and
        'unconfirmed' when it may be published although it did not succeed.

    Raises:
        ValueError: If not connected to LinkedIn or missing required data.
    """
    access_token = get_access_token()
    if not access_token:
        raise ValueError('LinkedIn not connected. Please authorize first.')

    member_urn = get_member_urn()
    if not member_urn:
        raise ValueError('Could not retrieve LinkedIn member URN.')

    if not summary:
        raise ValueError('Summary text is required for LinkedIn post.')

    # Upload cover image to LinkedIn if available
    image_urn = None
    if cover_image_url:
        image_urn = _upload_image_to_linkedin(cover_image_url)
        if not image_urn:
            logger.warning('Image upload failed, publishing article without thumbnail.')

    # Ensure newlines are real characters (not escaped \\n literals)
    summary = summary.replace('\\n', '\n')

    # Build the post payload (LinkedIn Posts API v2026-03)
    article = {
        'source': blog_url,
        'title': title,
    }
    if description:
        article['description'] = description
    if image_urn:
        article['thumbnail'] = image_urn

    post_data = {
        'author': member_urn,
        'commentary': summary,
        'visibility': 'PUBLIC',
        'distribution': {
            'feedDistribution': 'MAIN_FEED',
            'targetEntities': [],
            'thirdPartyDistributionChannels': [],
        },
        'content': {
            'article': article,
        },
        'lifecycleState': 'PUBLISHED',
        'isReshareDisabledByAuthor': False,
    }
    return _send_post(access_token, post_data)


@_not_sent_without_connection
def publish_post_to_linkedin(commentary: str, image_url: str = '') -> dict:
    """
    Publish a freeform post (text, optionally one image) to LinkedIn.

    Unlike publish_blog_to_linkedin there is no article preview: a
    text-only post sends no 'content' key; with an image the media URN
    from the Images API is attached as content.media.

    Returns the same dict as publish_blog_to_linkedin.
    Raises ValueError if not connected or commentary is empty.
    """
    access_token = get_access_token()
    if not access_token:
        raise ValueError('LinkedIn not connected. Please authorize first.')

    member_urn = get_member_urn()
    if not member_urn:
        raise ValueError('Could not retrieve LinkedIn member URN.')

    if not commentary:
        raise ValueError('Commentary text is required for LinkedIn post.')

    image_urn = None
    if image_url:
        image_urn = _upload_image_to_linkedin(image_url)
        if not image_urn:
            logger.warning('Image upload failed, publishing text-only post.')

    # Ensure newlines are real characters (not escaped \\n literals)
    commentary = commentary.replace('\\n', '\n')

    post_data = {
        'author': member_urn,
        'commentary': commentary,
        'visibility': 'PUBLIC',
        'distribution': {
            'feedDistribution': 'MAIN_FEED',
            'targetEntities': [],
            'thirdPartyDistributionChannels': [],
        },
        'lifecycleState': 'PUBLISHED',
        'isReshareDisabledByAuthor': False,
    }
    if image_urn:
        post_data['content'] = {'media': {'id': image_urn}}
    return _send_post(access_token, post_data)


# ---------------------------------------------------------------------------
# Connection status
# ---------------------------------------------------------------------------

def get_connection_status() -> dict:
    """
    Check if LinkedIn is connected and return status info.

    Uses cached profile info from the model to avoid unnecessary API calls.
    Falls back to API call if profile isn't cached.
    """
    from content.models import LinkedInToken

    token = LinkedInToken.load()
    access = token.get_access_token()

    if not access:
        return {'connected': False}

    # Use cached profile info if available
    if token.profile_name:
        return {
            'connected': True,
            'profile_name': token.profile_name,
            'profile_picture': token.profile_picture,
            'email': token.profile_email,
            'expires_at': token.expires_at.isoformat() if token.expires_at else None,
        }

    # Fallback: fetch from API and cache
    profile = _fetch_profile_from_api(access)
    if not profile:
        _clear_token()
        return {'connected': False, 'reason': 'Token expired or invalid.'}

    # Cache profile info
    token.member_sub = profile.get('sub', '')
    token.profile_name = profile.get('name', '')
    token.profile_picture = profile.get('picture', '')
    token.profile_email = profile.get('email', '')
    token.save(update_fields=[
        'member_sub', 'profile_name', 'profile_picture', 'profile_email',
    ])

    return {
        'connected': True,
        'profile_name': token.profile_name,
        'profile_picture': token.profile_picture,
        'email': token.profile_email,
        'expires_at': token.expires_at.isoformat() if token.expires_at else None,
    }
