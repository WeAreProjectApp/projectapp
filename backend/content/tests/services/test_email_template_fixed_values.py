"""Email templates must not carry hand-written dates, day counts or currencies.

A date, a number of days or a currency typed into a template reaches every
recipient as if it were theirs. Those values come from the context; the only
exceptions are fixed rules that are the same for everyone, listed below with
their reason.

For the same reason, the follow-ups of a proposal carry no term, no number of
instalments and no discount: those are agreed on each proposal.
"""
import re
from pathlib import Path

import pytest
from django.template.loader import render_to_string
from django.utils.html import strip_tags

from content.services.email_template_registry import resolve_field_values

BACKEND_DIR = Path(__file__).resolve().parents[3]

FULL_MONTHS = (
    'enero|febrero|marzo|abril|mayo|junio|julio|agosto|'
    'septiembre|setiembre|octubre|noviembre|diciembre'
)
SHORT_MONTHS = 'ene|feb|mar|abr|may|jun|jul|ago|sep|set|oct|nov|dic'

FIXED_VALUE = re.compile(
    r'\d+(?:\s*[–-]\s*\d+)?\s*(?:d[ií]as?|days?)\b'
    rf'|\b\d{{1,2}}\s+(?:de\s+)?(?:{FULL_MONTHS}|{SHORT_MONTHS})\b'
    rf'|\bde\s+(?:{FULL_MONTHS})\b'
    r'|\b(?:0?[1-9]|[12]\d|3[01])/(?:0?[1-9]|1[0-2])/\d{2,4}\b'
    r'|\b20\d\d-\d\d-\d\d\b',
    re.IGNORECASE,
)

SUPPORT_PERIOD = {'60 días'}  # post-delivery support, same for every project
CARD_RULE = {'2 días'}  # team notice: accounting card reminder rule
STATEMENT_RULE = {'8 días'}  # team notice: accounting statement reminder rule
DIGEST_RULES = {'3 días', '5 días'}  # team digest: its follow-up thresholds
STAGE_RULE = {'3 días'}  # team notice: stage overdue reminder frequency

ALLOWED = {
    'content/templates/emails/proposal_finished_client.html': SUPPORT_PERIOD,
    'content/templates/emails/accounting_card_reminder.html': CARD_RULE,
    'content/templates/emails/accounting_card_reminder.txt': CARD_RULE,
    'content/templates/emails/accounting_statement_reminder.html': STATEMENT_RULE,
    'content/templates/emails/accounting_statement_reminder.txt': STATEMENT_RULE,
    'content/templates/emails/daily_pipeline_digest.html': DIGEST_RULES,
    'content/templates/emails/daily_pipeline_digest.txt': DIGEST_RULES,
    'content/templates/emails/proposal_stage_overdue_notification.html': STAGE_RULE,
    'content/templates/emails/proposal_stage_overdue_notification.txt': STAGE_RULE,
}

CURRENCY = re.compile(r'\b(?:COP|USD)\b')
TEMPLATE_TAG = re.compile(r'\{\{.*?\}\}|\{%.*?%\}', re.DOTALL)

# Team notice of an income: incomes are kept in pesos and have no currency of their own.
PESOS_ONLY = {
    'content/templates/emails/income_completion_notice.html',
    'content/templates/emails/income_completion_notice.txt',
}

PROPOSAL_CONTEXT = {
    'client_name': 'Ana',
    'title': 'Sitio web',
    'proposal_url': 'https://example.test/proposal',
    'total_investment': '1.000.000',
    'discounted_investment': '800.000',
    'discount_percent': 20,
    'currency': 'COP',
    'signature_name': 'Equipo',
    'signature_role': 'Proyectos',
}

EXPIRY_EMAILS = ('proposal_reminder', 'proposal_urgency', 'proposal_urgency_no_discount')

ADJUSTED_PROPOSAL = 'Revisamos tus cambios y te escribimos apenas tengamos la propuesta ajustada.'
REPLY_TIME = 'Tu proyecto es importante para nosotros: te respondemos lo más pronto posible.'
PAYMENT_PLAN = 'Podemos revisar contigo un plan de pagos que se ajuste a tu flujo de caja.'
SAME_TOTAL = 'La inversión total no cambia.'

FOLLOW_UPS = {
    'proposal_negotiation_confirmation': ADJUSTED_PROPOSAL,
    'proposal_abandonment_followup': REPLY_TIME,
    'proposal_reengagement': PAYMENT_PLAN,
    'proposal_investment_interest_followup': f'{PAYMENT_PLAN} {SAME_TOTAL}',
}

TERM_OR_OFFER = re.compile(
    r'\d+\s*(?:h|horas?|d[ií]as?|semanas?|cuotas?|%)(?!\w)'
    r'|próximas horas|horario laboral|en 5 min|40/30/30|cuotas|descuento|oferta|letra chica',
    re.IGNORECASE,
)


def words_of(name, suffix, context):
    """What the client reads; in the HTML it starts with the line that the inbox shows next to the subject."""
    body = render_to_string(f'emails/{name}.{suffix}', context)
    return ' '.join(strip_tags(re.sub(r'<head>.*?</head>', '', body, flags=re.DOTALL)).split())


def test_email_templates_carry_only_the_listed_fixed_values():
    found = {}
    for path in sorted(BACKEND_DIR.glob('*/templates/emails/**/*')):
        if not path.is_file():
            continue
        source = path.read_text(encoding='utf-8')
        values = {' '.join(m.group(0).lower().split()) for m in FIXED_VALUE.finditer(source)}
        if values:
            found[path.relative_to(BACKEND_DIR).as_posix()] = values

    assert found == ALLOWED


def test_only_the_emails_of_records_in_pesos_write_a_currency():
    found = set()
    for path in sorted(BACKEND_DIR.glob('*/templates/emails/**/*')):
        if not path.is_file():
            continue
        # What a tag prints is the currency of the record, or its default.
        written = TEMPLATE_TAG.sub('', path.read_text(encoding='utf-8'))
        if CURRENCY.search(written):
            found.add(path.relative_to(BACKEND_DIR).as_posix())

    assert found == PESOS_ONLY


@pytest.mark.parametrize(('days', 'phrase'), [(1, '1 día'), (4, '4 días')])
@pytest.mark.parametrize('suffix', ['html', 'txt'])
@pytest.mark.parametrize('name', EXPIRY_EMAILS)
def test_the_days_left_are_those_of_the_proposal(name, suffix, days, phrase):
    body = render_to_string(f'emails/{name}.{suffix}', {**PROPOSAL_CONTEXT, 'days_remaining': days})

    assert re.search(rf'en {phrase}\b', body)


@pytest.mark.parametrize(('days', 'preheader'), [(1, 'queda 1 día.'), (4, 'quedan 4 días.')])
def test_the_urgency_preheader_counts_the_days_left(days, preheader):
    body = render_to_string(
        'emails/proposal_urgency_no_discount.html',
        {**PROPOSAL_CONTEXT, 'days_remaining': days},
    )

    assert preheader in body


@pytest.mark.parametrize('name', EXPIRY_EMAILS)
def test_without_an_expiry_no_email_announces_one(name):
    body = render_to_string(f'emails/{name}.html', PROPOSAL_CONTEXT)

    assert '1.000.000' in body
    assert 'expira en' not in body
    assert 'Vence' not in body


@pytest.mark.parametrize(
    ('name', 'label'),
    [
        ('proposal_reminder', 'Tiempo'),
        ('proposal_urgency_no_discount', 'Tiempo'),
        ('proposal_finished_client', 'Tiempo de entrega'),
    ],
)
def test_the_duration_is_shown_only_when_the_proposal_has_one(name, label):
    with_duration = render_to_string(
        f'emails/{name}.html', {**PROPOSAL_CONTEXT, 'total_duration': '6 semanas'},
    )
    without_duration = render_to_string(f'emails/{name}.html', PROPOSAL_CONTEXT)

    assert '6 semanas' in with_duration
    assert label in with_duration
    assert label not in without_duration


@pytest.mark.parametrize('suffix', ['html', 'txt'])
def test_the_discount_deadline_is_the_proposal_expiry(suffix):
    stored = resolve_field_values('proposal_urgency')
    for context in (PROPOSAL_CONTEXT, {**PROPOSAL_CONTEXT, **stored}):
        body = render_to_string(f'emails/proposal_urgency.{suffix}', {**context, 'days_remaining': 4})

        assert 'antes de que' in body
        assert 'esta semana' not in body
        assert 'cierre de la semana' not in body
        assert 'accedes hoy' not in body

    assert 'accedes hoy' not in stored['subject']


def test_the_scheduled_follow_up_states_no_pause_length():
    body = render_to_string('emails/proposal_scheduled_followup.html', PROPOSAL_CONTEXT)

    assert 'Retomamos' in body
    assert 'Pausa' not in body
    assert 'Próximo cupo' not in body


def test_the_investment_email_states_only_the_reading_time_it_was_given():
    measured = render_to_string(
        'emails/proposal_investment_interest_followup.html',
        {**PROPOSAL_CONTEXT, 'time_on_investment': '2m 5s'},
    )
    unknown = render_to_string('emails/proposal_investment_interest_followup.html', PROPOSAL_CONTEXT)

    assert '2m 5s' in measured
    assert '4 min 32 s' not in measured
    assert '1.000.000' in unknown
    assert 'Tiempo invertido' not in unknown


def test_the_initial_diagnostic_email_shows_the_configured_duration():
    with_duration = render_to_string(
        'emails/diagnostic_initial_sent.html',
        {'client_name': 'Ana', 'duration_label': '2 semanas'},
    )
    without_duration = render_to_string('emails/diagnostic_initial_sent.html', {'client_name': 'Ana'})

    assert '2 semanas' in with_duration
    assert 'Reporte completo' in without_duration
    assert 'Duración' not in without_duration


def test_the_final_diagnostic_email_states_no_sample_metrics():
    body = render_to_string(
        'emails/diagnostic_final_sent.html',
        {'client_name': 'Ana', 'investment_amount': '5.000.000', 'duration_label': '3 semanas'},
    )

    assert '5.000.000' in body
    assert '3 semanas' in body
    assert 'Salud del código' not in body
    assert 'Deuda técnica' not in body
    assert 'Riesgos críticos' not in body


@pytest.mark.parametrize('suffix', ['html', 'txt'])
@pytest.mark.parametrize(('name', 'approved'), FOLLOW_UPS.items())
def test_a_follow_up_gives_the_approved_text_and_no_term_or_offer(name, approved, suffix):
    """Fails if a term, a number of instalments or a discount is written into an email that every client gets."""
    stored = resolve_field_values(name)
    # With the texts of the template on their own, and with those that the panel starts from.
    for context in (PROPOSAL_CONTEXT, {**PROPOSAL_CONTEXT, **stored}):
        words = words_of(name, suffix, context)

        assert approved in words
        assert TERM_OR_OFFER.findall(words) == []

    assert TERM_OR_OFFER.findall(stored['subject']) == []


@pytest.mark.parametrize(
    ('name', 'preview'),
    [
        ('proposal_negotiation_confirmation', ADJUSTED_PROPOSAL),
        ('proposal_abandonment_followup', f'¿Te quedaron dudas sobre la propuesta? {REPLY_TIME}'),
    ],
)
def test_the_inbox_preview_gives_the_approved_text(name, preview):
    """Fails if the line that the inbox shows next to the subject says something else than the email."""
    assert words_of(name, 'html', PROPOSAL_CONTEXT).startswith(preview)


@pytest.mark.parametrize('suffix', ['html', 'txt'])
def test_the_options_after_a_rejection_read_in_order(suffix):
    """Fails if the options skip a letter, or if the email counts how many there are."""
    words = words_of('proposal_reengagement', suffix, PROPOSAL_CONTEXT)
    options = re.findall(r'\b([A-Z])\.? (?=Ajusta|Plan de|Podemos revisar|Conversar|Solo conversemos)', words)

    assert options == ['A', 'B', 'C']
    assert re.findall(r'\d+ (?:caminos|opciones)', words) == []


def test_the_email_after_a_rejection_says_that_it_follows_up_on_the_budget():
    """Fails if the header shows the client the name that the team gives to the email."""
    words = words_of('proposal_reengagement', 'html', PROPOSAL_CONTEXT)

    assert 'Seguimiento · Presupuesto' in words
    assert 're-engagement' not in words.lower()


@pytest.mark.parametrize('suffix', ['html', 'txt'])
def test_the_text_that_the_team_saved_replaces_the_approved_one(suffix):
    """Fails if the approved text covers the one that the team wrote in the panel."""
    saved = resolve_field_values(
        'proposal_investment_interest_followup', {'body_secondary': 'Escríbenos y armamos el plan contigo.'},
    )

    words = words_of('proposal_investment_interest_followup', suffix, {**PROPOSAL_CONTEXT, **saved})

    assert 'Escríbenos y armamos el plan contigo.' in words
    assert PAYMENT_PLAN not in words
