"""Why a proposal cannot be deleted, in words. One proposal and a group of them give the same reasons."""
from django.db.models import ProtectedError, RestrictedError
from django.db.models.deletion import Collector

HELD = (ProtectedError, RestrictedError)
_KEPT = {
    'contract_snapshots': ('contract_history_protected', 'conserva instantáneas permanentes de sus contratos'),
    'requirement_signed_copies': ('signed_discovery_protected', 'conserva la copia exacta de un levantamiento firmado'),
}
_OTHER = ('protected_history', 'conserva aprobaciones o constancias que no se pueden perder')


def refusal(proposal):
    """Return the code and the reason that hold a proposal, or None when it can be deleted."""
    try:
        # The same walk that a deletion does before it starts. It deletes nothing.
        Collector(using=proposal._state.db, origin=proposal).collect([proposal])
    except HELD:
        return _reason(proposal)
    return None


def _reason(proposal):
    for name, reason in _KEPT.items():
        if getattr(proposal, name).exists():
            return reason
    phases = [f'{phase.project.name} (fase {phase.order})' if phase.project else f'fase {phase.order}'
              for phase in proposal.project_phases.select_related('project')]
    if phases:
        return 'proposal_in_project', f"está vinculada a un proyecto lanzado a la plataforma: {', '.join(phases)}"
    return _OTHER


def refusals(proposals):
    """The proposals of a group that cannot be deleted, each with its code and its reason."""
    return [(proposal, *reason) for proposal in proposals.order_by('pk') if (reason := refusal(proposal))]
