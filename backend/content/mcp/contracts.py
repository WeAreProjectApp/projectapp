"""Explicit model-field review contract for every MCP connector.

``read_write`` means the connector can both return and mutate the field (often
through a service-driven action). ``read_only`` means callers can observe it
but the server owns changes. Every omitted field must sit in ``excluded`` with
an explanation; the contract test therefore turns a new model field into a
required MCP review instead of silent drift.
"""
from dataclasses import dataclass


def _names(value):
    return frozenset(value.split())


def _excluded(reason, value):
    return {field: reason for field in value.split()}


@dataclass(frozen=True)
class McpModelContract:
    model_label: str
    read_only: frozenset
    read_write: frozenset
    excluded: dict

    @property
    def classified_fields(self):
        return self.read_only | self.read_write | frozenset(self.excluded)


_RETENTION_MODELS = frozenset({
    'accounts.bugreport',
    'accounts.changerequest',
    'accounts.deliverable',
    'accounts.deliverydocumentlink',
    'accounts.deliverymessage',
    'accounts.deliveryoperation',
    'accounts.deliveryworkspace',
    'accounts.hostingsubscription',
    'accounts.issuecontext',
    'accounts.issueevent',
    'accounts.notification',
    'accounts.projectaccessnote',
    'accounts.projectadminaccess',
    'accounts.projectclientaccessevent',
    'accounts.projectclientaccesspolicy',
    'accounts.projectcontract',
    'accounts.projectdatamodelentity',
    'accounts.projecthosting',
    'accounts.projectidea',
    'accounts.projectideacollection',
    'accounts.projectphase',
    'accounts.requirementcatalog',
    'content.communicationfolder',
    'content.communicationthread',
    'content.document',
    'content.documentfolder',
    'content.documentstateepisode',
    'content.financingagreement',
    'content.hostingrecord',
    'content.incomerecord',
    'content.linktree',
    'content.projectbrandasset',
    'monitoring.resource',
    'secure_links.securelink',
    'secure_links.securelinkfolder',
})


def _contract(model_label, *, read_only='', read_write='', excluded=None):
    if model_label.lower() in _RETENTION_MODELS:
        excluded = {**(excluded or {}), 'retention_context': 'Propiedad histórica de datos sin proyecto: la fija la eliminación forzada del panel y sólo la libera el traslado auditado; nunca se edita directamente por MCP.'}

    from content.services.editorial_format import EDITORIAL_ROOTS
    roots = set(EDITORIAL_ROOTS.get(model_label.split('.')[-1].lower(), ()))
    if roots:
        if model_label.split('.')[-1].lower() in ('contracttemplate', 'confidentialitytemplate'):
            excluded = {**(excluded or {}), 'text_formats': 'Los campos content_markdown son fuente markdown_html_v1 nativa; formato y contenido se editan juntos mediante el servicio versionado.'}
        elif roots & set(read_write.split()):
            read_write += ' text_formats'
        elif roots & set(read_only.split()):
            read_only += ' text_formats'
        else:
            excluded = {**(excluded or {}), 'text_formats': 'Formato de contenido editorial que no pertenece a este flujo.'}

    return McpModelContract(
        model_label=model_label,
        read_only=_names(read_only),
        read_write=_names(read_write),
        excluded=excluded or {},
    )


_AUDIT_INTERNAL = 'Identificador de auditoría o integración administrado por el servidor.'
_PANEL_ONLY = 'Configuración avanzada reservada al panel; no forma parte del contrato MCP.'
# Forced project deletion is a panel-only command, not a writable Project
# model field. Existing MCP delete_project retains its empty-project boundary.
_COMMERCIAL_DOCUMENT = 'Campo exclusivo de cuentas de cobro; el MCP opera documentos Markdown y PDF subidos.'
_PLATFORM_PROFILE = 'Dato del perfil de plataforma fuera del alcance del gestor comercial de clientes.'
_AUTOMATION_STATE = 'Estado interno de automatización; se observa por resultados, no se manipula por MCP.'
_DOCUMENT_THREAD_DERIVED_POSITION = (
    'La posición se deriva de la cronología del hilo; el conector envía fechas, '
    'nunca posiciones.'
)
_CONTRACT_MIRROR_MODEL = _contract(
    'content.ContractTemplateMirror',
    read_only='id variant document revision synced_at',
    excluded=_excluded(
        'Estado transaccional interno: PDF vigente y respaldo de la copia importada; no son campos editables por MCP.',
        'template pdf_content imported_markdown',
    ),
)


MCP_MODEL_CONTRACTS = {
    'blog': (
        _contract(
            'content.BlogPost',
            read_only='id linkedin_post_id linkedin_published_at created_at updated_at',
            read_write=(
                'title_es title_en slug cover_image cover_image_url '
                'cover_image_credit cover_image_credit_url excerpt_es excerpt_en '
                'content_es content_en content_json_es content_json_en sources '
                'category read_time_minutes is_featured author meta_title_es '
                'meta_title_en meta_description_es meta_description_en '
                'meta_keywords_es meta_keywords_en linkedin_summary_es '
                'linkedin_summary_en is_published published_at'
            ),
        ),
    ),
    'documents': (
        _CONTRACT_MIRROR_MODEL,
        _contract(
            'content.BuildingOnDemandContractMirror',
            read_only='id document revision synced_at',
            excluded=_excluded(
                'Estado transaccional interno del contrato de célula y su PDF; el Gestor y los MCP delegan en el escritor contractual.',
                'contract pdf_content',
            ),
        ),
        _contract(
            'content.BuildingWithUsContractMirror',
            read_only='id document revision synced_at',
            excluded=_excluded(
                'Estado transaccional interno del contrato de alianza y su PDF; el Gestor y los MCP delegan en el escritor contractual.',
                'contract pdf_content',
            ),
        ),
        _contract(
            'accounts.Project',
            read_only='id name client current_state',
            excluded=(
                _excluded(
                    'Configuración operativa del proyecto reservada al panel; '
                    'el MCP de Documentos sólo referencia proyectos existentes.',
                    'description status state_review_required progress start_date '
                    'estimated_end_date payment_milestones hosting_tiers '
                    'hosting_start_date production_url staging_url admin_url '
                    'repository_url admin_username calculator_document',
                )
                | _excluded(
                    'Credencial cifrada del sitio del proyecto: nunca debe salir por MCP.',
                    'admin_password_encrypted',
                )
                | _excluded(_AUDIT_INTERNAL, 'created_at updated_at')
            ),
        ),
        _contract(
            'content.Document',
            read_only='id slug created_at updated_at is_archived content_format pdf_filename pdf_size pdf_sha256 pdf_version pdf_text_status',
            read_write=(
                'folder project client_user title is_client_visible status tags uploaded_pdf '
                'content_markdown client_name client_email_subject '
                'client_email_body client_whatsapp_message client_custom_notes '
                'language include_portada include_subportada include_contraportada'
            ),
            excluded=(
                _excluded(_AUDIT_INTERNAL, 'uuid created_by updated_by content_json')
                | _excluded('Texto derivado del PDF para búsqueda; no es contenido editable ni se expone íntegro.', 'pdf_search_text')
                | _excluded(
                    _COMMERCIAL_DOCUMENT,
                    'document_type deliverable issuer hosting_record income_record '
                    'source_proposal source_version generated_file '
                    'public_number issue_date due_date city currency subtotal '
                    'discount_total tax_total total notes terms_and_conditions '
                    'template_version metadata commercial_status requires_signature '
                    'signed_at signed_by signature_name signature_ip signature_user_agent',
                )
                | _excluded(_PANEL_ONLY, 'cover_type template_style')
                | _excluded(
                    'Los documentos archivados quedan fuera de circulación para el MCP.',
                    'archived_at archived_via_folder',
                )
            ),
        ),
        _contract(
            'content.DocumentState',
            read_only=(
                'id name description color group system_key catalog '
                'operational_effect'
            ),
            excluded=_excluded(
                'El catálogo de estados se administra en el panel; MCP aplica estados activos.',
                'normalized_name slug order is_active merged_into created_by '
                'updated_by created_at updated_at incompatibilities '
                'show_in_document_manager',
            ),
        ),
        _contract(
            'content.DocumentFolder',
            read_only='id slug managed_project managed_client created_at updated_at created_by creation_source creation_operation is_archived',
            read_write='name parent project client_user order',
            excluded=(
                _excluded(_AUTOMATION_STATE, 'system_key')
                | _excluded(
                    'El archivado de carpetas es una cascada reservada al panel.',
                    'archived_at archived_via_folder',
                )
            ),
        ),
        _contract(
            'content.DocumentOwnershipOperation',
            read_only=(
                'id plan_hash items created_folder_ids deleted_folder_snapshots '
                'created_project_id report reverts'
            ),
            excluded=(
                _excluded(
                    'Metadatos de auditoría administrados por el servidor; '
                    'no se incluyen en los reportes MCP de migración.',
                    'kind origin reason actor credential created_at',
                )
                | _excluded(
                    'Solicitud normalizada e idempotencia internas; el MCP '
                    'devuelve el plan y el recibo, no la entrada persistida.',
                    'request_id input',
                )
            ),
        ),
        _contract(
            'content.DocumentStateEpisode',
            read_only='id opened_by closed_by created_at updated_at',
            read_write='document state opened_at closed_at outcome close_note origin',
            excluded=_excluded(
                'El ciclo de proyectos se administra en el panel; el conector '
                'de documentos sólo opera episodios vinculados a documentos.',
                'project',
            ),
        ),
        _contract(
            'content.DocumentNote',
            read_only='id order created_at updated_at',
            read_write=(
                'document episode title content status resolution_note resolved_at '
                'deleted_at'
            ),
            excluded=_excluded(
                _AUDIT_INTERNAL,
                'created_by resolved_by deleted_by created_at_known',
            ),
        ),
        _contract(
            'content.DocumentNoteEvent',
            excluded=_excluded(
                'Bitácora append-only administrada por el servidor; el MCP '
                'observa el resultado de cada acción, no edita eventos.',
                'id document note event_type actor recorded_at details',
            ),
        ),
        _contract(
            'content.DocumentThread',
            read_only='id created_by updated_by created_at updated_at',
            read_write='title',
        ),
        _contract(
            'content.DocumentThreadItem',
            read_only='id linked_by updated_by linked_at updated_at',
            read_write='thread document occurred_on',
            excluded=_excluded(_DOCUMENT_THREAD_DERIVED_POSITION, 'position'),
        ),
    ),
    'clients': (
        _contract(
            'accounts.UserProfile',
            read_only=(
                'id user is_onboarded cedula nit address billing_code archived_at '
                'created_at updated_at'
            ),
            read_write='company_name phone',
            excluded=(
                _excluded('El conector siempre opera perfiles con rol cliente.', 'role')
                | _excluded(
                    _PLATFORM_PROFILE,
                    'email_verified email_verified_at date_of_birth gender '
                    'education_level avatar avatar_url theme_color cover_image '
                    'custom_cover_image profile_completed document_navigation_mode',
                )
                | _excluded('Controles IA administrados mediante el conector projects y sus servicios.', 'chatbot_enabled voice_reporting_enabled ai_request_limit ai_window_minutes')
                | _excluded(_AUDIT_INTERNAL, 'created_by archived_by access_version')
            ),
        ),
    ),
    'tasks': (
        _contract(
            'content.Task',
            read_only='id created_at updated_at',
            read_write=(
                'title description status priority board_type assignee due_date '
                'position is_archived archive_reason'
            ),
            excluded=_excluded(
                _AUTOMATION_STATE,
                'notified_40 notified_70 notified_100 last_overdue_notified_at',
            ),
        ),
        _contract(
            'content.TaskComment',
            read_only='id author created_at',
            read_write='task text',
        ),
        _contract(
            'content.TaskAlert',
            read_only='id sent created_at',
            read_write='task notify_at note',
        ),
    ),
    'accounting': (
        _contract(
            'content.IncomeSettlement',
            read_only='id status revision pocket_movement parents input_snapshot effects created_at updated_at',
            excluded=_excluded(_AUDIT_INTERNAL, 'created_by revisions'),
        ),
        _contract(
            'content.IncomeRecord',
            read_only=(
                'id created_at updated_at pocket_movement reminder_target_date '
                'reminder_last_sent_at reminder_count settlement'
            ),
            read_write=(
                'vat_rate '
                'notes ledger total_amount gustavo_amount carlos_amount concept '
                'kind client project origin period_date period_start period_end '
                'period_cadence destination expected_income reminders_muted '
                'reminders_muted_until is_receivable_candidate '
                'collection_confidence'
            ),
            excluded=_excluded(_AUDIT_INTERNAL, 'source_ref created_by'),
        ),
        _contract(
            'content.ExpenseRecord',
            read_only=(
                'id created_at updated_at deduction_type source_income pocket_movement settlement'
            ),
            read_write=(
                'vat_rate '
                'notes ledger total_amount gustavo_amount carlos_amount concept '
                'period_date category'
            ),
            excluded=_excluded(_AUDIT_INTERNAL, 'source_ref created_by'),
        ),
        _contract(
            'content.HostingRecord',
            read_only=(
                'id created_at updated_at expiry_notice_target '
                'expiry_notice_last_sent_at expiry_notice_count billing_requested_at'
            ),
            read_write=(
                'vat_rate '
                'notes client project client_name client_email client_contact_name '
                'client_identification domain_url monthly_value payment_modality '
                'benefit valid_from valid_to cycles_count payment_per_cycle '
                'total_paid is_active'
            ),
            excluded=_excluded(_AUDIT_INTERNAL, 'source_ref created_by'),
        ),
        _contract(
            'content.PocketMovement',
            read_only='id created_at updated_at',
            read_write='notes concept movement_date direction amount income_attribution',
            excluded=_excluded(_AUDIT_INTERNAL, 'source_ref created_by'),
        ),
        _contract(
            'content.RecurringPayment',
            read_only=(
                'id created_at updated_at cop_equivalent reminder_target_date '
                'reminder_last_sent_at reminders_muted reminders_muted_until '
                'is_archived archived_at'
            ),
            read_write=(
                'notes name price currency payment_method frequency custom_months '
                'billing_day cycle_anchor_date cost_type is_active category order'
            ),
            excluded=_excluded(_AUDIT_INTERNAL, 'source_ref created_by'),
        ),
        _contract(
            'content.AdsSpendRecord',
            read_only='id created_at updated_at',
            read_write='notes spend_date platform origin_card amount',
            excluded=_excluded(_AUDIT_INTERNAL, 'source_ref created_by'),
        ),
        _contract(
            'content.CardBalanceSnapshot',
            read_only='id created_at updated_at',
            read_write='notes snapshot_date card_name available_amount debt_amount',
            excluded=_excluded(_AUDIT_INTERNAL, 'source_ref created_by'),
        ),
        _contract(
            'content.NotificationRecipient',
            read_only='id created_at updated_at',
            read_write='notes email is_active',
            excluded=_excluded(_AUDIT_INTERNAL, 'source_ref created_by'),
        ),
        _contract(
            'content.AccountingSettings',
            read_only=(
                'id card_reminder_cycle_start card_reminder_last_sent_at '
                'statement_reminder_last_sent_at created_at updated_at'
            ),
            read_write=(
                'notifications_enabled card_reminder_enabled '
                'statement_reminder_enabled hosting_expiry_reminder_enabled '
                'payment_calendar_enabled overdue_reminder_frequency '
                'usd_exchange_rate income_default_view_mode '
                'collection_accounts_view_mode collection_accounts_group_by'
            ),
        ),
        _contract(
            'content.CreditCard',
            read_only='id created_at updated_at',
            read_write='notes name credit_limit is_active statements_since',
            excluded=_excluded(_AUDIT_INTERNAL, 'source_ref created_by'),
        ),
        _contract(
            'content.CreditCardStatement',
            read_only='id created_at updated_at',
            read_write=(
                'notes card_name period_date status purchases_total previous_balance '
                'payments_total interest_and_fees closing_balance minimum_payment '
                'due_date pdf_file'
            ),
            excluded=_excluded(_AUDIT_INTERNAL, 'source_ref created_by'),
        ),
        _contract(
            'content.CreditCardTransaction',
            read_only=(
                'id statement transaction_date raw_description original_amount '
                'original_currency installment_number installments_total created_at '
                'updated_at'
            ),
            read_write=(
                'notes merchant_name category amount is_identified is_reversal'
            ),
            excluded=_excluded(_AUDIT_INTERNAL, 'source_ref created_by'),
        ),
        _contract(
            'content.MerchantAlias',
            read_only='id created_at updated_at',
            read_write='notes match_text merchant_name default_category is_gateway',
            excluded=_excluded(_AUDIT_INTERNAL, 'source_ref created_by'),
        ),
    ),
    'diagnostics': (
        _contract(
            'content.WebAppDiagnostic',
            read_only=(
                'id uuid view_count last_viewed_at initial_sent_at final_sent_at '
                'responded_at created_at updated_at confidentiality_params'
            ),
            read_write=(
                'slug title client client_name client_email client_phone '
                'client_company language status investment_amount currency '
                'payment_terms duration_label size_category radiography expires_at'
            ),
            excluded=_excluded(_AUDIT_INTERNAL, 'created_by'),
        ),
        _contract(
            'content.DiagnosticSection',
            read_only='id diagnostic section_type',
            read_write='title order is_enabled content_json visibility',
        ),
    ),
    'proposals': (
        _contract(
            'content.ProposalDefaultConfig',
            read_only='id created_at updated_at',
            read_write=(
                'language sections_json default_currency default_total_investment '
                'hosting_percent hosting_discount_nine_month hosting_discount_semiannual '
                'hosting_discount_quarterly expiration_days reminder_days '
                'urgency_reminder_days default_discount_percent default_slug_pattern'
            ),
        ),
        _contract(
            'content.CompanySettings',
            read_only=(
                'contractor_full_name contractor_nit contractor_cedula contractor_email '
                'bank_name bank_account_type bank_account_number contract_city'
            ),
            read_write='service_contract_settings',
            excluded=_excluded(_PANEL_ONLY, 'id contractor_signature created_at updated_at'),
        ),
        _contract(
            'content.ContractTemplate',
            read_only='id name created_at updated_at',
            read_write='content_markdown product_content_markdown service_content_markdown',
            excluded=(
                _excluded(
                    'Selección y vínculo legado administrados por el servidor; las ediciones MCP son versionadas y confirmadas.',
                    'is_default mirror_document',
                )
                | _excluded(
                    'Configuración fijada por el inicializador; observable mediante list_contract_mirrors en documents y nunca editable por MCP.',
                    'mirror_folder',
                )
            ),
        ),
        _contract(
            'content.ContractTemplateVersion',
            read_only='id variant version markdown author_label change_note restored_from created_at',
            excluded=_excluded(
                'Relaciones de auditoría internas; el historial expone la etiqueta del autor y nunca la credencial.',
                'template author credential',
            ),
        ),
        _CONTRACT_MIRROR_MODEL,
        _contract(
            'content.EmailTemplateConfig',
            read_only='id template_key created_at updated_at',
            read_write='content_overrides is_active',
        ),
        _contract(
            'content.BusinessProposal',
            read_only=(
                'id uuid reminder_sent_at urgency_email_sent_at '
                'last_activity_at view_count first_viewed_at sent_at responded_at '
                'engagement_declining cached_heat_score deliverable '
                'platform_onboarding_completed_at platform_onboarding_status '
                'module_interests module_interests_updated_at '
                'created_at updated_at'
            ),
            read_write=(
                'title slug client client_name client_email language total_investment currency '
                'nationality hosting_percent hosting_discount_nine_month '
                'hosting_discount_semiannual hosting_discount_quarterly status '
                'expires_at reminder_days urgency_reminder_days discount_percent '
                'is_active automations_paused show_contract_terms show_explainer_video project_type market_type '
                'project_type_custom market_type_custom client_phone email_intro '
                'email_features email_method_phases email_signed_by selected_modules '
                'contract_params contract_modality service_contract_approved'
            ),
            excluded=(
                _excluded(
                    'Forma anterior del levantamiento. Nadie la lee: los casos tienen sus herramientas y esto sólo '
                    'sirve para volver a la versión anterior.',
                    'requirements_discovery',
                )
                | _excluded(
                    _AUTOMATION_STATE,
                    'revisit_alert_sent_at '
                    'abandonment_email_sent_at investment_interest_email_sent_at '
                    'followup_scheduled_at stakeholder_alert_sent_at '
                    'post_expiration_alert_sent_at calculator_followup_sent_at '
                    'last_automated_email_at first_view_notification_status '
                    'first_view_notification_attempts '
                    'first_view_notification_attempted_at '
                    'first_view_notification_sent_at '
                    'first_view_notification_last_error',
                )
                | _excluded(
                    'Respuesta privada del cliente; se gestiona en el flujo público.',
                    'rejection_reason rejection_comment',
                )
                | _excluded(
                    'Instantánea interna de precios históricos; sólo la migración y la edición financiera la gestionan.',
                    'legacy_pricing_snapshot package_pricing_context',
                )
                | _excluded(
                    'Manifiesto privado e inmutable del cierre; MCP usa la revisión autorizada y no escribe su JSON interno.',
                    'platform_approval_manifest',
                )
            ),
        ),
        _contract(
            'content.ProposalSection',
            read_only='id proposal section_type',
            read_write='title order is_enabled content_json is_wide_panel',
        ),
        _contract(
            'content.ProposalApprovalFile',
            read_only=(
                'id package binding proposal project title document_type filename sha256 size'
            ),
            excluded=(
                _excluded(_AUDIT_INTERNAL, 'deliverable source_key created_by created_at')
                | _excluded(
                    'Copia privada duradera: sólo se descarga por la herramienta autorizada, nunca por una ruta de almacenamiento.',
                    'file',
                )
            ),
        ),
        _contract(
            'content.ProposalShareLink',
            read_only=(
                'id proposal uuid recipient_name recipient_email view_count '
                'first_viewed_at created_at'
            ),
            read_write='shared_by_name shared_by_email',
        ),
        _contract(
            'content.ProposalDocument',
            read_only='id proposal is_generated is_archived content_markdown created_at updated_at',
            read_write='document_type title file custom_type_label',
        ),
        _contract(
            'content.ProposalContractSnapshot',
            read_only='id proposal payload actor_label source change_note from_modality to_modality restored_from_id created_at',
            excluded=_excluded(_AUDIT_INTERNAL, 'actor_id_snapshot'),
        ),
        _contract(
            'content.ProposalContractSnapshotFile',
            read_only='id snapshot source_document_id sha256',
            excluded=_excluded('Copia PDF inmutable descargable sólo desde el historial administrativo.', 'pdf_content'),
        ),
        _contract(
            'content.ProposalContractChangeIntent',
            excluded=_excluded(_AUDIT_INTERNAL, 'id proposal owner arguments source_hash status expires_at result'),
        ),
        _contract(
            'content.ProposalFormalization',
            read_only='id proposal html_body text_body status expires_at sent_at error',
            read_write='payload',
            excluded=_excluded(_AUDIT_INTERNAL, 'created_by mcp_credential source_hash created_at'),
        ),
        _contract(
            'content.ProposalFormalizationFile',
            read_only='id key filename description mime_type sha256 size',
            excluded=_excluded(
                'Archivo privado descargable sólo mediante artefacto temporal de la credencial propietaria.',
                'preparation file',
            ),
        ),
    ),
    'linkedin-personal': (
        _contract(
            'content.LinkedInPost',
            read_only=(
                'id status published_at linkedin_post_id error_message created_at updated_at'
            ),
            read_write='commentary scheduled_at',
            excluded=_excluded(
                'El conector personal v1 publica sólo texto; las imágenes quedan en el panel.',
                'image',
            ),
        ),
        _contract(
            'content.LinkedInToken',
            read_only=(
                'id expires_at refresh_token_expires_at member_sub profile_name '
                'profile_picture profile_email obtained_at updated_at'
            ),
            excluded=_excluded(
                'Credencial cifrada: nunca debe salir por MCP.',
                'access_token_encrypted refresh_token_encrypted',
            ),
        ),
    ),
    'communications': (
        _contract(
            'content.CommunicationFolder',
            read_only='id created_at updated_at',
            read_write='name parent client project',
        ),
        _contract(
            'accounts.CommunicationPanelPreference',
            excluded=_excluded(
                'Preferencia personal de interfaz; el MCP opera el registro '
                'conversacional y no la configuración visual de cada cuenta.',
                'id user navigation_mode thread_order page_size default_channel '
                'show_manual_help navigation_width updated_at',
            ),
        ),
        _contract(
            'content.CommunicationThread',
            read_only=(
                'id status last_activity_at closed_at created_at updated_at '
                'managed_project managed_client is_archived archived_at'
            ),
            read_write='client project title folder',
            excluded=_excluded(_AUDIT_INTERNAL, 'created_by updated_by'),
        ),
        _contract(
            'content.CommunicationMessage',
            read_only='id status recorded_at updated_at source voided_at void_reason',
            read_write=(
                'thread channel direction subject content occurred_at reply_to documents'
            ),
            excluded=(
                _excluded(_AUDIT_INTERNAL, 'created_by updated_by voided_by')
                | _excluded(
                    'Enlace interno al log de correo; la herramienta registra hechos manuales.',
                    'email_log',
                )
            ),
        ),
        _contract(
            'content.CommunicationAttachment',
            read_only='id created_at',
            read_write='message document',
        ),
        _contract(
            'content.CommunicationMessageRevision',
            read_only='id message changes edited_by edited_at',
        ),
        _contract(
            'content.CommunicationMessageDateCorrection',
            read_only=(
                'id message previous_occurred_at corrected_occurred_at reason '
                'corrected_by corrected_at'
            ),
        ),
        _contract(
            'secure_links.SecureLinkFolder',
            read_only='id managed_project is_archived archived_at archived_via_folder created_at updated_at',
            read_write='name parent order client project',
            excluded=_excluded(_AUDIT_INTERNAL, 'created_by'),
        ),
        _contract(
            'secure_links.SecureLink',
            read_only='id origin audience owner replaces expires_at consumed_at revoked_at sent_at sent_by activation_count created_at updated_at is_archived archived_at archived_via_folder',
            read_write='secret_type title language client project validity_days folder',
            excluded=(
                _excluded(
                    'Cifrado interno; crear/actualizar reciben fields y la lectura explícita confirmada devuelve contenido, nunca ciphertext.',
                    'payload_encrypted',
                )
                | _excluded(
                    'Capacidad del enlace: la URL sólo se entrega una vez al crear.',
                    'token_hash token_encrypted',
                )
                | _excluded(
                    'Datos de red y de contacto del creador o destinatario; sólo en el panel.',
                    'creator_name creator_email creator_ip consumed_ip consumed_user_agent',
                )
                | _excluded(_AUDIT_INTERNAL, 'created_by creation_request_id creation_request_fingerprint')
            ),
        ),
        _contract(
            'secure_links.SecureLinkEvent',
            read_only='id kind created_at',
            excluded=(
                _excluded(
                    'Auditoría del panel: IP, navegador y actor se revisan sólo allí.',
                    'actor ip_address user_agent details',
                )
                | _excluded('Relación implícita en get_secure_link.', 'link')
            ),
        ),
    ),
}


def _contracts_from(profile, *model_labels):
    """Reuse a reviewed legacy contract in a canonical area connector."""
    by_label = {
        contract.model_label: contract
        for contract in MCP_MODEL_CONTRACTS[profile]
    }
    return tuple(by_label[label] for label in model_labels)


MCP_MODEL_CONTRACTS['proposals'] += (
    _contract(
        'content.ProposalProjectReassignment',
        read_only='id proposal source_project_id target_project_id reason impact result created_at',
        excluded=_excluded('Registro inmutable de correcciones; el actor, la idempotencia y la huella se escriben sólo por el servicio autorizado.', 'request_id payload_hash actor'),
    ),
)


PROJECT_CONTRACTS = (
    _contract(
        'accounts.ProjectPhase',
        read_only='id project business_proposal hosting_activated_at created_at',
        read_write='order hosting_start_date',
        excluded=(
            _excluded('Contexto interno de datos conservados; no editable por MCP.', 'retention_context')
            | _excluded('Permiso anterior de lectura del levantamiento. Nadie lo lee ni lo escribe: el cliente ve lo que se publica.',
                        'discovery_share')
        ),
    ),
    _contract(
        'accounts.Deliverable',
        read_only='id project source_proposal source_epic_key source_epic_title current_version archived_at created_at updated_at',
        read_write='category title description is_archived',
        excluded=(
            _excluded('Archivo privado: sólo se opera mediante recursos y descargas autorizadas.', 'file')
            | _excluded(_AUDIT_INTERNAL, 'uploaded_by retention_context')
        ),
    ),
    _contract('accounts.DeliverableVersion',
        read_only='id deliverable version_number created_at',
        excluded=(_excluded('Archivo privado operado mediante assets y descarga autorizada.', 'file')
                  | _excluded(_AUDIT_INTERNAL, 'uploaded_by'))),
    _contract('accounts.DeliverableFile', read_only='id deliverable created_at',
        read_write='title category',
        excluded=(_excluded('Archivo privado operado mediante assets y descarga autorizada.', 'file')
                  | _excluded(_AUDIT_INTERNAL, 'uploaded_by'))),
    _contract('accounts.DeliverableClientFolder', read_only='id deliverable created_at',
        read_write='name order', excluded=_excluded(_AUDIT_INTERNAL, 'created_by')),
    _contract('accounts.DeliverableClientUpload', read_only='id deliverable created_at',
        read_write='title folder',
        excluded=(_excluded('Archivo privado operado mediante assets y descarga autorizada.', 'file')
                  | _excluded(_AUDIT_INTERNAL, 'uploaded_by'))),
    _contract('accounts.ProjectDataModelEntity', read_only='id project created_at updated_at',
        read_write='name description key_fields relationship',
        excluded=_excluded('Contexto interno conservado; no editable por MCP.', 'retention_context')),
    _contract('content.ProposalApprovalFile',
        read_only='id package binding proposal project deliverable title document_type filename size sha256 created_at',
        excluded=(_excluded('Fuente inmutable privada; la herramienta descarga un artefacto autorizado.', 'file')
                  | _excluded('Identidad interna y autor del paquete; no admite escritura por MCP.', 'source_key created_by'))),
    _contract(
        'content.ProjectBrandAsset',
        read_only='id project filename size created_at',
        read_write='title category file',
    ),
    _contract(
        'accounts.Project',
        read_only='id created_at updated_at calculator_document',
        read_write=(
            'name description client status current_state state_review_required '
            'progress start_date estimated_end_date payment_milestones hosting_tiers '
            'hosting_start_date'
        ),
        excluded=(
            _excluded(
                'URLs y accesos operativos; sólo se administran desde el detalle '
                'seguro del proyecto.',
                'production_url staging_url repository_url admin_url admin_username',
            )
            | _excluded(
                'Credencial cifrada del sitio: nunca se expone ni se modifica por MCP.',
                'admin_password_encrypted',
            )
        ),
    ),
    _contract(
        'accounts.ProjectAdminAccess',
        excluded=_excluded(
            'URLs administrativas, usuarios, secretos y auditoría reservados al '
            'detalle seguro del proyecto; el MCP no los consulta ni modifica.',
            'id project environment admin_url admin_username '
            'admin_password_encrypted updated_by created_at updated_at',
        ),
    ),
    _contract(
        'accounts.ProjectAccessNote',
        excluded=_excluded(
            'Notas operativas cifradas reservadas al detalle seguro del proyecto; '
            'el MCP no las consulta ni modifica.',
            'id project title content_encrypted is_sensitive created_by updated_by '
            'created_at updated_at',
        ),
    ),
    _contract(
        'content.DocumentStateGroup',
        read_only='id created_at updated_at',
        read_write='catalog name selection_mode order is_active',
    ),
    _contract(
        'content.DocumentState',
        read_only='id created_by updated_by created_at updated_at',
        read_write=(
            'catalog name description normalized_name slug color group order is_active '
            'system_key operational_effect show_in_document_manager merged_into '
            'incompatibilities'
        ),
    ),
    _contract(
        'content.DocumentStateEpisode',
        read_only='id opened_by closed_by created_at updated_at',
        read_write='project state opened_at closed_at outcome close_note origin',
        excluded=_excluded(
            'El Gestor de Proyectos opera únicamente episodios cuyo propietario es un proyecto.',
            'document',
        ),
    ),
)


# P4: immutable suggestion evidence and explicit visibility administration.
PROJECT_COLLABORATION_CONTRACTS = (
    _contract('accounts.ProjectIdea', read_only='id project recipient author author_label origin revision_number version archived_at archived_by created_at updated_at', read_write='text request_id'),
    _contract('accounts.ProjectIdeaRevision', read_only='id idea number text editor editor_label created_at'),
    _contract('accounts.ProjectIdeaCollection', read_only='id project recipient created_by creator_label created_at', read_write='title request_id'),
    _contract('accounts.ProjectIdeaCollectionItem', read_only='id collection idea revision_number source_version position text author_label idea_created_at'),
    _contract('accounts.ProjectClientAccessPolicy', read_only='id project version recipient updated_by created_at updated_at', read_write='permissions', excluded=_excluded('Huellas internas de autorización: nunca se consultan ni escriben por MCP.', 'bindings')),
    _contract('accounts.ProjectClientAccessEvent', read_only='id project recipient actor action fields policy_version created_at'),
)

DELIVERY_CONTRACTS = (
    _contract('accounts.DeliveryNotificationEvent',
        read_only='id project event_type audience recipients subject text_body status version error_code send_after created_at updated_at',
        excluded=_excluded('Captura privada y propiedad del servidor; no admite CRUD por MCP.',
                           'actor client operation_key from_email html_body public_context retention_context')),
    _contract('accounts.DeliveryNotificationAttempt',
        read_only='id event status error_code claimed_at finished_at created_at',
        excluded=_excluded('Recibo duradero y ownership internos; sólo se reintenta por el servicio autorizado.',
                           'request_id preview_sha256 requested_by credential gateway_snapshot')),
    _contract(
        'accounts.DeliveryWorkspace',
        read_only='project version',
        excluded=_excluded(
            'Clave interna del espacio: el cliente MCP usa project_id y la '
            'versión compartida, nunca el identificador de esta fila.',
            'id',
        ),
    ),
    _contract(
        'accounts.ProjectContract',
        read_only='id project version created_at updated_at',
        read_write='key title document proposal_document approval_file client_visible',
    ),
    _contract(
        'accounts.ContractAmendment',
        read_only='id version created_at updated_at',
        read_write='key title contract document proposal_document approval_file client_visible',
    ),
    _contract(
        'accounts.DeliveryScope',
        read_only='id version created_at updated_at',
        read_write='key title contract amendment description is_current',
    ),
    _contract(
        'accounts.DeliveryPhase',
        read_only='id version created_at updated_at',
        read_write='key title scope commercial_phase description order',
    ),
    _contract(
        'accounts.DeliveryStage',
        read_only='id version editorial_status created_at updated_at',
        read_write='key title phase description order',
    ),
    _contract(
        'accounts.Requirement',
        read_only='id version review_status case approved_version created_at updated_at',
        read_write='key title stage description guide order context source_references',
    ),
    _contract('accounts.RequirementCatalog', read_only='id project proposal revision'),
    _contract('accounts.RequirementCategory', read_only='id catalog key',
              read_write='name name_es name_en description aliases order archived selection required client_visible derive_from'),
    _contract('accounts.RequirementSubcategory', read_only='id category key',
              read_write='name name_es name_en description aliases order archived'),
    _contract('accounts.RequirementAssignment', read_only='id case proposal req_id delivery_requirement source author created_at',
              read_write='subcategory'),
    _contract('accounts.RequirementCategoryEvent', read_only='id catalog author created_at action detail'),
    _contract('accounts.RequirementCategoryRequest', read_only='id actor request_id digest',
              excluded=_excluded('Respuesta privada para reintentos del mismo actor.', 'result')),
    _contract('accounts.RequirementTestData', excluded=_excluded(
        'Forma anterior de los datos de prueba. Nadie la lee; sólo sirve para volver a la versión anterior.',
        'id catalog category subcategory proposal req_id entries')),
    _contract('accounts.RequirementCase', read_only='id proposal code withdrawn_at',
              read_write='position module priority scope verification internal_notes pointed_data'),
    _contract('accounts.RequirementCaseVersion', read_only='id case number edition created_by created_at changed_at',
              read_write='title description roles workflows expected_result change_note'),
    _contract('accounts.RequirementDatum', read_only='id catalog category subcategory case_version position',
              read_write='group label value',
              excluded=_excluded('Contraseña cifrada: se escribe con password y ninguna herramienta la devuelve.', 'password_encrypted')),
    _contract('accounts.RequirementSection', read_only='id proposal', read_write='position level title body'),
    _contract('accounts.RequirementSignedCopy', read_only='id proposal signed_at schema_version markdown revision created_at'),
    _contract('accounts.DiscoveryReference', read_only='id requirement proposal req_id revision'),
    _contract(
        'accounts.DeliveryPublication',
        read_only='id stage round payload published_by created_at',
    ),
    _contract(
        'accounts.DeliveryDocumentLink',
        read_only='id project created_by created_at',
        read_write='document level contract amendment scope phase stage requirement',
    ),
    _contract(
        'accounts.DeliveryDocumentSnapshot',
        read_only='id publication link title sha256 created_at',
        excluded=_excluded(
            'Ruta privada del PDF congelado; la descarga autorizada entrega un '
            'artefacto temporal ligado a la credencial, nunca la ruta.',
            'file',
        ),
    ),
    _contract(
        'accounts.ContractSignatureEvidence',
        read_only='id sha256 method source_sha256 attested_by created_at',
        read_write='contract amendment signer_name signed_at attestation',
        excluded=(_excluded(
            'PDF firmado en almacenamiento privado. La constancia consume un '
            'asset PDF validado y la descarga autorizada nunca expone la ruta.',
            'file',
        ) | _excluded(
            'Instantánea interna de la firma portal con datos de red y '
            'verificación. MCP solo expone método, actor, fecha y huellas; la '
            'copia contractual exacta se descarga por el servicio autorizado.',
            'source_snapshot',
        )),
    ),
    _contract(
        'accounts.RequirementReview',
        read_only=(
            'id publication requirement case_version actor requirement_version '
            'content_snapshot decision message environment is_external '
            'client_statement original_reviewer reviewed_at source_message '
            'source_snapshot evidence_document_ids created_at'
        ),
    ),
    _contract(
        'accounts.DeliveryReviewDocumentEvidence',
        read_only='id review document title sha256 created_at',
        excluded=_excluded(
            'Copia privada e inmutable del documento que respalda la conformidad. '
            'La descarga autorizada entrega un artefacto temporal mediante '
            'review_id y evidence_id, nunca su ruta de almacenamiento.',
            'file',
        ),
    ),
    _contract(
        'accounts.DeliveryMessage',
        read_only='id project actor created_at',
        read_write=(
            'level target_id requirements documents message is_internal '
            'context source_references reply_classifications'
        ),
    ),
    _contract(
        'accounts.DeliveryPromptContext',
        read_only=(
            'id contract client destination scope stage mode captured_version amendment_ids '
            'missing_sources uncertainties warnings complete prompt template schema '
            'conversation manifest_sha256 created_at'
        ),
        excluded=(
            _excluded(
                'Proyecto implícito en project_id; la captura se lee exclusivamente '
                'dentro de ese proyecto y no admite cambio de propietario.',
                'project',
            ) | _excluded(
                'Actor de auditoría asignado por la credencial; no se acepta '
                'suplantación ni se modifica una captura inmutable.',
                'actor',
            ) | _excluded(
                'Control interno de reintentos: crear recibe request_id, pero '
                'la lectura no expone el recibo ni su huella y no permite editarlo.',
                'request_id fingerprint',
            )
        ),
    ),
    _contract(
        'accounts.DeliveryPromptSource',
        read_only=(
            'source_key title origin source_id role applicability_note document '
            'proposal_document signature_evidence version version_kind date '
            'filename content_type sha256 fragments status warnings limits'
        ),
        excluded=(
            _excluded(
                'Fila interna de la fuente; MCP usa context_id y source_key '
                'para consultar la captura inmutable y descargar su copia.',
                'id context',
            ) | _excluded(
                'Ruta privada de la copia exacta. La descarga autorizada '
                'devuelve un artefacto temporal de la misma credencial.',
                'file',
            ) | _excluded(
                'Instantánea interna del origen, que puede contener notas y '
                'metadata de firma. Solo se exponen fragmentos verificables '
                'y metadatos autorizados, nunca esta captura interna.',
                'snapshot',
            ) | _excluded(
                'Fecha interna de la fila de fuente; la lectura devuelve la '
                'fecha del origen y la creación del contexto que retuvo la copia.',
                'created_at',
            )
        ),
    ),
    _contract(
        'accounts.DeliveryEvidenceEmail',
        read_only=(
            'id project stage to_recipients from_email subject html_body text_body '
            'captured_version manifest_sha256 created_at'
        ),
        excluded=(
            _excluded(
                'Titular capturado para revalidar el destinatario del proyecto; '
                'el DTO expone To y el cuerpo revisado, nunca permite reasignar '
                'al cliente ni editar evidencia preparada.',
                'client',
            ) | _excluded(
                'Propiedad y canal asignados por actor y credencial actuales. '
                'La preparación es personal e inmutable; no admite identidad '
                'enviada por el llamador ni acceso desde otro canal.',
                'prepared_by mcp_credential',
            ) | _excluded(
                'Recibo interno de preparación; request_id se recibe al crear '
                'para repetir de forma idempotente, nunca para editar la captura.',
                'request_id',
            ) | _excluded(
                'Fundamento conservado de la composición y conformidades. '
                'La herramienta devuelve su proyección pública revisada y '
                'archivos autorizados, nunca permite editar estas capturas.',
                'snapshot_payload closure_history',
            ) | _excluded(
                'Vínculo de auditoría asignado al preparar un reenvío explícito. '
                'No se acepta ni se modifica como relación CRUD; se observa '
                'la nueva preparación mediante el resultado de la acción.',
                'resend_of',
            )
        ),
    ),
    _contract(
        'accounts.DeliveryEvidenceEmailFile',
        read_only='id filename mime_type size_bytes sha256',
        excluded=(
            _excluded(
                'La preparación autorizada determina el correo propietario y '
                'la posición del adjunto en el manifest; no existe CRUD de archivos.',
                'email position',
            ) | _excluded(
                'Origen interno de la copia pública exacta. La lectura expone '
                'versión y hash del adjunto, sin permitir cambiar su origen.',
                'delivery_snapshot',
            ) | _excluded(
                'Ruta de almacenamiento privado: la descarga propia entrega '
                'bytes autorizados como artefacto temporal, nunca la ruta.',
                'file',
            )
        ),
    ),
    _contract(
        'accounts.DeliveryEvidenceEmailAttempt',
        read_only=(
            'id request_id status error_message claimed_at sent_at finished_at created_at'
        ),
        excluded=(
            _excluded(
                'Correo propietario y actor/credencial son implícitos en la '
                'preparación propia confirmada; nunca se aceptan para suplantar '
                'la identidad del intento.',
                'email actor mcp_credential',
            ) | _excluded(
                'Enlaces internos al transporte y al intento original. '
                'El historial común conserva la evidencia; los estados sólo '
                'los escribe el servicio después de reclamar durablemente el envío.',
                'gateway_snapshot email_log resend_of',
            ) | _excluded(
                'Marca interna de actualización del recibo mutable; la lectura '
                'expone fechas de reclamación y finalización, sin edición directa.',
                'updated_at',
            )
        ),
    ),
    _contract(
        'accounts.DeliveryOperation',
        excluded=_excluded(
            'Recibo interno de idempotencia: la operación acepta request_id y '
            'devuelve su resultado, pero no expone ni permite editar el registro '
            'de control, su huella o respuestas históricas internas.',
            'id project request_id actor fingerprint response created_at',
        ),
    ),
)


COMMERCIAL_CATALOG_CONTRACTS = (
    _contract(
        'content.AdditionalModuleCategory',
        read_only='id slug created_at updated_at',
        read_write='name_es name_en order is_active',
    ),
    _contract(
        'content.AdditionalModule',
        read_only='id slug created_at updated_at',
        read_write=(
            'category icon order is_active name_es name_en summary_es summary_en '
            'what_is_es what_is_en purpose_es purpose_en problems_solved_es '
            'problems_solved_en integrations_es integrations_en '
            'implementation_requirements_es implementation_requirements_en'
        ),
    ),
    _contract(
        'content.AdditionalModuleShareLink',
        read_only=(
            'id uuid created_by revoked_at view_count first_viewed_at last_viewed_at '
            'created_at'
        ),
        read_write=(
            'recipient_label client language is_active selected_modules '
            'show_explainer_video'
        ),
    ),
    _contract(
        'content.ExplainerVideoSettings',
        read_only='id created_at updated_at',
        read_write='show_additional_modules_video show_financing_video show_proposal_video show_building_on_demand_video',
    ),
    _contract(
        'content.HourPackage',
        read_only='id created_at updated_at pricing_model hours hourly_rate',
        read_write=(
            'nationality name_es name_en note_es note_en xs_count s_count m_count validity_months '
            'discount_percent is_active order'
        ),
    ),
    _contract(
        'content.HourPackageSettings',
        read_only='id created_at updated_at',
        read_write='default_view_mode base_rate_col base_rate_ext base_rate_usa xs_price_cop s_price_cop m_price_cop foreign_multiplier usa_multiplier alliance_xs_count alliance_s_count alliance_m_count',
    ),
)


CONTENT_CATALOG_CONTRACTS = (
    _contract(
        'content.PortfolioWork',
        read_only='id slug created_at updated_at',
        read_write=(
            'title_en title_es cover_image cover_image_url project_url '
            'category_title_en category_title_es excerpt_es excerpt_en '
            'content_json_es content_json_en meta_title_es meta_title_en '
            'meta_description_es meta_description_en meta_keywords_es '
            'meta_keywords_en is_published published_at order'
        ),
    ),
    _contract(
        'content.QRCard',
        read_only='id created_at updated_at',
        read_write='name destination_url destination_type linktree is_active',
    ),
    _contract(
        'content.Linktree',
        read_only='id created_at updated_at active_template_version',
        read_write=(
            'handle name kind project display_name role bio avatar logo background_color accent_color '
            'text_color muted_color button_text_color font_family claim_line_1 claim_line_2 '
            'badge_text footer_tagline show_brand_header pwa_enabled pwa_title '
            'pwa_description vcard_first_name vcard_last_name vcard_org vcard_email '
            'vcard_tel vcard_url is_active'
        ),
    ),
    # Nivel 3: paquetes inmutables creados por upload_linktree_template; el
    # único campo mutable es la compartición por cliente.
    _contract(
        'content.LinktreeTemplate',
        read_only='id owner client name manifest html css warnings created_at',
        read_write='is_shared',
        excluded=_excluded(
            'Rutas de almacenamiento privado; el MCP expone sólo metadatos por clave y descargas firmadas.',
            'assets',
        ),
    ),
    # Instantáneas validadas: se crean con upload/validate/override y se activan
    # sólo con publish_linktree_template tras la validación en navegador.
    _contract(
        'content.LinktreeTemplateVersion',
        read_only=(
            'id linktree template overrides profile document status report '
            'screenshots created_at published_at'
        ),
        excluded=(
            _excluded(
                'Rutas de almacenamiento privado; se sirven como vista previa firmada o artefacto temporal.',
                'assets',
            )
            | _excluded(
                'Huella interna del perfil; el MCP informa profile_current en lugar del hash.',
                'profile_digest',
            )
        ),
    ),
    _contract(
        'content.LinktreeTemplateClick',
        read_only='id version link_key day count',
    ),
    # Biblioteca de imágenes por tarjeta: upload_linktree_asset crea o
    # reemplaza por clave; las versiones publicadas conservan su instantánea.
    _contract(
        'content.LinktreeAsset',
        read_only='id linktree created_at updated_at',
        read_write='key alt image',
    ),
    _contract(
        'content.ProjectBrandAsset',
        excluded=_excluded(
            'Biblioteca privada del proyecto administrada y descargada exclusivamente en el panel.',
            'id project title category file filename size created_at',
        ),
    ),
    _contract(
        'content.LinktreeButton',
        read_only='id',
        read_write='linktree tier action label href icon order is_active',
    ),
)


LEDGER_CATALOG_CONTRACTS = (
    _contract(
        'content.RecurringCategory',
        read_only='id slug created_at updated_at',
        read_write='name order',
    ),
)


BILLING_CATALOG_CONTRACTS = (
    _contract(
        'content.HostingCycle',
        read_only='id created_by created_at updated_at',
        read_write=(
            'hosting_record modality amount paid_at period_from period_to '
            'cycles_represented notes'
        ),
        excluded=_excluded(_AUDIT_INTERNAL, 'source_ref'),
    ),
    _contract(
        'content.Document',
        read_only=(
            'id uuid generated_file public_number subtotal discount_total tax_total '
            'total created_by updated_by signed_at signed_by signature_name '
            'signature_ip signature_user_agent created_at updated_at'
        ),
        read_write=(
            'document_type folder project deliverable client_user issuer hosting_record '
            'income_record source_proposal source_version issue_date due_date city '
            'currency notes terms_and_conditions template_version metadata '
            'commercial_status title slug status is_client_visible requires_signature '
            'is_archived archived_at archived_via_folder'
        ),
        excluded=(
            _excluded(
                'Campos editoriales del Gestor de Documentos, ajenos al flujo de cobro.',
                'content_markdown content_json client_name client_email_subject '
                'client_email_body client_whatsapp_message client_custom_notes language '
                'cover_type include_portada include_subportada include_contraportada '
                'template_style tags',
            )
            | _excluded(
                'El PDF subido y sus metadatos se administran por documents; '
                'el flujo de cobro genera su PDF mediante generated_file.',
                'content_format uploaded_pdf pdf_filename pdf_size pdf_sha256 '
                'pdf_version pdf_search_text pdf_text_status',
            )
        ),
    ),
    _contract(
        'content.DocumentCollectionAccount',
        read_only='document created_at updated_at',
        read_write=(
            'vat_rate show_vat billing_concept due_date_mode payment_term_type payment_term_days '
            'payer_name payer_identification payer_identification_type payer_address payer_phone '
            'payer_email customer_name customer_identification '
            'customer_identification_type customer_contact_name customer_email '
            'customer_address customer_project_name observations support_reference'
        ),
    ),
    _contract(
        'content.DocumentItem',
        read_only='id line_total created_at updated_at',
        read_write=(
            'document position item_type description quantity unit_price '
            'discount_amount tax_amount period_start period_end reference_type '
            'reference_id'
        ),
    ),
    _contract(
        'content.DocumentPaymentMethod',
        read_only='id created_at updated_at',
        read_write=(
            'document payment_method_type bank_name account_type account_number '
            'account_holder_name account_holder_identification payment_instructions '
            'is_primary'
        ),
    ),
    _contract(
        'content.IssuerProfile',
        read_only='id created_at updated_at',
        read_write=(
            'name legal_name identification_type identification_number email phone '
            'address city country logo public_number_prefix default_payment_methods'
        ),
    ),
)


CALCULATOR_GENERAL_CONTRACTS = (
    _contract('content.RequirementCalculator', read_only='id current_revision document'),
    _contract('content.CalculatorRevision', read_only='id definition digest note author created_at'),
    _contract('content.CalculatorEstimate',
        read_only='id author created_at',
        read_write='definition_digest revision project_version project request_id requirement size signal_ids explanation expected_size',
        excluded=_excluded('Copia interna inmutable de los parámetros aplicados; los resultados de calibración usan esa copia sin exponerla al cliente.', 'snapshot')),
    _contract('content.CalculatorActual', read_only='id author created_at verified_cost_cop',
        read_write='estimate supersedes actual_hours hourly_cost_cop evidence cause cost_breakdown'),
    _contract('content.CalculatorCostReview', read_only='id corpus author created_at',
        read_write='definition_digest size corpus_digest note'),
)

CALCULATOR_PROJECT_CONTRACTS = (
    _contract('content.ProjectCalculatorVersion',
        read_only='id project base_revision document digest author approved_by approved_at pdf_digest created_at updated_at',
        read_write='definition status note',
        excluded=_excluded('Bytes congelados servidos exclusivamente por la descarga del documento aprobado.', 'pdf_content')),
    _contract('content.ProjectCalculatorChange', read_only='id version digest status note author created_at',
        excluded=_excluded('Copia interna de cada ajuste; MCP entrega el índice de eventos y la definición efectiva de la versión.', 'definition')),
)


from content.mcp.issue_contracts import build_issue_contracts

MCP_MODEL_CONTRACTS.update({
    # Read-only aggregate; every source model remains governed by its domain
    # connector contract instead of receiving a second mutation contract here.
    'operations': (),
    'commercial': (
        MCP_MODEL_CONTRACTS['clients']
        + MCP_MODEL_CONTRACTS['proposals']
        + MCP_MODEL_CONTRACTS['diagnostics']
        + COMMERCIAL_CATALOG_CONTRACTS
        + CALCULATOR_GENERAL_CONTRACTS
    ),
    'projects': (
        PROJECT_CONTRACTS + DELIVERY_CONTRACTS + PROJECT_COLLABORATION_CONTRACTS + CALCULATOR_PROJECT_CONTRACTS
        + (
            _contract('accounts.PlatformHelpSettings', read_only='id version', read_write='tour_enabled video_enabled'),
            _contract('accounts.ClientPlatformHelpSettings', read_only='id user version', read_write='tour_enabled video_enabled'),
            _contract('accounts.PlatformGuidedTour', read_only='id slug context kind published_revision version updated_at', read_write='priority is_active draft'),
            _contract('accounts.PlatformGuidedTourRevision', read_only='id tour number content created_by created_at'),
            _contract('accounts.PlatformTourProgress', read_only='id user tour status revision last_step updated_at'),
            _contract('accounts.PlatformHelpEvent', read_only='id actor action subject changes created_at'),
        )
        + build_issue_contracts(_contract)
        + (_contract(
            'content.ProjectRetentionContext',
            # list_project_retention_contexts audits it; nothing creates, edits or deletes it by MCP.
            read_only='id client original_project_id project_name category_counts created_by created_at',
            excluded=_excluded(
                'Índice de ids capturado al eliminar; la auditoría devuelve los ids que siguen conservados.',
                'retained_records',
            ),
        ), _contract(
            'content.ProjectRetentionOperation',
            # Written only by the audited adoption, undo, discard and reassignment services.
            read_only='id context operation origin target_project_id target_project_name request_id reason items removed_records reverts actor created_at',
            excluded=_excluded(
                'Huella interna de idempotencia; la auditoría expone la operación, no su hash.',
                'payload_hash',
            ),
        ), _contract(
            'content.DataIntegrityOperation',
            # Written only by the data-integrity engine (apply and undo).
            read_only='id kind source catalog_version scope request_id impact_hash reason steps history_operation_id reverts actor created_at',
            excluded=_excluded(
                'Huella interna de idempotencia; el registro expone la operación, no su hash.',
                'payload_hash',
            ),
        ))
    ),
    'content': (
        MCP_MODEL_CONTRACTS['blog']
        + MCP_MODEL_CONTRACTS['linkedin-personal']
        + CONTENT_CATALOG_CONTRACTS
    ),
    'accounting-ledger': (
        _contracts_from(
            'accounting',
            'content.IncomeRecord',
            'content.ExpenseRecord',
            'content.PocketMovement',
            'content.RecurringPayment',
            'content.AdsSpendRecord',
        )
        + LEDGER_CATALOG_CONTRACTS
    ),
    'accounting-billing': (
        _contracts_from(
            'accounting',
            'content.HostingRecord',
            'content.NotificationRecipient',
            'content.AccountingSettings',
        )
        + BILLING_CATALOG_CONTRACTS
    ),
    'accounting-cards': _contracts_from(
        'accounting',
        'content.CardBalanceSnapshot',
        'content.CreditCard',
        'content.CreditCardStatement',
        'content.CreditCardTransaction',
        'content.MerchantAlias',
    ),
})

# Each connector owns the same service contract as its Panel surface.
VIDEO_RESOURCE_CONTRACT = _contract(
    'content.VideoResource',
    read_only='id key module language proposal poster filename size sha256 duration_seconds width height revision updated_by created_at updated_at',
    read_write='mode file',
)
PARTNERSHIP_CONTRACTS = (
    _contract(
        'content.FinancingAgreement',
        read_write=(
            'client source_proposal source_project client_full_name client_company client_id_type '
            'client_id_number client_email client_phone original_contract_reference original_contract_date '
            'project_name financed_scope modality partnership_start_date currency total_value initial_payment '
            'hosting_value hosting_period installment_schedule template contract_markdown signed_document '
            'status completion_note cancellation_reason is_archived policy_revision'
        ),
        read_only=(
            'id uuid number cycle_number previous_agreement partnership_end_date eligibility_exchange_rate requirement_allowance '
            'financed_balance template_version resolved_contract_markdown resolved_contract_sha256 '
            'signed_document_sha256 signed_document_size ready_at ready_by activated_at activated_by '
            'completed_at completed_by cancelled_at cancelled_by second_cycle_approved_at second_cycle_approved_by '
            'archived_at archived_by created_by updated_by created_at updated_at'
        ),
    ),
    _contract('content.FinancingAgreementTemplate', read_only='id name version content_markdown is_default is_active created_at updated_at'),
    _contract(
        'content.FinancingPolicyRevision',
        read_only='id version created_by created_at',
        read_write='minimum_project_value_cop maximum_project_value_cop financing_months maximum_financed_percent late_hosting_increase_percent installment_due_day_start installment_due_day_end',
    ),
    _contract('content.FinancingAgreementEvent', read_only='id agreement event_type actor before_state after_state details created_at'),
)
MCP_MODEL_CONTRACTS['partnership-program'] = PARTNERSHIP_CONTRACTS + (VIDEO_RESOURCE_CONTRACT,)
MCP_MODEL_CONTRACTS['building-with-us'] = (
    _contract('content.BuildingWithUsProgram', read_only='id current_revision updated_at'),
    _contract(
        'content.BuildingWithUsProgramRevision',
        read_only='id version author_label restored_from created_at',
        read_write='content change_note',
        excluded=_excluded(
            'Autor y credencial fijados por la confirmación MCP; nunca se reciben como campos editables.',
            'author credential',
        ),
    ),
    _contract('content.BuildingWithUsContract', read_only='id current_revision updated_at'),
    _contract(
        'content.BuildingWithUsContractRevision',
        read_only='id version author_label restored_from created_at',
        read_write='markdown change_note',
        excluded=_excluded(
            'Autor y credencial fijados por la confirmación MCP; nunca se reciben como campos editables.',
            'author credential',
        ),
    ),
    _contract(
        'content.BuildingWithUsContractMirror',
        read_only='id contract document revision synced_at',
        excluded=_excluded('PDF derivado almacenado en la transacción de sincronización; se entrega sólo como descarga.', 'pdf_content'),
    ),
)
MCP_MODEL_CONTRACTS['building-on-demand'] = (
    _contract('content.BuildingOnDemandProgram', read_only='id current_revision updated_at'),
    _contract(
        'content.BuildingOnDemandProgramRevision',
        read_only='id version author_label restored_from created_at',
        read_write='content change_note',
        excluded=_excluded(
            'Autor y credencial fijados por la confirmación MCP; nunca se reciben como campos editables.',
            'author credential',
        ),
    ),
    _contract('content.BuildingOnDemandContract', read_only='id current_revision updated_at'),
    _contract(
        'content.BuildingOnDemandContractRevision',
        read_only='id version author_label restored_from created_at',
        read_write='markdown change_note',
        excluded=_excluded(
            'Autor y credencial fijados por la confirmación MCP; nunca se reciben como campos editables.',
            'author credential',
        ),
    ),
    _contract(
        'content.BuildingOnDemandContractMirror',
        read_only='id contract document revision synced_at',
        excluded=_excluded('PDF derivado almacenado en la transacción de sincronización; se entrega sólo como descarga.', 'pdf_content'),
    ),
)
MCP_MODEL_CONTRACTS['additional-modules'] = tuple(
    contract for contract in COMMERCIAL_CATALOG_CONTRACTS
    if contract.model_label.startswith('content.AdditionalModule')
) + (VIDEO_RESOURCE_CONTRACT,)
MCP_MODEL_CONTRACTS['proposals'] += (VIDEO_RESOURCE_CONTRACT,)
MCP_MODEL_CONTRACTS['commercial'] += PARTNERSHIP_CONTRACTS + (VIDEO_RESOURCE_CONTRACT,)
MCP_MODEL_CONTRACTS['building-on-demand'] += (VIDEO_RESOURCE_CONTRACT,)

for connector, field in [('partnership-program', 'show_financing_video'), ('additional-modules', 'show_additional_modules_video'), ('building-on-demand', 'show_building_on_demand_video')]:
    MCP_MODEL_CONTRACTS[connector] += (_contract(
        'content.ExplainerVideoSettings', read_only='id created_at updated_at', read_write=field,
        excluded={name: 'Interruptor de otro módulo; no es editable desde este conector.' for name in ('show_financing_video', 'show_additional_modules_video', 'show_proposal_video', 'show_building_on_demand_video') if name != field},
    ),)
MCP_MODEL_CONTRACTS['proposals'] += (_contract(
    'content.ExplainerVideoSettings', read_only='id created_at updated_at', read_write='show_proposal_video',
    excluded=_excluded('Interruptor de otro módulo.', 'show_financing_video show_additional_modules_video show_building_on_demand_video'),
),)


# P2: project billing identity/context. Mutations only via audited services.
PROJECT_BILLING_CONTRACTS = (
    _contract('accounts.HostingSubscription', read_only='id project plan base_monthly_amount discount_percent effective_monthly_amount billing_amount status start_date next_billing_date card_brand card_last_four created_at updated_at',
              excluded=_excluded(_AUTOMATION_STATE, 'wompi_payment_source_id card_exp_month card_exp_year is_archived archived_at')),
    _contract('accounts.Payment', read_only='id subscription amount description billing_period_start billing_period_end due_date status paid_at created_at is_archived archived_at',
              excluded=_excluded(_AUTOMATION_STATE, 'wompi_transaction_id wompi_payment_link_id wompi_payment_link_url charge_attempts last_charge_error next_retry_at')),
    _contract('content.HostingIncomePeriod', read_only='id hosting income start end'),
    _contract('content.HostingReceipt', read_only='id issuer reference settlement'),
    _contract('content.HostingReceiptAllocation', read_only='id receipt period liquid cycle existing_cycle'),
    _contract('content.HostingReceiptAttempt', excluded=_excluded(
        'Registro interno de reintentos del escritor compartido.', 'id receipt payload_hash')),
    _contract('accounts.ProjectHosting', read_only='id project version created_at updated_at', read_write='subscription operational_accounting_source'),
    _contract('accounts.ProjectHostingAccountingSource', read_only='id created_at', read_write='hosting hosting_record'),
    _contract('accounts.CollectionAccountContext', read_only='id document version updated_at pending_by pending_at', read_write='nature contract amendment hosting document_pending'),
    _contract('accounts.HostingEvidenceGroup', read_only='id hosting created_at', read_write='label'),
    _contract('accounts.HostingEvidence', read_only='id', read_write='group payment cycle document'),
    _contract('accounts.BillingContextEvent', read_only='id project retention_context document actor operation reason before after created_at'),
)

# Lifecycle fields change only through change_hosting_subscription in projects.
PROJECT_HOSTING_SUBSCRIPTION_CONTRACT = _contract(
    'accounts.HostingSubscription',
    read_only=(
        'id project plan base_monthly_amount discount_percent effective_monthly_amount '
        'billing_amount start_date card_brand card_last_four created_at updated_at'
    ),
    read_write='status next_billing_date',
    excluded=_excluded(
        _AUTOMATION_STATE,
        'wompi_payment_source_id card_exp_month card_exp_year is_archived archived_at',
    ),
)
MCP_MODEL_CONTRACTS['accounting-billing'] += PROJECT_BILLING_CONTRACTS
MCP_MODEL_CONTRACTS['projects'] += tuple(
    PROJECT_HOSTING_SUBSCRIPTION_CONTRACT
    if contract.model_label == 'accounts.HostingSubscription' else contract
    for contract in PROJECT_BILLING_CONTRACTS
)


SHARED_PROPOSAL_DOCUMENT_CONTRACTS = (
    _contract('content.ProposalApprovalPackage',
        read_only='id proposal number request_id payload_hash source_hash created_by created_at',
        excluded=_excluded('Manifiesto inmutable; se consulta por la revisión de aprobación.', 'manifest')),
    _contract('content.ProposalDocumentBinding',
        read_only='id document proposal source_key source_document current_file is_current draft_filename draft_sha256',
        excluded=_excluded('Archivo privado en borrador; sólo assets y descarga autorizada.', 'draft_file')),
)
MCP_MODEL_CONTRACTS['proposals'] += SHARED_PROPOSAL_DOCUMENT_CONTRACTS
MCP_MODEL_CONTRACTS['documents'] += SHARED_PROPOSAL_DOCUMENT_CONTRACTS


MCP_MODEL_CONTRACTS['projects'] += (
    _contract('monitoring.Resource', read_only='id key name kind server environment enabled', read_write='project'),
    _contract('monitoring.Source', read_only='id resource key name expected_interval enabled last_seen_at last_received_at last_error'),
    _contract('monitoring.Case', read_only='id source fingerprint fingerprint_hash title summary severity condition resource_snapshot evidence first_seen_at last_seen_at closed_at detections version', read_write='state'),
    _contract('monitoring.Report', read_only='id source title observed_at text resource_snapshot'),
    _contract('monitoring.Delivery', read_only='id source external_id digest kind observed_at received_at case report evidence heartbeat_hour milestone'),
    _contract('monitoring.CaseActivity', read_only='id case actor actor_name kind from_state to_state created_at', read_write='text'),
    _contract('monitoring.TelemetrySample', read_only='id delivery resource observed_at cpu_percent cpu_count load_1m ram_total_bytes ram_used_bytes disk_total_bytes disk_used_bytes'),
    _contract('monitoring.CapacityAllocation', read_only='id resource version updated_at', read_write='cpu_mode cpu_vcpu ram_mode ram_bytes storage_mode storage_bytes'),
    _contract('monitoring.CapacityChange', read_only='id allocation actor actor_name before after created_at'),
)


# Canonical catalogs combine every field contract of their source connectors.
# Shared model references are merged; a writable field takes precedence over
# a source connector's narrower read-only/excluded projection.
from content.mcp.module_catalog import MODULE_CONNECTORS  # noqa: E402

_ai_profile = next(item for item in MCP_MODEL_CONTRACTS['clients'] if item.model_label == 'accounts.UserProfile')
MCP_MODEL_CONTRACTS['projects'] += (
    _contract('accounts.UserProfile', read_only='user updated_at', read_write='chatbot_enabled voice_reporting_enabled ai_request_limit ai_window_minutes',
              excluded={field: 'Dato del perfil administrado por su módulo; IA solo gestiona sus interruptores.'
                        for field in _ai_profile.classified_fields - {'user', 'updated_at', 'chatbot_enabled', 'voice_reporting_enabled', 'ai_request_limit', 'ai_window_minutes'}}),
    _contract('accounts.PlatformAISettings', read_only='id version updated_at cache_epoch',
              read_write='chatbot_enabled voice_reporting_enabled chatbot_model voice_report_model monthly_audio_limit daily_user_audio_limit ai_request_limit ai_window_minutes max_output_tokens report_cache_enabled chatbot_cache_enabled report_cache_hours chatbot_cache_hours'),
    _contract('accounts.PlatformAICredential', read_only='id provider version last_test_status tested_at updated_at',
              excluded={'encrypted_value': 'Se administra mediante API key write-only; jamás se expone el secreto ni su ciphertext.'}),
    _contract('accounts.PlatformAITemplate', read_only='id family scenario language version updated_at', read_write='content'),
    _contract('accounts.PlatformAITemplateRevision', read_only='id template version content created_at',
              excluded={'actor': 'Actor de auditoría interno; las revisiones son inmutables.'}),
    _contract('accounts.PlatformAIUsage', read_only='id purpose operation provider model audio_seconds input_tokens output_tokens cache_read_tokens cache_write_tokens estimated_cost latency_ms status created_at',
              excluded=_excluded('Consumo agregado: no se exponen identidades individuales.', 'actor project')),
    _contract('accounts.PlatformAIEvent', read_only='id action target metadata created_at', excluded={'actor': 'Actor interno de auditoría.'}),
    _contract('accounts.PlatformAIJob', excluded=_excluded('Trabajo privado y temporal exclusivo de su autor JWT; no accesible por MCP administrativo.',
              'id actor project purpose operation request_id fingerprint status audio_name audio_seconds payload result error_code created_at updated_at expires_at')),
    _contract('accounts.PlatformAIQuotaReservation', excluded=_excluded('Reserva interna atómica de una solicitud; el panel/MCP administran la política sin alterar el historial de consumo.',
              'id actor request_id purpose fingerprint status redemption_request_id created_at')),
    _contract('accounts.AppiConversation', excluded=_excluded('Historial privado exclusivo de su autor JWT; el MCP administra configuración, no conversaciones del cliente.',
              'id actor project language title created_at expires_at')),
    _contract('accounts.AppiTurn', excluded=_excluded('Pregunta, respuesta y caché privados del cliente; sin lectura ni escritura administrativa por MCP.',
              'id conversation actor request_id request_fingerprint question language status query answer dependencies context_key exact_key quota_id created_at verified_at expires_at')),
)

MCP_MODEL_CONTRACTS['commercial'] = (
    MCP_MODEL_CONTRACTS['clients'] + MCP_MODEL_CONTRACTS['proposals']
    + MCP_MODEL_CONTRACTS['diagnostics']
)
MCP_MODEL_CONTRACTS['offerings'] = tuple(
    contract for contract in COMMERCIAL_CATALOG_CONTRACTS
    if contract.model_label.startswith('content.HourPackage')
)
MCP_MODEL_CONTRACTS['programs'] = ()

MCP_MODEL_CONTRACTS['procurement'] = (
    _contract('procurement.Settings', read_only='id updated_at', read_write='sync_enabled email_enabled sync_time daily_time weekly_time weekly_day lookback_days'),
    _contract('procurement.Opportunity', read_only='id source_id reference title description entity_name entity_nit department city method contract_type source_status budget unspsc_code published_at source_updated_at closing_at source_url first_seen_at synced_at', excluded={'source_data': 'Respuesta pública original interna; el MCP recibe campos normalizados.'}),
    _contract('procurement.Classification', read_only='id opportunity owner previous_state updated_at', read_write='state notes'),
    _contract('procurement.Activity', read_only='id classification actor action snapshot created_at', excluded={'credential': 'Atribución interna de la credencial, nunca su secreto.'}),
    _contract('procurement.SavedSearch', read_only='id owner updated_at', read_write='name filters is_favorite'),
    _contract('procurement.Alert', read_only='id version created_by updated_at', read_write='name filters recipients frequency is_active'),
    _contract('procurement.SyncRun', read_only='id status processed created errors message requested_by started_at finished_at created_at', excluded={'cursor': 'Cursor interno reanudable; no es editable.'}),
    _contract('procurement.Delivery', read_only='id opportunity_count recipient frequency status attempts error snapshot created_at attempted_at sent_at'),
    _contract('procurement.Notification', excluded=_excluded('Elegibilidad y vinculación de outbox administradas sólo por servicios; consultar entregas para la evidencia enviada.', 'id alert opportunity recipient delivery filters_snapshot status created_at')),
    _contract('procurement.ScheduleSlot', excluded=_excluded('Reserva interna para evitar ejecuciones duplicadas del reloj.', 'id kind day created_at')),
)

MCP_MODEL_CONTRACTS['data-integrity'] = (
    next(item for item in MCP_MODEL_CONTRACTS['projects'] if item.model_label == 'content.DataIntegrityOperation'),
    _contract('content.DataIntegrityScan', read_only='id request_id scope filters source actor catalog_version status error_code coverage created_at started_at finished_at',
              excluded={'results': 'Resultado privado consultable mediante el listado paginado de hallazgos.'}),
    _contract('content.DataIntegrityFinding', read_only='id fingerprint rule_id domain severity payload is_present is_accepted first_seen_at last_seen_at resolved_at last_scan'),
    _contract('content.DataIntegrityReview', read_only='id finding action reason actor source request_id created_at',
              excluded={'payload_hash': 'Huella interna de idempotencia.'}),
    _contract('content.DataIntegrityScanLease', excluded=_excluded('Coordinación interna y fencing del worker; no accesible por MCP.', 'key scan expires_at')),
)
MCP_MODEL_CONTRACTS['projects'] = tuple(item for item in MCP_MODEL_CONTRACTS['projects']
    if item.model_label != 'content.DataIntegrityOperation')

for canonical, (_, sources) in MODULE_CONNECTORS.items():
    grouped = {}
    for source in sources:
        for contract in MCP_MODEL_CONTRACTS[source]:
            grouped.setdefault(contract.model_label, []).append(contract)
    if canonical == 'accounting':
        for contract in (*PROJECT_BILLING_CONTRACTS, PROJECT_HOSTING_SUBSCRIPTION_CONTRACT):
            grouped.setdefault(contract.model_label, []).append(contract)
    merged = []
    for label, contracts in grouped.items():
        writable = frozenset().union(*(item.read_write for item in contracts))
        readonly = frozenset().union(*(item.read_only for item in contracts)) - writable
        excluded = {key: reason for item in contracts for key, reason in item.excluded.items()
                    if key not in writable | readonly}
        merged.append(McpModelContract(label, readonly, writable, excluded))
    MCP_MODEL_CONTRACTS[canonical] = tuple(merged)

# Platform tutorial resource administration shares the validated video lifecycle.
MCP_MODEL_CONTRACTS['projects'] += (VIDEO_RESOURCE_CONTRACT,)


# Authentication secrets are never part of the administrative MCP surface.
MCP_MODEL_CONTRACTS['projects'] += (
    _contract('hosting_control.Control', read_only='id resource version updated_at',
              read_write='mode suspension_title suspension_text banner_title banner_text'),
    _contract('hosting_control.Target', read_only='id control key origins lifecycle adapter acknowledged_version acknowledged_digest acknowledged_payload acknowledged_at last_seen_at last_error'),
    _contract('hosting_control.Event', read_only='id control actor actor_name source before after version created_at'),
    _contract('hosting_control.RuntimeCredential', excluded=_excluded('Credencial de transporte administrada exclusivamente mediante archivo protegido; nunca por MCP.', 'id label token_hash targets revoked_at')),
    _contract('accounts.PackageExampleRevision', read_only='id project language examples author note created_at'),
    _contract('accounts.PackageProjectSettings', read_only='id project nationality tax_rate version'),
    _contract('accounts.PackageOrder', read_only='id project client created_at package snapshot currency subtotal tax_rate total method status payment_reference checkout_url paid_at expires_at recorded_by',
              excluded=_excluded('Identidad del proveedor asignada únicamente por verificación del pago; no se expone ni edita por MCP.', 'payment_link_id transaction_id')),
    _contract('accounts.PackageRequest', read_only='id project client created_at ticket status version current_proposal updated_at'),
    _contract('accounts.PackageSizingProposal', read_only='id request estimate public_snapshot warranty author created_at'),
    _contract('accounts.PackageDecision', read_only='id proposal actor decision message created_at'),
    _contract('accounts.PackageMovement', read_only='id order size quantity kind decision reverses reason actor created_at'),
    _contract('accounts.PackageOperation', excluded=_excluded('Recibo interno de idempotencia y auditoría; no permite CRUD ni alteración de los efectos registrados.', 'id project actor request_id fingerprint receipt created_at')),
)
MCP_MODEL_CONTRACTS['commercial'] += (
    _contract('accounts.PackageExampleRevision', read_only='id project language examples author note created_at'),
)

MCP_MODEL_CONTRACTS['projects'] += (
    _contract('accounts.LoginChallenge', excluded=_excluded('Estado efímero de autenticación; nunca se expone por MCP.', 'id user surface browser_digest identity_digest code_digest access_version expires_at attempts closed device created_at')),
    _contract('accounts.AccessRateBucket', excluded=_excluded('Contadores internos contra abuso; nunca se exponen por MCP.', 'key requests updated_at')),
    _contract('accounts.GoogleIdentity', read_only='user created_at', excluded=_excluded('Identidad del proveedor privada; sólo se expone si está vinculado.', 'id subject')),
    _contract('accounts.AccessEvent', read_only='id user actor action method surface ip device created_at'),
)


# PA-263: stable catalogue keys; values are written only through the shared service.
PLATFORM_FEATURE_CONTRACTS = (
    _contract('accounts.PlatformFeatureSettings', read_only='id version updated_at', read_write='values'),
    _contract('accounts.ClientPlatformFeatureSettings', read_only='id user version updated_at', read_write='values'),
    _contract('accounts.PlatformFeatureEvent', read_only='id actor client scope changes version created_at'),
)

MCP_MODEL_CONTRACTS['projects'] += PLATFORM_FEATURE_CONTRACTS
