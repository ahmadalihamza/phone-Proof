from uuid import uuid4
import hashlib
import hmac
import json
import re
import time

from app.config import settings
from app.payment_providers import safepay_configured, SafepayPaymentProvider, ProviderUnavailable
import pytest

from .test_platform import create
from .test_shop_platform import account, buy


def test_product_website_is_public_and_discloses_checkout_status(client):
    page=client.get('/')
    assert page.status_code==200
    assert all(marker in page.text for marker in (
        'PKR 1,500','PKR 2,000','Card payments are unavailable',
        'id="support"','id="terms"','id="privacy"','href="/user"',
    ))
    stylesheet=re.search(r'"/portal-assets/[^"]+/portal.css"',page.text).group().strip('"')
    assert client.get(stylesheet).status_code==200


def test_google_portals_send_origin_only_to_google(client):
    for path in ('/user', '/account', '/shop'):
        assert client.get(path).headers['referrer-policy'] == 'strict-origin-when-cross-origin'
    for path in ('/admin', '/privacy', '/payments/return'):
        assert client.get(path).headers['referrer-policy'] == 'no-referrer'


def test_dashboard_assets_use_the_same_release_version(client):
    for path in ('/user','/account','/admin','/shop'):
        page=client.get(path)
        assert page.headers['cache-control']=='no-store'
        urls=re.findall(r'"/portal-assets/([a-f0-9]{16})/(portal\.(?:js|css))"',page.text)
        assert len(urls)==2 and urls[0][0]==urls[1][0]
        assert {asset for _,asset in urls}=={'portal.js','portal.css'}
    version=urls[0][0]
    css=client.get(f'/portal-assets/{version}/portal.css')
    assert css.status_code==200 and '.account-bar nav' in css.text
    assert 'immutable' in css.headers['cache-control']
    script=client.get(f'/portal-assets/{version}/portal.js')
    for module in re.findall(r'from "\./(portal-[a-z]+\.js)"',script.text):
        assert client.get(f'/portal-assets/{version}/{module}').status_code==200
    assert client.get('/portal-assets/portal.css').headers['cache-control']=='no-cache'
    assert client.get('/portal-assets/old-release/portal.css').status_code==404


def test_account_activity_and_admin_paid_subscription_are_scoped(client):
    api = '/api/v1'
    member = account(client, 'account-portal')
    separate = account(client, 'separate-user')
    admin = account(client, 'portal-operator', True)
    inspection, _ = create(client, member)
    purchase = buy(client, member, 'dealer')
    admin_page, member_page, shop_page = (client.get(path) for path in ('/admin','/user','/shop'))
    assert all(page.status_code == 200 for page in (admin_page,member_page,shop_page))
    assert '<body class="admin-dashboard">' in admin_page.text
    assert '<body class="user-dashboard">' in member_page.text
    assert client.get('/account').text == member_page.text
    assert len({page.text for page in (admin_page,member_page,shop_page)}) == 3
    assert client.get(api+'/account/activity').status_code == 401
    data = client.get(api+'/account/activity', headers=member).json()
    assert data['stats']['inspections'] == 1
    assert data['active_subscription']['plan_id'] == 'dealer'
    assert data['recent_inspections'][0]['id'] == inspection
    assert client.get(api+f'/account/inspections/{inspection}', headers=separate).status_code == 404
    assert client.get(api+'/admin/subscriptions', headers=member).status_code == 403
    assert client.get(api+'/admin/users?activity=recent', headers=member).status_code == 403
    assert client.post(api+'/auth/login',json={'email':'account-portal@example.com','password':'platform-test-password'}).status_code == 200
    assert client.get(api+'/admin/overview',headers=admin).json()['recently_signed_in_users'] >= 1
    recent = client.get(api+'/admin/users?q=account-portal&activity=recent',headers=admin).json()
    assert len(recent) == 1 and recent[0]['last_sign_in_at'] is not None
    assert client.get(api+'/admin/users?q=account-portal&activity=never',headers=admin).json() == []
    assert len(client.get(api+'/admin/users?q=separate-user&activity=never',headers=admin).json()) == 1
    subs = client.get(api+'/admin/subscriptions?q=account-portal&status=ACTIVE&limit=1', headers=admin).json()
    assert len(subs) == 1 and subs[0]['transaction_id'] == purchase['id']
    assert client.get(api+'/admin/subscriptions?status=ACTIVE&offset=1', headers=admin).json() == []


def test_safepay_requires_sandbox_and_independent_tracker_confirmation(monkeypatch):
    for key in ('safepay_api_key','safepay_secret_key','safepay_webhook_secret'):
        monkeypatch.setattr(settings,key,'fixture-only')
    monkeypatch.setattr(settings,'safepay_environment','production')
    assert not safepay_configured()
    monkeypatch.setattr(settings,'safepay_environment','sandbox')
    assert safepay_configured()
    provider = SafepayPaymentProvider()
    order = str(uuid4())
    payload = {'data': {'tracker': {'token': 'track_fixture', 'state': 'TRACKER_ENDED'},
               'purchase_totals': {'base_amount': {'amount': 5000, 'currency': 'PKR'}},
               'metadata': {'order_id': order}}}
    monkeypatch.setattr(provider, '_request', lambda *_: payload)
    observation = provider.verify_payment('track_fixture')
    assert (observation.transaction_id, observation.amount, observation.status) == (order, 50, 'PAID')
    with pytest.raises(ProviderUnavailable):
        provider.verify_payment('different_tracker')
    with pytest.raises(ProviderUnavailable):
        provider.refund_payment('track_fixture', observation.amount, 'PKR', order)


@pytest.mark.parametrize('live', [False, True])
def test_creem_checkout_requires_verified_order_and_grants_one_credit(client,monkeypatch,live):
    from app import creem
    from app.credits import seed_offers
    from app.db import SessionLocal
    from app.payment_providers import get_provider

    user=account(client,'creem-fixture')
    provider='creem_live' if live else 'creem'
    environment='live' if live else 'test'
    mode='prod' if live else 'test'
    for key,value in {
        f'creem_{environment}_api_key':'creem_fixture',f'creem_{environment}_product_id':'prod_fixture',
        f'creem_{environment}_webhook_secret':'fixture-signing-key','public_report_base_url':'https://example.com',
    }.items():
        monkeypatch.setattr(settings,key,value)
    if live:
        monkeypatch.setattr(settings,'app_env','production')
        monkeypatch.setattr(settings,'creem_live_enabled',True)
        monkeypatch.setattr(settings,'creem_live_sales_paused',False)
    with SessionLocal.begin() as db:
        seed_offers(db)

    checkout={'id':'ch_fixture','mode':mode,'product':'prod_fixture','units':1,'status':'pending'}
    checkout_url='https://www.creem.io/'+('' if live else 'test/')+'checkout/ch_fixture'
    def transport(self,method,path,**kwargs):
        if path=='/v1/products':
            return {'id':'prod_fixture','status':'active','billing_type':'onetime','currency':'USD','price':100,'mode':mode,'tax_mode':'inclusive'}
        if method=='POST':
            checkout['request_id']=kwargs['json']['request_id']
            return checkout | {'checkout_url':checkout_url}
        return checkout
    monkeypatch.setattr(creem.CreemPaymentProvider,'_request',transport)
    assert get_provider(provider,None).mode == mode
    api='/api/v1'
    url=api+'/payments/create'
    body={'plan_id':creem.LIVE_PLAN_ID if live else creem.PLAN_ID,'provider':provider,'idempotency_key':'fixture-creem-order'}
    assert client.post(url,headers=user,json=body|{'plan_id':'individual-v1'}).status_code==422
    assert client.post(url,headers=user,json=body|{'provider':'development'}).status_code==422
    response=client.post(url,headers=user,json=body)
    assert response.status_code==200,response.text
    tx=response.json()
    assert tx['checkout_url']==checkout_url
    retry=client.post(url,headers=user,json=body).json()
    assert (retry['id'],retry['checkout_url'])==(tx['id'],checkout_url)
    wallet=api+'/credits/wallet'
    assert client.get(wallet,headers=user).json()['balance']==0
    checkout.update(status='completed',order={'id':'ord_fixture','mode':mode,'type':'onetime','status':'paid','product':'prod_fixture',
                                              'amount':101,'amount_paid':100,'currency':'USD'})
    event={'id':'evt_fixture','eventType':'checkout.completed','created_at':int(time.time()*1000),'object':checkout}
    def deliver(event):
        raw=json.dumps(event).encode()
        sig=hmac.new(b'fixture-signing-key',raw,hashlib.sha256).hexdigest()
        return client.post(api+'/payments/webhooks/'+provider,content=raw,headers={'creem-signature':sig})
    assert deliver(event|{'object':checkout|{'mode':'test' if live else 'prod'}}).status_code==401
    assert deliver(event).status_code==503
    assert client.get(wallet,headers=user).json()['balance']==0
    checkout['order']['amount']=100
    if live:
        checkout['order']['amount_paid']=99
        assert deliver(event).status_code==503
        assert client.get(wallet,headers=user).json()['balance']==0
        checkout['order']['amount_paid']=100
    event['id']='evt_paid_fixture'
    for _ in range(2):
        response=deliver(event)
        assert response.status_code==200,response.text
    assert client.get(wallet,headers=user).json()['balance']==1
    assert client.get(f"{api}/transactions/{tx['id']}/receipt",headers=user).json()['document']['development'] is not live
    with SessionLocal.begin() as db:
        from app.operations import platform
        totals=platform(user=None,db=db)['collection_totals_by_currency']['USD']
    assert totals['verified' if live else 'sandbox']['gross_minor']==100
    assert totals['sandbox' if live else 'verified']['gross_minor']==0


@pytest.mark.parametrize(('live','tier','minor','limit'), [
    (False,'pro-plus',723,150), (True,'pro-plus',723,150), (True,'pro',542,100),
])
def test_creem_prepaid_term_uses_verified_product(client, monkeypatch, live, tier, minor, limit):
    from app import creem
    from app.billing import seed_plans
    from app.db import SessionLocal

    user = account(client, 'creem-pro-plus')
    environment = 'live' if live else 'test'
    mode = 'prod' if live else 'test'
    provider = 'creem_live' if live else 'creem'
    plan_id = f'creem-{tier}-30d' + ('-live-v1' if live else '-v1')
    for key, value in {
        'app_env': 'production' if live else 'hosted-sandbox', 'public_report_base_url': 'https://example.com',
        'creem_live_enabled': live, 'creem_live_sales_paused':False,
        f'creem_{environment}_api_key': 'creem_fixture',
        f'creem_{environment}_webhook_secret': 'fixture-signing-key',
        f'creem_{environment}_product_id': 'prod_credit',
        f"creem_{environment}_{tier.replace('-', '_')}_product_id": 'prod_proplus',
    }.items():
        monkeypatch.setattr(settings, key, value)
    with SessionLocal.begin() as db:
        seed_plans(db)

    checkout = {'id': 'ch_proplus', 'mode': mode, 'product': 'prod_proplus', 'units': 1, 'status': 'pending'}

    def transport(self, method, path, **kwargs):
        if path == '/v1/products':
            assert kwargs['params']['product_id'] == 'prod_proplus'
            return {'id':'prod_proplus','status':'active','billing_type':'onetime','currency':'USD','price':minor,'mode':mode,'tax_mode':'inclusive'}
        if method == 'POST':
            assert kwargs['json']['product_id'] == 'prod_proplus'
            checkout['request_id'] = kwargs['json']['request_id']
            path = 'checkout' if live else 'test/checkout'
            return checkout | {'checkout_url':f'https://creem.io/{path}/prod_proplus/session'}
        return checkout

    monkeypatch.setattr(creem.CreemPaymentProvider, '_request', transport)
    catalog_plan = next(p for p in client.get('/api/v1/plans').json()['plans'] if p['id']==plan_id)
    assert catalog_plan['provider']==provider and catalog_plan['checkout_available']
    order = client.post('/api/v1/payments/create', headers=user, json={
        'plan_id':plan_id,'provider':provider,'idempotency_key':'fixture-pro-plus'}).json()
    assert order['kind'] == 'SUBSCRIPTION_PURCHASE'
    assert client.get('/api/v1/subscriptions/current', headers=user).json() is None
    checkout.update(status='completed', order={'id':'ord_fixture','mode':mode,'type':'onetime','status':'paid','product':'prod_proplus',
                                             'amount':minor,'amount_paid':minor,'currency':'USD'})
    event = {'id':'evt_proplus','eventType':'checkout.completed','created_at':int(time.time()*1000),'object':checkout}
    raw = json.dumps(event).encode()
    signature = hmac.new(b'fixture-signing-key',raw,hashlib.sha256).hexdigest()
    webhook = f'/api/v1/payments/webhooks/{provider}'
    assert client.post(webhook,content=raw,headers={'creem-signature':'invalid'}).status_code==401
    delivery=client.post(webhook,content=raw,headers={'creem-signature':signature}).json()
    if live:
        assert delivery['status']=='PENDING'
        from app.reconcile_payments import run_once
        assert run_once(100)['checked']==1
        assert client.get('/api/v1/transactions',headers=user).json()[0]['status']=='PAID'
    else:
        assert delivery['status']=='PAID'
    assert client.post(webhook,content=raw,headers={'creem-signature':signature}).json()['duplicate']
    sub = client.get('/api/v1/subscriptions/current', headers=user).json()
    assert sub['report_limit'] == limit
    assert len(client.get('/api/v1/subscriptions/history', headers=user).json()) == 1
