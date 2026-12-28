from content.serializers.editorial import EditorialModelSerializer
from rest_framework import serializers

from accounts.models import UserProfile
from accounts.services import proposal_client_service
from content.serializers.service_contract_settings import ServiceTermField
from content.services.client_link_service import follow_client_in_link
from content.services.contract_variants import (
    COMBINED,
    MODALITY_VARIANTS,
    SERVICE,
    SERVICE_PARAM_KEYS,
    VARIANTS,
)
from content.services.proposal_contract_signer import release_signer, signer_outlook
from content.services.proposal_module_links import (
    ensure_functional_requirements_item_ids,
    normalize_technical_document_module_links,
)
from content.services.proposal_totals_service import editable_payment_options
from content.services.section_content_schemas import validate_section_content
from content.models import (
    BusinessProposal,
    EmailTemplateConfig,
    Nationality,
    ProposalAlert,
    ProposalProjectStage,
    ProposalSection,
    ProposalShareLink,
    ProposalDefaultConfig,
)
from content.serializers.proposal_clients import (
    ProposalClientSerializer,
    ProposalNestedClientSerializer,
)
from content.utils import validate_editable_slug, validate_email_domain_mx


# Sample addresses this system used to hand out: the import form started with one
# and the JSON template carried the other. They belong to nobody, and looking a
# client up by one files every proposal that keeps it under the same client.
SAMPLE_CLIENT_EMAILS = frozenset({'usuario@temp.example.com', 'client@example.com'})


def _validate_client_email_mx(value):
    """Shared field validator: a sample address counts as no email, and a domain
    with no MX/A records is rejected."""
    if value and value.strip().lower() in SAMPLE_CLIENT_EMAILS:
        return ''
    if value and not validate_email_domain_mx(value):
        raise serializers.ValidationError(
            'El dominio de este correo no puede recibir emails (sin registros MX).'
        )
    return value


class ProposalProjectStageSerializer(EditorialModelSerializer):
    """
    Serializer for ProposalProjectStage — internal project execution tracking.

    Exposes the stage dates + completion + alert timestamps. Used by the
    admin Cronograma tab to read stage state. Writes go through the
    dedicated update_project_stage / complete_project_stage endpoints,
    not through ProposalDetailSerializer (which is read-only for stages).
    """
    stage_label = serializers.CharField(source='get_stage_key_display', read_only=True)

    class Meta:
        model = ProposalProjectStage
        fields = (
            'id', 'stage_key', 'stage_label', 'order',
            'start_date', 'end_date', 'completed_at',
            'warning_sent_at', 'last_overdue_reminder_at',
            'created_at', 'updated_at',
        )
        read_only_fields = (
            'id', 'stage_label', 'completed_at',
            'warning_sent_at', 'last_overdue_reminder_at',
            'created_at', 'updated_at',
        )

    def validate(self, attrs):
        start = attrs.get('start_date', getattr(self.instance, 'start_date', None))
        end = attrs.get('end_date', getattr(self.instance, 'end_date', None))
        if start and end and start > end:
            raise serializers.ValidationError({
                'end_date': 'La fecha fin debe ser igual o posterior a la fecha de inicio.',
            })
        return attrs


class ProposalSectionListSerializer(EditorialModelSerializer):
    """
    Lightweight serializer for listing proposal sections in admin views.
    """

    class Meta:
        model = ProposalSection
        fields = ('id', 'section_type', 'title', 'order', 'is_enabled', 'is_wide_panel')


class ProposalSectionDetailSerializer(EditorialModelSerializer):
    """
    Full serializer for proposal sections, including content_json.
    """

    class Meta:
        model = ProposalSection
        fields = '__all__'

    def to_representation(self, instance):
        data = super().to_representation(instance)
        # The investment section's hostingPlan mirrors fields that live on
        # BusinessProposal (hosting_percent, hosting_discount_*). Normalize
        # here so every consumer — public UI, PDF renderer, platform
        # onboarding — reads the same numbers without re-implementing the
        # override locally.
        if (instance.section_type == 'investment'
                and isinstance(data.get('content_json'), dict)):
            from content.services.proposal_service import normalize_hosting_plan
            cj = data['content_json']
            if isinstance(cj.get('hostingPlan'), dict):
                # The parent serializer fingerprints the stored sections after rendering them.
                data['content_json'] = {
                    **cj,
                    'hostingPlan': normalize_hosting_plan(instance.proposal, cj['hostingPlan']),
                }
        return data


# What ProposalListSerializer reads besides the proposal itself. Every list joins it.
PROPOSAL_LIST_RELATED = ('client__user', 'deliverable__project__client__profile')


class ProposalListSerializer(EditorialModelSerializer):
    """
    Lightweight serializer for listing proposals in admin views.
    Includes computed fields for expiration status.
    """
    days_remaining = serializers.SerializerMethodField()
    is_expired = serializers.SerializerMethodField()
    available_transitions = serializers.SerializerMethodField()
    project_review_required = serializers.ReadOnlyField()
    linked_project = serializers.ReadOnlyField()
    # The full client serializer runs about 25 queries per proposal here, for counts that no list shows.
    client = ProposalNestedClientSerializer(read_only=True)

    class Meta:
        model = BusinessProposal
        fields = (
            'id', 'uuid', 'title', 'client_name', 'client_email', 'status',
            'total_investment', 'currency', 'nationality', 'expires_at',
            'view_count', 'created_at', 'days_remaining', 'is_expired',
            'is_active', 'show_contract_terms', 'show_explainer_video', 'automations_paused',
            'responded_at', 'last_activity_at',
            'project_type', 'market_type', 'client_phone',
            'project_type_custom', 'market_type_custom',
            'cached_heat_score', 'engagement_declining',
            'available_transitions', 'language', 'sent_at',
            'email_intro',
            'client', 'project_review_required', 'linked_project',
        )

    def get_days_remaining(self, obj):
        return obj.days_remaining

    def get_is_expired(self, obj):
        return obj.is_expired

    def get_available_transitions(self, obj):
        return obj.available_transitions


class ProposalDetailSerializer(EditorialModelSerializer):
    """
    Full serializer for a business proposal, used by both client and admin detail views.

    Includes nested sections (filtered by is_enabled for client, all for admin),
    nested requirement groups with items, and computed properties.
    """

    # The public payload is readable by anyone holding the proposal link, and
    # the public page reads none of these. contract_params alone carries the
    # client's cédula and email and the contractor's NIT and bank account.
    PUBLIC_HIDDEN_FIELDS = (
        'contract_params', 'change_logs', 'client', 'client_email', 'client_phone',
        'automations_paused', 'reminder_days', 'urgency_reminder_days',
        'reminder_sent_at', 'urgency_email_sent_at',
        'email_intro', 'email_features', 'email_method_phases', 'email_signed_by',
        'view_count', 'first_viewed_at', 'last_activity_at', 'responded_at',
        'available_transitions', 'proposal_documents',
        'platform_onboarding_completed_at', 'platform_onboarding_status', 'project_review_required', 'linked_project',
        'first_view_notification', 'contract_modality', 'service_contract_approved',
        'module_interests', 'module_interests_updated_at',
    )

    sections = serializers.SerializerMethodField()
    # project_stages is internal-only execution tracking; the model docstring
    # explicitly says it must never be rendered to the client. Gate by is_admin.
    project_stages = serializers.SerializerMethodField()
    days_remaining = serializers.SerializerMethodField()
    is_expired = serializers.SerializerMethodField()
    validity_text = serializers.SerializerMethodField()
    public_url = serializers.SerializerMethodField()
    discounted_investment = serializers.SerializerMethodField()
    discount_original_investment = serializers.SerializerMethodField()
    effective_total_investment = serializers.SerializerMethodField()
    has_confirmed_module_selection = serializers.ReadOnlyField()
    available_transitions = serializers.SerializerMethodField()
    proposal_documents = serializers.SerializerMethodField()
    first_view_notification = serializers.SerializerMethodField()
    # Slim on purpose: the client aggregates cost ~8-10 unannotated queries and
    # no proposal surface reads them. See ProposalNestedClientSerializer.
    project_review_required = serializers.ReadOnlyField()
    linked_project = serializers.ReadOnlyField()
    client = ProposalNestedClientSerializer(read_only=True)

    module_interests = serializers.JSONField(read_only=True)
    module_interests_updated_at = serializers.DateTimeField(read_only=True)
    change_logs = serializers.SerializerMethodField()

    class Meta:
        model = BusinessProposal
        fields = (
            'id', 'uuid', 'title', 'client_name', 'client_email', 'slug',
            'language', 'total_investment', 'currency', 'nationality',
            'hosting_percent',
            'hosting_discount_nine_month',
            'hosting_discount_semiannual', 'hosting_discount_quarterly',
            'status', 'expires_at',
            'reminder_days', 'urgency_reminder_days', 'discount_percent',
            'is_active', 'show_contract_terms', 'show_explainer_video', 'automations_paused',
            'reminder_sent_at', 'urgency_email_sent_at',
            'project_type', 'market_type', 'client_phone',
            'project_type_custom', 'market_type_custom',
            'last_activity_at',
            'view_count', 'first_viewed_at', 'sent_at', 'responded_at',
            'created_at', 'updated_at',
            'email_intro', 'email_features', 'email_method_phases', 'email_signed_by',
            'sections', 'project_stages', 'change_logs',
            'days_remaining', 'is_expired', 'validity_text', 'public_url',
            'discounted_investment', 'discount_original_investment', 'effective_total_investment',
            'selected_modules', 'has_confirmed_module_selection',
            'module_interests', 'module_interests_updated_at',
            'contract_params', 'contract_modality', 'service_contract_approved',
            'available_transitions', 'proposal_documents',
            'platform_onboarding_completed_at',
            'platform_onboarding_status',
            'first_view_notification',
            'client', 'project_review_required', 'linked_project',
        )

    def get_fields(self):
        # Dropping the fields here, not in to_representation, also skips
        # computing them (change logs, documents, transitions) for the public.
        fields = super().get_fields()
        if not self.context.get('is_admin', False):
            for name in self.PUBLIC_HIDDEN_FIELDS:
                fields.pop(name, None)
        return fields

    def to_representation(self, instance):
        data = super().to_representation(instance)
        if self.context.get('is_admin', False):
            from content.services.proposal_approval_service import source_hash
            from content.services import proposal_requirements_discovery as discovery

            data['requirements_discovery_available'] = discovery.available(instance)
            data['proposal_source_hash'] = source_hash(instance)
            package = instance.approval_packages.order_by('-number').first()
            data['approval_package_number'] = package.number if package else None
            data['contract_signer_on_client_change'] = signer_outlook([instance]).get(instance.pk, '')
            for section in data.get('sections', []):
                section['proposal_source_hash'] = data['proposal_source_hash']
        from content.services.video_resource_service import public_resource
        data['explainer_video'] = public_resource('proposal', instance.language)
        data['personalized_video'] = public_resource('proposal', instance.language, instance)['video']
        if not self.context.get('is_admin', False):
            from content.services.explainer_video_service import proposal_explainer_video_visible
            data['show_explainer_video'] = proposal_explainer_video_visible(
                instance, data['sections'],
            )
        return data

    def get_project_stages(self, obj):
        """Return project_stages only for admin requests; empty for public."""
        if not self.context.get('is_admin', False):
            return []
        stages = obj.project_stages.all()
        return ProposalProjectStageSerializer(stages, many=True).data

    def get_sections(self, obj):
        """
        Return sections ordered by 'order'.
        For public (client) requests, only enabled sections are returned.
        For admin requests, all sections are returned.
        """
        is_admin = self.context.get('is_admin', False)
        # Plain .all() reuses the view's prefetch cache (Meta ordering is
        # already ['order']); chaining .filter()/.order_by() would issue a
        # fresh query per proposal.
        sections = list(obj.sections.all())
        if not is_admin:
            sections = [s for s in sections if s.is_enabled]
        serialized = list(ProposalSectionDetailSerializer(sections, many=True).data)
        if not is_admin:
            from content.services.proposal_service import normalize_hosting_plan

            for section in serialized:
                if section.get('section_type') != 'investment':
                    continue
                content = dict(section.get('content_json') or {})
                content['hostingPlan'] = normalize_hosting_plan(
                    obj, content.get('hostingPlan') or {},
                )
                section['content_json'] = content
        return serialized

    def get_validity_text(self, obj):
        """Server-computed validity sentence shared verbatim with the PDF."""
        from content.services.proposal_service import ProposalService
        return ProposalService.compute_validity_text(obj)

    def get_days_remaining(self, obj):
        return obj.days_remaining

    def get_is_expired(self, obj):
        return obj.is_expired

    def get_public_url(self, obj):
        return obj.public_url

    def get_change_logs(self, obj):
        """Return change logs only for admin requests."""
        is_admin = self.context.get('is_admin', False)
        if not is_admin:
            return []
        # Meta ordering is ['-created_at']. Slicing the queryset (not a
        # materialized list) serves from the prefetch cache when one exists and
        # emits a LIMIT 50 query otherwise — the log table grows unboundedly
        # with proposal age, so loading every row just to keep 50 is not ok.
        logs = obj.change_logs.all()[:50]
        return [
            {
                'id': log.id,
                'change_type': log.change_type,
                'description': log.description,
                'field_name': log.field_name,
                'old_value': log.old_value,
                'new_value': log.new_value,
                'actor_type': log.actor_type,
                'created_at': log.created_at.isoformat(),
            }
            for log in logs
        ]

    def get_discount_original_investment(self, obj):
        from content.services.proposal_totals_service import discount_original_for_proposal
        return str(discount_original_for_proposal(obj))

    def get_discounted_investment(self, obj):
        from content.services.proposal_totals_service import discounted_total_for_proposal
        value = discounted_total_for_proposal(obj)
        return str(value) if value is not None else None

    def get_effective_total_investment(self, obj):
        return str(obj.total_investment)

    def get_available_transitions(self, obj):
        return obj.available_transitions

    def get_proposal_documents(self, obj):
        is_admin = self.context.get('is_admin', False)
        if not is_admin:
            return []
        # Meta ordering is ['-created_at']; plain .all() keeps prefetch warm.
        docs = list(obj.proposal_documents.all())
        bindings = {item.source_document_id: item for item in obj.document_bindings.all() if item.source_document_id}
        for document in docs:
            document._shared_binding = bindings.get(document.pk)
        from content.services.service_contract_freshness import current_service_snapshot
        snapshot = current_service_snapshot(obj) if any(d.document_type == 'contract_service' for d in docs) else None
        return [serialize_proposal_document(d, proposal=obj, service_snapshot=snapshot) for d in docs]

    def get_first_view_notification(self, obj):
        """Expose operational delivery details only inside the admin panel."""
        if not self.context.get('is_admin', False):
            return None
        return {
            'status': obj.first_view_notification_status,
            'attempts': obj.first_view_notification_attempts,
            'attempted_at': (
                obj.first_view_notification_attempted_at.isoformat()
                if obj.first_view_notification_attempted_at else None
            ),
            'sent_at': (
                obj.first_view_notification_sent_at.isoformat()
                if obj.first_view_notification_sent_at else None
            ),
            'last_error': obj.first_view_notification_last_error,
            'can_retry': (
                obj.first_view_notification_status
                == BusinessProposal.FirstViewNotificationStatus.FAILED
            ),
        }


class ContractParamsSerializer(serializers.Serializer):
    """Validate contract_params before saving to the JSONField.

    ``context['modality']`` scopes the rules to the documents the deal closes
    with (the single contract, or the product and service contracts), and
    ``context['variant']`` names the document being generated or edited.
    """

    CONTRACT_SOURCE_CHOICES = ('default', 'custom')

    contract_source = serializers.ChoiceField(
        choices=CONTRACT_SOURCE_CHOICES, default='default',
    )
    client_full_name = serializers.CharField(max_length=255, required=False, default='')
    client_cedula = serializers.CharField(max_length=30)
    client_email = serializers.EmailField(required=False, default='')
    contractor_full_name = serializers.CharField(max_length=255, required=False, default='')
    contractor_nit = serializers.CharField(
        max_length=30, required=False, default='', allow_blank=True,
    )
    contractor_cedula = serializers.CharField(
        max_length=30, required=False, default='', allow_blank=True,
    )
    contractor_email = serializers.EmailField(required=False, default='')
    bank_name = serializers.CharField(max_length=100, required=False, default='')
    bank_account_type = serializers.ChoiceField(
        choices=('Ahorros', 'Corriente'), default='Ahorros', required=False,
    )
    bank_account_number = serializers.CharField(max_length=50, required=False, default='')
    contract_city = serializers.CharField(max_length=100, required=False, default='Medellín')
    contract_date = serializers.CharField(max_length=20, required=False, default='')
    custom_contract_markdown = serializers.CharField(required=False, default='')
    product_contract_source = serializers.ChoiceField(
        choices=CONTRACT_SOURCE_CHOICES, default='default',
    )
    product_custom_contract_markdown = serializers.CharField(
        required=False, default='', allow_blank=True,
    )
    service_contract_source = serializers.ChoiceField(
        choices=CONTRACT_SOURCE_CHOICES, default='default',
    )
    service_custom_contract_markdown = serializers.CharField(
        required=False, default='', allow_blank=True,
    )
    service_initial_term = ServiceTermField(
        duration=True, max_length=100, required=False, default='', allow_blank=True,
    )
    service_renewal_notice_days = ServiceTermField(
        max_length=60, required=False, default='', allow_blank=True,
    )
    service_termination_notice_days = ServiceTermField(
        max_length=60, required=False, default='', allow_blank=True,
    )

    def validate(self, data):
        active = MODALITY_VARIANTS.get(self.context.get('modality'), (COMBINED,))
        for key in active:
            spec = VARIANTS[key]
            if data.get(spec.source_key) == 'custom' and not (data.get(spec.custom_key) or '').strip():
                raise serializers.ValidationError(
                    {spec.custom_key: f'Required when {spec.source_key} is "custom".'}
                )
        # The contract names EL CONTRATISTA by whichever document is on file,
        # so exactly one of the two has to be there. Scoped to the default
        # template, matching where the other required fields are enforced.
        uses_template = any(data.get(VARIANTS[key].source_key, 'default') == 'default' for key in active)
        if uses_template and not (
            (data.get('contractor_nit') or '').strip()
            or (data.get('contractor_cedula') or '').strip()
        ):
            raise serializers.ValidationError(
                {'contractor_nit': 'Indica el NIT o la cédula del contratista (al menos uno).'}
            )
        if uses_template and any(key in active for key in (COMBINED, SERVICE)):
            from content.serializers.service_contract_settings import fill_service_term_defaults
            data = fill_service_term_defaults(data)
        # Both contracts containing service clauses use the same commercial terms.
        variant = self.context.get('variant')
        if variant in {COMBINED, SERVICE} and data.get(VARIANTS[variant].source_key, 'default') == 'default':
            missing = {
                key: 'Indica este dato del contrato de servicio.'
                for key in SERVICE_PARAM_KEYS if not (data.get(key) or '').strip()
            }
            if missing:
                raise serializers.ValidationError(missing)
        return data


def serialize_proposal_document(d, *, proposal=None, service_snapshot=None):
    """Serialize a ProposalDocument instance to a dict. Used by views and serializers."""
    display = (
        d.custom_type_label
        if d.document_type == 'other' and d.custom_type_label
        else d.get_document_type_display()
    )
    from content.services.service_contract_freshness import service_contract_needs_regeneration
    needs_regeneration = (
        service_contract_needs_regeneration(proposal or d.proposal, d, expected_snapshot=service_snapshot)
        if d.document_type == 'contract_service' and d.is_generated else False
    )
    from content.services.proposal_shared_documents import resolved_source_document
    resolved = resolved_source_document(d)
    file_url = None
    if resolved.file:
        from urllib.parse import quote
        file_url = f'/api/proposals/{d.proposal_id}/documents/{d.pk}/download/?filename={quote(resolved.file.name.rsplit("/", 1)[-1])}'
    return {
        'id': d.id,
        'document_type': d.document_type,
        'document_type_display': display,
        'custom_type_label': d.custom_type_label,
        'title': d.title,
        'file': file_url,
        'is_generated': d.is_generated,
        'is_archived': d.is_archived,
        'created_at': d.created_at.isoformat(),
        'updated_at': d.updated_at.isoformat(),
        'needs_regeneration': needs_regeneration,
    }


class ProposalCreateUpdateSerializer(EditorialModelSerializer):
    """
    Serializer for creating and updating business proposal metadata.

    Client identity is canonical on ``BusinessProposal.client`` (FK to
    ``accounts.UserProfile``). The legacy ``client_name``/``client_email``/
    ``client_phone`` fields remain as write-through snapshots, kept in sync
    via ``proposal_client_service.sync_snapshot()``.

    Write contract:
        - ``client_id``: optional FK to an existing ``UserProfile``
          (role=client). When provided, that profile is used as-is and the
          name and phone are rebuilt from the profile. A different profile
          replaces the email snapshot with its registered address, or with
          an explicitly provided proposal address if the profile lacks one.
        - When ``client_id`` is omitted/null, the service is asked to
          ``get_or_create`` a profile from the inline fields. Empty email
          triggers placeholder generation.
        - ``propagate_client_updates``: write-only boolean. When ``true``
          AND a client is being updated inline, the service propagates the
          new values to the ``UserProfile`` (cascading to all linked
          proposals). Send only the fields that changed: the ones left out
          keep what is written on this proposal. Default ``false``.
    """

    client_id = serializers.PrimaryKeyRelatedField(
        queryset=UserProfile.objects.clients(),
        source='client',
        write_only=True,
        required=False,
        allow_null=True,
    )
    client_company = serializers.CharField(
        write_only=True, required=False, allow_blank=True, max_length=200, default='',
    )
    propagate_client_updates = serializers.BooleanField(
        write_only=True, required=False, default=False,
    )
    create_new_client = serializers.BooleanField(
        write_only=True, required=False, default=False,
    )
    client = ProposalClientSerializer(read_only=True)

    class Meta:
        model = BusinessProposal
        fields = (
            'title', 'client_name', 'client_email', 'slug',
            'language', 'total_investment', 'currency', 'nationality',
            'hosting_percent',
            'hosting_discount_nine_month',
            'hosting_discount_semiannual', 'hosting_discount_quarterly',
            'status', 'expires_at', 'reminder_days', 'urgency_reminder_days',
            'discount_percent', 'is_active', 'show_contract_terms', 'show_explainer_video',
            'automations_paused',
            'project_type', 'market_type', 'client_phone',
            'project_type_custom', 'market_type_custom',
            'email_intro', 'email_features', 'email_method_phases', 'email_signed_by',
            'client_id', 'client_company', 'propagate_client_updates',
            'create_new_client', 'client', 'service_contract_approved',
        )

    def validate_client_email(self, value):
        return _validate_client_email_mx(value)

    def validate_slug(self, value):
        slug = validate_editable_slug(
            value, BusinessProposal, self.instance, conflict_phrase='otra propuesta',
        )
        # An emptied field writes no link, so the proposal keeps the one it has.
        return slug or getattr(self.instance, 'slug', '')

    def validate_expires_at(self, value):
        """Ensure expiration date is in the future when actually being changed.

        Allow re-saving a proposal with its existing (possibly past) ``expires_at``
        unchanged so admins can edit other fields on an expired proposal.
        """
        if value is None:
            return value
        from django.utils import timezone
        existing = getattr(self.instance, 'expires_at', None)
        if existing is not None and existing == value:
            return value
        if value < timezone.now():
            raise serializers.ValidationError(
                'La fecha de expiración debe ser futura.'
            )
        return value

    def validate(self, attrs):
        """Validate metadata without bypassing the confirmed approval workflow."""
        if attrs.get("status") == "accepted":
            raise serializers.ValidationError({"status": "Usa la revisión de aprobación para confirmar contrato y proyecto."})
        target_client = attrs.get('client')
        changes_client = (
            self.instance is not None and target_client is not None
            and target_client.pk != self.instance.client_id
        )
        if (
            self.instance is not None and self.instance.deliverable_id
            and (attrs.get('create_new_client') or changes_client)
        ):
            raise serializers.ValidationError({
                'client_id': 'La propuesta ya tiene proyecto. Cambia su propietario mediante Cambiar cliente en Proyectos.',
            })
        status = attrs.get('status', getattr(self.instance, 'status', None))
        if status == BusinessProposal.Status.SENT:
            if changes_client:
                registered_email = '' if target_client.is_email_placeholder else target_client.user.email
                client_email = registered_email or attrs.get('client_email', '')
            else:
                client_email = attrs.get('client_email', getattr(self.instance, 'client_email', ''))
            if not client_email:
                raise serializers.ValidationError({
                    'client_email': 'Una propuesta enviada necesita el correo del cliente.',
                })
        return attrs

    # ------------------------------------------------------------------
    # client FK resolution + snapshot sync
    # ------------------------------------------------------------------

    def _pop_client_inputs(self, validated_data):
        """Strip client-related inputs from validated_data; return as dict."""
        return {
            'client': validated_data.pop('client', None),
            'name': validated_data.get('client_name', ''),
            'email': validated_data.get('client_email', ''),
            'phone': validated_data.get('client_phone', ''),
            'company': validated_data.pop('client_company', ''),
            'propagate': validated_data.pop('propagate_client_updates', False),
            'create_new': validated_data.pop('create_new_client', False),
        }

    def create(self, validated_data):
        client_inputs = self._pop_client_inputs(validated_data)
        profile = client_inputs['client']
        if profile is None:
            profile = proposal_client_service.get_or_create_client_for_proposal(
                name=client_inputs['name'],
                email=client_inputs['email'],
                phone=client_inputs['phone'],
                company=client_inputs['company'],
            )
        validated_data['client'] = profile
        proposal = super().create(validated_data)
        proposal_client_service.sync_snapshot(proposal)
        return proposal

    def update(self, instance, validated_data):
        previous_client = instance.client_id, instance.client_name
        proposal = self._update_with_client(instance, validated_data)
        proposal_client_service.follow_client_in_greeting(proposal, *previous_client)
        follow_client_in_link(proposal, *previous_client)
        release_signer(proposal, previous_client[0])
        return proposal

    def _update_with_client(self, instance, validated_data):
        client_inputs = self._pop_client_inputs(validated_data)
        explicit_profile = client_inputs['client']

        # Caller explicitly asked to create a brand-new client from the inline
        # fields (and did not pick an existing one). Create the profile and
        # (re)assign it WITHOUT touching the previously linked client. An email
        # that somebody else has is refused before anything is written.
        if client_inputs['create_new'] and explicit_profile is None:
            new_profile = proposal_client_service.create_standalone_client(
                name=client_inputs['name'],
                email=client_inputs['email'],
                phone=client_inputs['phone'],
                company=client_inputs['company'],
            )
            validated_data['client'] = new_profile
            proposal = super().update(instance, validated_data)
            proposal_client_service.sync_snapshot(proposal)
            return proposal

        # If caller passed a client_id, switch the FK and skip auto-create.
        if explicit_profile is not None:
            validated_data['client'] = explicit_profile
            if explicit_profile.pk != instance.client_id and 'client_email' not in validated_data:
                # The omitted snapshot follows the newly selected client.
                validated_data['client_email'] = (
                    '' if explicit_profile.is_email_placeholder else explicit_profile.user.email
                )
        # Otherwise: keep the current FK; the snapshot fields may still be
        # edited inline (overrides for THIS proposal only).

        # Optional propagation: when the admin opted in via the checkbox,
        # push the inline edits up to the canonical UserProfile so all other
        # proposals stay in sync.
        own_copy = {}
        if client_inputs['propagate']:
            target = explicit_profile or instance.client
            if target is not None:
                if target.pk == instance.client_id:
                    own_copy = proposal_client_service.untouched_client_copy(instance, validated_data)
                proposal_client_service.update_client_profile(
                    target,
                    name=client_inputs['name'] or None,
                    email=client_inputs['email'] or None,
                    phone=client_inputs['phone'] or None,
                    company=client_inputs['company'] or None,
                )

        proposal = super().update(instance, validated_data)

        # When we just switched FK or propagated upstream, reset the snapshot
        # so this proposal mirrors the canonical client identity, except for
        # what was written only on it and this save did not send.
        if explicit_profile is not None or client_inputs['propagate']:
            proposal_client_service.sync_snapshot(proposal)
        if own_copy:
            for name, value in own_copy.items():
                setattr(proposal, name, value)
            proposal.save(update_fields=[*own_copy])

        return proposal


class ProposalSettingsUpdateSerializer(ProposalCreateUpdateSerializer):
    investment_payment_percentages = serializers.ListField(
        child=serializers.DecimalField(
            max_digits=5, decimal_places=2, min_value=0, max_value=100, coerce_to_string=False,
        ),
        required=False,
        write_only=True,
        allow_empty=False,
        help_text='Porcentajes en el orden de las opciones editables de Inversión. Requiere la huella de la edición.',
    )

    class Meta(ProposalCreateUpdateSerializer.Meta):
        fields = (*ProposalCreateUpdateSerializer.Meta.fields, 'investment_payment_percentages')

    def validate_investment_payment_percentages(self, values):
        section = self.instance.sections.filter(section_type=ProposalSection.SectionType.INVESTMENT).first()
        count = sum(1 for _ in editable_payment_options(section.content_json)) if section else 0
        if len(values) != count:
            raise serializers.ValidationError('Envía un porcentaje por cada opción de pago editable.')
        return values

    def update(self, instance, validated_data):
        percentages = validated_data.pop('investment_payment_percentages', None)
        if percentages is not None and not validated_data:
            return instance
        return super().update(instance, validated_data)


class ProposalSectionUpdateSerializer(EditorialModelSerializer):
    """
    Serializer for updating a proposal section's content and metadata.
    """

    class Meta:
        model = ProposalSection
        fields = ('title', 'order', 'is_enabled', 'is_wide_panel', 'content_json')

    def validate_content_json(self, value):
        """Ensure content_json is a dictionary and matches the section schema."""
        if not isinstance(value, dict):
            raise serializers.ValidationError(
                'content_json must be a JSON object (dict).'
            )
        if self.instance is not None:
            schema_errors = validate_section_content(
                self.instance.section_type, value,
            )
            if schema_errors:
                raise serializers.ValidationError(schema_errors)
        if self.instance and self.instance.section_type == 'commercial_conditions':
            from content.services.requirement_package_service import normalize_section
            old = self.instance.content_json or {}
            return normalize_section(value, self.instance.proposal, old)
        if (
            self.instance
            and self.instance.section_type == ProposalSection.SectionType.TECHNICAL_DOCUMENT
        ):
            sections = [
                {
                    'section_type': section.section_type,
                    'content_json': value if section.pk == self.instance.pk else section.content_json,
                }
                for section in self.instance.proposal.sections.all()
            ]
            return normalize_technical_document_module_links(value, sections)
        if (
            self.instance
            and self.instance.section_type == ProposalSection.SectionType.FUNCTIONAL_REQUIREMENTS
        ):
            return ensure_functional_requirements_item_ids(value)
        return value


# ---------------------------------------------------------------------------
# JSON key → section_type mapping
# ---------------------------------------------------------------------------
SECTION_KEY_MAP = {
    'general': 'greeting',
    'executiveSummary': 'executive_summary',
    'contextDiagnostic': 'context_diagnostic',
    'conversionStrategy': 'conversion_strategy',
    'designUX': 'design_ux',
    'creativeSupport': 'creative_support',
    'developmentStages': 'development_stages',
    'processMethodology': 'process_methodology',
    'functionalRequirements': 'functional_requirements',
    'timeline': 'timeline',
    'investment': 'investment',
    'proposalSummary': 'proposal_summary',
    'finalNote': 'final_note',
    'nextSteps': 'next_steps',
    'technicalDocument': 'technical_document',
    'valueAddedModules': 'value_added_modules',
    'roiProjection': 'roi_projection',
    'commercialConditions': 'commercial_conditions',
}

SECTION_TYPE_TO_KEY = {v: k for k, v in SECTION_KEY_MAP.items()}


class ProposalFromJSONSerializer(serializers.Serializer):
    """
    Serializer for creating a proposal from a complete JSON payload.

    Accepts proposal metadata at the top level and a ``sections`` dict
    whose keys are camelCase section names mapped to content_json dicts.
    """

    title = serializers.CharField(max_length=255)
    client_name = serializers.CharField(max_length=255)
    # Optional FK to an existing client UserProfile. When provided, that
    # profile is used as-is and the inline client_* fields are ignored
    # (the snapshot is rebuilt from the profile via sync_snapshot).
    client_id = serializers.PrimaryKeyRelatedField(
        queryset=UserProfile.objects.clients(),
        source='client',
        write_only=True,
        required=False,
        allow_null=True,
    )
    client_email = serializers.EmailField(required=False, default='', allow_blank=True)
    client_phone = serializers.CharField(max_length=30, required=False, default='', allow_blank=True)
    client_company = serializers.CharField(max_length=200, required=False, default='', allow_blank=True)
    project_type = serializers.CharField(max_length=20, required=False, default='', allow_blank=True)
    market_type = serializers.CharField(max_length=20, required=False, default='', allow_blank=True)
    project_type_custom = serializers.CharField(max_length=100, required=False, default='', allow_blank=True)
    market_type_custom = serializers.CharField(max_length=100, required=False, default='', allow_blank=True)
    language = serializers.ChoiceField(
        choices=BusinessProposal.Language.choices, default='es',
    )
    total_investment = serializers.DecimalField(
        max_digits=12, decimal_places=2, required=False, default=0,
    )
    currency = serializers.ChoiceField(
        choices=BusinessProposal.Currency.choices, default='COP',
    )
    nationality = serializers.ChoiceField(
        choices=Nationality.choices, default='COL',
    )
    expires_at = serializers.DateTimeField(required=False, allow_null=True, default=None)
    reminder_days = serializers.IntegerField(required=False, default=10)
    urgency_reminder_days = serializers.IntegerField(required=False, default=15)
    discount_percent = serializers.IntegerField(required=False, default=0)
    show_contract_terms = serializers.BooleanField(required=False, default=True)
    # Creation supplies the model default; omission during JSON updates preserves the preference.
    show_explainer_video = serializers.BooleanField(required=False)
    service_contract_approved = serializers.BooleanField(required=False)
    email_intro = serializers.CharField(required=False, default='', allow_blank=True)
    text_formats = serializers.JSONField(required=False)
    sections = serializers.DictField(child=serializers.DictField(), required=True)

    def validate_client_email(self, value):
        return _validate_client_email_mx(value)

    def validate_expires_at(self, value):
        """Allow keeping the existing expires_at unchanged when re-importing JSON.

        Bound proposal is passed via context so we can compare against the
        currently stored value and skip the future-only check when nothing
        is actually being changed.
        """
        if value is None:
            return value
        from django.utils import timezone
        proposal = self.context.get('proposal')
        existing = getattr(proposal, 'expires_at', None) if proposal else None
        if existing is not None and existing == value:
            return value
        if value < timezone.now():
            raise serializers.ValidationError(
                'La fecha de expiración debe ser futura.'
            )
        return value

    def validate(self, attrs):
        from content.services.editorial_format import validate_editorial_values
        return validate_editorial_values('businessproposal', attrs, instance=self.context.get('proposal'))

    def validate_sections(self, value):
        from content.services.editorial_format import validate_nested_formats
        from content.services import proposal_requirements_discovery as discovery

        if discovery.JSON_KEY in value:
            try:
                discovery.validate_block(value[discovery.JSON_KEY], self.context.get('proposal'))
            except serializers.ValidationError as exc:
                raise serializers.ValidationError({discovery.JSON_KEY: exc.detail})
        validate_nested_formats({key: val for key, val in value.items() if key != discovery.JSON_KEY})
        if 'general' not in value:
            raise serializers.ValidationError(
                'The sections dict must include a "general" key with at least clientName.'
            )
        general = value['general']
        if not isinstance(general, dict) or not general.get('clientName'):
            raise serializers.ValidationError(
                'sections.general must contain a non-empty "clientName".'
            )
        # Strip _meta helper key if present (template download artifact)
        value.pop('_meta', None)
        # Per-section-type schema validation: each camelCase key maps to a
        # section_type and its dict becomes that section's content_json.
        schema_errors = {}
        for key, content in value.items():
            section_type = SECTION_KEY_MAP.get(key)
            if section_type is None or not isinstance(content, dict):
                continue
            section_errors = validate_section_content(section_type, content)
            if section_errors:
                schema_errors[key] = section_errors
        if schema_errors:
            raise serializers.ValidationError(schema_errors)
        return value


class ProposalResendSerializer(serializers.Serializer):
    """Optional editable message submitted by the individual resend modal."""

    email_intro = serializers.CharField(required=False, allow_blank=True)


class ProposalAlertSerializer(EditorialModelSerializer):
    """
    Serializer for creating and listing manual proposal alerts.
    """
    client_name = serializers.CharField(source='proposal.client_name', read_only=True)
    proposal_title = serializers.CharField(source='proposal.title', read_only=True)

    class Meta:
        model = ProposalAlert
        fields = (
            'id', 'proposal', 'alert_type', 'message', 'alert_date',
            'is_dismissed', 'created_at', 'client_name', 'proposal_title',
        )
        read_only_fields = ('id', 'created_at', 'client_name', 'proposal_title')


class ProposalShareLinkSerializer(EditorialModelSerializer):
    """
    Serializer for creating and displaying proposal share links.
    """

    class Meta:
        model = ProposalShareLink
        fields = (
            'id', 'uuid', 'shared_by_name', 'shared_by_email',
            'recipient_name', 'recipient_email',
            'view_count', 'first_viewed_at', 'created_at',
        )
        read_only_fields = (
            'id', 'uuid', 'view_count', 'first_viewed_at', 'created_at',
        )


class ProposalDefaultConfigSerializer(EditorialModelSerializer):
    """
    Serializer for retrieving and updating proposal default configurations.
    """

    class Meta:
        model = ProposalDefaultConfig
        fields = (
            'id',
            'language',
            'sections_json',
            'default_currency',
            'default_total_investment',
            'hosting_percent',
            'hosting_discount_nine_month',
            'hosting_discount_semiannual',
            'hosting_discount_quarterly',
            'expiration_days',
            'reminder_days',
            'urgency_reminder_days',
            'default_discount_percent',
            'default_slug_pattern',
            'created_at',
            'updated_at',
        )
        read_only_fields = ('id', 'created_at', 'updated_at')
        extra_kwargs = {
            'hosting_percent': {'min_value': 0, 'max_value': 100},
            'hosting_discount_nine_month': {'min_value': 0, 'max_value': 100},
            'hosting_discount_semiannual': {'min_value': 0, 'max_value': 100},
            'hosting_discount_quarterly': {'min_value': 0, 'max_value': 100},
            'default_discount_percent': {'min_value': 0, 'max_value': 100},
            'reminder_days': {'min_value': 0, 'max_value': 365},
            'urgency_reminder_days': {'min_value': 0, 'max_value': 365},
            'default_total_investment': {'min_value': 0},
        }

    def to_representation(self, instance):
        data = super().to_representation(instance)
        if data['sections_json'] == []:
            from content.services.proposal_service import ProposalService
            data['effective_sections_json'] = ProposalService.get_hardcoded_defaults(instance.language)
        return data

    def validate_language(self, value):
        if value not in ('es', 'en'):
            raise serializers.ValidationError(
                'Language must be "es" or "en".'
            )
        return value

    def validate_sections_json(self, value):
        if not isinstance(value, list):
            raise serializers.ValidationError(
                'sections_json must be a JSON array (list).'
            )
        required_keys = {'section_type', 'title', 'order', 'content_json'}
        for i, section in enumerate(value):
            if not isinstance(section, dict):
                raise serializers.ValidationError(
                    f'Each section must be a dict (index {i}).'
                )
            missing = required_keys - set(section.keys())
            if missing:
                raise serializers.ValidationError(
                    f'Section at index {i} is missing keys: {missing}'
                )
        normalized_sections = []
        technical_content = None
        schema_errors = []
        for section in value:
            cloned = dict(section)
            content_json = cloned.get('content_json')
            cloned['content_json'] = content_json if isinstance(content_json, dict) else {}
            schema_errors.extend(
                validate_section_content(
                    cloned.get('section_type'), cloned['content_json'],
                )
            )
            if cloned.get('section_type') == ProposalSection.SectionType.FUNCTIONAL_REQUIREMENTS:
                cloned['content_json'] = ensure_functional_requirements_item_ids(cloned['content_json'])
            if cloned.get('section_type') == ProposalSection.SectionType.TECHNICAL_DOCUMENT:
                technical_content = cloned['content_json']
            normalized_sections.append(cloned)

        if schema_errors:
            raise serializers.ValidationError(schema_errors)

        if technical_content is not None:
            canonical_technical = normalize_technical_document_module_links(
                technical_content,
                normalized_sections,
            )
            normalized_sections = [
                {
                    **section,
                    'content_json': canonical_technical
                    if section.get('section_type') == ProposalSection.SectionType.TECHNICAL_DOCUMENT
                    else section['content_json'],
                }
                for section in normalized_sections
            ]
        return normalized_sections

    def validate_expiration_days(self, value):
        if value < 1 or value > 365:
            raise serializers.ValidationError(
                'expiration_days must be between 1 and 365.'
            )
        return value


class EmailTemplateConfigSerializer(EditorialModelSerializer):
    """
    Serializer for retrieving and updating email template configurations.
    """

    class Meta:
        model = EmailTemplateConfig
        fields = (
            'id', 'template_key', 'content_overrides', 'is_active',
            'created_at', 'updated_at',
        )
        read_only_fields = ('id', 'template_key', 'created_at', 'updated_at')

    def validate_content_overrides(self, value):
        if not isinstance(value, dict):
            raise serializers.ValidationError(
                'content_overrides must be a JSON object (dict).'
            )
        return value
