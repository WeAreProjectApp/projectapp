"""How a Panel adapter says what it takes: a field that it does not publish is refused by its name.

Files, ETags and confirmations belong to ``panel_operation``, and so do the older ``data`` and
``query`` envelopes, which are still accepted with these same fields inside.
"""
from copy import deepcopy

from content.mcp.schema_policy import ASKED_KEY, closed_object


def reads(filters=None, required=(), **path_schemas):
    return {'query_schema': closed_object(deepcopy(filters or {}), required), 'path_schemas': path_schemas}


def writes(fields=None, required=(), **path_schemas):
    return {
        'payload_schema': closed_object(deepcopy(fields or {}), required),
        'query_schema': closed_object({}),
        'path_schemas': path_schemas,
    }


def asked(schema):
    """A required field that the connector itself asks for, before any confirmation, where it is shown with its value."""
    return {**schema, ASKED_KEY: True}


def text(description, **limits):
    return {'type': 'string', 'description': description, **limits}


def day(description, **limits):
    return text(f'{description} AAAA-MM-DD.', format='date', **limits)


def flag(description, **limits):
    return {'type': 'boolean', 'description': description, **limits}


def number(description, **limits):
    return {'type': 'integer', 'minimum': 1, 'description': description, **limits}


def count(description, **limits):
    return {'type': 'integer', 'minimum': 0, 'description': description, **limits}


def numbers(description, **limits):
    return {'type': 'array', 'items': {'type': 'integer', 'minimum': 1}, 'description': description, **limits}


def money(description, **limits):
    return {'type': ['number', 'string'], 'description': description, **limits}


def choice(description, *values, **limits):
    return {'type': 'string', 'enum': list(values), 'description': description, **limits}


def choices(description, *values, **limits):
    return {'type': 'array', 'items': {'type': 'string', 'enum': list(values)}, 'description': description, **limits}
