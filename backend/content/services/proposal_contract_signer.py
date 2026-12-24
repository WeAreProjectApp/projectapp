"""Who signs a proposal's contract, and what a new client does to it.

``contract_params`` keeps three values of the person who signs. They were typed
for one client, so they leave with that client and the next contract asks for
them again. The generated one is archived: it was written for that client. A
contract that was signed or sent stays as it is.
"""

from django.db.models import Exists, Max, OuterRef, Q

from content.models import BusinessProposal, EmailAttachmentSnapshot, EmailLog, ProposalDocument
from content.services.proposal_audit import log_proposal_change

SIGNER_KEYS = ('client_full_name', 'client_cedula', 'client_email')

ASK_AGAIN = 'ask_again'
GENERATE_AGAIN = 'generate_again'
KEPT = 'kept'

# Marks the release in the change log; no other entry uses it.
LOG_FIELD = 'contract_params'
RELEASED = {
    ASK_AGAIN: 'Contrato: se sacaron el nombre, la cédula y el correo de quien firmaba, '
               'porque la propuesta cambió de cliente. Hay que generarlo de nuevo.',
    GENERATE_AGAIN: 'Contrato: se archivó el que estaba generado, '
                    'porque la propuesta cambió de cliente. Hay que generarlo de nuevo.',
}

# Both send contracts, and nothing tells what they carried before deliveries were captured.
CONTRACT_TEMPLATES = ('proposal_documents_sent', 'proposal_formalization')
# A draft goes out with every personal value blank, so it names nobody.
DRAFT_PREFIX = 'Borrador_'
# An attachment gets its kind from its whole file name, where a client's name can hide a contract.
FINAL_PREFIX = 'Contrato_'


def _names_signer(proposal):
    params = proposal.contract_params or {}
    return any(str(params.get(key) or '').strip() for key in SIGNER_KEYS)


def _deal_closed(proposal):
    closed = (BusinessProposal.Status.ACCEPTED, BusinessProposal.Status.FINISHED)
    return bool(proposal.status in closed or proposal.deliverable_id or proposal.platform_approval_manifest)


def _with_contract_sent(proposal_ids):
    """The proposals that emailed a contract with its data, or may have."""
    final_contract = EmailAttachmentSnapshot.objects.filter(
        Q(business_kind__contains='contract') | Q(filename__startswith=FINAL_PREFIX), snapshot=OuterRef('snapshot'),
    ).exclude(filename__startswith=DRAFT_PREFIX)
    left = ~Q(status__in=(EmailLog.Status.FAILED, EmailLog.Status.SKIPPED))
    carried = Q(Exists(final_contract)) | Q(snapshot__isnull=True, template_key__in=CONTRACT_TEMPLATES)
    # Logged as failed because nobody could confirm it: it may have arrived.
    unconfirmed = Q(metadata__delivery_status='unknown')
    return set(
        EmailLog.objects.filter(proposal_id__in=proposal_ids)
        .filter((left & carried) | unconfirmed)
        .values_list('proposal_id', flat=True)
    )


def _with_generated_contract(proposal_ids):
    """The proposals with a contract in force, with or without a signer."""
    return set(
        ProposalDocument.objects.filter(
            proposal_id__in=proposal_ids, is_generated=True, is_archived=False,
            document_type__in=ProposalDocument.CONTRACT_DOC_TYPES,
        ).values_list('proposal_id', flat=True)
    )


def signer_outlook(proposals):
    """What a new client would do to the contract of each proposal, by proposal id.

    ``ask_again`` drops the signer and archives what was generated. ``generate_again``
    only archives: a contract with its own text has no signer when a change of
    modality made it. ``kept`` leaves both, because that contract was signed or
    sent. A proposal without a client, or with neither a signer nor a generated
    contract, is left out.
    """
    started = [proposal for proposal in proposals if proposal.client_id and proposal.contract_params]
    outcomes = {proposal.pk: ASK_AGAIN for proposal in started if _names_signer(proposal)}
    without_signer = [proposal.pk for proposal in started if proposal.pk not in outcomes]
    if without_signer:
        outcomes |= dict.fromkeys(_with_generated_contract(without_signer), GENERATE_AGAIN)
    kept = {proposal.pk for proposal in started if proposal.pk in outcomes and _deal_closed(proposal)}
    still_open = outcomes.keys() - kept
    if still_open:
        kept |= _with_contract_sent(still_open)
    return outcomes | dict.fromkeys(kept, KEPT)


def release_signer(proposal, previous_client_id):
    """Drop the signer of the previous client from a proposal that changed hands.

    The history of the proposal keeps the values; the log only says they left. The
    generated contract is archived too: one with its own text asks for no signer
    before it is sent, so nothing else would stop it from reaching the new client.
    A proposal that had no client gets its first one, so its signer stays.
    """
    if previous_client_id is None or proposal.client_id == previous_client_id:
        return
    outcome = signer_outlook([proposal]).get(proposal.pk)
    if outcome not in RELEASED:
        return
    proposal.contract_params = {
        key: value for key, value in proposal.contract_params.items() if key not in SIGNER_KEYS
    }
    proposal.save(update_fields=['contract_params', 'updated_at'])
    proposal.proposal_documents.filter(
        is_generated=True, document_type__in=ProposalDocument.CONTRACT_DOC_TYPES,
    ).update(is_archived=True)
    log_proposal_change(proposal, 'updated', field_name=LOG_FIELD, description=RELEASED[outcome])


def signer_released_at(proposal):
    """When the proposal last let go of its signer, or None: what is older names someone else."""
    return proposal.change_logs.filter(field_name=LOG_FIELD).aggregate(last=Max('created_at'))['last']
