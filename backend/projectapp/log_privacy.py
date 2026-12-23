"""Logging that never writes the private address of an MCP connector.

Django and gunicorn write the path of a request in messages of their own, so
hiding it logger by logger would always miss one. Every record of the process
is created by the class below, whatever logger or handler it goes through.
"""

import logging
import logging.config
import re

HIDDEN = '[oculto]'

# Keeps which connector, or which temporary file, it was. A copied address can
# carry a doubled slash, the brackets of an example or a query, and may appear
# inside a whole URL.
_PRIVATE_ADDRESS = re.compile(
    r'''(/api/+mcp(?:-uploads|-assets)?/+[^/\s"'<>]+/+)<?[^\s"'<>]+''', re.IGNORECASE,
)


def hide_private_addresses(text):
    """Replace what follows the connector in every address found in ``text``."""
    return _PRIVATE_ADDRESS.sub(rf'\g<1>{HIDDEN}', text)


class PrivateLogRecord(logging.LogRecord):
    """A record that hides private addresses in its message and its traceback."""

    def getMessage(self):  # noqa: N802 — the name belongs to logging
        return hide_private_addresses(super().getMessage())

    @property
    def exc_text(self):
        """Traceback text, stored here by the first formatter that renders it."""
        return self._exc_text

    @exc_text.setter
    def exc_text(self, value):
        self._exc_text = hide_private_addresses(value) if value else value


def configure_logging(config):
    """Apply ``LOGGING`` and create every later record as a private one."""
    logging.setLogRecordFactory(PrivateLogRecord)
    logging.config.dictConfig(config)
