"""
Admin status changes for business proposals.

Any known status can be set from the panel (admin mode). Side effects —
client email on draft→sent and finished-confirmation email — fire ONLY when the old→new pair is a *natural*
transition per ``BusinessProposal.ALLOWED_TRANSITIONS``; forced jumps are
data corrections and just save + log. Every change lands in
``ProposalChangeLog``. Acceptance waits for explicit internal project review.

Shared by the panel endpoint (``update_proposal_status``) and the MCP tool
of the same name so both surfaces behave identically.
"""

import logging

from django.db import transaction

from content.api_errors import ProposalActionError
from content.models import BusinessProposal, ProposalChangeLog
from content.services.proposal_audit import log_proposal_email

logger = logging.getLogger(__name__)


def change_status(proposal, new_status, *, source='inline', acting_user_id=None):
    """
    Change ``proposal.status`` to any known status.

    Returns ``(delivery, forced)`` where ``delivery`` is the email delivery
    report when the natural draft→sent path ran, or when a finished proposal
    had nobody to write to (``None`` otherwise), and ``forced`` says whether
    the jump was outside the natural flow.

    Raises :class:`ProposalActionError` on unknown status (``invalid_status``),
    no-op changes (``same_status``), or send failures propagated from
    ``ProposalService.send_proposal``.
    """
    new_status = (new_status or '').strip()
    valid_statuses = {choice[0] for choice in BusinessProposal.Status.choices}
    if new_status not in valid_statuses:
        raise ProposalActionError(
            f'Estado no válido: {new_status}.', code='invalid_status',
        )

    if new_status == BusinessProposal.Status.ACCEPTED and source != 'approval_review':
        raise ProposalActionError('Confirma cliente, proyecto y contrato desde la revisión de aprobación.',
                                  code='approval_required', hint='Usa review_proposal_approval.')
    old_status = proposal.status
    if new_status == old_status:
        raise ProposalActionError(
            f'La propuesta ya está en estado «{BusinessProposal.status_label_es(old_status)}».',
            code='same_status',
            hint='Actualiza la página para ver el estado actual de la propuesta.',
        )

    natural = new_status in BusinessProposal.ALLOWED_TRANSITIONS.get(
        old_status, frozenset(),
    )

    if (
        natural
        and old_status == BusinessProposal.Status.DRAFT
        and new_status == BusinessProposal.Status.SENT
    ):
        from content.services.proposal_service import ProposalService

        delivery = ProposalService.send_proposal(proposal)  # may raise
        log_proposal_email(proposal, 'sent', f'Proposal sent to {proposal.client_email} ({source}).')
        return delivery, False

    with transaction.atomic():
        proposal.status = new_status
        proposal.save(update_fields=['status'])
        ProposalChangeLog.objects.create(
            proposal=proposal,
            change_type='status_change',
            field_name='status',
            old_value=old_status,
            new_value=new_status,
            actor_type='seller',
            description=(
                f'Status changed from {old_status} to {new_status} ({source}'
                f'{"" if natural else ", admin forced"}).'
            ),
        )

    if natural and new_status == BusinessProposal.Status.FINISHED:
        # Only reachable naturally from 'accepted'.
        from content.services.proposal_email_service import _delivery, _is_unsendable_client_email

        if _is_unsendable_client_email(proposal.client_email):
            return _delivery(
                False, 'placeholder_email',
                'No salió el aviso al cliente porque la propuesta no tiene correo.',
            ), False
        try:
            from content.services.proposal_email_service import ProposalEmailService

            ProposalEmailService.send_finished_confirmation(proposal)
        except Exception:
            logger.exception(
                'Failed to send finished confirmation for proposal %s',
                proposal.id,
            )

    return None, (not natural)


def enqueue_onboarding_on_accept(proposal, *, acting_user_id):
    """Compatibility no-op: acceptance is pending explicit internal review."""
    return None
