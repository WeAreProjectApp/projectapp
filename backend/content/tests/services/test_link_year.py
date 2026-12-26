"""The {year} of a public link is the year the record was created, in Bogotá."""
import pytest
from freezegun import freeze_time

from content.models import BusinessProposal, DiagnosticDefaultConfig, ProposalDefaultConfig
from content.services import diagnostic_service
from content.tests.proposal_links import name_in_link

pytestmark = pytest.mark.django_db

# 9 pm of December 31 in Bogotá: for the server it is already the next year.
LAST_NIGHT_OF_2026 = '2027-01-01 02:00:00'


@freeze_time(LAST_NIGHT_OF_2026)
def test_the_link_of_a_new_proposal_carries_its_year():
    """Fails if the year is left out of the link, or is the one of the server clock."""
    ProposalDefaultConfig.objects.create(language='es', default_slug_pattern='propuesta-{client_name}-{year}')

    proposal = BusinessProposal.objects.create(title='Obra', client_name='Ana Gil')

    assert name_in_link(proposal.slug) == 'propuesta-ana-gil-2026'


@freeze_time(LAST_NIGHT_OF_2026)
def test_the_link_of_a_new_diagnostic_carries_its_year(diag_client_profile):
    """Fails if a diagnostic built from the same pattern loses its year."""
    DiagnosticDefaultConfig.objects.update_or_create(
        language='es', defaults={'default_slug_pattern': 'diagnostico-{year}'},
    )

    diagnostic = diagnostic_service.create_diagnostic(client=diag_client_profile, language='es')

    assert name_in_link(diagnostic.slug) == 'diagnostico-2026'


def test_a_link_rebuilt_later_keeps_the_year_of_the_proposal():
    """Fails if a proposal of last year gets the current one when its link is built again."""
    ProposalDefaultConfig.objects.create(language='es', default_slug_pattern='{client_name}-{year}')
    with freeze_time('2026-05-10 15:00:00'):
        proposal = BusinessProposal.objects.create(title='Obra', client_name='Ana Gil', slug='obra-de-ana')

    with freeze_time('2027-03-02 15:00:00'):
        proposal.slug = ''
        proposal.save(update_fields=['slug'])

    assert name_in_link(proposal.slug) == 'ana-gil-2026'
