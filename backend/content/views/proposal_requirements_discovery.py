"""Admin operations for the functional requirements document."""

from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAdminUser
from rest_framework.response import Response

from accounts.services import requirement_cases as cases
from accounts.services import requirement_categories as cat
from content.mcp.upload_tools import max_upload_bytes
from content.models import BusinessProposal
from content.services import proposal_requirements_discovery as discovery
from content.services import proposal_requirements_guide as guide


@api_view(['GET', 'POST', 'PATCH'])
@permission_classes([IsAdminUser])
@transaction.atomic
def proposal_requirements_discovery(request, proposal_id):
    if request.method != 'GET':
        cat.take_turn(proposal_id)
    proposal = get_object_or_404(BusinessProposal, pk=proposal_id)
    if request.method == 'GET' and (copy := request.query_params.get('signed_copy')):
        return _private(discovery.signed_copy(proposal, int(copy) if copy.isdecimal() else 0))
    if request.method == 'GET':
        return Response(discovery.payload(
            proposal, include_categories=str(request.query_params.get('include_categories', 'true')).lower() not in ('0', 'false'),
        ))

    raw = request.data
    if request.FILES:
        raw = _markdown_upload(request)
    try:
        data = discovery.validate_block(raw, proposal)
    except discovery.RequirementsMarkupError as exc:
        return Response({
            **exc.detail, 'code': 'INVALID_REQUIREMENTS_DISCOVERY',
            'detail': 'Revisa las reglas del levantamiento indicadas por línea.',
            **exc.report,
        }, status=status.HTTP_400_BAD_REQUEST)
    present = cases.exists(proposal)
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
    try:
        result = discovery.save(proposal, data, actor=request.user)
    except discovery.RequirementsMarkupError as exc:
        return Response({**exc.detail, 'code': 'INVALID_REQUIREMENTS_DISCOVERY', **exc.report}, status=400)
    return Response(
        {**discovery.payload(proposal), **result},
        status=status.HTTP_201_CREATED if request.method == 'POST' else status.HTTP_200_OK,
    )


def _markdown_upload(request):
    """The MCP bridge sends its owned Markdown asset as a multipart field."""
    if set(request.FILES) != {'markdown_file'} or len(request.FILES.getlist('markdown_file')) != 1:
        raise ValidationError({'markdown': 'Adjunta un solo archivo Markdown.'})
    data = request.data.dict()
    if 'markdown' in data:
        raise ValidationError({'markdown': 'Usa Markdown en línea o un archivo.'})
    asset = data.pop('markdown_file')
    if asset.content_type not in {'text/markdown', 'text/plain'}:
        raise ValidationError({'markdown': 'Usa un archivo Markdown UTF-8.'})
    if asset.size > max_upload_bytes(asset.content_type):
        raise ValidationError({'markdown': 'El archivo excede el tamaño permitido.'})
    try:
        data['markdown'] = asset.read().decode('utf-8')
    except UnicodeDecodeError as exc:
        raise ValidationError({'markdown': 'Usa un archivo Markdown UTF-8.'}) from exc
    if data.get('schema_version') in ('1', '2'):
        data['schema_version'] = int(data['schema_version'])
    if 'confirm' in data:
        data['confirm'] = data['confirm'] in ('true', 'True')
    return data


@api_view(['GET'])
@permission_classes([IsAdminUser])
def proposal_requirements_discovery_guide(request):
    try:
        payload = guide.read_guide(request.query_params.get('lang', 'es'))
    except guide.GuideError as exc:
        return Response({'detail': str(exc), 'code': exc.code, **exc.details}, status=status.HTTP_400_BAD_REQUEST)
    response = Response(payload)
    response['ETag'] = f'"{payload["etag"]}"'
    response['Cache-Control'] = 'private, no-store'
    return response


@api_view(['POST'])
@permission_classes([IsAdminUser])
def validate_proposal_requirements_discovery(request, proposal_id):
    proposal = get_object_or_404(BusinessProposal, pk=proposal_id)
    if not isinstance(request.data, dict) or set(request.data) - {'markdown'}:
        raise ValidationError({'markdown': 'Envía únicamente el Markdown que quieres validar.'})
    report = discovery.validate_markdown(request.data.get('markdown'), proposal)
    available, reason = discovery.panel_availability(proposal)
    return Response({
        'proposal_id': proposal.pk, 'available_in_panel': available, 'panel_availability_reason': reason, **report,
        # What it would add, change or withdraw. The screen says it before replacing anything.
        'changes': discovery.changes(proposal, request.data['markdown']) if report['valid'] else None,
    })


def _private(payload):
    response = Response(payload)
    response['Cache-Control'] = 'private, no-store'
    return response


@api_view(['GET'])
@permission_classes([IsAdminUser])
def proposal_requirements_outline(request, proposal_id):
    """The discovery in reading order, as the team or as the client would see it."""
    from accounts.services import requirement_outline

    proposal = get_object_or_404(BusinessProposal, pk=proposal_id)
    return _private(requirement_outline.for_proposal(
        proposal, client_preview=request.query_params.get('view') == 'client',
    ))


@api_view(['POST'])
@permission_classes([IsAdminUser])
def proposal_requirements_cases(request, proposal_id):
    """Add, change, move or withdraw cases by their fields."""
    proposal = get_object_or_404(BusinessProposal, pk=proposal_id)
    return _private(cases.write(request.user, _object(request), proposal))


@api_view(['POST'])
@permission_classes([IsAdminUser])
def proposal_requirements_test_data(request, proposal_id):
    from accounts.services import requirement_test_data

    proposal, data = get_object_or_404(BusinessProposal, pk=proposal_id), _object(request)
    if request.headers.get('If-Match'):
        data['if_match'] = request.headers['If-Match'].strip('"')
    return _private(requirement_test_data.write(request.user, data, proposal))


@api_view(['POST'])
@permission_classes([IsAdminUser])
def proposal_requirements_test_data_password(request, proposal_id):
    from accounts.services import requirement_outline

    proposal = get_object_or_404(BusinessProposal, pk=proposal_id)
    return _private(requirement_outline.reveal(_object(request), request.user, proposal=proposal))


@api_view(['GET', 'POST'])
@permission_classes([IsAdminUser])
def proposal_requirements_versions(request, proposal_id):
    """Every version of a case with its internal note, or another one for a case that was approved."""
    from accounts.services import requirement_versions

    proposal = get_object_or_404(BusinessProposal, pk=proposal_id)
    if request.method == 'GET':
        return _private(requirement_versions.history(request.user, proposal, request.query_params.get('code')))
    return _private(requirement_versions.create(request.user, _object(request), proposal))


def _object(request):
    if not isinstance(request.data, dict):
        raise ValidationError({'detail': 'Se esperaba un objeto JSON.'})
    return dict(request.data)


@api_view(['GET', 'POST'])
@permission_classes([IsAdminUser])
def proposal_categories(request, operation, proposal_id=None, project_id=None):
    from accounts.services import requirement_categories, requirement_query
    from accounts.services.delivery_access import project_for_actor, require_admin

    proposal = get_object_or_404(BusinessProposal, pk=proposal_id) if proposal_id else None
    project = None
    if project_id is not None:
        require_admin(request.user)
        project = project_for_actor(project_id, request.user)
    if operation == 'preview':
        from accounts.models import Project
        from accounts.services.requirement_catalog_link import preview
        pk = request.data.get('project_id')
        target = get_object_or_404(Project, pk=pk) if pk else None
        return Response({'category_merge': preview(proposal, target)})
    if operation in ('catalog', 'query', 'suggest'):
        data = {**request.data, 'action': operation}
        return Response(requirement_query.read(request.user, data, proposal=proposal, project=project,
                                               discovery=project is not None))
    data = dict(request.data)
    if request.headers.get('If-Match'):
        data['if_match'] = request.headers['If-Match'].strip('"')
    if operation == 'assign':
        data['action'] = 'assign'
    elif operation != 'manage' or data.get('action') not in ('upsert', 'seed', 'merge'):
        raise ValidationError('Acción no disponible.')
    return Response(requirement_categories.write(request.user, data, proposal=proposal, project=project,
                                                 require_workspace_version=False))
