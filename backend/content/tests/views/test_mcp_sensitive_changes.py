"""Before the assistant moves a login email, a hidden copy, a bank account or a price, it shows the change and waits."""
from copy import deepcopy
from decimal import Decimal
from types import SimpleNamespace

import pytest
from accounts.services import proposal_client_service

from content.mcp.connectors import TOOLS_BY_SLUG
from content.mcp.sensitive_changes import SENSITIVE_CHANGES
from content.models import (
    BusinessProposal,
    EmailCopyRecipient,
    HostingRecord,
    HourPackage,
    HourPackageSettings,
    McpConnector,
    ProposalSection,
)
from content.services import diagnostic_service

pytestmark = pytest.mark.django_db

CONTRACT = {
    'client_cedula': '900', 'contractor_nit': '901',
    'bank_name': 'Bancolombia', 'bank_account_type': 'Ahorros', 'bank_account_number': '111',
}
INVESTMENT = {
    'introText': 'Hola', 'totalInvestment': '$1.000.000', 'currency': 'COP',
    'paymentOptions': [{'label': '40% al firmar', 'description': '$400.000 COP'}],
    'modules': [{'id': 'chat', 'name': 'Chat', 'price': 100}],
}


def _investment(**changes):
    return {**deepcopy(INVESTMENT), **changes}


@pytest.fixture
def call(api_client, db):
    """Call a tool through the public address of its connector."""
    urls = {}

    def _call(name, arguments, slug='commercial'):
        if slug not in urls:
            connector, _ = McpConnector.objects.get_or_create(slug=slug, defaults={'name': slug})
            connector.is_active = True
            connector.save(update_fields=['is_active'])
            urls[slug] = f'/api/mcp/{slug}/{connector.generate_token()}/'
        response = api_client.post(urls[slug], {
            'jsonrpc': '2.0', 'id': 1, 'method': 'tools/call',
            'params': {'name': name, 'arguments': arguments},
        }, format='json')
        return response.data['result']['structuredContent']

    return _call


@pytest.fixture
def data(db):
    client = proposal_client_service.get_or_create_client_for_proposal(
        name='Ana Ruiz', email='ana@acme.co', phone='', company='Acme',
    )
    proposal = BusinessProposal.objects.create(
        title='Portal', client=client, client_name='Ana Ruiz', client_email='ana@acme.co',
        total_investment=Decimal('1000000'), status='negotiating', contract_params=dict(CONTRACT),
    )
    diagnostic = diagnostic_service.create_diagnostic(client=client, title='Revisión')
    diagnostic.investment_amount = Decimal('500000')
    diagnostic.save(update_fields=['investment_amount'])
    added = ProposalSection.objects.create(
        proposal=proposal, section_type='value_added_modules', title='Valor agregado', order=1,
        content_json={'intro': 'Hola', 'module_ids': ['chat'], 'conditions': {'chat': {'min_price_cop': 6000000}}},
    )
    prices = HourPackageSettings.load()
    prices.xs_price_cop = Decimal('50000')
    prices.save(update_fields=['xs_price_cop'])
    return SimpleNamespace(
        client=client, proposal=proposal, diagnostic=diagnostic, prices=prices, added=added,
        section=ProposalSection.objects.create(
            proposal=proposal, section_type='investment', title='Inversión',
            content_json=_investment(modules=[*INVESTMENT['modules'], {'name': 'Blog', 'price': None}]),
        ),
        package=HourPackage.objects.create(
            name_es='Ágil', name_en='Agile', pricing_model='requirements', nationality='COL', xs_count=1,
        ),
        hosting=HostingRecord.objects.create(
            client=client, client_name='Ana Ruiz', monthly_value=Decimal('100000'), payment_per_cycle=Decimal('300000'),
        ),
        copy=EmailCopyRecipient.objects.create(email='copia@acme.co', families=['proposals']),
    )


def _fresh(row, field):
    return getattr(type(row).objects.get(pk=row.pk), field)


def _json(data, **changes):
    return {
        'proposal_id': data.proposal.pk, 'title': 'Portal', 'client_name': 'Ana Ruiz', 'client_id': data.client.pk,
        'total_investment': '1000000', 'sections': {'general': {'clientName': 'Ana Ruiz'}}, **changes,
    }


def _login(data):
    return type(data.client).objects.get(pk=data.client.pk).user.email


def _total(data):
    return _fresh(data.proposal, 'total_investment')


# name: (connector, tool, arguments, before and after in the preview, how to read it, value once confirmed)
CHANGES = {
    'login': (
        'commercial', 'update_client', lambda d: {'client_id': d.client.pk, 'email': ' Nueva@acme.co '},
        ('ana@acme.co', 'nueva@acme.co'), _login, 'nueva@acme.co',
    ),
    'login-from-a-proposal': (
        'commercial', 'update_proposal_settings',
        lambda d: {'proposal_id': d.proposal.pk, 'client_email': 'nueva@acme.co', 'propagate_client_updates': True},
        ('ana@acme.co', 'nueva@acme.co'), _login, 'nueva@acme.co',
    ),
    'login-from-a-diagnostic': (
        'commercial', 'update_diagnostic',
        lambda d: {'diagnostic_id': d.diagnostic.pk, 'client_email': 'nueva@acme.co', 'propagate_client_updates': True},
        ('ana@acme.co', 'nueva@acme.co'), _login, 'nueva@acme.co',
    ),
    'proposal-total': (
        'commercial', 'update_proposal_settings',
        lambda d: {'proposal_id': d.proposal.pk, 'total_investment': '2000000'},
        ('1000000.00', '2000000.00'), _total, Decimal('2000000'),
    ),
    'proposal-total-inside-data': (
        'commercial', 'update_proposal_settings',
        lambda d: {'proposal_id': d.proposal.pk, 'data': {'total_investment': '2000000'}},
        ('1000000.00', '2000000.00'), _total, Decimal('2000000'),
    ),
    'proposal-json': (
        'commercial', 'update_proposal', lambda d: _json(d, total_investment='2000000'),
        ('1000000.00', '2000000.00'), _total, Decimal('2000000'),
    ),
    'proposal-json-without-its-total': (
        'commercial', 'update_proposal_from_json',
        lambda d: {key: value for key, value in _json(d).items() if key != 'total_investment'},
        ('1000000.00', '0'), _total, Decimal('0'),
    ),
    'section-price': (
        'commercial', 'update_proposal_section',
        lambda d: {'section_id': d.section.pk, 'content_json': _investment(modules=[{'name': 'Chat', 'price': 250}])},
        ('100', '250'), lambda d: _fresh(d.section, 'content_json')['modules'][0]['price'], 250,
    ),
    'bank-account': (
        'commercial', 'update_proposal_contract',
        lambda d: {'proposal_id': d.proposal.pk, 'contract_params': {'bank_account_number': '222'}},
        ('Bancolombia · Ahorros · 111', 'Bancolombia · Ahorros · 222'),
        lambda d: _fresh(d.proposal, 'contract_params')['bank_account_number'], '222',
    ),
    'diagnostic-price': (
        'commercial', 'update_diagnostic',
        lambda d: {'diagnostic_id': d.diagnostic.pk, 'investment_amount': 700000},
        ('500000.00', '700000.00'), lambda d: _fresh(d.diagnostic, 'investment_amount'), Decimal('700000'),
    ),
    'package-discount': (
        'commercial', 'update_hour_package', lambda d: {'package_id': d.package.pk, 'discount_percent': 10},
        ('50000 COP, con 0 % de descuento sobre 50000', '45000 COP, con 10 % de descuento sobre 50000'),
        lambda d: _fresh(d.package, 'discount_percent'), 10,
    ),
    'requirement-price': (
        'commercial', 'update_hour_package_settings', lambda d: {'xs_price_cop': '60000'},
        ('50000.00', '60000.00'), lambda d: _fresh(d.prices, 'xs_price_cop'), Decimal('60000'),
    ),
    'hosting-price': (
        'accounting', 'update_hosting', lambda d: {'record_id': d.hosting.pk, 'monthly_value': 120000},
        ('100000.00', '120000.00'), lambda d: _fresh(d.hosting, 'monthly_value'), Decimal('120000'),
    ),
    'more-hidden-copies': (
        'communications', 'update_email_copy_recipient',
        lambda d: {'recipient_id': d.copy.pk, 'families': ['proposals', 'security']},
        ('copia@acme.co: recibe copia oculta de Propuestas',
         'copia@acme.co: recibe copia oculta de Propuestas, Seguridad y acceso'),
        lambda d: _fresh(d.copy, 'families'), ['proposals', 'security'],
    ),
    'new-hidden-copy': (
        'communications', 'create_email_copy_recipient',
        lambda d: {'email': 'otra@acme.co', 'families': ['security']},
        ('Sin valor', 'otra@acme.co: recibe copia oculta de Seguridad y acceso'),
        lambda d: EmailCopyRecipient.objects.filter(email='otra@acme.co').count(), 1,
    ),
}
# name: (connector, tool, arguments, how to read it, value after the only call)
HARMLESS = {
    'client-phone': (
        'commercial', 'update_client', lambda d: {'client_id': d.client.pk, 'phone': '300'},
        lambda d: _fresh(d.client, 'phone'), '300',
    ),
    'client-same-email': (
        'commercial', 'update_client', lambda d: {'client_id': d.client.pk, 'email': 'ANA@acme.co', 'company': 'Otra'},
        lambda d: (_login(d), _fresh(d.client, 'company_name')), ('ana@acme.co', 'Otra'),
    ),
    'proposal-title': (
        'commercial', 'update_proposal_settings',
        lambda d: {'proposal_id': d.proposal.pk, 'title': 'Otro', 'total_investment': '1000000.00'},
        lambda d: _fresh(d.proposal, 'title'), 'Otro',
    ),
    'proposal-own-email': (
        'commercial', 'update_proposal_settings',
        lambda d: {'proposal_id': d.proposal.pk, 'client_email': 'otra@acme.co'},
        lambda d: (_login(d), _fresh(d.proposal, 'client_email')), ('ana@acme.co', 'otra@acme.co'),
    ),
    'proposal-json': (
        'commercial', 'update_proposal', lambda d: _json(d, title='Otro'),
        lambda d: _fresh(d.proposal, 'title'), 'Otro',
    ),
    'proposal-json-keeps-the-minimums-it-leaves-out': (
        'commercial', 'update_proposal',
        lambda d: _json(d, sections={
            'general': {'clientName': 'Ana Ruiz'}, 'valueAddedModules': {'intro': 'Otra', 'module_ids': ['chat']},
        }),
        lambda d: _fresh(d.added, 'content_json'),
        {'intro': 'Otra', 'module_ids': ['chat'], 'conditions': {'chat': {'min_price_cop': 6000000}}},
    ),
    'section-text': (
        'commercial', 'update_proposal_section',
        lambda d: {'section_id': d.section.pk, 'content_json': _investment(introText='Otra', modules=[
            {'name': 'Chat', 'price': '100.0'}, {'name': 'Blog'},
        ])},
        lambda d: _fresh(d.section, 'content_json')['introText'], 'Otra',
    ),
    'contract-city': (
        'commercial', 'update_proposal_contract',
        lambda d: {'proposal_id': d.proposal.pk, 'contract_params': {'contract_city': 'Bogotá'}},
        lambda d: _fresh(d.proposal, 'contract_params')['contract_city'], 'Bogotá',
    ),
    'diagnostic-title': (
        'commercial', 'update_diagnostic', lambda d: {'diagnostic_id': d.diagnostic.pk, 'title': 'Otro'},
        lambda d: _fresh(d.diagnostic, 'title'), 'Otro',
    ),
    'package-note': (
        'commercial', 'update_hour_package', lambda d: {'package_id': d.package.pk, 'note_es': 'Otra'},
        lambda d: _fresh(d.package, 'note_es'), 'Otra',
    ),
    'requirement-view': (
        'commercial', 'update_hour_package_settings', lambda d: {'default_view_mode': 'cards'},
        lambda d: _fresh(d.prices, 'default_view_mode'), 'cards',
    ),
    'hosting-note': (
        'accounting', 'update_hosting', lambda d: {'record_id': d.hosting.pk, 'notes': 'Otra'},
        lambda d: _fresh(d.hosting, 'notes'), 'Otra',
    ),
    'paused-copy': (
        'communications', 'update_email_copy_recipient', lambda d: {'recipient_id': d.copy.pk, 'is_active': False},
        lambda d: _fresh(d.copy, 'is_active'), False,
    ),
}


@pytest.mark.parametrize('case', CHANGES)
def test_a_sensitive_change_is_shown_and_waits_for_its_confirmation(call, data, case):
    # Bug caught: the assistant changes it in one step, or the preview hides what was there before.
    slug, tool, arguments, shown, read, saved = CHANGES[case]
    before = read(data)

    preview = call(tool, arguments(data), slug)

    assert [(row['before'], row['after']) for row in preview['impact']['changes']] == [shown]
    assert read(data) == before != saved

    call('confirm_action', {'confirmation_id': preview['confirmation_id']}, slug)

    assert read(data) == saved


@pytest.mark.parametrize('case', HARMLESS)
def test_any_other_edit_still_runs_in_one_step(call, data, case):
    # Bug caught: every edit of the team asks for a confirmation, or the same amount written otherwise counts as new.
    slug, tool, arguments, read, saved = HARMLESS[case]

    result = call(tool, arguments(data), slug)

    assert 'confirmation_required' not in result, result
    assert read(data) == saved, result


def test_a_change_confirmed_late_does_not_overwrite_a_newer_price(call, data):
    # Bug caught: confirming applies the old request over a price that someone else moved after the preview.
    preview = call('update_proposal_settings', {'proposal_id': data.proposal.pk, 'total_investment': '2000000'})
    BusinessProposal.objects.filter(pk=data.proposal.pk).update(total_investment=Decimal('3000000'))

    confirmed = call('confirm_action', {'confirmation_id': preview['confirmation_id']})

    assert confirmed['error']['code'] == 'STALE_VERSION'
    assert _total(data) == Decimal('3000000')


def test_an_amount_that_is_not_a_number_answers_its_error_without_a_preview(call, data):
    # Bug caught: a rejected call offers a confirmation for something that can never be applied.
    result = call('update_proposal_settings', {'proposal_id': data.proposal.pk, 'total_investment': 'mucho'})

    assert result['error']['code']
    assert 'confirmation_id' not in result
    assert _total(data) == Decimal('1000000')


@pytest.mark.parametrize('clause, shown', [
    ('Los pagos van a la cuenta Bancolombia Ahorros No. {}.', 'Los pagos van a la cuenta Bancolombia Ahorros No. {}.'),
    ('- Banco: Bancolombia\n- Tipo: Ahorros\n- Número: {}', '- Banco: Bancolombia / - Tipo: Ahorros / - Número: {}'),
], ids=['sentence', 'list'])
def test_the_account_written_in_a_custom_contract_is_shown(call, data, clause, shown):
    # Bug caught: a contract with its own text changes the account without touching the bank fields.
    text = f'{clause}\n\nSe pagan $1.500.000 en {{}} meses.'
    data.proposal.contract_params = {
        **CONTRACT, 'contract_source': 'custom', 'custom_contract_markdown': text.format('123456789', 3),
    }
    data.proposal.save(update_fields=['contract_params'])

    def edit(number, months):
        return call('update_proposal_contract', {'proposal_id': data.proposal.pk, 'contract_params': {
            'custom_contract_markdown': text.format(number, months),
        }})

    assert 'confirmation_required' not in edit('123456789', 6)
    change, = edit('987654321', 6)['impact']['changes']
    assert (change['before'], change['after']) == (shown.format('123456789'), shown.format('987654321'))


def test_the_confirmation_of_a_negotiation_shows_its_new_account(call, data):
    # Bug caught: a tool that always asked keeps its preview without saying that the account changes.
    preview = call('save_proposal_contract_negotiation', {
        'proposal_id': data.proposal.pk, 'contract_params': {'bank_account_number': '222'},
    })

    assert preview['impact']['summary']
    assert [row['after'] for row in preview['impact']['changes']] == ['Bancolombia · Ahorros · 222']


def test_the_import_shows_the_prices_inside_the_sections(call, data):
    # Bug caught: the JSON import keeps the total and changes what the client reads in the investment section.
    preview = call('update_proposal', _json(data, sections={
        'general': {'clientName': 'Ana Ruiz'},
        'investment': _investment(paymentOptions=[{'label': '100% al firmar', 'description': '$1.000.000 COP'}]),
    }))

    change, = preview['impact']['changes']
    assert change['field'] == 'Formas de pago'
    assert (change['before'], change['after']) == ('40% al firmar: $400.000 COP', '100% al firmar: $1.000.000 COP')


@pytest.fixture
def requirements(data):
    """The requirements of the same proposal: saving them writes the amounts of its investment again."""
    return ProposalSection.objects.create(
        proposal=data.proposal, section_type='functional_requirements', title='Requerimientos', order=2,
        content_json={'intro': 'Hola', 'groups': []},
    )


def _write_investment(data, total, payment):
    data.section.content_json = _investment(
        totalInvestment=total, paymentOptions=[{'label': '40% al firmar', 'description': payment}],
    )
    data.section.save(update_fields=['content_json'])


def _first_payment(data):
    return _fresh(data.section, 'content_json')['paymentOptions'][0]['description']


@pytest.mark.parametrize('edit, saved', [
    ({'content_json': {'intro': 'Otra', 'groups': []}}, ('Requerimientos', 'Otra')),
    ({'title': 'Alcance'}, ('Alcance', 'Hola')),
], ids=['content', 'title'])
def test_editing_the_requirements_shows_what_it_rewrites_in_the_investment(call, data, requirements, edit, saved):
    # Bug caught: an amount rounded by hand changes in the investment while the assistant edits the requirements.
    _write_investment(data, '$1.000.000', '$410.000 COP')

    preview = call('update_proposal_section', {'section_id': requirements.pk, **edit})

    changes = preview.get('impact', {}).get('changes', [])
    assert [(row['field'], row['before'], row['after']) for row in changes] == [
        ('Formas de pago', '40% al firmar: $410.000 COP', '40% al firmar: $400.000 COP'),
    ]
    assert changes[0]['target'].startswith('Inversión · ')
    assert _first_payment(data) == '$410.000 COP'

    call('confirm_action', {'confirmation_id': preview['confirmation_id']})

    requirements.refresh_from_db()
    assert _first_payment(data) == '$400.000 COP'
    assert (requirements.title, requirements.content_json['intro']) == saved


@pytest.mark.parametrize('total, payment', [
    ('$1.000.000', '$400.000 COP'), ('$1,000,000', '$400,000 COP'),
], ids=['same-text', 'other-separators'])
def test_editing_the_requirements_runs_in_one_step_when_the_amounts_stay(call, data, requirements, total, payment):
    # Bug caught: every edit of the requirements waits for a confirmation that has no new amount to show.
    _write_investment(data, total, payment)

    result = call('update_proposal_section', {
        'section_id': requirements.pk, 'content_json': {'intro': 'Otra', 'groups': []},
    })

    assert 'confirmation_required' not in result, result
    assert _fresh(requirements, 'content_json')['intro'] == 'Otra'
    assert _first_payment(data) == '$400.000 COP'


def test_requirements_that_are_not_valid_answer_their_error_without_a_preview(call, data, requirements):
    # Bug caught: a rejected edit offers a confirmation for amounts that it would never rewrite.
    _write_investment(data, '$1.000.000', '$410.000 COP')

    result = call('update_proposal_section', {'section_id': requirements.pk, 'content_json': {'groups': 'ninguno'}})

    assert result['error']['code']
    assert 'confirmation_id' not in result
    assert _first_payment(data) == '$410.000 COP'


def test_every_guarded_tool_is_published_with_its_confirmation():
    # Bug caught: a renamed tool loses its guard, or one connector publishes it without asking.
    published = [tool for tools in TOOLS_BY_SLUG.values() for tool in tools if tool['name'] in SENSITIVE_CHANGES]

    assert {tool['name'] for tool in published} == set(SENSITIVE_CHANGES)
    assert all(tool['requires_confirmation'] and tool['etag_resolver'] for tool in published)
