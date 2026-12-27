"""Tests for collection account serializers."""

import pytest

from accounts.serializers_collection_accounts import CollectionAccountDetailSerializer
from content.models import Document
from content.services.document_type_utils import get_collection_account_document_type

pytestmark = pytest.mark.django_db


def test_collection_account_detail_serializer_sets_collection_account_to_null_without_row():
    dt = get_collection_account_document_type()
    doc = Document.objects.create(title='Bare doc', document_type=dt)

    data = CollectionAccountDetailSerializer(doc).data

    assert data['collection_account'] is None
