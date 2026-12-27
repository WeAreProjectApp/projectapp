from content.services.entity_history import historical_write

"""
Proposal-time client lifecycle for ``UserProfile`` (role=client).

This module is the silent counterpart to ``accounts.services.onboarding`` —
it creates / reuses / updates / deletes ``UserProfile`` rows for the
proposal admin panel WITHOUT sending invitation emails.

Key invariants
--------------
- Every ``BusinessProposal.client`` points to a ``UserProfile`` with
  ``role=ROLE_CLIENT``. Admin accounts are never reused.
- ``BusinessProposal`` keeps the legacy ``client_name`` / ``client_email`` /
  ``client_phone`` columns as **write-through snapshots** synced via
  ``sync_snapshot``. Reads should still work even if Profile is later edited.
- Empty client emails get a placeholder ``cliente_<id>@temp.example.com``,
  generated via a 2-step save so the id is part of the address. The
  ``UserProfile.is_email_placeholder`` property is the runtime check used by
  email automations to skip sending.
- Deleting a client requires it to be a true orphan: nothing that would stop
  deleting its user — proposals, projects, diagnostics, incomes, hostings,
  conversations and every other protected relation, as listed by
  ``client_deletion.deletion_blockers``.
"""

import logging
import secrets

from django.contrib.auth import get_user_model
from django.contrib.auth.hashers import make_password
from django.db import transaction
from django.db.models import Q

from accounts.models import UserProfile
from accounts.services import client_deletion

logger = logging.getLogger(__name__)

User = get_user_model()


def generate_placeholder_email(profile_id):
    """Return the canonical placeholder email for a given profile id."""
    return f'cliente_{profile_id}{UserProfile.PLACEHOLDER_EMAIL_DOMAIN}'


def _split_name(full_name):
    """Split a free-form full name into (first, last). Both capped at 150 chars."""
    parts = (full_name or '').strip().split(maxsplit=1)
    first = parts[0] if parts else ''
    last = parts[1] if len(parts) > 1 else ''
    return first[:150], last[:150]


def build_client_display_name(profile):
    """Best-effort full name for a client profile (falls back to email/company)."""
    user = profile.user
    full = user.get_full_name().strip()
    if full:
        return full
    if profile.company_name:
        return profile.company_name
    return user.email or 'Cliente'


def _comparable(value):
    """One spelling to compare two names or two addresses."""
    return ' '.join(str(value or '').split()).casefold()


def payload_keeps_client(proposal, data):
    """Whether a JSON payload leaves a proposal with the client it already has.

    The JSON tab sends back the address the proposal has and the assistant may
    send none: neither asks for another client. Only a client id or a different
    address does. A proposal without a client still takes one from its payload.
    """
    if proposal.client_id is None or data.get('client'):
        return False
    email = _comparable(data.get('client_email'))
    return not email or email == _comparable(proposal.client_email)


def typed_client_copy(proposal, data):
    """Client data written on a proposal that new content from JSON leaves in place.

    A proposal copies its client's record, and the panel lets the team edit that
    copy for one proposal. Copying the record again would undo the edit. The name
    stays whatever the payload says: an export brings back the greeting's, and a
    name never moves a proposal. The phone stays when it is repeated or left out.
    """
    typed = {'client_name': proposal.client_name, 'client_email': proposal.client_email}
    if _comparable(data.get('client_phone') or proposal.client_phone) == _comparable(proposal.client_phone):
        typed['client_phone'] = proposal.client_phone
    return {name: value for name, value in typed.items() if value}


def untouched_client_copy(proposal, data):
    """Client data written on a proposal that a correction of its client leaves out.

    ``data`` only brings what was corrected, and copying the record again would
    replace the rest unasked. A copy that says the same as the record is not
    here: it follows the record. Nor is that of a proposal with a project, where
    the panel shows the record instead.
    """
    if proposal.client is None or proposal.deliverable_id:
        return {}
    _, record = client_snapshot_updates(proposal.client)[0]
    written = {name: getattr(proposal, name) for name in record if name not in data}
    return {
        name: value for name, value in written.items()
        if value and _comparable(value) != _comparable(record[name])
    }


def unused_client_name_warning(proposal, data):
    """Say that a JSON payload names someone else and the proposal stays with its client.

    A name alone never moves a proposal, so an answer without this would read as
    if the client had changed. Call it before the update: it reads the name the
    greeting has now, which is the one an export of the proposal brings back.
    """
    name = ' '.join((data.get('client_name') or '').split())
    if not name or not payload_keeps_client(proposal, data):
        return ''
    current = build_client_display_name(proposal.client)
    greeting = proposal.sections.filter(section_type='greeting').values_list('content_json', flat=True).first() or {}
    known = (current, proposal.client.company_name, proposal.client_name, greeting.get('clientName'))
    if _comparable(name) in {_comparable(value) for value in known}:
        return ''
    return (
        f'La propuesta sigue a nombre de {current}. '
        f'Para pasarla a {name}, cámbiale el cliente en la edición.'
    )


def _create_user_shell(*, username, email, first_name, last_name):
    """Create an inactive ``User`` with an unusable password."""
    user = User(
        username=username[:150],
        email=email[:254],
        first_name=first_name,
        last_name=last_name,
        is_active=False,
    )
    user.password = make_password(None)
    user.save()
    return user


def _resolve_existing_user(normalized_email):
    """Find a user by case-insensitive email match, then by username fallback."""
    user = User.objects.filter(email__iexact=normalized_email).first()
    if user is not None:
        return user
    return User.objects.filter(username__iexact=normalized_email).first()


@transaction.atomic
def get_or_create_client_for_proposal(*, name='', email='', phone='', company='',
                                      nit='', cedula='', address='', billing_code=None,
                                      current=None, current_phone=''):
    """
    Get-or-create a ``UserProfile`` (role=client) used as the FK target of a
    ``BusinessProposal``. Never sends invitation emails.

    ``nit`` and ``billing_code`` are the billing identity the collection-account
    flow needs; they are set on creation and, when the client already exists,
    only used to fill blanks — a stored value is never overwritten here.
    ``billing_code`` must arrive normalized (see
    ``accounts.services.billing_code``) and is persisted as ``None`` when empty,
    never ``''``: the column is unique, so ``''`` would collide across clients.

    ``name`` is only given to a client shown with neither a name nor a company:
    whoever is typed next to the email of a known client does not rename it.

    Resolution order:
    1. If ``email`` is non-empty:
        a. Match an existing ``User`` (case-insensitive on ``email`` then
           ``username``). Reuse the linked client profile, or create one if
           the user has none yet.
        b. If the matched user is an admin, log a warning and fall through
           to placeholder creation (admin accounts are never hijacked).
        c. Otherwise create a fresh ``User`` + ``UserProfile``.
    2. If no client came out of the email, ``current`` (the client the
       proposal already has) stays. A name alone never moves a proposal.
    3. Otherwise create a placeholder profile via 2-step save.

    ``current_phone`` is the phone written on that proposal. The JSON tab sends
    it when the JSON has none, so nobody but ``current`` is given that number.

    Returns the resolved ``UserProfile`` instance.
    """
    normalized = (email or '').strip().lower()
    first_name, last_name = _split_name(name)
    company = (company or '').strip()
    phone = (phone or '').strip()[:30]
    repeats_current = current is not None and _comparable(phone) == _comparable(current_phone)
    phone_for_others = '' if repeats_current else phone
    nit = (nit or '').strip()[:32]
    cedula = (cedula or '').strip()[:20]
    address = (address or '').strip()[:512]
    billing_code = billing_code or None

    if normalized:
        existing_user = _resolve_existing_user(normalized)
        if existing_user is not None:
            existing_profile = UserProfile.objects.filter(user=existing_user).first()
            if existing_profile is None:
                # Bare User with no profile — adopt as client.
                profile = UserProfile.objects.create(
                    user=existing_user,
                    role=UserProfile.ROLE_CLIENT,
                    is_onboarded=False,
                    company_name=company,
                    phone=phone_for_others,
                    nit=nit,
                    cedula=cedula,
                    address=address,
                    billing_code=billing_code,
                )
                _maybe_fill_user_names(existing_user, first_name, last_name)
                return profile
            if existing_profile.role == UserProfile.ROLE_CLIENT:
                # Reuse — opportunistically fill missing fields. The name goes first:
                # a client already shown by its company is not renamed, and a company
                # that arrives in this same call must not count as one it had.
                if not existing_profile.company_name:
                    _maybe_fill_user_names(existing_user, first_name, last_name)
                _fill_missing_fields(
                    existing_profile, company=company,
                    phone=phone if existing_profile == current else phone_for_others,
                    nit=nit, cedula=cedula, address=address, billing_code=billing_code,
                )
                return existing_profile
            logger.warning(
                'proposal_client_service: refusing to reuse non-client user '
                '(id=%s email=%s role=%s); generating placeholder.',
                existing_user.pk, normalized, existing_profile.role,
            )
            # Fall through to placeholder.
        else:
            # No matching user — create a fresh shell + profile from this email.
            user = _create_user_shell(
                username=normalized,
                email=normalized,
                first_name=first_name,
                last_name=last_name,
            )
            profile = UserProfile.objects.create(
                user=user,
                role=UserProfile.ROLE_CLIENT,
                is_onboarded=False,
                company_name=company,
                phone=phone_for_others,
                nit=nit,
                cedula=cedula,
                address=address,
                billing_code=billing_code,
            )
            return profile

    if current is not None:
        _fill_missing_fields(
            current, company=company, phone=phone,
            nit=nit, cedula=cedula, address=address, billing_code=billing_code,
        )
        return current

    # Empty email or admin collision → placeholder.
    return _create_placeholder_profile(
        first_name=first_name,
        last_name=last_name,
        company=company,
        phone=phone,
        nit=nit,
        cedula=cedula,
        address=address,
        billing_code=billing_code,
    )


class ClientEmailTaken(ValueError):
    """The email typed for a new client already has an account.

    ``client`` is the profile that has it, or ``None`` when it is a team account.
    """

    def __init__(self, message, *, client=None):
        super().__init__(message)
        self.client = client


def _email_taken(owner):
    """Say whose email it is, and what to do about it."""
    if owner.role != UserProfile.ROLE_CLIENT:
        return ClientEmailTaken('Ese correo es de una cuenta del equipo. Escribe otro o deja el campo vacío.')
    name = build_client_display_name(owner)
    if owner.archived_at is not None:
        message = f'Ese correo ya es de «{name}», un cliente archivado. Desarchívalo en Clientes para usarlo.'
    else:
        message = f'Ese correo ya es de «{name}». Búscalo en la lista de clientes para usarlo.'
    return ClientEmailTaken(message, client=owner)


def create_standalone_client(*, email='', **identity):
    """Create a client asked for as new: the panel form, the assistant and the edit of a proposal.

    ``get_or_create_client_for_proposal`` reuses whoever has the email, which is
    right while a proposal is being created. Here it would drop the name, phone
    and company just typed and still answer "created", so a taken email is
    refused with ``ClientEmailTaken`` and nothing is saved.
    """
    normalized = (email or '').strip().lower()
    user = _resolve_existing_user(normalized) if normalized else None
    owner = UserProfile.objects.select_related('user').filter(user=user).first() if user else None
    if owner is not None:
        raise _email_taken(owner)
    return get_or_create_client_for_proposal(email=email, **identity)


def _create_placeholder_profile(*, first_name, last_name, company, phone,
                                nit='', cedula='', address='', billing_code=None):
    """Two-step save to embed the new profile id in the placeholder email."""
    temp_token = secrets.token_hex(8)
    temp_username = f'pending_{temp_token}'
    temp_email = f'{temp_username}{UserProfile.PLACEHOLDER_EMAIL_DOMAIN}'

    user = _create_user_shell(
        username=temp_username,
        email=temp_email,
        first_name=first_name,
        last_name=last_name,
    )
    profile = UserProfile.objects.create(
        user=user,
        role=UserProfile.ROLE_CLIENT,
        is_onboarded=False,
        company_name=company,
        phone=phone,
        nit=nit,
        cedula=cedula,
        address=address,
        billing_code=billing_code,
    )

    final_username = f'cliente_{profile.pk}'
    final_email = generate_placeholder_email(profile.pk)
    user.username = final_username
    user.email = final_email
    user.save(update_fields=['username', 'email'])
    return profile


def _fill_missing_fields(profile, *, company, phone, nit='', cedula='', address='', billing_code=None):
    """Fill empty profile fields without overwriting existing data."""
    dirty = []
    if company and not profile.company_name:
        profile.company_name = company
        dirty.append('company_name')
    if phone and not profile.phone:
        profile.phone = phone
        dirty.append('phone')
    if nit and not profile.nit:
        profile.nit = nit
        dirty.append('nit')
    if cedula and not profile.cedula:
        profile.cedula = cedula
        dirty.append('cedula')
    if address and not profile.address:
        profile.address = address
        dirty.append('address')
    if billing_code and not profile.billing_code:
        profile.billing_code = billing_code
        dirty.append('billing_code')
    if dirty:
        dirty.append('updated_at')
        profile.save(update_fields=dirty)


def _maybe_fill_user_names(user, first_name, last_name):
    """Name a User that has no name at all.

    One that has a name keeps it as it is: adding the missing half of another
    name would show a client that does not exist.
    """
    if not first_name or user.get_full_name().strip():
        return
    user.first_name = first_name
    user.last_name = last_name
    user.save(update_fields=['first_name', 'last_name'])


@transaction.atomic
@historical_write
def update_client_profile(profile, *, name=None, email=None, phone=None,
                          company=None, nit=None, cedula=None, address=None,
                          billing_code=None):
    """
    Update the canonical client identity (User + UserProfile) and cascade
    the new values to all linked proposals' snapshots.

    Any argument left as ``None`` is preserved. Pass an empty string to
    explicitly clear a field.

    The archive state is deliberately NOT here: archiving a client suspends
    its projects and cancels their future billing, so it belongs to
    ``accounts.services.client_archive_service``, which previews that impact
    first. Letting an identity edit carry ``is_archived`` would archive a
    client through the ordinary save button, with no preview and no audit row.
    """
    user = profile.user
    user_dirty = []
    profile_dirty = []

    if name is not None:
        first_name, last_name = _split_name(name)
        if user.first_name != first_name:
            user.first_name = first_name
            user_dirty.append('first_name')
        if user.last_name != last_name:
            user.last_name = last_name
            user_dirty.append('last_name')

    if email is not None:
        normalized = email.strip().lower()
        if normalized and normalized != (user.email or '').lower():
            # Guard against hijacking another existing user.
            collision = (
                User.objects
                .filter(Q(email__iexact=normalized) | Q(username__iexact=normalized))
                .exclude(pk=user.pk)
                .first()
            )
            if collision is not None:
                raise ValueError(
                    f'Otro usuario ya está usando el email {normalized}.'
                )
            user.email = normalized
            user.username = normalized[:150]
            user_dirty.extend(['email', 'username'])
        elif not normalized and user.email and not (user.email or '').endswith(UserProfile.PLACEHOLDER_EMAIL_DOMAIN):
            # Caller explicitly cleared the email — fall back to placeholder.
            user.email = generate_placeholder_email(profile.pk)
            user.username = f'cliente_{profile.pk}'
            user_dirty.extend(['email', 'username'])

    if phone is not None:
        if profile.phone != phone[:30]:
            profile.phone = phone[:30]
            profile_dirty.append('phone')

    if company is not None:
        if profile.company_name != company:
            profile.company_name = company
            profile_dirty.append('company_name')

    for field, value in (('nit', nit), ('cedula', cedula), ('address', address),
                         ('billing_code', billing_code)):
        if value is None:
            continue
        value = (value or '').strip()
        if field == 'billing_code':
            value = value or None
        if getattr(profile, field) != value:
            setattr(profile, field, value)
            profile_dirty.append(field)

    snapshot_dirty = bool(user_dirty) or any(
        field in ('phone', 'company_name') for field in profile_dirty
    )

    if user_dirty:
        user.save(update_fields=user_dirty)
    if profile_dirty:
        profile_dirty.append('updated_at')
        profile.save(update_fields=profile_dirty)

    if snapshot_dirty:
        sync_snapshot_for_profile(profile)

    return profile


def client_snapshot_updates(profile):
    """Business values a client's linked proposal and diagnostic copies receive."""
    from content.models import BusinessProposal
    from content.models.web_app_diagnostic import WebAppDiagnostic

    user = profile.user
    common = {'client_name': build_client_display_name(profile), 'client_phone': profile.phone}
    if user.email and not user.email.endswith(UserProfile.PLACEHOLDER_EMAIL_DOMAIN):
        common['client_email'] = user.email
    return ((BusinessProposal, common),
            (WebAppDiagnostic, {**common, 'client_company': profile.company_name or ''}))


def sync_snapshot_for_profile(profile):
    """Mirror the client identity onto every linked BusinessProposal /
    WebAppDiagnostic snapshot in a single bulk UPDATE per model.

    Raw bulk update: bypasses auto_now and per-row signals on purpose.
    Idempotent — safe to call repeatedly.

    The ``client_email`` snapshot is only overwritten when the linked user
    has a real (non-placeholder) email. This preserves the admin-typed
    ``client_email`` on the proposal when the linked profile is a placeholder
    (e.g. admin-account collision), so client-facing emails can still be sent.
    """
    from django.utils import timezone

    now = timezone.now()
    for model, values in client_snapshot_updates(profile):
        model.objects.filter(client=profile).update(**values, updated_at=now)


def sync_snapshot(proposal):
    """
    Mirror the canonical client identity onto the legacy snapshot fields of
    a single proposal. Called from serializers right after assigning
    ``proposal.client``. Saves the proposal in-place.

    The ``client_email`` snapshot is only overwritten when the linked user
    has a real (non-placeholder) email — otherwise the typed ``client_email``
    set by the caller is preserved so the proposal can still be emailed.
    """
    profile = proposal.client
    if profile is None:
        return proposal
    user = profile.user
    proposal.client_name = build_client_display_name(profile)
    proposal.client_phone = profile.phone or ''
    update_fields = ['client_name', 'client_phone']
    if user.email and not user.email.endswith(UserProfile.PLACEHOLDER_EMAIL_DOMAIN):
        proposal.client_email = user.email
        update_fields.append('client_email')
    proposal.save(update_fields=update_fields)
    return proposal


def _same_name(one, other):
    return (one or '').strip().casefold() == (other or '').strip().casefold()


def follow_client_in_greeting(proposal, previous_client_id, previous_name):
    """
    Address the greeting to the client a proposal was just handed to.

    The greeting section keeps its own copy of the name, and that copy is what
    the public page and the PDF show. It follows the new client only while it
    still says ``previous_name``: any other text was written on purpose.

    Returns the text left in place when it names someone else, so the caller
    can tell the operator, or '' when there is nothing to review.
    """
    if proposal.client_id == previous_client_id:
        return ''
    greeting = proposal.sections.filter(section_type='greeting').first()
    if greeting is None:
        return ''
    written = str((greeting.content_json or {}).get('clientName') or '').strip()
    # A blank greeting already shows the client of the proposal.
    if not written or _same_name(written, proposal.client_name):
        return ''
    if not _same_name(written, previous_name):
        return written
    greeting.content_json = {**greeting.content_json, 'clientName': proposal.client_name}
    greeting.save(update_fields=['content_json'])
    return ''


def sync_diagnostic_snapshot(diagnostic):
    """
    Mirror the canonical client identity onto the snapshot fields of a
    single diagnostic. Called from serializers right after reassigning
    ``diagnostic.client``. Saves the diagnostic in-place.

    Same email rule as ``sync_snapshot``: the ``client_email`` snapshot is
    only overwritten when the linked user has a real (non-placeholder)
    email — otherwise the typed ``client_email`` is preserved.
    """
    profile = diagnostic.client
    if profile is None:
        return diagnostic
    user = profile.user
    diagnostic.client_name = build_client_display_name(profile)
    diagnostic.client_phone = profile.phone or ''
    diagnostic.client_company = profile.company_name or ''
    update_fields = ['client_name', 'client_phone', 'client_company']
    if user.email and not user.email.endswith(UserProfile.PLACEHOLDER_EMAIL_DOMAIN):
        diagnostic.client_email = user.email
        update_fields.append('client_email')
    diagnostic.save(update_fields=update_fields)
    return diagnostic


@transaction.atomic
def delete_orphan_client(profile):
    """
    Delete a client profile (and its underlying ``User``) **only** if nothing
    would stop deleting its user: no proposals, no platform projects, no
    diagnostics, no accounting incomes, no hostings, no communication threads
    and no other protected relation. Raises ``ValueError`` with a
    machine-readable code otherwise.

    Error codes, checked in this order:
        - ``client_has_proposals``: linked to one or more BusinessProposals.
        - ``client_has_projects``: linked to one or more platform Projects
          (which transitively cover deliverables, requirements, etc.).
        - ``client_has_diagnostics``: linked to one or more WebAppDiagnostics.
        - ``client_has_incomes``: linked to one or more IncomeRecords. The
          FK is PROTECT, so the DB would refuse anyway — this raises the
          actionable error before that happens.
        - ``client_has_hostings``: linked to one or more HostingRecords,
          same PROTECT rationale.
        - ``client_has_communications``: linked to one or more client
          conversation threads. The registry is an audit trail and is never
          removed as a side effect of deleting a client.
        - ``client_has_protected_references``: any other row whose relation
          would make Django refuse the delete (communication folders,
          financing agreements, retained project contexts, delivery records…).
          Raised as ``ClientDeletionBlocked``, whose ``relations`` maps each
          relation to its row count.

    Relations that are ``SET_NULL`` (documents, folders, email logs, secure
    links) never block: the delete leaves those rows without a client, by
    design.
    """
    proposals_count = profile.proposals.count()
    if proposals_count > 0:
        raise ValueError(f'client_has_proposals:{proposals_count}')

    projects_count = profile.user.projects.count()
    if projects_count > 0:
        raise ValueError(f'client_has_projects:{projects_count}')

    diagnostics_count = profile.web_app_diagnostics.count()
    if diagnostics_count > 0:
        raise ValueError(f'client_has_diagnostics:{diagnostics_count}')

    incomes_count = profile.income_records.count()
    if incomes_count > 0:
        raise ValueError(f'client_has_incomes:{incomes_count}')

    hostings_count = profile.hosting_records.count()
    if hostings_count > 0:
        raise ValueError(f'client_has_hostings:{hostings_count}')

    communications_count = profile.communication_threads.count()
    if communications_count > 0:
        raise ValueError(f'client_has_communications:{communications_count}')

    relations = client_deletion.blocker_counts(profile.user_id)
    if relations:
        raise client_deletion.ClientDeletionBlocked(relations)

    # One delete: the profile goes with its user in cascade, and the Collector
    # checks every protected relation before removing anything. Deleting the
    # profile first let its post_delete signal erase the avatar and cover even
    # when the user's delete then failed and the rows were rolled back.
    profile.user.delete()
