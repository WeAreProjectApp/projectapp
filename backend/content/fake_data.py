"""Shared contract and deterministic context for development seed commands.

The management commands in this project are intentionally callable on their
own.  Keeping the safety check and the clock/random contract here prevents a
child command from bypassing the protections of ``create_fake_data``.
"""

from __future__ import annotations

import hashlib
import random
import uuid
from dataclasses import dataclass
from datetime import date, datetime, time
from functools import cached_property

from django.conf import settings
from django.core.management.base import CommandError
from django.utils import timezone


DEFAULT_COUNT = 60
DEFAULT_SEED = 20_260_826


@dataclass(frozen=True)
class SeedContext:
    """Stable random stream and business clock for one seed module."""

    seed: int
    anchor_date: date
    namespace: str

    @property
    def module_seed(self) -> int:
        digest = hashlib.sha256(
            f'{self.seed}:{self.namespace}'.encode('utf-8'),
        ).digest()
        return int.from_bytes(digest[:8], byteorder='big', signed=False)

    @cached_property
    def rng(self) -> random.Random:
        return random.Random(self.module_seed)

    @property
    def anchor_now(self):
        value = datetime.combine(self.anchor_date, time(hour=12))
        return timezone.make_aware(value, timezone.get_current_timezone())

    def uuid(self, natural_key: str) -> uuid.UUID:
        return uuid.uuid5(
            uuid.NAMESPACE_URL,
            f'projectapp:fake:{self.seed}:{self.namespace}:{natural_key}',
        )


def add_seed_arguments(parser, *, count_default: int | None = None) -> None:
    """Add the cross-command deterministic options without duplicating flags."""

    if count_default is not None:
        parser.add_argument(
            '--count',
            type=int,
            default=count_default,
            help=f'Target root-record volume (default: {count_default}).',
        )
    parser.add_argument(
        '--seed',
        type=int,
        default=DEFAULT_SEED,
        help=f'Deterministic dataset seed (default: {DEFAULT_SEED}).',
    )
    parser.add_argument(
        '--anchor-date',
        type=date.fromisoformat,
        default=None,
        metavar='YYYY-MM-DD',
        help='Business-date anchor. Defaults to the current local date.',
    )


def seed_context(options, namespace: str) -> SeedContext:
    anchor_date = options.get('anchor_date') or timezone.localdate()
    return SeedContext(
        seed=int(options.get('seed', DEFAULT_SEED)),
        anchor_date=anchor_date,
        namespace=namespace,
    )


def seed_global_random(context: SeedContext) -> random.Random:
    """Seed legacy global-random consumers while returning an isolated RNG."""

    random.seed(context.module_seed)
    return context.rng


def ensure_fake_data_allowed(command_name: str) -> None:
    """Fail closed before any fake-data command can touch the database.

    The setting is deliberately a positive capability.  Base and production
    settings keep it hard-false; only dedicated development/test settings may
    enable it.  Environment naming or ``DEBUG`` alone is not accepted as proof.
    """

    if (getattr(settings, 'FAKE_DATA_ALLOWED', False) is not True
            or getattr(settings, 'IS_PRODUCTION', False)):
        raise CommandError(
            f'{command_name} is disabled for this settings module. '
            'Fake data requires FAKE_DATA_ALLOWED=True in a dedicated '
            'development or test configuration.',
        )


# Every concrete accounts/content model must be classified here.  The focused
# contract test compares this set with Django's app registry, turning the
# maintenance rule into an executable check for every future model delivery.
SEEDED_MODELS = {
    'accounts.PackageOrder', 'accounts.PackageRequest', 'accounts.PackageProjectSettings',
    'accounts.ClientPlatformFeatureSettings',
    'monitoring.Resource', 'monitoring.Source', 'monitoring.Case', 'monitoring.Report',
    # Explicitly marked demo capacity and samples from create_fake_monitoring.
    'monitoring.CapacityAllocation', 'monitoring.TelemetrySample',
    'secure_links.SecureLink', 'secure_links.SecureLinkFolder',
    'accounts.BugReport', 'accounts.ChangeRequest', 'accounts.DataModelEntity',
    'accounts.CommunicationPanelPreference',
    'accounts.Deliverable', 'accounts.HostingSubscription',
    'accounts.Notification', 'accounts.Payment', 'accounts.Project',
    'accounts.ProjectAccessNote', 'accounts.ProjectAdminAccess',
    'accounts.ProjectIdea', 'accounts.ProjectIdeaCollection', 'accounts.ProjectClientAccessPolicy',
    'accounts.ProjectDataModelEntity', 'accounts.Requirement',
    'accounts.ProjectContract', 'accounts.ContractAmendment',
    'accounts.ProjectHosting',
    'accounts.DeliveryScope', 'accounts.DeliveryPhase', 'accounts.DeliveryStage',
    'accounts.SavedFilterTab', 'accounts.UserProfile',
    'content.AdsSpendRecord', 'content.BlogPost', 'content.BusinessProposal',
    'content.AdditionalModuleShareLink',
    'content.CardBalanceSnapshot', 'content.EmailCopyRecipient',
    'content.CommunicationFolder', 'content.CommunicationMessage',
    'content.CommunicationThread',
    'content.CompanySettings', 'content.Contact', 'content.CreditCard',
    'content.CreditCardStatement', 'content.Document',
    'content.DocumentThread',
    'content.DocumentFolder', 'content.DocumentState',
    'content.DocumentStateGroup', 'content.DocumentTag', 'content.EmailLog',
    'content.EmailTemplateConfig', 'content.ExpenseRecord',
    'content.FinancingAgreement',
    'content.HostingRecord', 'content.HourPackage', 'content.IncomeRecord',
    'content.IssuerProfile', 'content.LinkedInPost', 'content.Linktree',
    'content.ProjectBrandAsset', 'content.LinktreeTemplate',
    'content.McpConnector', 'content.McpRequestLog', 'content.MerchantAlias',
    'content.NotificationRecipient', 'content.PocketMovement',
    'content.PortfolioWork', 'content.ProposalDefaultConfig', 'content.QRCard',
    'content.RecurringCategory', 'content.RecurringPayment', 'content.Task',
    'content.ViewMapSettings', 'content.WebAppDiagnostic',
}

DERIVED_MODELS = {
    'accounts.PackageMovement', 'accounts.PackageOperation', 'accounts.PackageSizingProposal',
    'accounts.PackageDecision', 'accounts.PackageExampleRevision',
    'monitoring.CaseActivity', 'secure_links.SecureLinkEvent',
    'monitoring.CapacityChange',
    'content.ConsultingProgramRevision',
    'content.BuildingOnDemandProgramRevision',
    'content.BuildingOnDemandContractRevision', 'content.BuildingOnDemandContractMirror',
    'content.BuildingWithUsProgramRevision',
    'content.BuildingWithUsContractRevision', 'content.BuildingWithUsContractMirror',
    'accounts.BugComment', 'accounts.ChangeRequestComment',
    # Captured by ticket operations, never fabricated as independent history.
    'accounts.IssueContext', 'accounts.IssueResponse',
    'accounts.IssueAttachment', 'accounts.IssueEvent',
    'accounts.DeliverableClientFolder', 'accounts.DeliverableClientUpload',
    'accounts.DeliverableFile', 'accounts.DeliverableVersion',
    'accounts.PaymentHistory', 'accounts.ProjectPhase',
    'accounts.ProjectIdeaRevision', 'accounts.ProjectIdeaCollectionItem', 'accounts.ProjectClientAccessEvent',
    'accounts.DeliveryWorkspace', 'accounts.DeliveryPublication',
    'accounts.ContractSignatureEvidence', 'accounts.RequirementReview',
    'accounts.DeliveryReviewDocumentEvidence',
    'accounts.DeliveryDocumentLink', 'accounts.DeliveryDocumentSnapshot',
    'accounts.DeliveryMessage',
    'accounts.CollectionAccountContext', 'accounts.ProjectHostingAccountingSource',
    'accounts.HostingEvidenceGroup', 'accounts.HostingEvidence', 'accounts.BillingContextEvent',
    'content.AccountingChangeLog',
    'content.ClientDocumentNumberSequence', 'content.CommunicationAttachment',
    'content.CommunicationMessageDateCorrection',
    'content.CommunicationMessageRevision',
    'content.CreditCardTransaction', 'content.DiagnosticAttachment',
    'content.DiagnosticChangeLog', 'content.DiagnosticSection',
    'content.DiagnosticSectionView', 'content.DiagnosticViewEvent',
    'content.DocumentCollectionAccount', 'content.DocumentItem',
    'content.DocumentThreadItem',
    'content.DocumentNote', 'content.DocumentNoteEvent',
    'content.ContractTemplateVersion', 'content.ContractTemplateMirror',
    'content.DocumentNumberSequence',
    'content.DocumentPaymentMethod', 'content.DocumentStateEpisode',
    'content.DocumentStateEpisodeEvent', 'content.EmailAttachmentSnapshot',
    'content.EmailBody', 'content.EmailDeliverySnapshot',
    'content.EmailLinkSnapshot', 'content.EmailLogTarget',
    'content.EntityHistory', 'content.EntityRevision',
    'content.FinancingAgreementEvent',
    'content.FinancingAgreementNumberSequence',
    'content.HostingCycle', 'content.LinktreeButton', 'content.LinktreeAsset',
    'content.LinktreeTemplateVersion', 'content.LinktreeTemplateClick',
    'content.ProposalAlert', 'content.ProposalChangeLog',
    'content.ProposalDocument', 'content.ProposalProjectStage',
    'content.ProposalSection', 'content.ProposalSectionView',
    'content.ProposalShareLink', 'content.ProposalViewEvent',
    'content.TaskAlert', 'content.TaskComment',
    'content.AdditionalModuleShareView',
}

CATALOG_MODELS = {
    'accounts.PlatformFeatureSettings',
    'secure_links.SecureLinkFolderLock',

    # Published calculator rules are administrative configuration; demo seeds
    # preserve the exact revision and never manufacture calibration authority.
    'content.RequirementCalculator', 'content.CalculatorRevision',
    'content.RequirementsDiscoveryGuide', 'content.RequirementsDiscoveryGuideVersion',
    'accounts.PlatformAISettings', 'accounts.PlatformAITemplate', 'accounts.PlatformAITemplateRevision',
    # Help defaults and published revisions belong to the global catalog;
    # migrations and administrators maintain them, not demo-data generation.
    'accounts.PlatformHelpSettings', 'accounts.PlatformGuidedTour',
    'accounts.PlatformGuidedTourRevision',
    'content.ConsultingProgram',
    'content.BuildingOnDemandProgram',
    'content.BuildingOnDemandContract',
    'content.BuildingWithUsProgram',
    'content.BuildingWithUsContract',
    'content.AccountingSettings', 'content.AdditionalModule',
    'content.AdditionalModuleCategory', 'content.ConfidentialityTemplate',
    'content.ContractTemplate', 'content.DiagnosticDefaultConfig',
    'content.DocumentType', 'content.ExplainerVideoSettings',
    'content.FinancingAgreementTemplate', 'content.FinancingPolicyRevision',
    'content.HourPackageSettings', 'content.VideoResource',
}

EXEMPT_MODELS = {
    # Opt-in catalogs, accepted classifications and cited sources belong to their
    # author. General demo resets must never seed them or invent an audit trail.
    'accounts.RequirementCatalog', 'accounts.RequirementCategory', 'accounts.RequirementSubcategory',
    'accounts.RequirementAssignment', 'accounts.RequirementCategoryEvent', 'accounts.RequirementCategoryRequest',
    'accounts.DiscoveryReference', 'accounts.RequirementTestData',
    # What was agreed, tested and signed is written by its author, never by a demo seed.
    'accounts.RequirementCase', 'accounts.RequirementCaseVersion', 'accounts.RequirementDatum',
    'accounts.RequirementSection', 'accounts.RequirementSignedCopy',
    'accounts.PlatformFeatureEvent',
    # Provider ingestion receipts and real authentication material are not
    # evidence that a fake monitoring source actually delivered an event.
    'monitoring.Credential', 'monitoring.Delivery',

    # Negotiated agreements and measured execution require explicit staff
    # input. Fabricating these would contaminate the calibration evidence.
    # A confirmed non-production reset removes their protected business graph.
    'content.ProjectCalculatorVersion', 'content.ProjectCalculatorChange',
    'content.CalculatorEstimate', 'content.CalculatorActual', 'content.CalculatorCostReview',
    # Private client conversations and expiring replies reflect real requests;
    # demo seeds must not fabricate their content or quota provenance.
    'accounts.AppiConversation', 'accounts.AppiTurn',
    # Client help preferences are provisioned on access and changed explicitly;
    # demo generation must preserve defaults instead of inventing preferences.
    'accounts.ClientPlatformHelpSettings',
    # Seen steps and audit events require real user or administrator actions;
    # demo generation must not suppress onboarding or fabricate its history.
    'accounts.PlatformTourProgress', 'accounts.PlatformHelpEvent',
    # Login and access-control events are security evidence from real actions.
    'accounts.AccessEvent',
    # Real provider secrets, paid activity and private expiring jobs are never fabricated.
    'accounts.PlatformAICredential', 'accounts.PlatformAIJob',
    'accounts.PlatformAIUsage', 'accounts.PlatformAIEvent',
    'accounts.PlatformAIQuotaReservation',
    # Ownership receipts are created only by the migration engine, never by demo seeds.
    'content.DocumentOwnershipOperation',
    # Provenance is created only by an explicitly confirmed forced deletion;
    # demo generation must never fabricate a deleted project or its ownership.
    'content.ProjectRetentionContext',
    # Adoption, undo and discard receipts exist only after an explicit operator
    # action on retained data; demo generation never fabricates that history.
    'content.ProjectRetentionOperation',
    # Integrity scans, findings and decisions require real executions;
    # demo seeds never fabricate audit history or runtime publication leases.
    'content.DataIntegrityOperation',
    'content.DataIntegrityScan', 'content.DataIntegrityFinding',
    'content.DataIntegrityReview', 'content.DataIntegrityScanLease',
    # Retained authoring proof is created only by explicit administrative
    # source selection, never fabricated by automatic demo-data generation.
    # Authorized fake resets dissolve its protected graph in dependency order.
    'accounts.DeliveryPromptContext', 'accounts.DeliveryPromptSource',
    # Closure-email previews/files/attempts require an explicit administrator
    # preparation and reviewed transport action, never automatic demo sending.
    'accounts.DeliveryEvidenceEmail', 'accounts.DeliveryEvidenceEmailFile',
    'accounts.DeliveryEvidenceEmailAttempt',
    # Activity events and SMTP attempts arise from actual committed operations;
    # seeds must never fabricate delivery/acknowledgement or dispatch notices.
    'accounts.DeliveryNotificationEvent', 'accounts.DeliveryNotificationAttempt',
    'content.IncomeCompletionNotice',
    # Operational mutex provisioned by migration, not fabricated demo data.
    'content.DocumentFolderMutationLock',
    # Immutable private packet copies require explicit real proposal review;
    # seeds must never fabricate approval, signatures or these retained files.
    'content.ProposalApprovalFile',
    'content.ProposalApprovalPackage', 'content.ProposalDocumentBinding',
    # Contract snapshots preserve reviewed originals; demo seeds must not
    # fabricate contract changes, signed content or restoration evidence.
    'content.ProposalContractSnapshot', 'content.ProposalContractSnapshotFile',
    # Ephemeral verification/confirmation/upload material and real OAuth/MCP
    # credentials must never be fabricated as reusable demo secrets.
    # Runtime replay receipts are produced by real administrative actions.
    'accounts.DeliveryOperation',
    'content.IncomeSettlement',
    # The accounting service creates these from verified forecasts and receipts.
    'content.HostingIncomePeriod', 'content.HostingReceipt', 'content.HostingReceiptAttempt',
    'content.HostingReceiptAllocation',
    'accounts.VerificationCode', 'content.LinkedInToken',
    'accounts.LoginChallenge', 'accounts.AccessRateBucket', 'accounts.GoogleIdentity',
    'content.ProposalFormalization', 'content.ProposalFormalizationFile',
    'content.ProposalContractChangeIntent',
    'content.ProposalProjectReassignment',
    'content.McpActionIntent', 'content.McpCredential', 'content.McpUpload',
    # Retirement needs real usage and uninterrupted observation evidence;
    # demo seeds must never fabricate either source of retirement authority.
    'content.McpUsageDaily', 'content.McpObservation',
}


def covered_model_labels() -> set[str]:
    return SEEDED_MODELS | DERIVED_MODELS | CATALOG_MODELS | EXEMPT_MODELS
