"""Admin operations for the functional requirements document."""

from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAdminUser
from rest_framework.response import Response

from content.models import BusinessProposal
from content.services import proposal_requirements_discovery as discovery


@api_view(['GET', 'POST', 'PATCH'])
@permission_classes([IsAdminUser])
@transaction.atomic
def proposal_requirements_discovery(request, proposal_id):
    proposals = BusinessProposal.objects.all()
    if request.method != 'GET':
        proposals = proposals.select_for_update()
    proposal = get_object_or_404(proposals, pk=proposal_id)
    if request.method == 'GET':
        return Response(discovery.payload(proposal))

    data = discovery.validate_block(request.data)
    present = bool(proposal.requirements_discovery)
    if request.method == 'POST' and present:
        return Response(
            {'detail': 'La propuesta ya tiene un levantamiento.', 'code': 'requirements_discovery_exists'},
            status=status.HTTP_409_CONFLICT,
        )
    if request.method == 'PATCH' and not present:
        return Response(
            {'detail': 'La propuesta aún no tiene un levantamiento.', 'code': 'requirements_discovery_missing'},
            status=status.HTTP_404_NOT_FOUND,
        )
    discovery.save(proposal, data)
    return Response(
        discovery.payload(proposal),
        status=status.HTTP_201_CREATED if request.method == 'POST' else status.HTTP_200_OK,
    )
