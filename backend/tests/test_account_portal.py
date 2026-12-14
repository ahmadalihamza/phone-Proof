from uuid import uuid4
import hashlib
import hmac
import json
import time

from app.config import settings
from app.payment_providers import safepay_configured, SafepayPaymentProvider, ProviderUnavailable
import pytest

from .test_platform import create
from .test_shop_platform import account, buy


def test_account_activity_and_admin_paid_subscription_are_scoped(client):
    api = '/api/v1'
    member = account(client, 'account-portal')
    separate = account(client, 'separate-user')
    admin = account(client, 'portal-operator', True)
    inspection, _ = create(client, member)
    purchase = buy(client, member, 'dealer')
    assert client.get('/user').status_code == 200
    assert client.get(api+'/account/activity').status_code == 401
    data = client.get(api+'/account/activity', headers=member).json()
    assert data['stats']['inspections'] == 1
    assert data['active_subscription']['plan_id'] == 'dealer'
    assert data['recent_inspections'][0]['id'] == inspection
    assert client.get(api+f'/account/inspections/{inspection}', headers=separate).status_code == 404
    assert client.get(api+'/admin/subscriptions', headers=member).status_code == 403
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


def test_creem_test_checkout_requires_verified_order_and_grants_one_credit(client,monkeypatch):
    from app import creem
    from app.credits import seed_offers
    from app.db import SessionLocal
    from app.payment_providers import get_provider

    user=account(client,'creem-fixture')
    for key,value in {
        'creem_test_api_key':'test-key','creem_test_product_id':'prod_fixture',
        'creem_test_webhook_secret':'fixture-signing-key','public_report_base_url':'https://example.com',
    }.items():
        monkeypatch.setattr(settings,key,value)
    with SessionLocal.begin() as db:
        seed_offers(db)

    checkout={'id':'ch_fixture','mode':'test','product':'prod_fixture','units':1,'status':'pending'}
    checkout_url='https://www.creem.io/test/checkout/ch_fixture'
    def transport(self,method,path,**kwargs):
        if path=='/v1/products':
            return {'id':'prod_fixture','billing_type':'onetime','currency':'USD','price':100,'mode':'test'}
        if method=='POST':
            checkout['request_id']=kwargs['json']['request_id']
            return checkout | {'checkout_url':checkout_url}
        return checkout
    monkeypatch.setattr(creem.CreemTestProvider,'_request',transport)
    assert isinstance(get_provider('creem',None),creem.CreemTestProvider)
    api='/api/v1'
    url=api+'/payments/create'
    body={'plan_id':creem.PLAN_ID,'provider':'creem','idempotency_key':'fixture-creem-order'}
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
    checkout.update(status='completed',order={'type':'onetime','status':'paid','product':'prod_fixture',
                                              'amount':101,'currency':'USD'})
    event={'id':'evt_fixture','eventType':'checkout.completed','created_at':int(time.time()*1000),'object':checkout}
    def deliver(event):
        raw=json.dumps(event).encode()
        sig=hmac.new(b'fixture-signing-key',raw,hashlib.sha256).hexdigest()
        return client.post(api+'/payments/webhooks/creem',content=raw,headers={'creem-signature':sig})
    assert deliver(event).status_code==503
    assert client.get(wallet,headers=user).json()['balance']==0
    checkout['order']['amount']=100
    event['id']='evt_paid_fixture'
    for _ in range(2):
        response=deliver(event)
        assert response.status_code==200,response.text
    assert client.get(wallet,headers=user).json()['balance']==1
    assert client.get(f"{api}/transactions/{tx['id']}/receipt",headers=user).json()['document']['development']
