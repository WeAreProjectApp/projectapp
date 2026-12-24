"""Proposal MCP parity behavior over the public JSON-RPC endpoint."""
from datetime import timedelta
from types import SimpleNamespace

import pytest
from accounts.models import Deliverable, Project, ProjectPhase, UserProfile
from django.contrib.auth import get_user_model

from content.models import (
    BusinessProposal,
    DocumentState,
    EntityHistory,
    EntityRevision,
    McpConnector,
    McpActionIntent,
    ProposalDefaultConfig,
    ProposalSection,
    Document,
    DocumentType,
)
from content.services.project_state_service import initialize_project_state


def _rpc(name, arguments, message_id=1):
    return {
        'jsonrpc': '2.0', 'id': message_id, 'method': 'tools/call',
        'params': {'name': name, 'arguments': arguments},
    }


def _call(api_client, token, name, arguments):
    return api_client.post(
        f'/api/mcp/proposals/{token}/', _rpc(name, arguments), format='json',
    ).data['result']


def _list_tools(api_client, token):
    return api_client.post(
        f'/api/mcp/proposals/{token}/',
        {'jsonrpc': '2.0', 'id': 1, 'method': 'tools/list'}, format='json',
    ).data['result']['tools']


def _payload(result):
    return result['structuredContent']


def _reassignment_context():
    User = get_user_model()
    client_user = User.objects.create_user(username='mcp-reassignment-client', password='test')
    client = UserProfile.objects.create(user=client_user, role=UserProfile.ROLE_CLIENT)
    source = Project.objects.create(name='MCP source', client=client_user)
    target = Project.objects.create(name='MCP target', client=client_user)
    proposal = BusinessProposal.objects.create(
        title='MCP proposal correction', client=client, client_name='MCP client',
        client_email='mcp-client@example.test', total_investment=1,
        status=BusinessProposal.Status.ACCEPTED,
    )
    package = Deliverable.objects.create(project=source, title='MCP package', uploaded_by=client_user)
    proposal.deliverable = package
    proposal.save(update_fields=['deliverable'])
    phase = ProjectPhase.objects.create(project=source, business_proposal=proposal, order=1)
    return SimpleNamespace(client=client, client_user=client_user, source=source, target=target, proposal=proposal, phase=phase)


def _reassignment_arguments(ctx, impact_hash):
    return {
        'proposal_id': ctx.proposal.pk, 'target_project_id': ctx.target.pk,
        'reason': 'Correct MCP project association', 'expected_impact_hash': impact_hash,
        'request_id': 'mcp-reassignment-request',
    }


@pytest.fixture
def proposals_token(db):
    connector, _ = McpConnector.objects.get_or_create(
        slug='proposals', defaults={'name': 'Proposal MCP'},
    )
    connector.is_active = True
    connector.save(update_fields=['is_active'])
    return connector.generate_token()


@pytest.mark.django_db
class TestProposalMcpSettings:
    @pytest.mark.parametrize('target_status', [Project.STATUS_ACTIVE, Project.STATUS_SUSPENDED])
    def test_reassignment_requires_mcp_confirmation_before_moving_the_phase(
        self, api_client, proposals_token, target_status,
    ):
        """An eligible destination receives the phase only after MCP confirmation."""
        ctx = _reassignment_context()
        state = DocumentState.objects.get(catalog='projects', system_key=target_status)
        initialize_project_state(ctx.target, state)
        preview = _payload(_call(api_client, proposals_token, 'preview_proposal_project_reassignment', {
            'proposal_id': ctx.proposal.pk, 'target_project_id': ctx.target.pk,
        }))
        assert preview['blockers'] == []

        pending = _call(api_client, proposals_token, 'reassign_proposal_project',
                        _reassignment_arguments(ctx, preview['impact_hash']))
        ctx.phase.refresh_from_db()
        assert _payload(pending)['confirmation_required'] is True
        assert ctx.phase.project_id == ctx.source.pk
        confirmed = _call(api_client, proposals_token, 'confirm_action', {
            'confirmation_id': _payload(pending)['confirmation_id'],
        })

        assert confirmed['isError'] is False
        ctx.phase.refresh_from_db()
        ctx.target.refresh_from_db()
        assert ctx.phase.project_id == ctx.target.pk
        assert (ctx.target.current_state_id, ctx.target.status) == (state.pk, target_status)

    def test_reassignment_rejects_an_invalid_impact_hash_before_creating_an_intent(
        self, api_client, proposals_token,
    ):
        """Fails if MCP records a pending correction when the reassignment hash is malformed."""
        ctx = _reassignment_context()

        result = _call(
            api_client, proposals_token, 'reassign_proposal_project',
            _reassignment_arguments(ctx, 'a' * 63),
        )

        ctx.phase.refresh_from_db()
        assert result['isError'] is True
        assert _payload(result)['error']['code'] == 'VALIDATION_ERROR'
        assert ctx.phase.project_id == ctx.source.pk
        assert McpActionIntent.objects.filter(tool_name='reassign_proposal_project').count() == 0

    def test_reassignment_rejects_an_outdated_preview_before_creating_an_intent(
        self, api_client, proposals_token,
    ):
        """Fails if MCP creates a pending correction from an impact changed by a new proposal document."""
        ctx = _reassignment_context()
        preview = _payload(_call(api_client, proposals_token, 'preview_proposal_project_reassignment', {
            'proposal_id': ctx.proposal.pk, 'target_project_id': ctx.target.pk,
        }))
        Document.objects.create(
            title='Changed after preview', project=ctx.source, client_user=ctx.source.client,
            source_proposal=ctx.proposal,
        )

        result = _call(
            api_client, proposals_token, 'reassign_proposal_project',
            _reassignment_arguments(ctx, preview['impact_hash']),
        )

        ctx.phase.refresh_from_db()
        assert result['isError'] is True
        assert _payload(result)['error']['code'] == 'STALE_VERSION'
        assert ctx.phase.project_id == ctx.source.pk
        assert McpActionIntent.objects.filter(tool_name='reassign_proposal_project').count() == 0

    def test_reassignment_rejects_a_financial_document_before_creating_an_intent(
        self, api_client, proposals_token,
    ):
        """Fails if MCP records a pending reassignment despite a financial document blocker."""
        ctx = _reassignment_context()
        document_type, _ = DocumentType.objects.get_or_create(
            code='collection_account', defaults={'name': 'Cuenta de cobro'},
        )
        Document.objects.create(
            title='Collection account', project=ctx.source, client_user=ctx.source.client,
            source_proposal=ctx.proposal, document_type=document_type,
        )
        preview = _payload(_call(api_client, proposals_token, 'preview_proposal_project_reassignment', {
            'proposal_id': ctx.proposal.pk, 'target_project_id': ctx.target.pk,
        }))

        result = _call(
            api_client, proposals_token, 'reassign_proposal_project',
            _reassignment_arguments(ctx, preview['impact_hash']),
        )

        ctx.phase.refresh_from_db()
        assert result['isError'] is True
        assert _payload(result)['error']['code'] == 'CONFLICT'
        assert _payload(result)['error']['details']['blockers'][0]['code'] == 'financial_document'
        assert ctx.phase.project_id == ctx.source.pk
        assert McpActionIntent.objects.filter(tool_name='reassign_proposal_project').count() == 0

    def test_history_tool_redacts_private_file_paths_from_a_real_mcp_response(
        self, api_client, proposals_token, proposal,
    ):
        """Fails if MCP history reads reveal a stored file path in snapshots or change values."""
        history, _ = EntityHistory.objects.get_or_create(
            entity_type='proposal', object_id=proposal.pk,
            defaults={'object_label': proposal.title},
        )
        revision = EntityRevision.objects.create(
            history=history, number=999, action='updated',
            snapshot={'generated_file': 'private/proposals/contract.pdf', 'title': proposal.title},
            changes=[
                {'field': 'generated_file', 'old': 'private/proposals/old.pdf',
                 'new': 'private/proposals/contract.pdf', 'lines': ['private/proposals/contract.pdf']},
                {'field': 'title', 'old': 'Before', 'new': 'After'},
            ],
        )

        result = _call(api_client, proposals_token, 'get_proposal_history_version', {
            'object_id': proposal.pk, 'revision_id': revision.pk,
        })
        payload = _payload(result)

        assert result['isError'] is False
        assert payload['snapshot'] == {'title': proposal.title}
        assert payload['changes'] == [{'field': 'generated_file'}, {'field': 'title', 'old': 'Before', 'new': 'After'}]
        assert 'private/proposals' not in str(payload)

    def test_restricted_credential_does_not_gain_proposal_write_tools(self, api_client, proposals_token):
        """Fails if a restricted credential discovers proposal mutations outside its explicit allowlist."""
        connector = McpConnector.objects.get(slug='proposals')
        credential = connector.credential_for_token(proposals_token)
        credential.allowed_tools = ['get_proposal_defaults']
        credential.save(update_fields=['allowed_tools'])

        names = {tool['name'] for tool in _list_tools(api_client, proposals_token)}

        assert 'get_proposal_defaults' in names
        assert 'update_proposal_contract' not in names
        assert 'send_proposal_formalization' not in names

    def test_partial_settings_update_preserves_omitted_metadata(
        self, api_client, proposals_token, proposal,
    ):
        """Fails if a one-field MCP update erases proposal metadata not sent by the caller."""
        original_email = proposal.client_email

        result = _call(api_client, proposals_token, 'update_proposal_settings', {
            'proposal_id': proposal.pk, 'title': 'Scope revised by MCP',
        })

        proposal.refresh_from_db()
        assert result['isError'] is False
        assert proposal.title == 'Scope revised by MCP'
        assert proposal.client_email == original_email

    def test_settings_relink_without_email_uses_the_same_recipient_rules(
        self, api_client, proposals_token, proposal,
    ):
        from accounts.services import proposal_client_service

        replacement = proposal_client_service.get_or_create_client_for_proposal(
            name='Propuesta MCP sin correo',
        )
        result = _call(api_client, proposals_token, 'update_proposal_settings', {
            'proposal_id': proposal.pk, 'client_id': replacement.pk,
        })

        assert result['isError'] is False
        proposal.refresh_from_db()
        assert proposal.client_id == replacement.pk
        assert proposal.client_email == ''

    def test_settings_update_persists_service_approval_without_erasing_email(
        self, api_client, proposals_token, proposal,
    ):
        """Fails if the MCP service switch is dropped or clears metadata omitted from its update."""
        original_email = proposal.client_email

        result = _call(api_client, proposals_token, 'update_proposal_settings', {
            'proposal_id': proposal.pk, 'service_contract_approved': True,
        })

        proposal.refresh_from_db()
        assert result['isError'] is False
        assert proposal.service_contract_approved is True
        assert proposal.client_email == original_email

    def test_settings_update_saves_payment_edit_with_existing_if_match(
        self, api_client, proposals_token, proposal,
    ):
        section = ProposalSection.objects.create(
            proposal=proposal, section_type='investment', title='Inversión',
            content_json={
                'hostingPlan': {'hostingPercent': 80},
                'paymentOptions': [{'label': '40% al firmar', 'description': 'Pago inicial'}],
            },
        )

        source = _call(api_client, proposals_token, 'get_proposal', {'proposal_id': proposal.pk})
        pending = _call(api_client, proposals_token, 'update_proposal_settings', {
            'proposal_id': proposal.pk, 'if_match': _payload(source)['proposal_source_hash'],
            'hosting_percent': 70, 'investment_payment_percentages': [45.5],
        })
        result = _call(api_client, proposals_token, 'confirm_action', {
            'confirmation_id': _payload(pending)['confirmation_id'],
        })

        section.refresh_from_db()
        assert result['isError'] is False
        assert section.content_json['hostingPlan']['hostingPercent'] == 70
        assert section.content_json['paymentOptions'][0]['label'] == '45.5% al firmar'

    def test_settings_update_records_the_mcp_actor_in_entity_history(
        self, api_client, proposals_token, proposal,
    ):
        """Fails if ordinary MCP settings writes stop recording their technical actor in history."""
        result = _call(api_client, proposals_token, 'update_proposal_settings', {
            'proposal_id': proposal.pk, 'title': 'History audited by MCP',
        })

        revision = EntityHistory.objects.get(
            entity_type='proposal', object_id=proposal.pk,
        ).entries.get(action='updated')
        assert result['isError'] is False
        assert revision.source == 'mcp:proposals'
        credential = McpConnector.objects.get(slug='proposals').credential_for_token(proposals_token)
        assert revision.actor_id_snapshot == credential.actor.pk

    def test_unknown_settings_field_is_rejected_without_a_write(
        self, api_client, proposals_token, proposal,
    ):
        """Fails if a misspelled MCP setting is accepted as a silent successful no-op."""
        original_title = proposal.title

        result = _call(api_client, proposals_token, 'update_proposal_settings', {
            'proposal_id': proposal.pk, 'titlle': 'Typo must not persist',
        })

        proposal.refresh_from_db()
        assert result['isError'] is True
        # The incoming central validator classifies unknown root fields separately.
        assert _payload(result)['error']['code'] in {'VALIDATION_ERROR', 'unknown_field'}
        assert proposal.title == original_title

    def test_defaults_read_uses_the_requested_english_language(
        self, api_client, proposals_token,
    ):
        """Fails if the MCP defaults bridge drops the requested language selector."""
        result = _call(api_client, proposals_token, 'get_proposal_defaults', {'lang': 'en'})

        assert result['isError'] is False
        assert _payload(result)['language'] == 'en'

    def test_defaults_reject_a_stale_sections_replacement(
        self, api_client, proposals_token,
    ):
        """Fails if an MCP defaults write replaces sections loaded before another editor saved."""
        first_read = _call(api_client, proposals_token, 'get_proposal_defaults', {'lang': 'en'})
        current = _payload(first_read)
        config = ProposalDefaultConfig.objects.create(
            language='en', sections_json=current['sections_json'], expiration_days=21,
        )
        loaded = _payload(_call(api_client, proposals_token, 'get_proposal_defaults', {'lang': 'en'}))
        concurrent_sections = loaded['sections_json'][:-1]
        ProposalDefaultConfig.objects.filter(pk=config.pk).update(
            sections_json=concurrent_sections,
            updated_at=config.updated_at + timedelta(seconds=1),
        )

        result = _call(api_client, proposals_token, 'update_proposal_defaults', {
            'language': 'en', 'sections_json': loaded['sections_json'],
            'base_updated_at': loaded['updated_at'],
        })

        assert result['isError'] is True
        assert _payload(result)['error']['code'] == 'STALE_DEFAULTS'
        config.refresh_from_db()
        assert config.sections_json == concurrent_sections

    def test_defaults_update_keeps_the_requested_english_language(
        self, api_client, proposals_token,
    ):
        """Fails if an MCP defaults update stores English values under the Spanish configuration."""
        current = _payload(_call(api_client, proposals_token, 'get_proposal_defaults', {'lang': 'en'}))

        result = _call(api_client, proposals_token, 'update_proposal_defaults', {
            'language': 'en', 'expiration_days': 28,
        })

        assert result['isError'] is False
        assert _payload(result)['language'] == 'en'
        assert _payload(result)['expiration_days'] == 28
        assert ProposalDefaultConfig.objects.get(language='en').sections_json == current['sections_json']

    def test_service_settings_sorts_a_valid_catalog_before_persisting(
        self, api_client, proposals_token, company_settings,
    ):
        """Fails if valid service-term options are persisted in caller order instead of canonical order."""
        settings = {
            'duration_options': [12, 3, 6],
            'notice_options': [90, 30, 60],
            'default_duration': 6,
            'default_renewal_notice': 30,
            'default_termination_notice': 60,
        }

        result = _call(api_client, proposals_token, 'update_proposal_service_settings', {
            'service_contract_settings': settings,
        })

        company_settings.refresh_from_db()
        assert result['isError'] is False
        assert company_settings.service_contract_settings['duration_options'] == [3, 6, 12]
        assert company_settings.service_contract_settings['notice_options'] == [30, 60, 90]

    def test_service_settings_reject_an_unlisted_default_without_overwriting_catalog(
        self, api_client, proposals_token, company_settings,
    ):
        """Fails if the MCP accepts a service default that cannot be selected in its catalog."""
        before = company_settings.service_contract_settings
        invalid = {
            'duration_options': [3, 6],
            'notice_options': [30, 60],
            'default_duration': 12,
            'default_renewal_notice': 30,
            'default_termination_notice': 60,
        }

        result = _call(api_client, proposals_token, 'update_proposal_service_settings', {
            'service_contract_settings': invalid,
        })

        company_settings.refresh_from_db()
        assert result['isError'] is True
        assert _payload(result)['error']['code'] == 'VALIDATION_ERROR'
        assert company_settings.service_contract_settings == before


@pytest.mark.django_db
class TestProposalMcpContractMarkdown:
    @pytest.mark.parametrize(
        ('modality', 'variant', 'source_key', 'markdown_key', 'initial_params'),
        [
            ('single', 'combined', 'contract_source', 'custom_contract_markdown', {
                'client_cedula': '900123456',
            }),
            ('split', 'product', 'product_contract_source', 'product_custom_contract_markdown', {
                'client_cedula': '900123456',
                'service_contract_source': 'custom',
                'service_custom_contract_markdown': '# Existing service terms',
            }),
        ],
    )
    def test_custom_contract_markdown_round_trips_in_its_own_variant(
        self, api_client, proposals_token, proposal, modality, variant, source_key, markdown_key,
        initial_params,
    ):
        """Fails if custom contract text is written to or read from a different contract variant."""
        proposal.status = BusinessProposal.Status.NEGOTIATING
        proposal.contract_modality = modality
        proposal.contract_params = initial_params
        proposal.save(update_fields=['status', 'contract_modality', 'contract_params'])
        markdown = f'# {variant.title()} contractual scope'

        updated = _call(api_client, proposals_token, 'update_proposal_contract', {
            'proposal_id': proposal.pk,
            'variant': variant,
            'contract_params': {source_key: 'custom', markdown_key: markdown},
        })
        read = _call(api_client, proposals_token, 'read_proposal_contract_markdown', {
            'proposal_id': proposal.pk, 'variant': variant,
        })

        proposal.refresh_from_db()
        assert updated['isError'] is False
        assert proposal.contract_params[markdown_key] == markdown
        assert read['isError'] is False
        assert _payload(read)['markdown'].strip() == markdown

    def test_custom_service_contract_appends_generated_conditions_after_custom_prose(
        self, api_client, proposals_token, proposal,
    ):
        """Fails if the service read drops custom prose or its automatic economic conditions."""
        markdown = '# Service contractual scope'
        proposal.status = BusinessProposal.Status.NEGOTIATING
        proposal.contract_modality = 'split'
        proposal.contract_params = {
            'client_cedula': '900123456',
            'product_contract_source': 'custom',
            'product_custom_contract_markdown': '# Existing product terms',
        }
        proposal.save(update_fields=['status', 'contract_modality', 'contract_params'])

        updated = _call(api_client, proposals_token, 'update_proposal_contract', {
            'proposal_id': proposal.pk,
            'variant': 'service',
            'contract_params': {
                'service_contract_source': 'custom',
                'service_custom_contract_markdown': markdown,
            },
        })
        read = _call(api_client, proposals_token, 'read_proposal_contract_markdown', {
            'proposal_id': proposal.pk, 'variant': 'service',
        })

        proposal.refresh_from_db()
        rendered = _payload(read)['markdown'].strip()
        assert updated['isError'] is False
        assert proposal.contract_params['service_custom_contract_markdown'] == markdown
        assert read['isError'] is False
        assert rendered.startswith(f'{markdown}\n\n### Condiciones particulares del servicio')
        assert '**Condiciones de renovación**' in rendered

    def test_service_edit_preserves_product_custom_markdown(
        self, api_client, proposals_token, proposal,
    ):
        """Fails if a service contract update overwrites the product contract custom Markdown."""
        product_markdown = '# Product terms stay intact'
        proposal.status = BusinessProposal.Status.NEGOTIATING
        proposal.contract_modality = 'split'
        proposal.contract_params = {
            'client_cedula': '900123456',
            'product_contract_source': 'custom',
            'product_custom_contract_markdown': product_markdown,
        }
        proposal.save(update_fields=['status', 'contract_modality', 'contract_params'])

        result = _call(api_client, proposals_token, 'update_proposal_contract', {
            'proposal_id': proposal.pk,
            'variant': 'service',
            'contract_params': {
                'service_contract_source': 'custom',
                'service_custom_contract_markdown': '# Service terms',
            },
        })

        proposal.refresh_from_db()
        assert result['isError'] is False
        assert proposal.contract_params['product_custom_contract_markdown'] == product_markdown
        assert proposal.contract_params['service_custom_contract_markdown'] == '# Service terms'

    def test_resetting_one_split_contract_to_default_preserves_the_other_markdown(
        self, api_client, proposals_token, proposal,
    ):
        """Fails if restoring a product template deletes the independent service custom text."""
        service_markdown = '# Service terms remain private'
        proposal.status = BusinessProposal.Status.NEGOTIATING
        proposal.contract_modality = 'split'
        proposal.contract_params = {
            'client_cedula': '900123456', 'contractor_nit': '900123456-7',
            'product_contract_source': 'custom',
            'product_custom_contract_markdown': '# Product terms',
            'service_contract_source': 'custom',
            'service_custom_contract_markdown': service_markdown,
        }
        proposal.save(update_fields=['status', 'contract_modality', 'contract_params'])

        result = _call(api_client, proposals_token, 'update_proposal_contract', {
            'proposal_id': proposal.pk, 'variant': 'product',
            'contract_params': {'product_contract_source': 'default'},
        })

        proposal.refresh_from_db()
        assert result['isError'] is False
        assert proposal.contract_params['product_contract_source'] == 'default'
        assert proposal.contract_params['service_custom_contract_markdown'] == service_markdown

    def test_single_contract_rejects_the_service_variant(
        self, api_client, proposals_token, proposal,
    ):
        """Fails if the MCP edits a service document that does not exist in a single closing."""
        proposal.status = BusinessProposal.Status.NEGOTIATING
        proposal.contract_modality = 'single'
        proposal.contract_params = {'client_cedula': '900123456'}
        proposal.save(update_fields=['status', 'contract_modality', 'contract_params'])

        result = _call(api_client, proposals_token, 'update_proposal_contract', {
            'proposal_id': proposal.pk,
            'variant': 'service',
            'contract_params': {
                'service_contract_source': 'custom',
                'service_custom_contract_markdown': '# Inactive contract',
            },
        })

        assert result['isError'] is True
        assert _payload(result)['error']['code'] == 'INACTIVE_VARIANT'
