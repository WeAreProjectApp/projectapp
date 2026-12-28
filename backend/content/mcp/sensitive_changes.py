"""What an assistant must show, with its value before and after, before it changes it.

Four things: the email a client logs in with, the hidden copies of the emails, the
bank account of a contract and the prices. The tools listed at the end also edit
harmless fields, so each call is compared with what is stored: it waits for a
confirmation only when one of the four would really change.

Every comparison validates with the serializer of the tool itself. A call whose data
is not valid brings no changes here, and the tool answers its own error. What only the
write can refuse, like an email that another user has, is refused when it is confirmed.
"""
from copy import copy, deepcopy
from decimal import Decimal, InvalidOperation
import re

from accounts.models import UserProfile
from accounts.services.proposal_client_service import build_client_display_name
from content.email_copy_families import EMAIL_COPY_FAMILY_CHOICES
from content.mcp.confirmation import canonical_arguments_hash
from content.models import (
    BusinessProposal,
    EmailCopyRecipient,
    HostingRecord,
    HourPackage,
    HourPackageSettings,
    ProposalSection,
    WebAppDiagnostic,
)
from content.serializers.accounting import HostingRecordCreateUpdateSerializer
from content.serializers.client_email_copy import EmailCopyRecipientSerializer
from content.serializers.diagnostic import DiagnosticUpdateSerializer
from content.serializers.hour_packages import HourPackageCreateUpdateSerializer, HourPackageSettingsSerializer
from content.serializers.proposal import (
    SECTION_TYPE_TO_KEY,
    ContractParamsSerializer,
    ProposalFromJSONSerializer,
    ProposalSectionUpdateSerializer,
    ProposalSettingsUpdateSerializer,
)
from content.services import contract_variants
from content.services.proposal_service import merge_value_added_legal_terms, preserve_manual_hour_rate_keys
from content.services.proposal_totals_service import editable_payment_options, manual_investment_update
from content.services.requirement_package_service import normalize_section, priced_package

PROPOSAL_PRICES = {
    'total_investment': 'Inversión total',
    'currency': 'Moneda',
    'discount_percent': 'Descuento (%)',
    'hosting_percent': 'Hosting (% de la inversión)',
    'hosting_discount_quarterly': 'Descuento del hosting trimestral (%)',
    'hosting_discount_semiannual': 'Descuento del hosting semestral (%)',
    'hosting_discount_nine_month': 'Descuento del hosting de 9 meses (%)',
    'nationality': 'Mercado, que fija la moneda y el precio de los paquetes',
}
DIAGNOSTIC_PRICES = {
    'investment_amount': 'Inversión', 'currency': 'Moneda', 'payment_terms': 'Reparto de los pagos',
}
REQUIREMENT_PRICES = {
    'xs_price_cop': 'Precio de un requerimiento XS (COP)',
    's_price_cop': 'Precio de un requerimiento S (COP)',
    'm_price_cop': 'Precio de un requerimiento M (COP)',
    'foreign_multiplier': 'Factor de precio, extranjeros',
    'usa_multiplier': 'Factor de precio, Estados Unidos',
    'base_rate_col': 'Tarifa por hora, Colombia',
    'base_rate_ext': 'Tarifa por hora, extranjeros',
    'base_rate_usa': 'Tarifa por hora, Estados Unidos',
}
HOSTING_PRICES = {
    'monthly_value': 'Valor mensual', 'payment_per_cycle': 'Pago por período',
    'vat_rate': 'IVA (%)', 'payment_modality': 'Cada cuánto se paga',
}
# Keys that carry money inside the free content of a proposal section.
SECTION_PRICES = {
    'totalInvestment': 'Inversión total', 'currency': 'Moneda', 'paymentOptions': 'Formas de pago',
    'price': 'Precio', 'referencePrice': 'Precio de lista', 'totalPrice': 'Precio final',
    'monthlyPrice': 'Precio mensual', 'annualPrice': 'Precio anual',
    'discountPercent': 'Descuento (%)', 'hostingPercent': 'Hosting (% de la inversión)',
    'freeMonths': 'Meses gratis', 'hourlyRate': 'Tarifa por hora', 'manualHourlyRate': 'Tarifa por hora acordada',
    'manualCurrency': 'Moneda de la tarifa acordada',
    'min_price_cop': 'Inversión mínima (COP)', 'min_price_usd': 'Inversión mínima (USD)',
}
SECTION_BLOCKS = {'hostingPlan': 'Plan de hosting', 'conditions': 'Módulos de valor agregado'}
# A custom contract carries its account inside the text.
ACCOUNT_WORD = re.compile(r'cuenta|banc|ahorros|corriente|nequi|daviplata|swift|iban', re.IGNORECASE)
ACCOUNT_NUMBER = re.compile(r'\d(?:[ .-]?\d){5,}|\{bank_')
AMOUNT = re.compile(r'\$\s?\d[\d.,]*')
# $1,000,000 and $1.000.000 are the same amount.
THOUSANDS = re.compile(r'(?<=\d)[.,](?=\d{3}(?!\d))')


# ── Shared pieces ────────────────────────────────────────────────────────────

def _shown(value):
    """Text for whoever reviews the change; an empty value says so."""
    if value in (None, '', [], {}):
        return 'Sin valor'
    if isinstance(value, Decimal):
        return format(value, 'f')
    if isinstance(value, dict):
        return ', '.join(f'{key}: {_shown(item)}' for key, item in value.items())
    if isinstance(value, (list, tuple)):
        return ' / '.join(map(_shown, value))
    return str(value)


def _comparable(value):
    """1000, '1000.00' and Decimal('1000') are the same amount."""
    if value in (None, ''):
        return ''
    if isinstance(value, (dict, list, tuple)):
        return value
    try:
        return Decimal(str(value))
    except InvalidOperation:
        return str(value).strip().lower()


def _change(field, target, before, after):
    return {'field': field, 'target': target, 'before': _shown(before), 'after': _shown(after)}


def _row(queryset, pk):
    """The record a call edits, or ``None``: the tool itself answers for a wrong id."""
    try:
        return queryset.filter(pk=pk).first()
    except (TypeError, ValueError):
        return None


def _payload(tool, arguments):
    """The body the Panel would receive: loose fields win over the ones inside ``data``."""
    operation = tool.get('_panel_operation')
    if operation is None:
        return arguments
    envelope = {'data', 'query', 'if_match', *operation['path_params'], *operation['asset_fields']}
    data = arguments.get('data')
    return {
        **(data if isinstance(data, dict) else {}),
        **{key: value for key, value in arguments.items() if key not in envelope},
    }


def _validated(serializer_class, instance, data):
    """What a partial edit would save; nothing when the tool would reject it."""
    if instance is None:
        return {}
    serializer = serializer_class(instance, data=data, partial=True)
    return serializer.validated_data if serializer.is_valid() else {}


def _field_changes(stored, new, labels, target):
    return [
        _change(label, target, getattr(stored, field), new[field]) for field, label in labels.items()
        if field in new and _comparable(getattr(stored, field)) != _comparable(new[field])
    ]


def _proposal_label(proposal):
    return f'Propuesta {proposal.pk} · {proposal.title}'


# ── The email a client logs in with ──────────────────────────────────────────

def _login_email(profile, email):
    """Same rule as ``update_client_profile``: ``None`` keeps it and an empty text takes it away."""
    if profile is None or email is None:
        return []
    current, email = profile.user.email or '', email.strip().lower()
    if email == current.lower() or (not email and profile.is_email_placeholder):
        return []
    return [_change(
        'Correo con el que entra el cliente', f'Cliente {profile.pk} · {build_client_display_name(profile)}',
        current, email or 'Uno provisorio, que no recibe correos',
    )]


def client_changes(_tool, arguments):
    profile = _row(UserProfile.objects.clients(), arguments.get('client_id'))
    return _login_email(profile, arguments.get('email'))


# ── Hidden copies ────────────────────────────────────────────────────────────

def _copy_state(recipient):
    if recipient is None:
        return None
    families = [label for family, label in EMAIL_COPY_FAMILY_CHOICES if family in recipient.families]
    state = f'recibe copia oculta de {", ".join(families)}' if recipient.is_active else 'en pausa'
    return f'{recipient.email}: {state}'


def copy_changes(tool, arguments):
    creating = tool['name'].startswith('create_')
    recipient = None if creating else _row(EmailCopyRecipient.objects, arguments.get('recipient_id'))
    if recipient is None and not creating:
        return []
    serializer = EmailCopyRecipientSerializer(recipient, data=_payload(tool, arguments), partial=not creating)
    if not serializer.is_valid():
        return []
    edited = EmailCopyRecipient() if creating else copy(recipient)
    for field, value in serializer.validated_data.items():
        setattr(edited, field, value)
    before, after = _copy_state(recipient), _copy_state(edited)
    # Pausing a recipient takes access away, so it needs no confirmation.
    if not creating and (before == after or not edited.is_active):
        return []
    return [_change('Copia oculta de los correos', 'Destinatarios de copia', before, after)]


# ── Bank account of a contract ───────────────────────────────────────────────

def _account_lines(text):
    """The lines of a custom text that carry an account.

    A list spreads the account over several lines, so a number counts when the words of
    an account are in its line or in the 3 before or after it.
    """
    lines = [line.strip() for line in (text or '').splitlines() if line.strip()]
    kept = set()
    for index, line in enumerate(lines):
        if ACCOUNT_NUMBER.search(AMOUNT.sub('', line)):
            around = range(max(index - 3, 0), min(index + 4, len(lines)))
            words = [near for near in around if ACCOUNT_WORD.search(lines[near])]
            kept.update([index, *words] if words else [])
    return [lines[index] for index in sorted(kept)]


def _bank_account(params, spec):
    """The account a contract prints: its own fields, or the lines of a custom text that carry it."""
    if params.get(spec.source_key) == 'custom':
        return ' / '.join(_account_lines(params.get(spec.custom_key)))
    bank, number = params.get('bank_name') or '', params.get('bank_account_number') or ''
    return f"{bank} · {params.get('bank_account_type') or 'Ahorros'} · {number}" if bank or number else ''


def contract_changes(tool, arguments):
    from content.views.proposal import _merged_contract_params

    proposal, payload = _row(BusinessProposal.objects, arguments.get('proposal_id')), _payload(tool, arguments)
    if proposal is None:
        return []
    active, variant = contract_variants.active_variants(proposal), payload.get('variant') or None
    serializer = ContractParamsSerializer(
        data=_merged_contract_params(proposal, payload.get('contract_params', {})),
        context={'modality': contract_variants.modality(proposal), 'variant': variant},
    )
    if (variant and variant not in active) or not serializer.is_valid():
        return []
    changes = []
    for spec in (contract_variants.VARIANTS[key] for key in active):
        before = _bank_account(proposal.contract_params or {}, spec)
        after = _bank_account(serializer.validated_data, spec)
        if before != after:
            changes.append(_change('Cuenta bancaria', f'{spec.label} · {_proposal_label(proposal)}', before, after))
    return changes


# ── Prices ───────────────────────────────────────────────────────────────────

def _section_amounts(content, owner=()):
    """Every amount inside a section, with the item that carries it."""
    if isinstance(content, list):
        for index, row in enumerate(content, 1):
            named = row if isinstance(row, dict) else {}
            name = named.get('name') or named.get('title') or named.get('label') or named.get('packageId') or index
            yield from _section_amounts(row, (*owner, str(name)))
    elif isinstance(content, dict):
        for key, value in content.items():
            if key == 'paymentOptions' and isinstance(value, list):
                yield (*owner, key), [
                    f"{row.get('label', '')}: {row.get('description', '')}" for row in value if isinstance(row, dict)
                ]
            elif key in SECTION_PRICES:
                yield (*owner, key), value
            else:
                block = () if isinstance(value, list) else (SECTION_BLOCKS.get(key, key),)
                yield from _section_amounts(value, (*owner, *block))


def _section_changes(stored, new, target):
    before, after = {}, {}
    for content, amounts in ((stored, before), (new, after)):
        # Two items may share a name: keep the amounts of both. An empty amount is the same as none.
        for path, value in _section_amounts(content):
            if value not in (None, ''):
                amounts.setdefault(path, []).append(value)
    return [
        _change(SECTION_PRICES[path[-1]], ' · '.join((*path[:-1], target)), before.get(path), after.get(path))
        for path in {**before, **after}
        if list(map(_comparable, before.get(path, []))) != list(map(_comparable, after.get(path, [])))
    ]


def _investment_changes(proposal, label):
    """The amounts that saving the requirements writes again in the investment."""
    update = manual_investment_update(proposal)
    if update is None:
        return []
    section, content = update
    return [
        change for change in _section_changes(section.content_json, content, f'{section.title} · {label}')
        if THOUSANDS.sub('', change['before']) != THOUSANDS.sub('', change['after'])
    ]


def section_changes(tool, arguments):
    section = _row(ProposalSection.objects.select_related('proposal'), arguments.get('section_id'))
    if section is None:
        return []
    serializer = ProposalSectionUpdateSerializer(section, data=_payload(tool, arguments), partial=True)
    if not serializer.is_valid():
        return []
    label = _proposal_label(section.proposal)
    content = serializer.validated_data.get('content_json', section.content_json)
    changes = _section_changes(section.content_json, content, f'{section.title} · {label}')
    # Any edit of the requirements does it, even one that only changes their title.
    if section.section_type == ProposalSection.SectionType.FUNCTIONAL_REQUIREMENTS:
        changes += _investment_changes(section.proposal, label)
    return changes


def proposal_json_changes(tool, arguments):
    """The JSON import replaces everything it brings, and a total it leaves out becomes zero."""
    proposal = _row(BusinessProposal.objects, arguments.get('proposal_id'))
    if proposal is None:
        return []
    serializer = ProposalFromJSONSerializer(data=_payload(tool, arguments), context={'proposal': proposal})
    if not serializer.is_valid():
        return []
    new, label = serializer.validated_data, _proposal_label(proposal)
    changes = _field_changes(proposal, new, PROPOSAL_PRICES, label)
    edited = copy(proposal)
    edited.nationality, edited.language = new['nationality'], new['language']
    for section in proposal.sections.all():
        content = new['sections'].get(SECTION_TYPE_TO_KEY.get(section.section_type))
        if content is None:
            continue
        stored = section.content_json or {}
        # What the import keeps from the stored section is not a change.
        if section.section_type == ProposalSection.SectionType.VALUE_ADDED_MODULES:
            content = merge_value_added_legal_terms(content, stored)
        if section.section_type == ProposalSection.SectionType.COMMERCIAL_CONDITIONS:
            content = normalize_section(preserve_manual_hour_rate_keys(content, stored), edited, stored)
        changes += _section_changes(stored, content, f'{section.title} · {label}')
    return changes


def proposal_settings_changes(tool, arguments):
    proposal = _row(BusinessProposal.objects, arguments.get('proposal_id'))
    new = _validated(ProposalSettingsUpdateSerializer, proposal, _payload(tool, arguments))
    if not new:
        return []
    label = _proposal_label(proposal)
    changes = _field_changes(proposal, new, PROPOSAL_PRICES, label)
    percentages = new.get('investment_payment_percentages')
    if percentages is not None:
        section = proposal.sections.filter(section_type=ProposalSection.SectionType.INVESTMENT).first()
        current = [Decimal(match[1].replace(',', '.')) for _, match in editable_payment_options(section.content_json)]
        if current != percentages:
            changes.append(_change('Reparto de los pagos (%)', label, current, percentages))
    # A brand-new client starts with the email that came in: no existing login moves.
    if new.get('propagate_client_updates') and (new.get('client') or not new.get('create_new_client')):
        changes += _login_email(new.get('client') or proposal.client, new.get('client_email') or None)
    return changes


def diagnostic_changes(_tool, arguments):
    diagnostic = _row(WebAppDiagnostic.objects, arguments.get('diagnostic_id'))
    new = _validated(DiagnosticUpdateSerializer, diagnostic, {
        key: value for key, value in arguments.items() if key != 'diagnostic_id'
    })
    if not new:
        return []
    changes = _field_changes(
        diagnostic, new, DIAGNOSTIC_PRICES, f'Diagnóstico {diagnostic.pk} · {diagnostic.title}',
    )
    if new.get('propagate_client_updates'):
        client = new.get('client') or diagnostic.client
        # A reassigned diagnostic first takes the email of its new client, so that login stays.
        if client.pk == diagnostic.client_id or client.is_email_placeholder:
            changes += _login_email(client, new.get('client_email', diagnostic.client_email) or None)
    return changes


def _package_price(package):
    price = priced_package(package)
    return (f"{price['total_price']} {package.currency}, con {package.discount_percent} % de descuento "
            f"sobre {price['reference_price']}")


def hour_package_changes(tool, arguments):
    package = _row(HourPackage.objects, arguments.get('package_id'))
    new = _validated(HourPackageCreateUpdateSerializer, package, _payload(tool, arguments))
    if not new:
        return []
    edited = copy(package)
    for field, value in new.items():
        setattr(edited, field, value)
    before, after = _package_price(package), _package_price(edited)
    return [] if before == after else [
        _change('Precio del paquete', f'Paquete {package.pk} · {package.name_es}', before, after),
    ]


def hour_package_settings_changes(tool, arguments):
    settings = HourPackageSettings.load()
    new = _validated(HourPackageSettingsSerializer, settings, _payload(tool, arguments))
    return _field_changes(settings, new, REQUIREMENT_PRICES, 'Paquetes de requerimientos')


def hosting_changes(_tool, arguments):
    hosting = _row(HostingRecord.objects, arguments.get('record_id'))
    new = _validated(HostingRecordCreateUpdateSerializer, hosting, arguments)
    return _field_changes(hosting, new, HOSTING_PRICES, f'Hosting {hosting.pk} · {hosting.client_name}') if new else []


# ── The rule ─────────────────────────────────────────────────────────────────

LOGIN, COPIES = 'el correo con el que entra un cliente', 'quién recibe copia oculta de los correos'
BANK, PRICE = 'la cuenta bancaria', 'un precio'
SENSITIVE_CHANGES = {
    'update_client': (client_changes, LOGIN),
    'create_email_copy_recipient': (copy_changes, COPIES),
    'update_email_copy_recipient': (copy_changes, COPIES),
    'update_proposal_contract': (contract_changes, BANK),
    'save_proposal_contract_negotiation': (contract_changes, BANK),
    'update_proposal': (proposal_json_changes, PRICE),
    'update_proposal_from_json': (proposal_json_changes, PRICE),
    'update_proposal_section': (section_changes, PRICE),
    'update_proposal_settings': (proposal_settings_changes, f'{PRICE} o {LOGIN}'),
    'update_diagnostic': (diagnostic_changes, f'{PRICE} o {LOGIN}'),
    'update_hour_package': (hour_package_changes, PRICE),
    'update_hour_package_settings': (hour_package_settings_changes, PRICE),
    'update_hosting': (hosting_changes, PRICE),
}


def confirm_sensitive_changes(tool):
    """Make a tool wait for a confirmation when a call moves one of the four, in place.

    The preview lists each change, and confirming fails if the stored value moved in
    between. A tool that always asked keeps asking, and now shows what would change.
    """
    if tool['name'] not in SENSITIVE_CHANGES:
        return
    find, subject = SENSITIVE_CHANGES[tool['name']]
    always_asks, build_impact = tool.get('requires_confirmation'), tool.get('impact_builder')

    def changes(arguments):
        # Some validators complete the payload in place; the tool must receive it as it came.
        return find(tool, deepcopy(arguments))

    def impact(arguments):
        base = build_impact(arguments) if build_impact else {
            'summary': f'Cambia {subject}. Revisa el antes y el después.', 'operation': tool['name'],
        }
        return {**base, 'changes': changes(arguments)}

    tool.update(
        risk='sensitive', requires_confirmation=True, impact_builder=impact,
        etag_resolver=lambda arguments: {'changes': canonical_arguments_hash(changes(arguments))},
    )
    if not always_asks:
        tool['confirmation_predicate'] = lambda arguments: bool(changes(arguments))
        tool['description'] += (
            f' Si cambia {subject}, devuelve el antes y el después y espera confirm_action; lo demás se aplica directo.'
        )
