"""Provider contracts and configured payment gateway adapters."""
import base64
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal
import hashlib
import hmac
import json
from typing import Mapping, Protocol
from urllib.parse import urlencode

from fastapi import HTTPException
import httpx
from sqlalchemy import select

from .config import settings

TEST_PROVIDERS = ('development', 'safepay', 'creem')


class ProviderUnavailable(Exception):
    """Uncertain provider outcome; retain the transaction for reconciliation."""


class InvalidWebhook(Exception):
    """Signature, timestamp or authenticated merchant identity is invalid."""


@dataclass(frozen=True)
class PaymentRequest:
    transaction_id: str
    amount: Decimal
    currency: str
    description: str
    product_id: str | None = None


@dataclass(frozen=True)
class HostedCheckout:
    reference: str
    url: str | None


@dataclass(frozen=True)
class PaymentObservation:
    reference: str
    transaction_id: str
    amount: Decimal
    currency: str
    status: str
    order_id: str | None = None


@dataclass(frozen=True)
class VerifiedWebhook:
    event_id: str
    reference: str
    transaction_id: str
    occurred_at: datetime


class PaymentProvider(Protocol):
    """Adapters authenticate merchant identity, use bounded timeouts and redact errors.

    Creation must use transaction_id as the provider's idempotency key. Verification
    queries the provider independently of callbacks. Refunds use refund_id as their
    idempotency key and return an ID only after confirmed settlement. Hosted payment
    collection and real provider-specific webhook authentication belong in an adapter.
    """
    def create_payment(self, request: PaymentRequest) -> str | HostedCheckout: ...
    def verify_payment(self, reference: str) -> PaymentObservation: ...
    def verify_webhook(self, payload: bytes, headers: Mapping[str, str]) -> VerifiedWebhook: ...
    def refund_payment(self, reference: str, amount: Decimal, currency: str, refund_id: str) -> str: ...


class DevelopmentPaymentProvider:
    """A local simulator, with no external gateway or actual movement of money."""
    def __init__(self, db):
        self.db = db

    def create_payment(self, request):
        return 'development-' + request.transaction_id

    def verify_payment(self, reference):
        from .billing import PaymentAttempt, Transaction
        attempt = self.db.scalar(select(PaymentAttempt).where(
            PaymentAttempt.provider == 'development', PaymentAttempt.provider_reference == reference))
        if not attempt:
            raise ProviderUnavailable('Unknown development attempt')
        transaction = self.db.get(Transaction, attempt.transaction_id)
        return PaymentObservation(reference, transaction.id, transaction.amount,
                                  transaction.currency, attempt.development_outcome or 'PENDING')

    def verify_webhook(self, payload, headers):
        # The simulator has an authenticated, development-only settlement route.
        raise InvalidWebhook('Development webhooks are unavailable')

    def refund_payment(self, reference, amount, currency, refund_id):
        return 'development-refund-' + refund_id


def safepay_configured() -> bool:
    return settings.app_env!='production' and settings.safepay_environment == 'sandbox' and all(
        value.strip() for value in (settings.safepay_api_key, settings.safepay_secret_key, settings.safepay_webhook_secret))


def available_providers() -> list[str]:
    from .creem import configured
    providers: list[str] = []
    if safepay_configured():
        providers.append('safepay')
    if configured():
        providers.append('creem')
    if configured('creem_live') and not settings.creem_live_sales_paused:
        providers.append('creem_live')
    if settings.app_env == 'development' and settings.development_payments:
        providers.append('development')
    return providers


class SafepayPaymentProvider:
    """Safepay sandbox tracker, hosted checkout and independent reporter verification."""

    def __init__(self):
        self.api_base = 'https://sandbox.api.getsafepay.com'
        self.checkout_base = self.api_base+'/checkout/pay'

    def _request(self, method: str, path: str, *, json_body: dict | None = None) -> dict:
        headers = {'X-SFPY-MERCHANT-SECRET': settings.safepay_secret_key.strip()}
        try:
            with httpx.Client(timeout=httpx.Timeout(15.0, connect=5.0)) as client:
                response = client.request(method, self.api_base + path, json=json_body, headers=headers)
        except httpx.HTTPError:
            raise ProviderUnavailable('Safepay API unreachable') from None
        if response.status_code not in (200, 201):
            raise ProviderUnavailable(f'Safepay API returned status {response.status_code}')
        try:
            body = response.json()
        except ValueError:
            raise ProviderUnavailable('Invalid Safepay API JSON response') from None
        if not isinstance(body, dict):
            raise ProviderUnavailable('Unexpected Safepay response structure')
        return body

    def create_payment(self, request: PaymentRequest) -> str:
        minor = int((request.amount * Decimal(100)).to_integral_value())
        body = self._request('POST', '/order/payments/v3/', json_body={
            'merchant_api_key': settings.safepay_api_key.strip(),
            'intent': 'CYBERSOURCE',
            'mode': 'payment',
            'currency': request.currency,
            'amount': minor,
            'entry_mode': 'raw',
            'metadata': {
                'source': 'custom',
                'order_id': request.transaction_id,
            },
        })
        data = body.get('data', body)
        if not isinstance(data,dict):
            raise ProviderUnavailable('Invalid Safepay tracker response')
        tracker = (data.get('tracker') or {}).get('token') if isinstance(data.get('tracker'), dict) else None
        tracker = tracker or data.get('token')
        if not isinstance(tracker, str) or not 1 <= len(tracker) <= 100:
            raise ProviderUnavailable('Safepay did not return a valid tracker token')
        return tracker

    def checkout_url(self, reference: str, transaction_id: str) -> str:
        passport = self._request('POST', '/client/passport/v1/token')
        tbt = passport.get('data')
        if not isinstance(tbt, str) or not tbt.strip():
            raise ProviderUnavailable('Safepay did not issue a checkout passport token')
        base = settings.public_report_base_url.rstrip('/')
        redirect_url = f'{base}/payments/return?' + urlencode({
            'provider': 'safepay', 'transaction_id': transaction_id, 'tracker': reference,
        })
        cancel_url = f'{base}/payments/return?' + urlencode({
            'provider': 'safepay', 'transaction_id': transaction_id, 'cancelled': '1',
        })
        params = {
            'tracker': reference,
            'beacon': reference,
            'tbt': tbt.strip(),
            'env': settings.safepay_environment,
            'source': 'custom',
            'order_id': transaction_id,
            'redirect_url': redirect_url,
            'cancel_url': cancel_url,
        }
        return f'{self.checkout_base}?{urlencode(params)}'

    def verify_payment(self, reference: str) -> PaymentObservation:
        body = self._request('GET', f'/reporter/api/v2/payments/{reference}')
        data = body.get('data')
        if not isinstance(data, dict):
            raise ProviderUnavailable('Safepay payment details unavailable')
        tracker_obj = data.get('tracker') if isinstance(data.get('tracker'), dict) else data
        token = tracker_obj.get('token') or data.get('token')
        if not isinstance(token,str) or token!=reference:
            raise ProviderUnavailable('Safepay response does not identify the expected tracker')
        state = str(tracker_obj.get('state') or data.get('state') or '').upper()
        totals = data.get('purchase_totals') if isinstance(data.get('purchase_totals'), dict) else {}
        amount_box = totals.get('base_amount') or totals.get('quote_amount') or {}
        if isinstance(amount_box, dict) and 'amount' in amount_box and 'currency' in amount_box:
            raw_amount = amount_box['amount']
            currency = str(amount_box['currency']).upper()
        else:
            raw_amount = tracker_obj.get('amount', data.get('amount'))
            currency = str(tracker_obj.get('currency') or data.get('currency') or '').upper()
        try:
            if isinstance(raw_amount,bool) or not str(raw_amount).isdigit():
                raise ValueError('Expected integer minor units')
            amount = Decimal(raw_amount) / Decimal(100)
        except (TypeError, ValueError):
            raise ProviderUnavailable('Safepay returned invalid payment amount') from None
        metadata = data.get('metadata') if isinstance(data.get('metadata'), dict) else {}
        if not metadata and isinstance(tracker_obj.get('metadata'), dict):
            metadata = tracker_obj['metadata']
        order_meta = metadata.get('order_id')
        order_id = str(order_meta.get('value') if isinstance(order_meta, dict) else (order_meta or ''))
        status_map = {
            'TRACKER_ENDED': 'PAID',
            'TRACKER_CANCELLED': 'CANCELLED',
            'TRACKER_EXPIRED': 'EXPIRED',
            'TRACKER_VOIDED': 'FAILED',
            'TRACKER_REVERSED': 'FAILED',
            'TRACKER_DISPUTED': 'FAILED',
            'TRACKER_STARTED': 'PENDING',
            'TRACKER_ENROLLED': 'PENDING',
            'TRACKER_AUTHORIZED': 'PENDING',
        }
        return PaymentObservation(str(token), order_id, amount, currency, status_map.get(state, 'PENDING'))

    def verify_webhook(self, payload: bytes, headers: Mapping[str, str]) -> VerifiedWebhook:
        secret = settings.safepay_webhook_secret.strip()
        if not secret:
            raise ProviderUnavailable('Safepay webhook secret is not configured')
        lowered = {k.lower(): v for k, v in headers.items()}
        signature = lowered.get('x-sfpy-signature', '').strip()
        if not signature:
            raise InvalidWebhook('Missing Safepay signature')
        timestamp = lowered.get('x-sfpy-timestamp', '').strip()
        verified = False
        if signature.startswith('sha256=') and timestamp:
            provided_hex = signature[7:].lower()
            signed = timestamp.encode('utf-8') + b'.' + payload
            keys = [secret.encode('utf-8')]
            try:
                decoded = base64.b64decode(secret, validate=True)
                if decoded:
                    keys.insert(0, decoded)
            except Exception:
                pass
            for key in keys:
                expected = hmac.new(key, signed, hashlib.sha256).hexdigest()
                if hmac.compare_digest(expected, provided_hex):
                    verified = True
                    break
        else:
            expected_sha512 = hmac.new(secret.encode('utf-8'), payload, hashlib.sha512).hexdigest()
            verified = hmac.compare_digest(expected_sha512, signature.lower())
        if not verified:
            raise InvalidWebhook('Invalid Safepay webhook signature')
        try:
            parsed = json.loads(payload.decode('utf-8'))
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise InvalidWebhook('Invalid Safepay webhook JSON') from None
        if not isinstance(parsed, dict):
            raise InvalidWebhook('Invalid Safepay webhook object')
        data = parsed.get('data') if isinstance(parsed.get('data'), dict) else parsed
        nested = data.get('notification') if isinstance(data.get('notification'), dict) else {}
        tracker = data.get('tracker') or data.get('token') or nested.get('tracker') or parsed.get('tracker')
        if isinstance(tracker, dict):
            tracker = tracker.get('token')
        metadata = data.get('metadata') if isinstance(data.get('metadata'), dict) else {}
        if not metadata and isinstance(nested.get('metadata'), dict):
            metadata = nested['metadata']
        order_meta = metadata.get('order_id')
        order_id = ((order_meta.get('value') if isinstance(order_meta, dict) else order_meta)
                    or data.get('order_id') or nested.get('order_id') or parsed.get('order_id'))
        event_id = lowered.get('x-sfpy-event-id', '').strip() or parsed.get('token') or data.get('token') or hashlib.sha256(payload).hexdigest()[:40]
        occurred_at = None
        if timestamp:
            try:
                occurred_at = datetime.fromtimestamp(int(timestamp), tz=timezone.utc)
            except ValueError:
                try:
                    occurred_at = datetime.fromisoformat(timestamp.replace('Z', '+00:00'))
                except ValueError:
                    raise InvalidWebhook('Invalid Safepay webhook timestamp') from None
        elif isinstance(data.get('created_at'), str):
            try:
                occurred_at = datetime.fromisoformat(data['created_at'].replace('Z', '+00:00'))
            except ValueError:
                occurred_at = None
        if occurred_at is None:
            occurred_at = datetime.now(timezone.utc)
        elif occurred_at.tzinfo is None:
            occurred_at = occurred_at.replace(tzinfo=timezone.utc)
        if not isinstance(tracker, str) or not tracker or not isinstance(order_id, str) or not order_id:
            raise InvalidWebhook('Missing Safepay tracker or order_id')
        return VerifiedWebhook(str(event_id)[:100], tracker[:100], order_id, occurred_at)

    def refund_payment(self, reference: str, amount: Decimal, currency: str, refund_id: str) -> str:
        raise ProviderUnavailable('Safepay refund confirmation is awaiting merchant certification')


def get_provider(name, db) -> PaymentProvider:
    from .creem import CreemPaymentProvider, configured
    if name == 'creem' and configured():
        return CreemPaymentProvider()
    if name == 'creem_live' and configured(name):
        return CreemPaymentProvider(live=True)
    if name == 'safepay' and safepay_configured():
        return SafepayPaymentProvider()
    if name == 'development' and settings.app_env == 'development' and settings.development_payments:
        return DevelopmentPaymentProvider(db)
    # Add a genuine merchant adapter only after its protocol and credentials are
    # provisioned. An arbitrary name can never select a simulator in production.
    raise HTTPException(503, 'No merchant payment adapter configured')
