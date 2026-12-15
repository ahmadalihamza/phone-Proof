"""Creem hosted checkout for one USD report credit."""
from datetime import datetime, timezone
from decimal import Decimal
import hashlib
import hmac
import json
import logging
from urllib.parse import urlsplit

import httpx

from .config import settings
from .payment_providers import HostedCheckout, InvalidWebhook, PaymentObservation, ProviderUnavailable, VerifiedWebhook

PLAN_ID = 'creem-usd-test-v1'
LIVE_PLAN_ID = 'creem-usd-live-v1'
OFFER_PROVIDERS = {PLAN_ID: 'creem', LIVE_PLAN_ID: 'creem_live'}
PRICE = Decimal('1.00')
CURRENCY = 'USD'
logger = logging.getLogger(__name__)
TEST_SUBSCRIPTIONS = {
    'creem-pro-30d-v1': ('Pro', Decimal('5.42'), 100, 'creem_test_pro_product_id'),
    'creem-pro-plus-30d-v1': ('Pro Plus', Decimal('7.23'), 150, 'creem_test_pro_plus_product_id'),
}
LIVE_SUBSCRIPTIONS = {
    'creem-pro-30d-live-v1': ('Pro', Decimal('5.42'), 100, 'creem_live_pro_product_id'),
    'creem-pro-plus-30d-live-v1': ('Pro Plus', Decimal('7.23'), 150, 'creem_live_pro_plus_product_id'),
}
SUBSCRIPTIONS = TEST_SUBSCRIPTIONS | LIVE_SUBSCRIPTIONS
SUBSCRIPTION_PROVIDERS = {key: 'creem' for key in TEST_SUBSCRIPTIONS} | {
    key: 'creem_live' for key in LIVE_SUBSCRIPTIONS}


def subscription_configured(plan_id):
    return configured(SUBSCRIPTION_PROVIDERS[plan_id]) and bool(getattr(settings, SUBSCRIPTIONS[plan_id][3]))


def safe_checkout_url(value, mode='test'):
    if not isinstance(value, str) or not 1 <= len(value) <= 2048 or any(c.isspace() for c in value):
        return None
    try:
        url = urlsplit(value)
    except ValueError:
        return None
    if url.scheme != 'https':
        return None
    if mode == 'prod':
        accepted = (url.netloc in ('www.creem.io', 'creem.io') and url.path.startswith('/checkout/')) or (
            url.netloc == 'checkout.creem.io' and not url.path.startswith('/test/'))
    else:
        accepted = url.netloc in ('checkout.creem.io', 'test-checkout.creem.io') or (
            url.netloc in ('www.creem.io', 'creem.io') and url.path.startswith('/test/checkout/'))
    return value if accepted else None


def configured(provider='creem'):
    if provider == 'creem_live':
        return settings.app_env == 'production' and settings.creem_live_enabled
    return settings.public_report_base_url.startswith('https://') and all(
        value.strip() for value in (settings.creem_test_api_key, settings.creem_test_product_id,
                                     settings.creem_test_webhook_secret))


class CreemPaymentProvider:
    def __init__(self, *, live=False):
        self.mode = 'prod' if live else 'test'
        self.api = 'https://api.creem.io' if live else 'https://test-api.creem.io'
        self.api_key = settings.creem_live_api_key if live else settings.creem_test_api_key
        self.product_id = settings.creem_live_product_id if live else settings.creem_test_product_id
        self.webhook_secret = settings.creem_live_webhook_secret if live else settings.creem_test_webhook_secret
        self.provider = 'creem_live' if live else 'creem'

    def products(self):
        products = {self.product_id: PRICE} if self.product_id else {}
        for _, price, _, field in (LIVE_SUBSCRIPTIONS if self.mode == 'prod' else TEST_SUBSCRIPTIONS).values():
            product_id = getattr(settings, field)
            if product_id:
                products[product_id] = price
        return products

    def _request(self, method, path, **kwargs):
        try:
            with httpx.Client(base_url=self.api, timeout=12, headers={'x-api-key': self.api_key}) as client:
                response = client.request(method, path, **kwargs)
                response.raise_for_status()
                value = response.json()
        except (httpx.HTTPError, ValueError):
            raise ProviderUnavailable('Creem API did not confirm the request') from None
        if not isinstance(value, dict) or value.get('mode') != self.mode:
            raise ProviderUnavailable('Creem response did not match the checkout environment')
        return value

    def _product(self, product_id, price):
        product = self._request('GET', '/v1/products', params={'product_id': product_id})
        if (product.get('id') != product_id or product.get('billing_type') != 'onetime'
                or product.get('currency') != CURRENCY or product.get('price') != int(price*100)
                or product.get('pay_what_you_want') is True
                or (self.mode == 'prod' and product.get('tax_mode') != 'inclusive')):
            raise ProviderUnavailable('Creem product does not match the USD credit offer')
        return product_id

    def create_payment(self, request):
        product_ids = [key for key, price in self.products().items() if price == request.amount]
        if request.currency != CURRENCY or len(product_ids) != 1 or not product_ids[0]:
            raise ProviderUnavailable('Creem checkout amount is unavailable for this order')
        product_id = self._product(product_ids[0], request.amount)
        checkout = self._request('POST', '/v1/checkouts', json={
            'product_id': product_id, 'request_id': request.transaction_id, 'units': 1,
            'success_url': settings.public_report_base_url.rstrip('/')+'/payments/return?provider='+self.provider})
        ref = checkout.get('id')
        if not isinstance(ref, str) or not ref.startswith('ch_') or len(ref) > 100:
            raise ProviderUnavailable('Creem checkout reference was unavailable')
        if checkout.get('request_id') != request.transaction_id:
            raise ProviderUnavailable('Creem checkout did not match the initiating request')
        checkout_url = safe_checkout_url(checkout.get('checkout_url'), self.mode)
        if not checkout_url:
            logger.warning('Creem checkout creation returned no supported payment link')
        return HostedCheckout(ref, checkout_url)

    def _checkout(self, reference):
        record = self._request('GET', '/v1/checkouts', params={'checkout_id': reference})
        product = record.get('product')
        product_id = product.get('id') if isinstance(product, dict) else product
        if (record.get('id') != reference or product_id not in self.products()
                or record.get('units') != 1 or not isinstance(record.get('request_id'), str)):
            logger.warning(
                'Creem checkout retrieval mismatch: reference_match=%s product_match=%s single_unit=%s '
                'units_missing=%s request_key_present=%s',
                record.get('id') == reference, product_id in self.products(),
                record.get('units') == 1, 'units' not in record, isinstance(record.get('request_id'), str),
            )
            raise ProviderUnavailable('Creem checkout did not match this offer')
        return record, product_id

    def checkout_url(self, reference, transaction_id):
        record, _ = self._checkout(reference)
        value = record.get('checkout_url')
        if not isinstance(value, str) or record['request_id'] != transaction_id:
            logger.warning('Creem checkout link unavailable: has_url=%s request_key_matches=%s',
                           isinstance(value, str), record['request_id'] == transaction_id)
            raise ProviderUnavailable('Creem checkout link was unavailable')
        if not safe_checkout_url(value, self.mode):
            logger.warning('Creem checkout returned an unexpected URL origin')
            raise ProviderUnavailable('Creem returned an unexpected checkout host')
        return value

    def verify_payment(self, reference):
        record, product_id = self._checkout(reference)
        order = record.get('order')
        status = 'PENDING'
        amount, currency = self.products()[product_id], CURRENCY
        if record.get('status') == 'completed':
            if not isinstance(order, dict) or order.get('status') != 'paid' or record.get('subscription'):
                raise ProviderUnavailable('Creem order has no paid one-time settlement')
            self._product(product_id, amount)
            price = order.get('amount')
            if (order.get('product') != product_id or type(price) is not int
                    or price != int(amount*100) or order.get('currency') != CURRENCY
                    or order.get('discount_amount', 0) not in (0, None)
                    or (self.mode == 'prod' and (order.get('type') != 'onetime'
                        or type(order.get('amount_paid')) is not int or order['amount_paid'] != price))):
                raise ProviderUnavailable('Creem settlement did not match the product and price')
            amount, currency, status = Decimal(price)/100, order['currency'], 'PAID'
        return PaymentObservation(reference, record['request_id'], amount, currency, status)

    def verify_webhook(self, payload, headers):
        signature = next((v for k,v in headers.items() if k.lower()=='creem-signature'), '')
        expected = hmac.new(self.webhook_secret.encode(), payload, hashlib.sha256).hexdigest()
        if not hmac.compare_digest(expected, signature):
            raise InvalidWebhook('Creem webhook authentication failed')
        try:
            event = json.loads(payload)
            checkout = event['object']
            if event['eventType'] != 'checkout.completed' or checkout['mode'] != self.mode:
                raise ValueError()
            if not all(isinstance(v,str) and 0<len(v)<=100 for v in
                       (event['id'],checkout['id'],checkout['request_id'])):
                raise ValueError()
            return VerifiedWebhook(event['id'], checkout['id'], checkout['request_id'],
                                   datetime.fromtimestamp(event['created_at']/1000,tz=timezone.utc))
        except (ValueError, TypeError, KeyError, OverflowError, OSError):
            raise InvalidWebhook('Creem webhook is not a checkout completion for this environment') from None

    def refund_payment(self, reference, amount, currency, refund_id):
        raise ProviderUnavailable('Creem refund settlement requires merchant review')
