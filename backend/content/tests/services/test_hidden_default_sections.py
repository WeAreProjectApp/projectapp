"""A section hidden in the defaults is hidden in every new proposal, also in the ones made from JSON."""
import pytest

from content.models import ProposalDefaultConfig
from content.services.proposal_service import ProposalService, build_proposal_from_json

pytestmark = pytest.mark.django_db


@pytest.fixture
def timeline_hidden_by_default():
    sections = ProposalService.get_default_sections('es')
    for section in sections:
        if section['section_type'] == 'timeline':
            section['is_enabled'] = False
    return ProposalDefaultConfig.objects.create(language='es', sections_json=sections)


def _create(sections):
    proposal, _ = build_proposal_from_json({
        'title': 'Obra', 'client_name': 'Ana Gil', 'sections': sections,
    })
    return proposal


def test_a_section_hidden_in_the_defaults_is_not_shown(timeline_hidden_by_default):
    """Fails if the client sees a section that the team had hidden, or stops seeing the others."""
    shown = dict(_create({}).sections.values_list('section_type', 'is_enabled'))

    assert shown.pop('timeline') is False
    assert set(shown.values()) == {True}


def test_the_text_written_for_a_hidden_section_is_kept(timeline_hidden_by_default):
    """Fails if the JSON shows the section by itself, or its text is lost before the team turns it on."""
    timeline = _create({'timeline': {'title': 'Cronograma de Ana'}}).sections.get(section_type='timeline')

    assert timeline.is_enabled is False
    assert timeline.content_json['title'] == 'Cronograma de Ana'
