"""Soft-archive helpers: retain rows for audit instead of CASCADE deletes."""

from django.db.models import F, Q
from django.utils import timezone

# A project can change hands while its proposal stays with the client it was
# written for. The new client must not see that proposal's deliverable, nor the
# ones created from each module of its technical document. A proposal without a
# linked client counts as the project's own: creating a project from a proposal
# does not fill that field.
# On its own, the first half is the rule of a commercial phase, which carries the
# title of its proposal and the hosting price that comes from it.
OWN_CLIENT_PHASE = (
    Q(business_proposal__client__isnull=True)
    | Q(business_proposal__client__user=F('project__client'))
)
OWN_CLIENT_PROPOSAL = OWN_CLIENT_PHASE & (
    Q(source_proposal__client__isnull=True)
    | Q(source_proposal__client__user=F('project__client'))
)


def proposal_is_from_project_client(proposal, project) -> bool:
    """Same rule as ``OWN_CLIENT_PROPOSAL``, for one loaded proposal."""
    return proposal.client_id is None or proposal.client.user_id == project.client_id


def deliverable_visible_to_client(deliverable) -> bool:
    if deliverable.is_archived:
        return False
    proposals = (getattr(deliverable, 'business_proposal', None), deliverable.source_proposal)
    return all(
        proposal is None or proposal_is_from_project_client(proposal, deliverable.project)
        for proposal in proposals
    )


def wants_include_archived(request) -> bool:
    v = str(request.query_params.get('include_archived', '')).lower()
    return v in ('1', 'true', 'yes')


def filter_not_archived(qs, request, *, admin_may_include_archived: bool):
    """
    Restrict queryset to is_archived=False unless admin passes include_archived=1.
    """
    profile = getattr(request.user, 'profile', None)
    if admin_may_include_archived and profile and profile.is_admin and wants_include_archived(request):
        return qs
    return qs.filter(is_archived=False)


def filter_deliverables_for_list(qs, request, *, is_admin: bool):
    qs = filter_not_archived(qs, request, admin_may_include_archived=is_admin)
    return qs if is_admin else qs.filter(OWN_CLIENT_PROPOSAL)


def filter_change_requests_for_list(qs, request, *, is_admin: bool):
    return filter_not_archived(qs, request, admin_may_include_archived=is_admin)


def filter_bug_reports_for_list(qs, request, *, is_admin: bool):
    return filter_not_archived(qs, request, admin_may_include_archived=is_admin)


def filter_subscriptions_for_list(qs, request, *, is_admin: bool):
    return filter_not_archived(qs, request, admin_may_include_archived=is_admin)


def deliverable_visible_for_request(deliverable, request) -> bool:
    profile = getattr(request.user, 'profile', None)
    if profile and profile.is_admin:
        return True
    return deliverable_visible_to_client(deliverable)


def bug_visible_for_request(bug, request) -> bool:
    profile = getattr(request.user, 'profile', None)
    if profile and profile.is_admin:
        return True
    return not bug.is_archived


def change_request_visible_for_request(cr, request) -> bool:
    profile = getattr(request.user, 'profile', None)
    if profile and profile.is_admin:
        return True
    return not cr.is_archived


def archive_record(instance, *, extra_update_fields=()):
    instance.is_archived = True
    instance.archived_at = timezone.now()
    fields = ['is_archived', 'archived_at'] + list(extra_update_fields)
    instance.save(update_fields=list(dict.fromkeys(fields)))


def unarchive_record(instance, *, extra_update_fields=()):
    instance.is_archived = False
    instance.archived_at = None
    fields = ['is_archived', 'archived_at'] + list(extra_update_fields)
    instance.save(update_fields=list(dict.fromkeys(fields)))
