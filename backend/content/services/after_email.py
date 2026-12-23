"""What is saved once an email already left."""
import logging
from contextlib import contextmanager

logger = logging.getLogger(__name__)


@contextmanager
def after_email(record):
    """Save a record of an email that already left: a failure is logged, never raised.

    Raising it would tell the sender that nothing left, and the client would get a second email.
    What has to be saved together brings its own transaction: opening one here could fail too.
    """
    try:
        yield
    except Exception:
        logger.exception('Not saved after its email left: %s', record)
