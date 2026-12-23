"""The radiography is free JSON, but the page reads its stack by parts: another shape is refused, and never breaks it."""
import pytest

from content.models import WebAppDiagnostic

pytestmark = pytest.mark.django_db


@pytest.mark.parametrize('radiography', [
    {'stack': 'Django'},
    {'stack': {'backend': 'Django'}},
    'Django con Vue',
], ids=['stack', 'backend', 'whole'])
def test_a_text_in_place_of_the_stack_is_refused_and_the_stored_one_stays(admin_client, diagnostic, radiography):
    # Bug caught: it is stored, and from then on neither the panel nor the client can open the diagnostic.
    stored = diagnostic.radiography

    response = admin_client.patch(
        f'/api/diagnostics/{diagnostic.id}/update/', data={'radiography': radiography}, format='json',
    )

    assert response.status_code == 400
    assert '"stack": {"backend"' in response.json()['radiography'][0]
    diagnostic.refresh_from_db()
    assert diagnostic.radiography == stored


def test_the_client_opens_a_diagnostic_stored_with_another_shape(api_client, diagnostic):
    # Bug caught: a text stored where the page expects an object or a number is a server error for the client.
    WebAppDiagnostic.objects.filter(pk=diagnostic.pk).update(
        status=WebAppDiagnostic.Status.SENT, payment_terms=['60', '40'],
        radiography={'stack': 'Django', 'entities_count': 'unas 12', 'modules': ['Ventas']},
    )

    response = api_client.get(f'/api/diagnostics/public/{diagnostic.uuid}/')

    assert response.status_code == 200
    shown = response.json()['render_context']
    assert shown['modules_list'] == '1. Ventas'
    assert shown['entities_count'] == 'unas 12'
    assert shown['entities_size'] == ''
    assert shown['stack_backend_name'] == ''
