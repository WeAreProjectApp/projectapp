"""The radiography and the payment terms are free JSON, but the page reads them by parts.

Another shape is refused, and one already stored never breaks the page nor shows terms nobody wrote.
"""
import pytest

from content.models import DiagnosticDefaultConfig, WebAppDiagnostic
from content.services import diagnostic_service
from content.services.diagnostic_pdf_service import DiagnosticPdfService

pytestmark = pytest.mark.django_db

UNREADABLE_TERMS = [['60', '40'], {'anticipo': 50}, {'initial_pct': '60%', 'final_pct': '40%'}]


@pytest.fixture
def default_split(db):
    return DiagnosticDefaultConfig.objects.create(language='es', payment_initial_pct=60, payment_final_pct=40)


@pytest.mark.parametrize('terms', UNREADABLE_TERMS, ids=['list', 'other-key', 'text'])
def test_payment_terms_without_the_percentages_are_refused(admin_client, diagnostic, terms):
    # Bug caught: they are stored, and the client reads the default split as if it had been agreed.
    stored = diagnostic.payment_terms

    response = admin_client.patch(
        f'/api/diagnostics/{diagnostic.id}/update/', data={'payment_terms': terms}, format='json',
    )

    diagnostic.refresh_from_db()
    assert response.status_code == 400
    assert response.json()['payment_terms'] == ['Usa los porcentajes: {"initial_pct": 60, "final_pct": 40}.']
    assert diagnostic.payment_terms == stored


@pytest.mark.parametrize('terms', [
    {}, {'initial_pct': None, 'final_pct': None}, {'initial_pct': 55, 'final_pct': 45},
], ids=['nothing', 'to-be-decided', 'both'])
def test_payment_terms_the_panel_writes_are_accepted(admin_client, diagnostic, terms):
    # Bug caught: a diagnostic with a percentage still to be decided can no longer be saved.
    response = admin_client.patch(
        f'/api/diagnostics/{diagnostic.id}/update/', data={'payment_terms': terms}, format='json',
    )

    diagnostic.refresh_from_db()
    assert response.status_code == 200
    assert diagnostic.payment_terms == terms


@pytest.mark.parametrize(('terms', 'whole'), [
    ({'initial_pct': 55}, {'initial_pct': 55, 'final_pct': 45}),
    ({'initial_pct': None, 'final_pct': 30}, {'initial_pct': 70, 'final_pct': 30}),
    ({'initial_pct': 33.3}, {'initial_pct': 33.3, 'final_pct': 66.7}),
], ids=['initial', 'final', 'decimals'])
def test_one_percentage_alone_leaves_the_rest_to_the_other(admin_client, diagnostic, default_split, terms, whole):
    # Bug caught: the missing one comes from the default split, and the client reads 55 % and 40 %.
    response = admin_client.patch(
        f'/api/diagnostics/{diagnostic.id}/update/', data={'payment_terms': terms}, format='json',
    )

    diagnostic.refresh_from_db()
    shown = diagnostic_service.build_render_context(diagnostic)
    assert response.status_code == 200
    assert (shown['payment_initial_pct'], shown['payment_final_pct']) == (whole['initial_pct'], whole['final_pct'])
    assert diagnostic.payment_terms == whole


@pytest.mark.parametrize('terms', [
    {'initial_pct': 60, 'final_pct': 60}, {'initial_pct': 50, 'final_pct': 40},
], ids=['more', 'less'])
def test_payment_terms_that_are_not_the_whole_price_are_refused(admin_client, diagnostic, terms):
    # Bug caught: the client reads two payments that together are more, or less, than the price.
    stored = diagnostic.payment_terms

    response = admin_client.patch(
        f'/api/diagnostics/{diagnostic.id}/update/', data={'payment_terms': terms}, format='json',
    )

    diagnostic.refresh_from_db()
    assert response.status_code == 400
    assert response.json()['payment_terms'] == ['El pago inicial y el pago final deben sumar 100.']
    assert diagnostic.payment_terms == stored


def test_terms_stored_before_stay_as_they_are_until_somebody_saves_them(admin_client, diagnostic):
    # Bug caught: a diagnostic from before cannot be opened or renamed, or its percentages change on their own.
    before = {'initial_pct': 60, 'final_pct': 60}
    WebAppDiagnostic.objects.filter(pk=diagnostic.pk).update(payment_terms=before)

    opened = admin_client.get(f'/api/diagnostics/{diagnostic.id}/detail/')
    renamed = admin_client.patch(
        f'/api/diagnostics/{diagnostic.id}/update/', data={'title': 'Otro título'}, format='json',
    )

    diagnostic.refresh_from_db()
    shown = opened.json()['render_context']
    assert (shown['payment_initial_pct'], shown['payment_final_pct']) == (60, 60)
    assert renamed.status_code == 200
    assert diagnostic.title == 'Otro título'
    assert diagnostic.payment_terms == before


@pytest.mark.parametrize(('before', 'sent'), [
    ({'initial_pct': 60, 'final_pct': 60}, {'initial_pct': 60, 'final_pct': 60}),
    ({'initial_pct': '60', 'final_pct': '60'}, {'initial_pct': 60, 'final_pct': 60}),
    ({'initial_pct': 60, 'final_pct': 60, 'nota': 'Contado'}, {'initial_pct': 60, 'final_pct': 60}),
    ({'initial_pct': 55}, {'initial_pct': 55, 'final_pct': None}),
    ({'initial_pct': '60%', 'final_pct': '40%'}, {'initial_pct': '60%', 'final_pct': '40%'}),
], ids=['equal', 'text', 'another-key', 'one-alone', 'unreadable'])
def test_the_terms_nobody_touched_do_not_stop_another_change(admin_client, diagnostic, before, sent):
    # Bug caught: the panel sends the terms with every save, and a diagnostic from before cannot be renamed.
    WebAppDiagnostic.objects.filter(pk=diagnostic.pk).update(payment_terms=before)

    response = admin_client.patch(
        f'/api/diagnostics/{diagnostic.id}/update/',
        data={'title': 'Otro título', 'payment_terms': sent}, format='json',
    )

    diagnostic.refresh_from_db()
    assert response.status_code == 200
    assert diagnostic.title == 'Otro título'
    assert diagnostic.payment_terms == before


@pytest.mark.parametrize('sent', [
    {'initial_pct': 60, 'final_pct': 50}, {'initial_pct': 60, 'final_pct': 60, 'nota': 'Contado'},
], ids=['another-percentage', 'another-key'])
def test_terms_that_do_change_have_to_be_the_whole_price(admin_client, diagnostic, sent):
    # Bug caught: a diagnostic that did not add up before takes anything from then on.
    before = {'initial_pct': 60, 'final_pct': 60}
    WebAppDiagnostic.objects.filter(pk=diagnostic.pk).update(payment_terms=before)

    response = admin_client.patch(
        f'/api/diagnostics/{diagnostic.id}/update/', data={'payment_terms': sent}, format='json',
    )

    diagnostic.refresh_from_db()
    assert response.status_code == 400
    assert response.json()['payment_terms'] == ['El pago inicial y el pago final deben sumar 100.']
    assert diagnostic.payment_terms == before


@pytest.mark.parametrize('terms', UNREADABLE_TERMS, ids=['list', 'other-key', 'text'])
def test_stored_terms_nobody_can_read_show_no_split(diagnostic, default_split, terms):
    # Bug caught: the page shows 60/40, with its amounts, for terms that say something else.
    diagnostic.payment_terms = terms

    shown = diagnostic_service.build_render_context(diagnostic)
    checks = {row['key']: row['passed'] for row in diagnostic_service.build_scorecard(diagnostic)['checks']}

    assert shown['payment_initial_pct'] == ''
    assert shown['payment_final_pct'] == ''
    assert checks['payment_terms'] is False


def test_the_pdf_is_made_with_terms_nobody_can_read(diagnostic):
    # Bug caught: the PDF of the diagnostic is not made at all.
    diagnostic.payment_terms = ['60', '40']

    assert DiagnosticPdfService.generate(diagnostic).startswith(b'%PDF')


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


def test_the_client_opens_a_diagnostic_stored_with_another_shape(api_client, diagnostic, default_split):
    # Bug caught: a text stored where the page expects an object or a number is a server error for the client.
    WebAppDiagnostic.objects.filter(pk=diagnostic.pk).update(
        status=WebAppDiagnostic.Status.SENT, payment_terms=['60', '40'],
        radiography={'stack': 'Django', 'entities_count': 'unas 12', 'modules': ['Ventas']},
    )

    response = api_client.get(f'/api/diagnostics/public/{diagnostic.uuid}/')

    assert response.status_code == 200
    shown = response.json()['render_context']
    assert (shown['payment_initial_pct'], shown['payment_final_pct']) == ('', '')
    assert shown['modules_list'] == '1. Ventas'
    assert shown['entities_count'] == 'unas 12'
    assert shown['entities_size'] == ''
    assert shown['stack_backend_name'] == ''
