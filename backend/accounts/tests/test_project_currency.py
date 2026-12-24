"""A project says what it is worth in the currency of its proposals.

Pesos and dollars are kept apart in the project list, in the detail and in the
hosting tiers, which are only ever charged online in pesos.
"""
from decimal import Decimal

import pytest
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient

from accounts.models import Project, ProjectPhase, UserProfile
from accounts.serializers import ProjectDetailSerializer
from accounts.services.tokens import get_tokens_for_user
from content.models import BusinessProposal

User = get_user_model()
pytestmark = pytest.mark.django_db


def _user(email, role):
    user = User.objects.create_user(username=email, email=email, password='pass12345')
    UserProfile.objects.create(user=user, role=role, is_onboarded=True, profile_completed=True)
    return user


@pytest.fixture
def project():
    return Project.objects.create(name='Portal', client=_user('dueno@cliente.co', UserProfile.ROLE_CLIENT))


@pytest.fixture
def admin_api():
    client = APIClient()
    token = get_tokens_for_user(_user('equipo@agencia.co', UserProfile.ROLE_ADMIN))['access']
    client.credentials(HTTP_AUTHORIZATION=f'Bearer {token}')
    return client


def _add_phase(project, order, currency, investment):
    proposal = BusinessProposal.objects.create(
        title=f'Fase {order}', client_name='Cliente', currency=currency,
        total_investment=Decimal(investment), hosting_percent=50,
        hosting_discount_quarterly=10,
    )
    ProjectPhase.objects.create(project=project, business_proposal=proposal, order=order)


def _row(api, project):
    return next(row for row in api.get('/api/accounts/projects/').json() if row['id'] == project.id)


def _detail(api, project):
    return api.get(f'/api/accounts/projects/{project.id}/').json()


@pytest.mark.parametrize('read', [_row, _detail], ids=['list', 'detail'])
def test_project_in_dollars_says_so(admin_api, project, read):
    """Fails if the value of a project in dollars arrives without its currency."""
    _add_phase(project, 1, 'USD', '4000.00')

    data = read(admin_api, project)

    assert data['phases_totals'] == [{'currency': 'USD', 'amount': 4000.0}]
    assert data['phases_total_amount'] == 4000.0


@pytest.mark.parametrize('read', [_row, _detail], ids=['list', 'detail'])
def test_pesos_and_dollars_are_never_added_up(admin_api, project, read):
    """Fails if one phase in dollars is added to another one in pesos."""
    _add_phase(project, 1, 'USD', '4000.00')
    _add_phase(project, 2, 'COP', '12000000.00')
    _add_phase(project, 3, 'COP', '3000000.00')

    data = read(admin_api, project)

    assert data['phases_totals'] == [
        {'currency': 'COP', 'amount': 15000000.0},
        {'currency': 'USD', 'amount': 4000.0},
    ]
    assert data['phases_total_amount'] is None


def _quarterly(tiers):
    return next(tier for tier in tiers if tier['frequency'] == 'quarterly')


def test_hosting_tiers_leave_out_the_phase_that_is_not_charged_online(admin_api, project):
    """Fails if a phase in dollars changes the hosting price of the ones in pesos."""
    _add_phase(project, 1, 'USD', '4000.00')
    _add_phase(project, 2, 'COP', '12000000.00')

    tier = _quarterly(_detail(admin_api, project)['hosting_tiers'])

    assert tier['currency'] == 'COP'
    assert tier['base_monthly'] == 500000
    assert tier['billing_amount'] == 1350000


def test_answer_to_a_write_keeps_the_currencies_apart_too(project):
    """Creating or editing a project answers without the optimized query."""
    _add_phase(project, 1, 'USD', '4000.00')
    _add_phase(project, 2, 'COP', '12000000.00')

    data = ProjectDetailSerializer(project).data

    assert [total['currency'] for total in data['phases_totals']] == ['COP', 'USD']
    assert _quarterly(data['hosting_tiers'])['billing_amount'] == 1350000


def test_hosting_tiers_of_a_project_in_dollars_stay_in_dollars(admin_api, project):
    """Fails if a project with no phase in pesos loses its own prices."""
    _add_phase(project, 1, 'USD', '2400.00')

    tier = _quarterly(_detail(admin_api, project)['hosting_tiers'])

    assert (tier['currency'], tier['base_monthly'], tier['billing_amount']) == ('USD', 100, 270)
