"""
Wompi payment gateway integration service.

Supports payment links and stored-card recurring billing via payment sources.
Docs: https://docs.wompi.co/docs/colombia/fuentes-de-pago/

Environment variables:
    WOMPI_PUBLIC_KEY — Bearer token for public API (tokenization, merchant info)
    WOMPI_PRIVATE_KEY — Bearer token for private API auth
    WOMPI_INTEGRITY_SECRET — SHA256 integrity signature secret
    WOMPI_API_URL — Base URL (sandbox or production)
"""

import hashlib
import hmac
import logging

import requests
from django.conf import settings

logger = logging.getLogger(__name__)

# Each acceptance token a charge can need, and where Wompi puts it in the merchant's data.
ACCEPTANCE_FIELDS = {
    'acceptance_token': 'presigned_acceptance',
    'accept_personal_auth': 'presigned_personal_data_auth',
}
# Two addresses can be tried in a row while the client waits.
ACCEPTANCE_TIMEOUT_SECONDS = 5
# No answer, a rejection, or an answer that is not what the documentation shows.
ACCEPTANCE_ERRORS = (requests.RequestException, ValueError, AttributeError)


def _get_headers():
    return {
        'Authorization': f'Bearer {settings.WOMPI_PRIVATE_KEY}',
        'Content-Type': 'application/json',
    }


def create_payment_link(payment):
    """
    Create a Wompi payment link for a Payment instance.
    Returns (link_id, link_url) on success, raises on failure.
    """
    from accounts.models import Payment

    amount_in_cents = int(payment.amount * 100)

    redirect_url = _get_redirect_url(payment)
    payload = {
        'name': payment.description or f'Hosting — {payment.subscription.project.name}',
        'description': (
            f'Pago hosting {payment.billing_period_start.strftime("%d/%m/%Y")} '
            f'— {payment.billing_period_end.strftime("%d/%m/%Y")}'
        ),
        'single_use': True,
        'collect_shipping': False,
        'currency': 'COP',
        'amount_in_cents': amount_in_cents,
    }
    if redirect_url:
        payload['redirect_url'] = redirect_url

    integrity_str = f'{payment.id}{amount_in_cents}COP{settings.WOMPI_INTEGRITY_SECRET}'
    payload['integrity_signature'] = hashlib.sha256(integrity_str.encode()).hexdigest()

    url = f'{settings.WOMPI_API_URL}/payment_links'

    try:
        resp = requests.post(url, json=payload, headers=_get_headers(), timeout=15)
        resp.raise_for_status()
        data = resp.json().get('data', {})

        link_id = data.get('id', '')
        link_url = f'https://checkout.wompi.co/l/{link_id}' if link_id else ''

        from accounts.models import PaymentHistory
        from accounts.services.payment_history import record_payment_status_change

        old_status = payment.status
        payment.wompi_payment_link_id = link_id
        payment.wompi_payment_link_url = link_url
        payment.status = Payment.STATUS_PROCESSING
        payment.save(update_fields=[
            'wompi_payment_link_id', 'wompi_payment_link_url', 'status',
        ])
        record_payment_status_change(
            payment, old_status, Payment.STATUS_PROCESSING, PaymentHistory.SOURCE_WOMPI_LINK,
        )

        logger.info('Wompi payment link created: %s for payment %s', link_id, payment.id)
        return link_id, link_url

    except requests.RequestException as e:
        logger.error('Wompi API error creating payment link: %s', e)
        raise


def verify_transaction(transaction_id):
    """
    Verify a transaction status with Wompi.
    Returns the transaction data dict.
    """
    url = f'{settings.WOMPI_API_URL}/transactions/{transaction_id}'

    try:
        resp = requests.get(url, headers=_get_headers(), timeout=15)
        resp.raise_for_status()
        return resp.json().get('data', {})
    except requests.RequestException as e:
        logger.error('Wompi API error verifying transaction %s: %s', transaction_id, e)
        raise


def validate_event_signature(event):
    """
    Validate a Wompi event signature per the official spec:

        checksum = SHA256(concat(data values listed in signature.properties)
                          + timestamp + WOMPI_EVENTS_SECRET)

    The property list is read from the event itself — Wompi may change it, so
    it must never be hard-coded. Returns True only when the recomputed checksum
    matches event.signature.checksum.
    Docs: https://docs.wompi.co/en/docs/colombia/eventos/
    """
    signature = event.get('signature') or {}
    properties = signature.get('properties') or []
    received = signature.get('checksum') or ''
    if not received or not properties:
        return False

    timestamp = event.get('timestamp') or signature.get('timestamp') or ''
    data = event.get('data') or {}

    parts = []
    for path in properties:
        value = data
        for key in str(path).split('.'):
            value = value.get(key) if isinstance(value, dict) else None
        parts.append('' if value is None else str(value))

    raw = ''.join(parts) + str(timestamp) + settings.WOMPI_EVENTS_SECRET
    expected = hashlib.sha256(raw.encode()).hexdigest()
    return hmac.compare_digest(expected.lower(), str(received).lower())


class WompiUnavailableError(requests.RequestException):
    """Wompi gave no acceptance token, so nothing could be charged. Its text reaches the client."""


def _request_acceptance_tokens(url, headers, names):
    resp = requests.get(url, headers=headers, timeout=ACCEPTANCE_TIMEOUT_SECONDS)
    resp.raise_for_status()
    data = resp.json().get('data') or {}
    tokens = {name: (data.get(ACCEPTANCE_FIELDS[name]) or {}).get('acceptance_token') for name in names}
    if not all(tokens.values()):
        raise ValueError('The answer has no acceptance token')
    return tokens


def _failure_reason(exc):
    """What failed, without the text of the exception: it carries the address with the merchant's key."""
    response = getattr(exc, 'response', None)
    return type(exc).__name__ if response is None else f'HTTP {response.status_code}'


def _fetch_acceptance_tokens(*names):
    """
    Ask Wompi for the merchant's acceptance tokens, at its current address first.

    GET /merchants/<public key> is the previous one. Wompi announced its end for
    2026-10-31, so it may stop answering any day: it stays only as a second try
    while the current one proves itself. An answer without the token is a failure.
    Docs: https://docs.wompi.co/docs/colombia/tokens-de-aceptacion/
    """
    merchants = f'{settings.WOMPI_API_URL}/merchants'
    try:
        return _request_acceptance_tokens(
            f'{merchants}/info', {'x-merchant-public-key': settings.WOMPI_PUBLIC_KEY}, names,
        )
    except ACCEPTANCE_ERRORS as exc:
        reason = _failure_reason(exc)
    try:
        tokens = _request_acceptance_tokens(f'{merchants}/{settings.WOMPI_PUBLIC_KEY}', {}, names)
    except ACCEPTANCE_ERRORS as exc:
        logger.error('WOMPI_MERCHANT_INFO_FAILED current=%s previous=%s', reason, _failure_reason(exc))
        raise WompiUnavailableError(
            'Wompi no responde en este momento. No se hizo ningún cobro. Intenta de nuevo en unos minutos.',
        ) from None
    logger.warning('WOMPI_MERCHANT_INFO_FALLBACK current=%s', reason)
    return tokens


def get_acceptance_token():
    """Fetch the merchant acceptance token required for transactions."""
    return _fetch_acceptance_tokens('acceptance_token')['acceptance_token']


def tokenize_card(number, exp_month, exp_year, cvc, card_holder):
    """
    Tokenize a credit/debit card via Wompi public API.
    Returns the token `data` dict (id, brand, last_four, ...).
    """
    url = f'{settings.WOMPI_API_URL}/tokens/cards'
    headers = {
        'Authorization': f'Bearer {settings.WOMPI_PUBLIC_KEY}',
        'Content-Type': 'application/json',
    }
    payload = {
        'number': number.replace(' ', '').replace('-', ''),
        'exp_month': str(exp_month).zfill(2),
        'exp_year': str(exp_year).zfill(2),
        'cvc': str(cvc),
        'card_holder': card_holder,
    }

    try:
        resp = requests.post(url, json=payload, headers=headers, timeout=15)
        resp.raise_for_status()
        data = resp.json().get('data', {})
        token_id = data.get('id', '')
        if not token_id:
            raise ValueError('No token ID in Wompi response')
        logger.info('Card tokenized: %s (last4: %s)', token_id[:20], data.get('last_four', ''))
        return data
    except requests.RequestException as e:
        logger.error('Wompi card tokenization error: %s', e)
        raise


def create_card_transaction(payment, card_token, acceptance_token, reference, signature):
    """
    Create a Wompi transaction for a card payment.
    Always uses installments=1 (subscription payment, no multi-cuota).
    """
    amount_in_cents = int(payment.amount * 100)

    payload = {
        'amount_in_cents': amount_in_cents,
        'currency': 'COP',
        'customer_email': payment.subscription.project.client.email,
        'payment_method': {
            'type': 'CARD',
            'token': card_token,
            'installments': 1,
        },
        'payment_method_type': 'CARD',
        'reference': reference,
        'signature': signature,
        'acceptance_token': acceptance_token,
    }

    url = f'{settings.WOMPI_API_URL}/transactions'

    try:
        resp = requests.post(url, json=payload, headers=_get_headers(), timeout=15)
        resp.raise_for_status()
        data = resp.json().get('data', {})
        txn_id = data.get('id', '')
        txn_status = data.get('status', '')
        logger.info('Card transaction created: %s status=%s', txn_id, txn_status)
        return data
    except requests.RequestException as e:
        logger.error('Wompi create card transaction error: %s', e)
        raise


def get_acceptance_tokens():
    """
    Fetch both merchant acceptance tokens required to create a payment source:
      - acceptance_token: end-user privacy policy
      - accept_personal_auth: personal data handling authorization
    Returns a dict {acceptance_token, accept_personal_auth}.
    """
    return _fetch_acceptance_tokens(*ACCEPTANCE_FIELDS)


def create_payment_source(card_token, customer_email, acceptance_token, accept_personal_auth):
    """
    Create a reusable Wompi payment source from a tokenized card.
    When the merchant has 3DS enabled, the returned data carries
    extra.is_three_ds=True and an extra.three_ds_auth flow that the
    frontend must complete before the source becomes AVAILABLE.
    Returns the full `data` dict from Wompi.
    """
    url = f'{settings.WOMPI_API_URL}/payment_sources'
    payload = {
        'type': 'CARD',
        'token': card_token,
        'customer_email': customer_email,
        'acceptance_token': acceptance_token,
        'accept_personal_auth': accept_personal_auth,
    }
    try:
        resp = requests.post(url, json=payload, headers=_get_headers(), timeout=20)
        resp.raise_for_status()
        data = resp.json().get('data', {})
        logger.info(
            'Wompi payment source created: %s status=%s',
            data.get('id'), data.get('status'),
        )
        return data
    except requests.RequestException as e:
        logger.error('Wompi create payment source error: %s', e)
        raise


def get_payment_source(payment_source_id):
    """
    Fetch a payment source's current state — used to poll the 3DS auth flow.
    Returns the full `data` dict from Wompi.
    """
    url = f'{settings.WOMPI_API_URL}/payment_sources/{payment_source_id}'
    try:
        resp = requests.get(url, headers=_get_headers(), timeout=15)
        resp.raise_for_status()
        return resp.json().get('data', {})
    except requests.RequestException as e:
        logger.error('Wompi get payment source %s error: %s', payment_source_id, e)
        raise


def delete_payment_source(payment_source_id):
    """
    Best-effort removal of a stored payment source at Wompi.

    Wompi does not officially document a delete endpoint for payment sources,
    so this never raises: the source of truth is clearing the local reference
    on the subscription. Returns True if Wompi acknowledged the deletion,
    False otherwise.
    """
    url = f'{settings.WOMPI_API_URL}/payment_sources/{payment_source_id}'
    try:
        resp = requests.delete(url, headers=_get_headers(), timeout=15)
        resp.raise_for_status()
        logger.info('Wompi payment source deleted: %s', payment_source_id)
        return True
    except requests.RequestException as e:
        logger.warning(
            'Wompi delete payment source %s failed (clearing locally anyway): %s',
            payment_source_id, e,
        )
        return False


def charge_with_payment_source(payment, payment_source_id, reference, signature):
    """
    Charge a Payment using a stored payment source (recurring subscription billing).
    Sends recurrent=True so Wompi applies COF / 3RI protection.
    Returns the transaction `data` dict from Wompi.
    """
    amount_in_cents = int(payment.amount * 100)
    payload = {
        'amount_in_cents': amount_in_cents,
        'currency': 'COP',
        'customer_email': payment.subscription.project.client.email,
        'payment_source_id': int(payment_source_id),
        'payment_method': {'installments': 1},
        'reference': reference,
        'signature': signature,
        'recurrent': True,
    }
    url = f'{settings.WOMPI_API_URL}/transactions'
    try:
        resp = requests.post(url, json=payload, headers=_get_headers(), timeout=20)
        resp.raise_for_status()
        data = resp.json().get('data', {})
        logger.info(
            'Wompi recurring charge created: txn=%s status=%s payment=%s',
            data.get('id'), data.get('status'), payment.id,
        )
        return data
    except requests.RequestException as e:
        logger.error('Wompi charge with payment source error for payment %s: %s', payment.id, e)
        raise


def _get_redirect_url(payment):
    """Build the redirect URL after payment completion.
    Returns empty string in dev (http) — Wompi WAF blocks non-https redirect URLs.
    """
    base = getattr(settings, 'FRONTEND_BASE_URL', 'http://localhost:3000')
    if not base.startswith('https'):
        return ''
    project_id = payment.subscription.project_id
    return f'{base}/platform/projects/{project_id}/payments?payment={payment.id}'
