"""Strict write contracts for Platform delivery authoring and review."""
from rest_framework import serializers


class StrictSerializer(serializers.Serializer):
    def to_internal_value(self, data):
        if not isinstance(data, dict):
            raise serializers.ValidationError({'non_field_errors': ['Se esperaba un objeto JSON.']})
        unknown = set(data) - set(self.fields)
        if unknown:
            raise serializers.ValidationError({key: 'Campo no permitido.' for key in sorted(unknown)})
        return super().to_internal_value(data)


GUIDE_PUBLICATION_FIELDS = {
    'environment': 'el ambiente de prueba',
    'steps': 'los pasos',
    'expected_result': 'el resultado esperado',
    'failure_signals': 'cómo reconocer un fallo',
}
ROLE_GUIDE_PUBLICATION_FIELDS = {
    'access': 'el acceso previo del rol',
    'allowed_actions': 'qué puede ver y hacer el rol',
    'blocked_actions': 'qué no puede ver o hacer el rol',
    'blocked_steps': 'los pasos para comprobar un caso bloqueado',
    'blocked_result': 'el resultado esperado del caso bloqueado',
}


def guide_publication_fields(guide, *, sourced, approved):
    """Keep drafts permissive while preserving already approved guide versions."""
    fields = dict(GUIDE_PUBLICATION_FIELDS)
    if sourced and guide.get('role') and not approved:
        fields.update(ROLE_GUIDE_PUBLICATION_FIELDS)
    return fields


class GuideSerializer(StrictSerializer):
    role = serializers.CharField(required=False, allow_blank=True, max_length=300)
    access = serializers.CharField(required=False, allow_blank=True, max_length=20000)
    allowed_actions = serializers.CharField(required=False, allow_blank=True, max_length=20000)
    blocked_actions = serializers.CharField(required=False, allow_blank=True, max_length=20000)
    blocked_steps = serializers.ListField(child=serializers.CharField(max_length=3000), required=False, max_length=100)
    blocked_result = serializers.CharField(required=False, allow_blank=True, max_length=20000)
    dependencies = serializers.CharField(required=False, allow_blank=True, max_length=20000)
    environment = serializers.CharField(required=False, allow_blank=True, max_length=500)
    preparation = serializers.CharField(required=False, allow_blank=True, max_length=20000)
    data = serializers.CharField(required=False, allow_blank=True, max_length=20000)
    steps = serializers.ListField(child=serializers.CharField(max_length=3000), required=False, max_length=100)
    expected_result = serializers.CharField(required=False, allow_blank=True, max_length=20000)
    failure_signals = serializers.CharField(required=False, allow_blank=True, max_length=20000)


class VersionedSerializer(StrictSerializer):
    expected_version = serializers.IntegerField(min_value=0)
    request_id = serializers.CharField(max_length=100, required=False)


class NodeSerializer(VersionedSerializer):
    key = serializers.SlugField(max_length=100)
    title = serializers.CharField(max_length=300)


class SourceReferenceSerializer(StrictSerializer):
    source_key = serializers.CharField(max_length=100)
    locator = serializers.CharField(max_length=2048)
    quote = serializers.CharField(max_length=20000)


class ReplyClassificationSerializer(StrictSerializer):
    request = serializers.CharField(max_length=5000)
    classification = serializers.ChoiceField(choices=['inside_scope', 'outside_scope', 'indeterminate'])
    rationale = serializers.CharField(max_length=10000)
    citations = SourceReferenceSerializer(many=True, required=False)


class ContractSerializer(NodeSerializer):
    document_id = serializers.IntegerField(min_value=1, required=False, allow_null=True)
    proposal_document_id = serializers.IntegerField(min_value=1, required=False, allow_null=True)
    approval_file_id = serializers.IntegerField(min_value=1, required=False, allow_null=True)
    client_visible = serializers.BooleanField(required=False)


class AmendmentSerializer(ContractSerializer):
    contract_id = serializers.IntegerField(min_value=1)


class ScopeSerializer(NodeSerializer):
    contract_id = serializers.IntegerField(min_value=1)
    amendment_id = serializers.IntegerField(min_value=1, required=False, allow_null=True)
    description = serializers.CharField(required=False, allow_blank=True, max_length=20000)
    is_current = serializers.BooleanField(required=False)


class PhaseSerializer(NodeSerializer):
    scope_id = serializers.IntegerField(min_value=1)
    commercial_phase_id = serializers.IntegerField(min_value=1, required=False, allow_null=True)
    description = serializers.CharField(required=False, allow_blank=True, max_length=20000)
    order = serializers.IntegerField(min_value=0, required=False)


class StageSerializer(NodeSerializer):
    phase_id = serializers.IntegerField(min_value=1)
    description = serializers.CharField(required=False, allow_blank=True, max_length=20000)
    order = serializers.IntegerField(min_value=0, required=False)


class CategoryPairSerializer(StrictSerializer):
    category = serializers.SlugField(max_length=80)
    subcategory = serializers.SlugField(max_length=80)


class DiscoveryReferenceSerializer(StrictSerializer):
    proposal_id = serializers.IntegerField(min_value=1)
    req_id = serializers.RegexField(r'^REQ-\d{3,}$', max_length=100)


class RequirementSerializer(NodeSerializer):
    stage_id = serializers.IntegerField(min_value=1)
    description = serializers.CharField(required=False, allow_blank=True, max_length=20000)
    guide = GuideSerializer(required=False)
    order = serializers.IntegerField(min_value=0, required=False)
    context_id = serializers.UUIDField(required=False, allow_null=True)
    source_references = SourceReferenceSerializer(many=True, required=False)
    categories = CategoryPairSerializer(many=True, required=False)
    discovery_ref = DiscoveryReferenceSerializer(required=False)
    categories_etag = serializers.CharField(max_length=128, required=False)


class PublishSerializer(VersionedSerializer):
    request_id = serializers.CharField(max_length=100)


class PrepareSerializer(PublishSerializer):
    """The phase and the contract are only asked when a project has several."""
    proposal_id = serializers.IntegerField(min_value=1, required=False)
    contract_id = serializers.IntegerField(min_value=1, required=False)


class RequirementIdsSerializer(VersionedSerializer):
    requirement_ids = serializers.ListField(child=serializers.IntegerField(min_value=1), min_length=1, max_length=200)

    def validate_requirement_ids(self, value):
        return list(dict.fromkeys(value))


class DecisionSerializer(StrictSerializer):
    requirement_id = serializers.IntegerField(min_value=1)
    version = serializers.IntegerField(min_value=1)
    # The mark of the text that somebody read. Only a case of a discovery has one.
    edition = serializers.IntegerField(min_value=1, required=False)
    decision = serializers.ChoiceField(choices=['approved', 'objected', 'rejected'])
    message = serializers.CharField(required=False, allow_blank=True, max_length=20000)
    environment = serializers.CharField(required=False, allow_blank=True, max_length=200)


class ReviewSerializer(PublishSerializer):
    decisions = DecisionSerializer(many=True, allow_empty=False)
    message = serializers.CharField(required=False, allow_blank=True, max_length=20000)
    document_ids = serializers.ListField(child=serializers.IntegerField(min_value=1), required=False, max_length=20)
    evidence_message = serializers.CharField(required=False, allow_blank=True, max_length=20000)
    evidence_document_ids = serializers.ListField(child=serializers.IntegerField(min_value=1), required=False, max_length=20)
    client_statement = serializers.BooleanField(required=False)
    source_message_id = serializers.IntegerField(min_value=1, required=False)
    original_reviewer = serializers.CharField(max_length=300, required=False)
    occurred_at = serializers.DateTimeField(required=False)
    evidence_channel = serializers.ChoiceField(choices=['email', 'whatsapp', 'document'], required=False)
    external_reference = serializers.CharField(max_length=1000, required=False)


LEVELS = ['project', 'contract', 'amendment', 'scope', 'phase', 'stage', 'requirement']


class LinkSerializer(VersionedSerializer):
    level = serializers.ChoiceField(choices=LEVELS)
    target_id = serializers.IntegerField(min_value=1)
    document_id = serializers.IntegerField(min_value=1)


class MessageSerializer(PublishSerializer):
    level = serializers.ChoiceField(choices=LEVELS)
    target_id = serializers.IntegerField(min_value=1)
    requirement_ids = serializers.ListField(child=serializers.IntegerField(min_value=1), required=False, max_length=100)
    message = serializers.CharField(max_length=20000)
    document_ids = serializers.ListField(child=serializers.IntegerField(min_value=1), required=False, max_length=20)
    is_internal = serializers.BooleanField(required=False)
    context_id = serializers.UUIDField(required=False)
    source_references = SourceReferenceSerializer(many=True, required=False)
    classifications = ReplyClassificationSerializer(many=True, required=False)
    human_reviewed = serializers.BooleanField(required=False)


class PromptAttachmentSerializer(StrictSerializer):
    discovery_proposal_id = serializers.IntegerField(min_value=1, required=False)
    document_id = serializers.IntegerField(min_value=1, required=False)
    proposal_document_id = serializers.IntegerField(min_value=1, required=False)
    role = serializers.ChoiceField(choices=['contractual_annex', 'reference'])
    applicability_note = serializers.CharField(max_length=5000)

    def validate(self, data):
        if len({'document_id', 'proposal_document_id', 'discovery_proposal_id'} & data.keys()) != 1:
            raise serializers.ValidationError('Selecciona exactamente un documento de origen.')
        return data


class PromptContextSerializer(PublishSerializer):
    mode = serializers.ChoiceField(choices=['guides', 'reply'])
    contract_id = serializers.IntegerField(min_value=1, required=False)
    amendment_ids = serializers.ListField(child=serializers.IntegerField(min_value=1), max_length=30, required=False, default=list)
    scope_id = serializers.IntegerField(min_value=1, required=False, allow_null=True)
    stage_id = serializers.IntegerField(min_value=1, required=False, allow_null=True)
    sources = PromptAttachmentSerializer(many=True, max_length=30, required=False, default=list)
    missing_sources = serializers.ListField(child=serializers.CharField(max_length=1000), max_length=30, required=False, default=list)
    uncertainties = serializers.ListField(child=serializers.CharField(max_length=2000), max_length=30, required=False, default=list)
    instructions = serializers.CharField(max_length=10000, required=False, allow_blank=True, default='')


class ReplyPayloadSerializer(StrictSerializer):
    schema_version = serializers.IntegerField(min_value=2, max_value=2)
    context_id = serializers.UUIDField()
    response_text = serializers.CharField(max_length=20000)
    classifications = ReplyClassificationSerializer(many=True, allow_empty=False, max_length=100)


class ReplyDestinationSerializer(StrictSerializer):
    kind = serializers.ChoiceField(choices=['bug', 'change'])
    id = serializers.IntegerField(min_value=1)


class ContractReplyContextSerializer(PromptContextSerializer):
    mode = serializers.ChoiceField(choices=['reply'], default='reply')
    contract_id = serializers.IntegerField(min_value=1, required=False, allow_null=True, default=None)
    destination = ReplyDestinationSerializer()
    expected_ticket_version = serializers.IntegerField(min_value=0)


class SignatureSerializer(PublishSerializer):
    signer_name = serializers.CharField(max_length=255)
    signed_at = serializers.DateTimeField()
    attestation = serializers.CharField(max_length=20000)


NODE_SERIALIZERS = {
    'contracts': ContractSerializer, 'amendments': AmendmentSerializer,
    'scopes': ScopeSerializer, 'phases': PhaseSerializer,
    'stages': StageSerializer, 'requirements': RequirementSerializer,
}
