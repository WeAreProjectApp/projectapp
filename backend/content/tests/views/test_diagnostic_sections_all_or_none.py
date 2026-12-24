"""Saving several sections of a diagnostic: all of them, or none, and the answer says why."""
import pytest

from content.models import McpActionIntent, McpConnector

pytestmark = pytest.mark.django_db

REFUSED_STYLE = {
    'content_json': {'body': '<p style="position:fixed">Contenido prohibido</p>'},
    'text_formats': {'/content_json/body': 'markdown_html_v1'},
}


def _save(admin_client, diagnostic, sections):
    return admin_client.post(
        f'/api/diagnostics/{diagnostic.id}/sections/bulk-update/', {'sections': sections}, format='json',
    )


@pytest.mark.parametrize('stranger', [
    {'id': 999_999, 'title': 'Alcance de otro diagnóstico'},
    {'title': 'Una sección sin id'},
    'no es una sección',
])
def test_panel_saves_none_when_one_is_not_from_this_diagnostic(admin_client, diagnostic, stranger):
    """Fails if the list is reported as saved while one of its sections was skipped."""
    own = diagnostic.sections.first()
    title = own.title

    response = _save(admin_client, diagnostic, [{'id': own.id, 'title': 'Editada'}, stranger])

    own.refresh_from_db()
    assert response.status_code == 400
    assert response.json()['code'] == 'section_not_found'
    assert response.json()['error'] == 'La sección #2 de la lista no es de este diagnóstico'
    assert response.json()['hint'] == 'No se guardó ninguna sección.'
    assert own.title == title


def test_panel_names_the_section_that_cannot_be_saved(admin_client, diagnostic):
    """Fails if a refused section is answered with «Datos inválidos» and nobody can tell which one."""
    first, second = diagnostic.sections.all()[:2]

    response = _save(admin_client, diagnostic, [
        {'id': first.id, 'title': 'Editada'}, {'id': second.id, 'visibility': 'nadie'},
    ])

    assert response.status_code == 400
    assert response.json()['code'] == 'validation_error'
    assert response.json()['error'].startswith(f'La sección «{second.title}» no se puede guardar: visibility: ')


def test_panel_applies_both_changes_of_a_section_that_comes_twice(admin_client, diagnostic):
    """Fails if the second entry writes back what the first one had just changed."""
    section = diagnostic.sections.first()

    response = _save(admin_client, diagnostic, [
        {'id': section.id, 'title': 'Editada'}, {'id': section.id, 'is_enabled': False},
    ])

    section.refresh_from_db()
    assert response.status_code == 200
    assert section.title == 'Editada'
    assert section.is_enabled is False


def _ask_assistant(api_client, diagnostic, sections):
    connector, _ = McpConnector.objects.get_or_create(slug='diagnostics', defaults={'name': 'Gestor de Diagnósticos'})
    connector.is_active = True
    connector.save(update_fields=['is_active'])
    response = api_client.post(f'/api/mcp/diagnostics/{connector.generate_token()}/', {
        'jsonrpc': '2.0', 'id': 1, 'method': 'tools/call',
        'params': {
            'name': 'bulk_update_diagnostic_sections',
            'arguments': {'diagnostic_id': diagnostic.id, 'sections': sections},
        },
    }, format='json')
    return response.data['result']['structuredContent']


@pytest.mark.parametrize('change', [{'visibility': 'nadie'}, REFUSED_STYLE])
def test_assistant_names_the_refused_section_before_asking_to_confirm(api_client, diagnostic, change):
    """Fails if the assistant asks to confirm, or reports as saved, a change that cannot be saved."""
    first, second = diagnostic.sections.all()[:2]
    title = first.title

    answer = _ask_assistant(api_client, diagnostic, [
        {'id': first.id, 'title': 'Editada'}, {'id': second.id, **change},
    ])

    first.refresh_from_db()
    assert answer['error']['message'].startswith(f'La sección «{second.title}» no se puede guardar: ')
    assert answer['error']['message'].endswith('. No se guardó ninguna sección.')
    assert McpActionIntent.objects.count() == 0
    assert first.title == title


def test_assistant_refuses_a_section_of_another_diagnostic(api_client, diagnostic):
    """Fails if the assistant reports as saved a section that belongs to another diagnostic."""
    answer = _ask_assistant(api_client, diagnostic, [{'id': 999_999, 'title': 'Alcance'}])

    assert answer['error']['message'] == (
        'La sección #1 de la lista no es de este diagnóstico. No se guardó ninguna sección.'
    )
    assert McpActionIntent.objects.count() == 0
