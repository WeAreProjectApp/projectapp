"""The ledger tools offer only what the server keeps, and every filter that it applies."""
from datetime import date
from decimal import Decimal

import pytest

from content.mcp.accounting_tools import ACCOUNTING_TOOLS
from content.models import HostingRecord
from content.views.accounting import _ENTITIES, _apply_filters, base_queryset

LEDGERS = [
    'income', 'expense', 'hosting', 'pocket', 'recurring', 'ads', 'card_snapshot', 'notification_recipient',
]
# record_id chooses the record; project_name is resolved to the project before saving.
RESOLVED_BEFORE_SAVING = {'record_id', 'project_name'}


class _AskedNames(dict):
    """Empty filters that remember every name the server looks for."""

    def __init__(self):
        super().__init__()
        self.names = set()

    def get(self, name, default=None):
        self.names.add(name)
        return default


def _tool(name):
    return next(tool for tool in ACCOUNTING_TOOLS if tool['name'] == name)


@pytest.mark.parametrize('action', ['create', 'update'])
@pytest.mark.parametrize('entity', LEDGERS)
def test_a_ledger_tool_offers_only_fields_that_are_saved(entity, action):
    """Fails if a tool offers a field that the server drops while the assistant says that it changed it."""
    fields = _ENTITIES[entity]['write']().fields
    saved = {name for name, field in fields.items() if not field.read_only}

    offered = set(_tool(f'{action}_{entity}')['input_schema']['properties']) - RESOLVED_BEFORE_SAVING

    assert 'notes' in offered
    assert offered - saved == set()


@pytest.mark.django_db
@pytest.mark.parametrize('entity', LEDGERS)
def test_a_ledger_list_offers_the_filters_that_the_server_applies(entity):
    """Fails if a list offers a filter that does nothing, or hides one that works."""
    asked = _AskedNames()

    _apply_filters(base_queryset(_ENTITIES[entity]), asked, _ENTITIES[entity])

    assert set(_tool(f'list_{entity}')['input_schema']['properties']) == asked.names


@pytest.mark.django_db
def test_hostings_are_listed_by_the_month_they_expire():
    """Fails if "which hostings expire in January" is answered with the ones that started in January."""
    for name, start, end in (
        ('Empieza en enero', date(2026, 1, 10), date(2026, 7, 9)),
        ('Vence en enero', date(2025, 7, 20), date(2026, 1, 19)),
    ):
        HostingRecord.objects.create(
            client_name=name, monthly_value=Decimal('100000'), valid_from=start, valid_to=end,
        )
    tool = _tool('list_hosting')

    listed = tool['handler']({'valid_to_from': '2026-01-01', 'valid_to_until': '2026-01-31'})

    offered = tool['input_schema']['properties']
    assert [row['client_name'] for row in listed['results']] == ['Vence en enero']
    assert offered['valid_to_until']['description'] == 'YYYY-MM-DD, incluida. Filtra por valid_to.'
    assert offered['date_to']['description'] == 'YYYY-MM-DD, incluida. Filtra por valid_from.'
