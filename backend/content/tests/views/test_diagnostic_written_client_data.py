"""What the team writes while handing a diagnostic to another client is what gets saved."""

import pytest
from django.urls import reverse

from content.mcp import diagnostic_tools

pytestmark = pytest.mark.django_db

WRITTEN = {
    'client_name': 'Beto Gil, Sistemas',
    'client_email': 'sistemas@example.com',
    'client_phone': '+57 311 222 2222',
    'client_company': 'Gil Sistemas',
}


@pytest.fixture
def beto(make_client_profile):
    return make_client_profile(
        company='Gil SAS', first_name='Beto', last_name='Gil', email='beto@example.com', phone='+57 311 000 0000',
    )


@pytest.fixture
def ana_diagnostic(diagnostic):
    """A diagnostic that has the four data of its first client."""
    diagnostic.client_phone = '+57 300 999 9999'
    diagnostic.client_company = 'Vega SAS'
    diagnostic.save(update_fields=['client_phone', 'client_company'])
    return diagnostic


def _by_panel(admin_client, diagnostic, data):
    return admin_client.patch(reverse('update-diagnostic', args=[diagnostic.pk]), data, format='json').data


def _by_assistant(admin_client, diagnostic, data):
    return diagnostic_tools.update_diagnostic({'diagnostic_id': diagnostic.pk, **data})


def _copy_on(diagnostic):
    diagnostic.refresh_from_db()
    return {name: getattr(diagnostic, name) for name in WRITTEN}


@pytest.mark.parametrize('update', [_by_panel, _by_assistant], ids=['panel', 'assistant'])
def test_data_written_for_the_new_client_stays(admin_client, ana_diagnostic, beto, update):
    """Fails if the save that changes the client swaps what was written for what the record says."""
    update(admin_client, ana_diagnostic, {'client_id': beto.pk, **WRITTEN})

    assert _copy_on(ana_diagnostic) == WRITTEN
    assert ana_diagnostic.client_id == beto.pk
    beto.refresh_from_db()
    assert (beto.phone, beto.company_name) == ('+57 311 000 0000', 'Gil SAS')


def test_data_written_for_the_new_client_reach_its_record_when_asked(admin_client, ana_diagnostic, beto):
    """Fails if updating the record in the same save copies the record onto itself."""
    _by_panel(admin_client, ana_diagnostic, {
        'client_id': beto.pk, 'client_phone': '+57 311 222 2222', 'propagate_client_updates': True,
    })

    beto.refresh_from_db()
    assert beto.phone == '+57 311 222 2222'
    assert _copy_on(ana_diagnostic)['client_phone'] == '+57 311 222 2222'


def test_a_phone_erased_for_the_new_client_stays_empty(admin_client, ana_diagnostic, beto):
    _by_panel(admin_client, ana_diagnostic, {'client_id': beto.pk, 'client_phone': ''})

    assert _copy_on(ana_diagnostic) == {
        'client_name': 'Beto Gil', 'client_email': 'beto@example.com', 'client_phone': '', 'client_company': 'Gil SAS',
    }


def test_data_of_the_previous_client_do_not_follow_the_diagnostic(admin_client, ana_diagnostic, beto):
    """Fails if a form that still shows the first client leaves its data under the second one."""
    data_of_ana = _copy_on(ana_diagnostic)

    _by_panel(admin_client, ana_diagnostic, {'client_id': beto.pk, **data_of_ana})

    assert _copy_on(ana_diagnostic) == {
        'client_name': 'Beto Gil', 'client_email': 'beto@example.com',
        'client_phone': '+57 311 000 0000', 'client_company': 'Gil SAS',
    }
