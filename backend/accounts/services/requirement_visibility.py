"""Which phases of a project let its client read the requirements discovery.

Nothing is shared by itself. Sharing stores the project and the client it was
meant for, so the permission cannot outlive either of them, and every change of
project or client empties it: going back does not bring it to life again.
A proposal that stayed with the previous client is never read by the new one.
"""
from django.db import transaction

from accounts.models import ProjectPhase
from accounts.services import requirement_categories as cat
from accounts.services.archive import OWN_CLIENT_PHASE, proposal_is_from_project_client
from accounts.services.delivery_access import fail, require_admin
from content.services.proposal_audit import log_proposal_change

FIELD = 'requirements_visibility'


def _recipient(project):
    return f'{project.pk}:{project.client_id}'


def is_shared(phase):
    return (phase.project_id is not None and phase.discovery_share == _recipient(phase.project)
            and proposal_is_from_project_client(phase.business_proposal, phase.project))


def phase_of(proposal):
    return proposal.project_phases.filter(project__isnull=False).select_related('project__client').first()


def phases_of(project):
    """Phases with a discovery, in commercial order."""
    return [phase for phase in ProjectPhase.objects.filter(project=project).select_related(
        'project', 'business_proposal__client').order_by('order', 'pk') if phase.business_proposal.requirements_discovery]


def shared_phases(project):
    return [phase for phase in phases_of(project) if is_shared(phase)]


def is_readable(project):
    """Whether Platform has something to show, without loading any phase that is not shared."""
    if not getattr(project, '_detail_shares_discovery', True):
        # The detail of the project already asked: most of them share nothing.
        return False
    return any(ProjectPhase.objects.filter(
        OWN_CLIENT_PHASE, project=project, discovery_share=_recipient(project),
    ).values_list('business_proposal__requirements_discovery', flat=True))


def visibility(proposal):
    """Tell the team whether the client reads this phase, or why it cannot be shared yet."""
    phase, reason = phase_of(proposal), None
    if not proposal.requirements_discovery:
        reason = 'no_document'
    elif not phase:
        reason = 'no_project'
    elif not proposal_is_from_project_client(proposal, phase.project):
        reason = 'other_client'
    return {
        'shared': bool(phase and not reason and is_shared(phase)), 'can_share': reason is None, 'reason': reason,
        # General data and the ones of a category belong to the project: any phase that is shown opens them.
        'client_reads_project': bool(phase) and is_readable(phase.project),
        'project': {'id': phase.project_id, 'name': phase.project.name} if phase else None,
        'client': (phase.project.client.get_full_name() or phase.project.client.email) if phase else None,
    }


@transaction.atomic
def set_visibility(actor, data, proposal):
    """Share one proposal with the client of its project, or stop sharing it."""
    require_admin(actor)
    if set(data) != {'shared'} or type(data['shared']) is not bool:
        fail('Indica shared con true o false.', 'visibility_format')
    cat.owner(proposal, lock=True)
    proposal.refresh_from_db(fields=['requirements_discovery', 'client'])
    phase = phase_of(proposal)
    if phase:
        phase = ProjectPhase.objects.select_for_update().select_related('project').get(pk=phase.pk)
    if data['shared']:
        if not proposal.requirements_discovery:
            fail('Carga primero el levantamiento.', 'visibility_without_document')
        if not phase:
            fail('La propuesta aún no tiene proyecto. Podrás mostrarlo cuando lo tenga.', 'visibility_without_project')
        if not proposal_is_from_project_client(proposal, phase.project):
            fail('La propuesta es de otro cliente: el del proyecto no la ve.', 'visibility_other_client')
    wanted = _recipient(phase.project) if phase and data['shared'] else None
    if phase and phase.discovery_share != wanted:
        phase.discovery_share = wanted
        phase.save(update_fields=['discovery_share'])
        log_proposal_change(
            proposal, 'updated', field_name=FIELD, old_value=str(not data['shared']).lower(),
            new_value=str(data['shared']).lower(),
            description=f'{actor.get_username()} {"mostró" if data["shared"] else "dejó de mostrar"} el levantamiento al cliente.',
        )
    return visibility(proposal)


def withdraw(project):
    """A project that changes hands stops sharing every phase."""
    phases = ProjectPhase.objects.filter(project=project, discovery_share__isnull=False).select_related('business_proposal')
    for phase in phases:
        log_withdrawal(phase.business_proposal)
    phases.update(discovery_share=None)


def log_withdrawal(proposal):
    log_proposal_change(
        proposal, 'updated', actor_type='system', field_name=FIELD, old_value='true', new_value='false',
        description='El levantamiento dejó de mostrarse: cambió el proyecto o el cliente.',
    )
