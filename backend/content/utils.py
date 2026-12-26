import ipaddress
import logging
import requests
import secrets
import urllib.parse
from datetime import date, datetime
from functools import lru_cache
from zoneinfo import ZoneInfo

import dns.resolver
from django.conf import settings
from django.contrib.auth import get_user
from django.utils import timezone as dj_timezone
from django.utils.text import slugify
from rest_framework.fields import BooleanField

from content.services.email_delivery_service import (
    DeliveryClassification,
    EmailDeliveryGateway,
)

logger = logging.getLogger(__name__)

_BOGOTA_TZ = ZoneInfo('America/Bogota')


def now_bogota() -> datetime:
    """Return the current `datetime` in America/Bogota (UTC-5, no DST)."""
    return dj_timezone.now().astimezone(_BOGOTA_TZ)


def get_client_ip(request):
    """Return the address our web server saw, or None when there is none.

    nginx reaches Django through a local socket, so REMOTE_ADDR arrives empty and
    the address is the one it adds at the end of X-Forwarded-For. Without nginx in
    front, as in development, it is REMOTE_ADDR.
    """
    hops = request.META.get('HTTP_X_FORWARDED_FOR') or request.META.get('REMOTE_ADDR') or ''
    try:
        return str(ipaddress.ip_address(hops.split(',')[-1].strip()))
    except ValueError:
        return None


def is_staff_session(request):
    """Return whether the underlying Django session belongs to staff.

    Public tracking endpoints intentionally disable DRF authentication so they
    remain anonymous and CSRF-free. Reading the underlying HttpRequest keeps
    the panel session available solely to exclude internal previews.
    """
    django_request = getattr(request, '_request', request)
    user = get_user(django_request)
    return bool(user.is_authenticated and user.is_staff)


def today_bogota() -> date:
    """Return today's calendar date in America/Bogota."""
    return now_bogota().date()


def to_bogota_date(dt) -> date | None:
    """Convert a datetime to its Bogotá calendar date, or None if falsy."""
    if not dt:
        return None
    if dj_timezone.is_naive(dt):
        dt = dj_timezone.make_aware(dt)
    return dt.astimezone(_BOGOTA_TZ).date()


def add_months(base: date, months: int) -> date:
    """Add calendar months, clamping the day (Jan 31 + 1 month = Feb 28)."""
    month_index = base.month - 1 + months
    year = base.year + month_index // 12
    month = month_index % 12 + 1
    last_day = [
        31, 29 if year % 4 == 0 and (year % 100 != 0 or year % 400 == 0) else 28,
        31, 30, 31, 30, 31, 31, 30, 31, 30, 31,
    ][month - 1]
    return date(year, month, min(base.day, last_day))

_SPANISH_MONTHS = {
    1: 'enero', 2: 'febrero', 3: 'marzo', 4: 'abril',
    5: 'mayo', 6: 'junio', 7: 'julio', 8: 'agosto',
    9: 'septiembre', 10: 'octubre', 11: 'noviembre', 12: 'diciembre',
}

# Public alias: single owner of the Spanish month-name table (1-12, lowercase).
SPANISH_MONTHS = _SPANISH_MONTHS

# Índice = date.weekday() (lunes=0).
_SPANISH_WEEKDAYS_ABBR = ('Lun', 'Mar', 'Mié', 'Jue', 'Vie', 'Sáb', 'Dom')
_SPANISH_MONTHS_ABBR = (
    'ene', 'feb', 'mar', 'abr', 'may', 'jun',
    'jul', 'ago', 'sep', 'oct', 'nov', 'dic',
)


_dns_resolver = dns.resolver.Resolver()
_dns_resolver.lifetime = 2.0


@lru_cache(maxsize=256)
def check_domain_mx(domain):
    """Return True if *domain* has MX (non-null) or A records.

    Detects RFC 7505 null MX (exchange=".") as invalid.
    Fails open on timeout so a slow nameserver doesn't block the caller.
    """
    try:
        mx_records = _dns_resolver.resolve(domain, 'MX')
        for rdata in mx_records:
            if str(rdata.exchange).rstrip('.') == '':
                return False
        return True
    except dns.exception.Timeout:
        return True
    except (dns.resolver.NoAnswer, dns.resolver.NXDOMAIN,
            dns.resolver.NoNameservers):
        pass
    try:
        _dns_resolver.resolve(domain, 'A')
        return True
    except (dns.resolver.NoAnswer, dns.resolver.NXDOMAIN,
            dns.resolver.NoNameservers, dns.exception.Timeout):
        pass
    return False


_PLACEHOLDER_EMAIL_DOMAIN = 'temp.example.com'


def validate_email_domain_mx(email):
    """Return True if the email domain can receive mail (has MX or A records).

    Returns True on empty/blank input so optional fields pass through.
    Placeholder addresses ending in @temp.example.com are always allowed.
    """
    if not email or '@' not in email:
        return True
    domain = email.rsplit('@', 1)[1].lower().strip()
    if not domain:
        return True
    if domain == _PLACEHOLDER_EMAIL_DOMAIN:
        return True
    try:
        return check_domain_mx(domain)
    except Exception:
        logger.warning('DNS lookup failed for domain %s, allowing email', domain)
        return True


def format_cop_email(value):
    """Format a number for COP email display: 1'490.000

    Uses dot as thousands separator and apostrophe as millions separator.
    Truncates to integer (COP values have no meaningful cents).
    Examples: 1490000 → "1'490.000", 123456 → "123.456", 5000 → "5.000"
    """
    if value is None:
        return ''
    try:
        cleaned = str(value).replace(',', '')
        num = int(float(cleaned))
    except (TypeError, ValueError):
        return str(value)
    if num < 0:
        return f'-{format_cop_email(-num)}'
    formatted = f'{num:,}'
    groups = formatted.split(',')
    if len(groups) <= 2:
        return '.'.join(groups)
    return "'".join(groups[:-1]) + f'.{groups[-1]}'


def format_bogota_date(dt) -> str:
    """Return 'Jue, 16 jul 2026' in Bogotá timezone (America/Bogota).

    Accepts both datetime and date instances. Plain date instances are
    formatted directly (no timezone conversion needed).
    """
    if not dt:
        return ''
    if isinstance(dt, datetime):
        if dj_timezone.is_naive(dt):
            dt = dj_timezone.make_aware(dt)
        dt = dt.astimezone(_BOGOTA_TZ)
    elif not isinstance(dt, date):
        return ''
    return (
        f'{_SPANISH_WEEKDAYS_ABBR[dt.weekday()]}, '
        f'{dt.day} {_SPANISH_MONTHS_ABBR[dt.month - 1]} {dt.year}'
    )


def format_bogota_datetime(dt) -> str:
    """Return 'Lun, 3 ago 2026, 15:20' in Bogotá timezone (America/Bogota)."""
    if not dt:
        return ''
    if dj_timezone.is_naive(dt):
        dt = dj_timezone.make_aware(dt)
    bogota = dt.astimezone(_BOGOTA_TZ)
    return f'{format_bogota_date(bogota)}, {bogota.strftime("%H:%M")}'

def send_whatsapp_notification(message, phone=None):
    """
    Sends a WhatsApp notification using the CallMeBot API
    
    Args:
        message (str): The message you want to send
        phone (str, optional): Phone number with country code (defaults to the one configured in settings)
    
    Returns:
        bool: True if sent successfully, False otherwise
    """
    # If no phone is provided, use the one from settings
    if phone is None:
        # Make sure to add WHATSAPP_PHONE in settings.py
        phone = getattr(settings, 'WHATSAPP_PHONE', None)
        if not phone:
            print("❌ WhatsApp notification failed: WHATSAPP_PHONE not configured")
            return False
    
    # API key for CallMeBot (add in settings.py)
    api_key = getattr(settings, 'CALLMEBOT_API_KEY', None)
    if not api_key:
        print("❌ WhatsApp notification failed: CALLMEBOT_API_KEY not configured")
        return False
    
    # URL encode the message
    encoded_message = urllib.parse.quote(message)
    
    # CallMeBot API URL
    url = f"https://api.callmebot.com/whatsapp.php?phone={phone}&text={encoded_message}&apikey={api_key}"
    
    try:
        print(f"📱 Sending WhatsApp notification to {phone}...")
        response = requests.get(url)
        
        if response.status_code == 200:
            print(f"✅ WhatsApp notification sent successfully!")
            return True
        else:
            print(f"❌ WhatsApp notification failed with status {response.status_code}")
            print(f"Response: {response.text}")
            return False
            
    except Exception as e:
        print(f"❌ Error sending WhatsApp notification: {e}")
        return False

def send_email_notification(subject, message, recipient_email=None):
    """
    Sends an email notification
    
    Args:
        subject (str): Email subject
        message (str): Email message body
        recipient_email (str, optional): Recipient email (defaults to the one configured in settings)
    
    Returns:
        bool: True if sent successfully, False otherwise
    """
    if recipient_email is None:
        recipient_email = getattr(settings, 'NOTIFICATION_EMAIL', None)
        if not recipient_email:
            print("❌ Email notification failed: NOTIFICATION_EMAIL not configured")
            return False
    
    from_email = getattr(settings, 'DEFAULT_FROM_EMAIL', None)
    if not from_email:
        print("❌ Email notification failed: DEFAULT_FROM_EMAIL not configured")
        return False
    
    try:
        print(f"📧 Sending email notification to {recipient_email}...")
        EmailDeliveryGateway.send_plain(
            subject=subject,
            body=message,
            from_email=from_email,
            recipients=[recipient_email],
            template_key='generic_internal_notification',
            classification=DeliveryClassification.INTERNAL,
            fail_silently=False,
            # The visitor waits for this email: a mail server that hangs must not
            # outlast the web worker and show an error for a message already saved.
            connection=EmailDeliveryGateway.bounded_connection(timeout_seconds=10),
        )
        print(f"✅ Email notification sent successfully!")
        return True
    except Exception as e:
        print(f"❌ Error sending email notification: {e}")
        return False


def coerce_bool(value, default=True):
    """Coerce request data (bool, str, None) to a Python bool.

    Uses DRF's BooleanField.TRUE_VALUES as the truthy set; returns *default*
    when *value* is None instead of raising (DRF raises).
    """
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        value = value.lower()
    return value in BooleanField.TRUE_VALUES


def safe_slug(value, fallback='document'):
    """Slugify *value*, falling back when the result is empty (or value is None)."""
    return slugify(value or '') or fallback


def render_slug_pattern(pattern, instance, fallback):
    """Render a slug pattern against a model instance (BusinessProposal or WebAppDiagnostic).

    Supported placeholders: ``{client_name}``, ``{project_type}``, ``{year}``.
    Unknown placeholders are left as-is so slugify strips them cleanly.
    The rendered string is then passed through :func:`safe_slug`.
    """
    pattern = (pattern or '').strip() or '{client_name}'
    # The link is built before the first save, so a new record takes today's year.
    created_on = to_bogota_date(getattr(instance, 'created_at', None)) or today_bogota()
    mapping = {
        'client_name': getattr(instance, 'client_name', '') or '',
        'project_type': instance.get_project_type_display() if getattr(instance, 'project_type', '') else '',
        'year': created_on.year,
    }
    rendered = pattern
    for key, val in mapping.items():
        rendered = rendered.replace('{' + key + '}', str(val))
    return safe_slug(rendered, fallback)


def validate_editable_slug(value, model, instance=None, conflict_phrase='otra propuesta'):
    """Validate a user-supplied slug for editable public URLs.

    Checks format (lowercase alnum + hyphens), length (≤120) and uniqueness
    on ``model`` excluding ``instance``. ``conflict_phrase`` is the Spanish
    article+noun used after "por" in the conflict message (e.g.
    ``'otra propuesta'`` or ``'otro diagnóstico'``). Raises
    ``rest_framework.serializers.ValidationError`` on failure; returns the
    stripped value on success (empty string is allowed and returned as-is).
    """
    from rest_framework import serializers

    value = (value or '').strip()
    if not value:
        return value
    if slugify(value) != value:
        raise serializers.ValidationError(
            'Solo se permiten minúsculas, números y guiones (sin espacios ni acentos).'
        )
    if len(value) > 120:
        raise serializers.ValidationError(
            'La URL personalizada no puede superar 120 caracteres.'
        )
    qs = model.objects.filter(slug=value)
    if instance is not None:
        qs = qs.exclude(pk=instance.pk)
    if qs.exists():
        raise serializers.ValidationError(
            f'Esa URL ya está en uso por {conflict_phrase}. Elige una distinta.'
        )
    return value


# Letters a cut slug leaves free for the number that makes it unique: up to «-9999».
SLUG_NUMBER_ROOM = 5


def _cut_slug(slug, length):
    """Cut a slug, without the loose separator a cut may leave at the end: the form rejects it."""
    return slug[:length].rstrip('-_')


def resolve_unique_slug(base, model, exclude_pk=None, slug_field='slug'):
    """Return a unique slug derived from *base*, appending ``-2``, ``-3``… on collision.

    It always fits in the column. A longer *base* is cut, because MySQL refuses
    the whole save instead of cutting the value.

    Single DB round-trip: fetch every existing slug with the same prefix and
    find the first free candidate in Python, instead of looping `.exists()`
    per candidate.
    """
    max_length = model._meta.get_field(slug_field).max_length
    base = _cut_slug(base or 'propuesta', max_length)
    stem = _cut_slug(base, max_length - SLUG_NUMBER_ROOM)
    qs = model.objects.filter(**{f'{slug_field}__startswith': stem})
    if exclude_pk:
        qs = qs.exclude(pk=exclude_pk)
    taken = set(qs.values_list(slug_field, flat=True))
    if base not in taken:
        return base
    counter = 2
    while f'{stem}-{counter}' in taken:
        counter += 1
    return f'{stem}-{counter}'


# The letters that end a new link: consonants, without «y», so that they never spell
# a word, and without «l», which reads as a one or as a capital «i».
SLUG_LETTERS = 'bcdfghjkmnpqrstvwxz'
SLUG_LETTERS_LENGTH = 8


def _random_slug_letters():
    return ''.join(secrets.choice(SLUG_LETTERS) for _ in range(SLUG_LETTERS_LENGTH))


def ends_in_slug_letters(slug):
    """Whether a slug ends in a hyphen and random letters: nobody writes one like that by hand."""
    name, _, letters = slug.rpartition('-')
    return bool(name) and len(letters) == SLUG_LETTERS_LENGTH and set(letters) <= set(SLUG_LETTERS)


def resolve_slug_with_letters(base, model, slug_field='slug'):
    """Return a unique slug made of *base*, a hyphen and random letters: ``ana-vega-kdtrmwbz``.

    It always fits in the column: a longer *base* is cut, never the letters. A
    slug that is already taken gets other letters instead of a number.
    """
    max_length = model._meta.get_field(slug_field).max_length
    stem = _cut_slug(base, max_length - SLUG_LETTERS_LENGTH - 1)
    while True:
        slug = f'{stem}-{_random_slug_letters()}'
        if not model.objects.filter(**{slug_field: slug}).exists():
            return slug
