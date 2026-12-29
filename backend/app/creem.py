"""Creem hosted checkout for prepaid USD purchases."""
from datetime import datetime, timezone
from decimal import Decimal
import hashlib
import hmac
import json
import logging
import re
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
    if plan_id in LIVE_SUBSCRIPTIONS and settings.creem_live_sales_paused:
        return False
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
        if not url.path.strip('/') or '%' in url.path or chr(92) in value or '..' in url.path:
            return None
        accepted = (url.netloc in ('www.creem.io', 'creem.io') and url.path.startswith('/checkout/')) or (
            url.netloc == 'checkout.creem.io' and not url.path.startswith('/test'))
    else:
        accepted = url.netloc in ('checkout.creem.io', 'test-checkout.creem.io') or (
            url.netloc in ('www.creem.io', 'creem.io') and url.path.startswith('/test/checkout/'))
    return value if accepted else None


def configured(provider='creem'):
    if provider == 'creem_live':
        return settings.app_env == 'production' and settings.creem_live_enabled
    return settings.app_env != "production" and settings.public_report_base_url.startswith('https://') and all(
        value.strip() for value in (settings.creem_test_api_key, settings.creem_test_product_id,
                                     settings.creem_test_webhook_secret))


class SettlementMismatch(ProviderUnavailable):
    """Provider returned an inconsistent order. Suppress further payment links."""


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
                or type(product.get('price')) is not int or product.get('billing_period') not in (None,'once')
                or any(product.get(k) for k in (
                    'pay_what_you_want','discount','addons','add_ons','localized_prices','adaptive_pricing',
                    'business_net_pricing','usage_prices','trial_period_days','trial_price','recurring_interval'))
                or product.get('pricing_type','fixed') != 'fixed'
                or product.get('status') != 'active'
                or (self.mode == 'prod' and product.get('tax_mode') != 'inclusive')):
            raise ProviderUnavailable('Creem product does not match the USD credit offer')
        return product_id

    def validate_offer(self, product_id, amount):
        if not product_id or self.products().get(product_id) != amount:
            raise ProviderUnavailable('Invalid offer')
        self._validated = (self._product(product_id, amount), amount)

    def create_payment(self, request):
        if request.currency != CURRENCY or not request.product_id or self.products().get(request.product_id) != request.amount:
            raise ProviderUnavailable('Creem checkout amount is unavailable for this order')
        if getattr(self,'_validated',None) != (request.product_id, request.amount):
            self.validate_offer(request.product_id, request.amount)
        self._validated = None
        product_id = request.product_id
        checkout = self._request('POST', '/v1/checkouts', json={
            'product_id': product_id, 'request_id': request.transaction_id, 'units': 1,
            'success_url': settings.public_report_base_url.rstrip('/')+'/payments/return?provider='+self.provider})
        ref = checkout.get('id')
        if not isinstance(ref, str) or not ref.startswith('ch_') or len(ref) > 100:
            raise ProviderUnavailable('Creem checkout reference was unavailable')
        product = checkout.get('product')
        if (checkout.get('request_id') != request.transaction_id
                or (product.get('id') if isinstance(product, dict) else product) != product_id
                or type(checkout.get('units')) is not int or checkout['units'] != 1
                or checkout.get('discount') or checkout.get('subscription')
                or checkout.get('custom_price') is not None or checkout.get('trial_period_days')
                or checkout.get('status') != 'pending' or any(checkout.get(k) for k in ('addons','add_ons','discount_code','discount_amount'))):
            raise ProviderUnavailable('Creem checkout did not match the initiating request')
        checkout_url = safe_checkout_url(checkout.get('checkout_url'), self.mode)
        if not checkout_url:
            raise ProviderUnavailable('No trusted checkout link')
        return HostedCheckout(ref, checkout_url)

    def _checkout(self, reference, expected=None):
        record = self._request('GET', '/v1/checkouts', params={'checkout_id': reference})
        product = record.get('product')
        product_id = product.get('id') if isinstance(product, dict) else product
        if (record.get('id') != reference or not isinstance(product_id,str)
                or record.get('custom_price') is not None or record.get('trial_period_days')
                or any(record.get(k) for k in ('addons','add_ons','discount_code','discount_amount','discount','subscription'))
                or (product_id != expected if expected else product_id not in self.products())
                or type(record.get('units')) is not int
                or record.get('units') != 1 or not isinstance(record.get('request_id'), str)):
            logger.warning(
                'Creem checkout retrieval mismatch: reference_match=%s product_match=%s single_unit=%s '
                'units_missing=%s request_key_present=%s',
                record.get('id') == reference, isinstance(product_id,str) and product_id in self.products(),
                record.get('units') == 1, 'units' not in record, isinstance(record.get('request_id'), str),
            )
            raise SettlementMismatch('Creem checkout did not match this offer')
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

    def verify_payment(self, reference, expected=None, gross=None):
        record, product_id = self._checkout(reference, expected)
        order_id = None
        order = record.get('order')
        status = 'PENDING'
        amount, currency = gross if expected else self.products()[product_id], CURRENCY
        if record.get('status') == 'expired' and not order:
            status = 'EXPIRED'
        if record.get('status') == 'completed':
            if not isinstance(order, dict) or order.get('status') != 'paid' or record.get('subscription'):
                raise SettlementMismatch('Creem order has no paid one-time settlement')
            order_id = order.get('id')
            if (not isinstance(order_id, str) or not 1 <= len(order_id) <= 100
                    or order.get('mode') != self.mode or order.get('discount') or record.get('discount')
                    or record.get('addons') or order.get('subscription')
                    or order.get('fx_currency') not in (None, CURRENCY)
                    or order.get('amount_due', order.get('amount')) != order.get('amount')
                    or order.get('fx_amount_paid') not in (None, order.get('amount'))):
                raise SettlementMismatch('Creem order requires review')
            price = order.get('amount')
            if (order.get('product') != product_id or type(price) is not int
                    or price != int(amount*100) or order.get('currency') != CURRENCY
                    or order.get('discount_amount', 0) not in (0, None)
                    or (self.mode == 'prod' and (order.get('type') != 'onetime'
                        or type(order.get('amount_paid')) is not int or order['amount_paid'] != price))):
                raise SettlementMismatch('Creem settlement did not match the product and price')
            amount, currency, status = Decimal(price)/100, order['currency'], 'PAID'
        return PaymentObservation(reference, record['request_id'], amount, currency, status, order_id)

    def verify_webhook(self, payload, headers):
        signature = next((v for k,v in headers.items() if k.lower()=='creem-signature'), '')
        expected = hmac.new(self.webhook_secret.encode(), payload, hashlib.sha256).hexdigest()
        if not re.fullmatch('[a-f0-9]{64}', signature) or not hmac.compare_digest(expected, signature):
            raise InvalidWebhook('Creem webhook authentication failed')
        try:
            event = json.loads(payload)
            checkout = event['object']
            if type(event['created_at']) is not int or event.get('mode',self.mode) != self.mode or event['eventType'] != 'checkout.completed' or checkout['mode'] != self.mode:
                raise ValueError()
            if not all(isinstance(v,str) and 0<len(v)<=100 for v in
                       (event['id'],checkout['id'],checkout['request_id'])):
                raise ValueError()
            return VerifiedWebhook(event['id'], checkout['id'], checkout['request_id'],
                                   datetime.fromtimestamp(event['created_at']/1000,tz=timezone.utc))
        except (ValueError, TypeError, KeyError, OverflowError, OSError):
            raise InvalidWebhook('Creem webhook is not a checkout completion for this environment') from None

    def reversal(self, tx, order_id):
        """Read only. Never issue a refund or infer one from a dashboard action."""
        checkout, _ = self._checkout(tx.provider_reference, tx.plan_snapshot['product_id'])
        order = checkout.get('order')
        if (self.mode != 'prod' or checkout['request_id'] != tx.id or not isinstance(order, dict)
                or order.get('id') != order_id or not order_id or order.get('mode') != self.mode
                or order.get('product') != tx.plan_snapshot['product_id']):
            raise ProviderUnavailable('Order needs merchant review')
        ref = order.get('transaction')
        if not isinstance(ref, str) or not 1 <= len(ref) <= 100:
            raise ProviderUnavailable('Missing Creem transaction')
        record = self._request('GET', '/v1/transactions', params={'transaction_id':ref})
        cents = int(tx.amount * 100)
        refunded = record.get('refunded_amount')
        if (record.get('id') != ref or record.get('order') != order_id or record.get('currency') != tx.currency
                or record.get('type') != 'payment' or type(record.get('amount_paid')) is not int
                or record.get('amount_paid') != cents or record.get('subscription')):
            raise ProviderUnavailable('Provider review mismatch')
        if record.get('status') == 'chargedBack':
            return 'DISPUTED', ref, None
        if type(refunded) is int and 0 < refunded <= cents:
            full = refunded == cents
            if record.get('status') == ('refunded' if full else 'partialRefund'):
                return 'REFUNDED' if full else 'PARTIAL', ref, Decimal(refunded)/100
        raise ProviderUnavailable('No confirmed reversal')

    def refund_payment(self, reference, amount, currency, refund_id):
        raise ProviderUnavailable('Creem refund settlement requires merchant review')
