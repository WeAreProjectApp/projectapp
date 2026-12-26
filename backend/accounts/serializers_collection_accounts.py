from rest_framework import serializers
from accounts.services.billing_context import context_data

from content.models import (
    Document,
    DocumentCollectionAccount,
    DocumentItem,
    DocumentPaymentMethod,
    DocumentType,
)
from content.services.collection_account_service import commercial_is_overdue


class DocumentTypeBriefSerializer(serializers.ModelSerializer):
    class Meta:
        model = DocumentType
        fields = ('id', 'code', 'name')


class DocumentCollectionAccountSerializer(serializers.ModelSerializer):
    """Snapshot payer/customer fields are filled on issue."""

    class Meta:
        model = DocumentCollectionAccount
        fields = (
            'vat_rate',
            'billing_concept',
            'payment_term_type',
            'payment_term_days',
            'payer_name',
            'payer_identification',
            'payer_identification_type',
            'payer_address',
            'payer_phone',
            'payer_email',
            'customer_name',
            'customer_identification',
            'customer_identification_type',
            'customer_contact_name',
            'customer_email',
            'customer_address',
            'observations',
            'support_reference',
            'created_at',
            'updated_at',
        )
        read_only_fields = ('created_at', 'updated_at')


class DocumentItemSerializer(serializers.ModelSerializer):
    class Meta:
        model = DocumentItem
        fields = (
            'id',
            'position',
            'item_type',
            'description',
            'quantity',
            'unit_price',
            'discount_amount',
            'tax_amount',
            'line_total',
            'period_start',
            'period_end',
            'reference_type',
            'reference_id',
            'created_at',
            'updated_at',
        )
        read_only_fields = ('id', 'created_at', 'updated_at')


class DocumentPaymentMethodSerializer(serializers.ModelSerializer):
    class Meta:
        model = DocumentPaymentMethod
        fields = (
            'id',
            'payment_method_type',
            'bank_name',
            'account_type',
            'account_number',
            'account_holder_name',
            'account_holder_identification',
            'payment_instructions',
            'is_primary',
            'created_at',
            'updated_at',
        )
        read_only_fields = ('id', 'created_at', 'updated_at')


class CollectionAccountListSerializer(serializers.ModelSerializer):
    context = serializers.SerializerMethodField()
    project_name = serializers.CharField(source='project.name', default='')

    def get_context(self, obj):
        return context_data(getattr(obj, 'billing_context', None))

    document_type = DocumentTypeBriefSerializer(read_only=True)
    is_overdue = serializers.SerializerMethodField()
    project_id = serializers.IntegerField(read_only=True)
    client_user_id = serializers.IntegerField(read_only=True)

    class Meta:
        model = Document
        fields = (
            'context', 'project_name',
            'id',
            'uuid',
            'document_type',
            'title',
            'public_number',
            'commercial_status',
            'issue_date',
            'due_date',
            'currency',
            'total',
            'project_id',
            'client_user_id',
            'created_at',
            'updated_at',
            'is_overdue',
        )

    def get_is_overdue(self, obj):
        return commercial_is_overdue(obj)


class CollectionAccountDetailSerializer(serializers.ModelSerializer):
    context = serializers.SerializerMethodField()
    project_name = serializers.CharField(source='project.name', default='')
    vat_rate = serializers.DecimalField(source='collection_account.vat_rate', max_digits=5, decimal_places=2, read_only=True, allow_null=True)

    def get_context(self, obj):
        return context_data(getattr(obj, 'billing_context', None))

    document_type = DocumentTypeBriefSerializer(read_only=True)
    collection_account = serializers.SerializerMethodField()
    items = DocumentItemSerializer(many=True, read_only=True)
    payment_methods = DocumentPaymentMethodSerializer(many=True, read_only=True)
    is_overdue = serializers.SerializerMethodField()
    project_id = serializers.IntegerField(allow_null=True, required=False)
    client_user_id = serializers.IntegerField(allow_null=True, required=False)
    issuer_id = serializers.IntegerField(allow_null=True, read_only=True)

    class Meta:
        model = Document
        fields = (
            'context', 'project_name',
            'id',
            'uuid',
            'document_type',
            'title',
            'public_number',
            'commercial_status',
            'issue_date',
            'due_date',
            'city',
            'currency',
            'vat_rate',
            'subtotal',
            'discount_total',
            'tax_total',
            'total',
            'notes',
            'terms_and_conditions',
            'template_version',
            'metadata',
            'project_id',
            'client_user_id',
            'issuer_id',
            'collection_account',
            'items',
            'payment_methods',
            'created_at',
            'updated_at',
            'is_overdue',
        )
        read_only_fields = (
            'uuid',
            'public_number',
            'commercial_status',
            'issue_date',
            'issuer_id',
            'created_at',
            'updated_at',
            'is_overdue',
        )

    def get_collection_account(self, obj):
        ext = DocumentCollectionAccount.objects.filter(document_id=obj.pk).first()
        if not ext:
            return None
        return DocumentCollectionAccountSerializer(ext).data

    def get_is_overdue(self, obj):
        return commercial_is_overdue(obj)
