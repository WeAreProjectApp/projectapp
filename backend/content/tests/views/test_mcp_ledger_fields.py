"""The ledger tools offer only what the server keeps."""
import pytest

from content.mcp.accounting_tools import ACCOUNTING_TOOLS
from content.views.accounting import _ENTITIES

# record_id chooses the record; project_name is resolved to the project before saving.
RESOLVED_BEFORE_SAVING = {'record_id', 'project_name'}


@pytest.mark.parametrize('action', ['create', 'update'])
@pytest.mark.parametrize('entity', [
    'income', 'expense', 'hosting', 'pocket', 'recurring', 'ads', 'card_snapshot', 'notification_recipient',
])
def test_a_ledger_tool_offers_only_fields_that_are_saved(entity, action):
    """Fails if a tool offers a field that the server drops while the assistant says that it changed it."""
    tool = next(tool for tool in ACCOUNTING_TOOLS if tool['name'] == f'{action}_{entity}')
    fields = _ENTITIES[entity]['write']().fields
    saved = {name for name, field in fields.items() if not field.read_only}

    offered = set(tool['input_schema']['properties']) - RESOLVED_BEFORE_SAVING

    assert 'notes' in offered
    assert offered - saved == set()
