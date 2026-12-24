"""A tool names the field it does not know; it never answers as if that field had counted."""
from unittest.mock import Mock

import pytest

from content.mcp.connectors import LEGACY_TOOLS_BY_SLUG, TOOLS_BY_SLUG
from content.mcp.protocol import ToolError, handle_message
from content.models import McpConnector, Task

UNKNOWN = 'field_nobody_published'
MESSAGE = 'Campo desconocido o de solo lectura.'


def _request(name, arguments):
    return {
        'jsonrpc': '2.0', 'id': 1, 'method': 'tools/call',
        'params': {'name': name, 'arguments': arguments},
    }


def _dispatch(tool, arguments):
    _, response = handle_message(_request(tool['name'], arguments), [tool])
    return response['result']


@pytest.fixture
def call_connector(api_client, db):
    def call(slug, name, arguments):
        connector, _ = McpConnector.objects.get_or_create(slug=slug, defaults={'name': slug})
        connector.is_active = True
        connector.save(update_fields=['is_active'])
        token = connector.generate_token()
        response = api_client.post(f'/api/mcp/{slug}/{token}/', _request(name, arguments), format='json')
        return response.data['result']
    return call


@pytest.mark.parametrize('catalog', [TOOLS_BY_SLUG, LEGACY_TOOLS_BY_SLUG], ids=['public', 'legacy'])
def test_every_closed_tool_names_an_unknown_field(catalog):
    """Fails if any connector, current or legacy, runs a tool that drops a field without saying so."""
    closed = {
        f'{slug}.{tool["name"]}': tool for slug, tools in catalog.items() for tool in tools
        if tool['input_schema'].get('additionalProperties') is False
    }
    silent = []
    for key, tool in closed.items():
        handler = Mock(side_effect=ToolError('The tool ran.'))
        result = _dispatch({**tool, 'handler': handler}, {UNKNOWN: True})
        errors = result['structuredContent']['error']['details'].get('errors', [])
        if {'field': UNKNOWN, 'code': 'unknown_field', 'message': MESSAGE} not in errors:
            silent.append(key)

    assert {
        'tasks.create_task', 'tasks.list_tasks', 'diagnostics.update_diagnostic', 'accounting.create_expense',
    } <= set(closed)
    assert silent == []


def test_a_filter_nobody_published_does_not_return_the_whole_ledger(call_connector, make_expense):
    """Fails if the assistant gets every expense, and adds them up, when it asked for one supplier."""
    make_expense(concept='Servidor')
    make_expense(concept='Publicidad')

    result = call_connector('accounting', 'list_expense', {'supplier': 'Servidor'})

    assert result['isError'] is True
    assert result['structuredContent'] == {'ok': False, 'error': {
        'code': 'unknown_field', 'message': f'supplier: {MESSAGE}',
        'details': {'supplier': [MESSAGE], 'errors': [
            {'field': 'supplier', 'code': 'unknown_field', 'message': MESSAGE},
        ]},
    }}


def test_a_task_is_not_created_without_the_person_it_was_for(call_connector):
    """Fails if a misspelled assignee leaves the task with nobody while the assistant says it is assigned."""
    result = call_connector('tasks', 'create_task', {'title': 'Llamar al cliente', 'assignee': 7})

    assert result['isError'] is True
    assert result['structuredContent']['error']['details']['errors'] == [
        {'field': 'assignee', 'code': 'unknown_field', 'message': MESSAGE},
    ]
    assert Task.objects.filter(title='Llamar al cliente').count() == 0


@pytest.mark.parametrize('name', ['detail', 'code', 'requirements', 'results'])
def test_a_field_called_like_a_part_of_the_answer_is_named_too(call_connector, name):
    """Fails if the refusal of a field with a name the answer uses for itself does not say which one it was."""
    result = call_connector('tasks', 'create_task', {'title': 'Llamar al cliente', name: 'algo'})

    error = result['structuredContent']['error']
    assert (error['code'], error['message']) == ('unknown_field', f'{name}: {MESSAGE}')
    assert error['details']['errors'] == [{'field': name, 'code': 'unknown_field', 'message': MESSAGE}]


def test_a_diagnostic_is_not_half_saved_when_a_field_is_unknown(call_connector, diagnostic):
    """Fails if the title is saved and the price, under a name that does not exist, is lost in silence."""
    title = diagnostic.title

    result = call_connector('diagnostics', 'update_diagnostic', {
        'diagnostic_id': diagnostic.pk, 'title': 'Otro nombre', 'price': 5000000,
    })

    diagnostic.refresh_from_db()
    assert result['structuredContent']['error']['message'] == f'price: {MESSAGE}'
    assert diagnostic.title == title


def test_a_missing_field_keeps_the_message_of_the_tool():
    """Fails if the shared check starts to answer for what each tool already explains better."""
    def save(arguments):
        raise ToolError('Escribe el texto de la nota.')

    result = _dispatch({
        'name': 'save_note', 'connector': 'tasks', 'risk': 'write', 'handler': save,
        'input_schema': {
            'type': 'object', 'additionalProperties': False,
            'properties': {'text': {'type': 'string'}}, 'required': ['text'],
        },
    }, {})

    assert result['structuredContent']['error']['message'] == 'Escribe el texto de la nota.'


def test_an_article_in_the_old_format_can_still_be_updated():
    """Fails if the check rejects a field that a tool accepts without publishing it."""
    tool = next(tool for tool in TOOLS_BY_SLUG['blog'] if tool['name'] == 'update_blog_post')

    result = _dispatch({
        **tool, 'requires_confirmation': False, 'handler': lambda arguments: {'saved': arguments['content_es']},
    }, {'post_id': 3, 'content_es': '<p>Texto</p>'})

    assert result['isError'] is False
    assert result['structuredContent'] == {'saved': '<p>Texto</p>'}
