"""PDF chapter selection and order, independent of the editable web order."""

COMMERCIAL_SECTION_ORDER = (
    'executive_summary',
    'context_diagnostic',
    'conversion_strategy',
    'roi_projection',
    'design_ux',
    'creative_support',
    'process_methodology',
    'timeline',
    'investment',
    'functional_requirements',
    'value_added_modules',
    'development_stages',
    'final_note',
    'next_steps',
    'commercial_conditions',
)

COMMERCIAL_DOWNLOAD_SECTIONS = frozenset(COMMERCIAL_SECTION_ORDER) - {'process_methodology', 'timeline'}

FORMAL_COMMERCIAL_SECTIONS = frozenset({
    'executive_summary', 'conversion_strategy', 'design_ux',
    'creative_support', 'process_methodology', 'timeline', 'investment',
    'functional_requirements', 'value_added_modules', 'commercial_conditions',
})

FORMAL_TECHNICAL_SECTIONS = ('stack', 'dataModel', 'epics')


def ordered_commercial_sections(sections, *, included_sections=COMMERCIAL_SECTION_ORDER):
    """Return the selected chapters in their canonical print order."""
    positions = {
        kind: index for index, kind in enumerate(COMMERCIAL_SECTION_ORDER)
        if kind in included_sections
    }
    return sorted(
        (section for section in sections if section.section_type in positions),
        key=lambda section: positions[section.section_type],
    )
