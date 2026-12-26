"""Save several sections of one diagnostic: all of them, or none.

The Panel and the assistant share this, so both name the section that cannot be
saved. It used to be skipped, and the answer was that everything had been saved.
"""
from django.db import transaction

from content.api_errors import ProposalActionError
from content.mcp.errors import normalize_error
from content.models import DiagnosticChangeLog, WebAppDiagnostic
from content.serializers.diagnostic import DiagnosticSectionUpdateSerializer
from content.services.diagnostic_service import log_change


class SectionRefused(ProposalActionError):
    """One section cannot be saved, so none of the list was."""

    def __init__(self, message, *, code):
        super().__init__(message, code=code, hint='No se guardó ninguna sección.')


def check_sections(diagnostic: WebAppDiagnostic, entries: list) -> list:
    """Check the whole list before any section is saved, and name the first one refused."""
    sections = {str(section.pk): section for section in diagnostic.sections.all()}
    checked = []
    for position, entry in enumerate(entries, start=1):
        section = sections.get(str(entry.get('id'))) if isinstance(entry, dict) else None
        if section is None:
            raise SectionRefused(
                f'La sección #{position} de la lista no es de este diagnóstico',
                code='section_not_found',
            )
        serializer = DiagnosticSectionUpdateSerializer(section, data=entry, partial=True)
        if not serializer.is_valid():
            reason = normalize_error(serializer.errors)[0]
            raise SectionRefused(
                f'La sección «{section.title}» no se puede guardar: {reason}'.rstrip('.'),
                code='validation_error',
            )
        checked.append(serializer)
    return checked


@transaction.atomic
def update_sections(diagnostic: WebAppDiagnostic, entries: list, *, source: str = '') -> None:
    """Save the sections of the list and record it once in the activity of the diagnostic."""
    checked = check_sections(diagnostic, entries)
    for serializer in checked:
        serializer.save()
    if checked:
        log_change(
            diagnostic,
            change_type=DiagnosticChangeLog.ChangeType.SECTION_UPDATED,
            description=f'{len(checked)} secciones actualizadas en bloque{source}.',
            actor_type=DiagnosticChangeLog.ActorType.SELLER,
        )
