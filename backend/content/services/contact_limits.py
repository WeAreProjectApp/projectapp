"""Hourly limits of the public contact form.

The counters live in the database, next to the sign-in ones: every worker shares
them, and the form does not start depending on Redis.
"""
import logging
import math

from django.db import DatabaseError, transaction
from django.utils import timezone

from accounts.models import AccessRateBucket
from accounts.services.access import digest
from content.utils import get_client_ip

logger = logging.getLogger(__name__)

WINDOW_SECONDS = 3600
# People behind one address (an office, a mobile carrier) share this count.
MESSAGES_PER_VISITOR = 10
# Shared by everybody. Past it messages are still saved, only without their own
# email: refusing them would let a single sender close the form for all.
EMAILS_PER_HOUR = 30


def _take_place(key, maximum):
    """Take one of the places of the last hour. Return 0, or the seconds until one is free."""
    now = timezone.now().timestamp()
    try:
        with transaction.atomic():
            bucket, _ = AccessRateBucket.objects.select_for_update().get_or_create(key=key)
            recent = [moment for moment in bucket.requests if moment > now - WINDOW_SECONDS]
            if len(recent) >= maximum:
                return math.ceil(recent[0] + WINDOW_SECONDS - now)
            bucket.requests = [*recent, now]
            bucket.save(update_fields=['requests', 'updated_at'])
    except DatabaseError:
        # Without its counter the form keeps receiving messages.
        logger.warning('contact_limit_unavailable', exc_info=True)
    return 0


def visitor_wait(request):
    """Count a message of this visitor. Return 0, or the seconds to wait to send it."""
    address = get_client_ip(request)
    if address is None:
        return 0
    return _take_place(f'contact:ip:{digest(address)}', MESSAGES_PER_VISITOR)


def take_email():
    """Tell whether the message that was just saved gets its own email."""
    return _take_place('contact:email', EMAILS_PER_HOUR) == 0


def take_notice():
    """Tell whether the team has to be told that messages are arriving without email."""
    return _take_place('contact:notice', 1) == 0
