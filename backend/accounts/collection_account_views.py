"""
JWT API views for collection accounts (platform): list, read, download and issue.

They are made, paid and cancelled from the panel.
"""
from django.db import transaction
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from accounts.services.billing_access import documents_for_actor, is_billing_admin
from accounts.services.billing_read import account_queryset, visible_accounts
from accounts.serializers_billing_read import BillingAccountListSerializer, BillingAccountDetailSerializer
from accounts.permissions import IsAdminRole
from accounts.serializers_collection_accounts import (
    CollectionAccountDetailSerializer,
    CollectionAccountListSerializer,
)
from content.models import Document, IssuerProfile
from content.services.collection_account_service import (
    CollectionAccountError,
    attach_later_dates,
    issue_collection_account,
)
from content.services.collection_account_numbering import client_number_allocator
from content.services.collection_account_snapshot_service import (
    CollectionAccountSnapshotError,
    discard_stored_collection_account_pdf,
    persist_collection_account_pdf,
    stored_collection_account_pdf,
)


def _base_collection_qs():
    return account_queryset()

def _visible_qs_for_user(request):
    return documents_for_actor(_base_collection_qs(), request.user)

def _is_platform_admin(request):
    return is_billing_admin(request.user)

@api_view(['GET'])
@permission_classes([IsAuthenticated])
def collection_account_list_view(request):
    qs = visible_accounts(request.user, request.query_params)
    if _is_platform_admin(request) and request.query_params.get('client_user_id'):
        qs = qs.filter(client_user_id=request.query_params['client_user_id'])
    serializer = CollectionAccountListSerializer if _is_platform_admin(request) else BillingAccountListSerializer
    return Response(serializer(attach_later_dates(qs), many=True).data)


def _detail_queryset_for_request(request):
    if _is_platform_admin(request):
        return _base_collection_qs()
    return _visible_qs_for_user(request)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def collection_account_detail_view(request, account_id):
    doc = _detail_queryset_for_request(request).filter(pk=account_id).first()
    if not doc:
        return Response(
            {'detail': 'Not found.'},
            status=status.HTTP_404_NOT_FOUND,
        )
    serializer = CollectionAccountDetailSerializer if _is_platform_admin(request) else BillingAccountDetailSerializer
    return Response(serializer(doc).data)


@api_view(['POST'])
@permission_classes([IsAuthenticated, IsAdminRole])
def collection_account_issue_view(request, account_id):
    doc = _base_collection_qs().filter(pk=account_id).first()
    if not doc:
        return Response(
            {'detail': 'Not found.'},
            status=status.HTTP_404_NOT_FOUND,
        )
    issuer = IssuerProfile.objects.order_by('pk').first()
    if not issuer:
        return Response(
            {'detail': 'No issuer profile configured.'},
            status=status.HTTP_400_BAD_REQUEST,
        )
    stored = None
    try:
        with transaction.atomic():
            # Same series as the panel and hosting flows: one client, one
            # consecutivo, instead of a second numbering living in parallel.
            issue_collection_account(
                doc,
                issuer=issuer,
                acting_user=request.user,
                number_allocator=client_number_allocator(doc, issuer),
            )
            doc = _base_collection_qs().get(pk=doc.pk)
            stored = persist_collection_account_pdf(doc)
    except (CollectionAccountError, CollectionAccountSnapshotError) as e:
        discard_stored_collection_account_pdf(stored)
        return Response({'detail': str(e)}, status=status.HTTP_400_BAD_REQUEST)
    except Exception:
        discard_stored_collection_account_pdf(stored)
        raise
    doc = _base_collection_qs().get(pk=doc.pk)
    return Response(CollectionAccountDetailSerializer(doc).data)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def collection_account_pdf_view(request, account_id):
    doc = _detail_queryset_for_request(request).filter(pk=account_id).first()
    if not doc:
        return Response(
            {'detail': 'Not found.'},
            status=status.HTTP_404_NOT_FOUND,
        )
    if doc.commercial_status == Document.CommercialStatus.DRAFT and not _is_platform_admin(request):
        return Response(
            {'detail': 'Not found.'},
            status=status.HTTP_404_NOT_FOUND,
        )

    try:
        pdf_bytes = stored_collection_account_pdf(doc)
    except CollectionAccountSnapshotError as exc:
        return Response(
            {'detail': str(exc)},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )
    from django.http import HttpResponse
    from django.utils.http import content_disposition_header

    from content.utils import safe_slug

    # The consecutivo is already filename-safe and is how both sides refer to
    # the document; slugify used to lowercase it into pa-mimittos-001, which
    # did not match the name the panel and the email attachment produce.
    filename = doc.public_number or safe_slug(doc.title, 'collection-account')
    response = HttpResponse(pdf_bytes, content_type='application/pdf')
    # Django's builder quotes and escapes; a manually typed consecutivo can
    # carry a `"` that hand-rolled interpolation would let break the header.
    response['Content-Disposition'] = content_disposition_header(
        True, f'{filename}.pdf',
    )
    return response
