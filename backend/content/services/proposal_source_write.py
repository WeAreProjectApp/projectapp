"""Optimistic writes to shared proposal sources, under the aggregate lock."""
from functools import partial, wraps
from django.db import transaction
from rest_framework.response import Response
from content.models import ProposalDocument, ProposalSection


def proposal_source_write(view=None, *, versioned_fields=()):
    if view is None:
        return partial(proposal_source_write, versioned_fields=versioned_fields)

    @wraps(view)
    def guarded(request, *args, **kwargs):
        from accounts.services.requirement_categories import take_turn
        from content.services.proposal_approval_service import source_hash, load_proposal
        proposal_id = kwargs.get('proposal_id')
        if proposal_id is None and kwargs.get('section_id'):
            proposal_id = ProposalSection.objects.filter(pk=kwargs['section_id']).values_list('proposal_id', flat=True).first()
        if proposal_id is None and kwargs.get('doc_id'):
            proposal_id = ProposalDocument.objects.filter(pk=kwargs['doc_id']).values_list('proposal_id', flat=True).first()
        with transaction.atomic():
            # The whole JSON may bring a discovery, and its cases take the project first.
            proposal = take_turn(proposal_id)
            if proposal and (
                any(field in request.data for field in versioned_fields)
                or proposal.approval_packages.exists()
            ):
                expected = request.headers.get('X-Proposal-Version') or request.headers.get('If-Match') or request.data.get('source_hash')
                actual = source_hash(load_proposal(proposal_id))
                if expected != actual:
                    return Response({'detail': 'La propuesta cambió. Conserva tus cambios y revisa la versión actual.',
                                     'code': 'stale_source', 'source_hash': actual}, status=409)
            response = view(request, *args, **kwargs)
            if proposal and 200 <= response.status_code < 300:
                response['X-Proposal-Version'] = source_hash(load_proposal(proposal_id))
            return response
    return guarded
