from uuid import uuid4
from datetime import timedelta
from concurrent.futures import ThreadPoolExecutor
import secrets
import pytest
from sqlalchemy import select
from app import reports
from app.billing import Plan, Subscription, Transaction, Usage
from app.config import settings
from app.db import SessionLocal, utcnow
from app.models import Report
from app.shop_models import Shop, GuestHold
from .test_shop_platform import approved, account
from .test_platform import API, create, results_for


def seed(db,shop,limit):
    key='ep-pro' if limit<=100 else 'ep-plus'
    owner=db.get(Shop,shop).owner_id
    if not db.get(Plan,key):
        db.add(Plan(id=key,name='Synthetic plan',price=1500,report_limit=limit))
        db.flush()
    t=Transaction(user_id=owner,plan_id=key,kind='SUBSCRIPTION_PURCHASE',idempotency_key=str(uuid4()),
                  amount=1500,provider='easypaisa_manual',status='PAID',fulfillment_status='FULFILLED')
    db.add(t)
    db.flush()
    term=Subscription(user_id=owner,plan_id=key,transaction_id=t.id,report_limit=limit,
                      current_period_end=utcnow()+timedelta(days=30))
    db.add(term)
    db.flush()
    return term.id


def setup(client,monkeypatch,limit):
    monkeypatch.setattr(settings,'require_cosmetic',False)
    admin=account(client,'admin',True)
    owner,shop=approved(client,admin,'sponsor')
    with SessionLocal.begin() as db:
        seed(db,shop,limit)
    return owner,admin,shop


def invitation(client,owner,**kwargs):
    response=client.post(API+'/shop/guests',headers=owner,json=kwargs)
    assert response.status_code==201,response.text
    v=response.json()
    return dict(session=v['id'],code=v['code'],client=secrets.token_hex(32),
                model='Fixture',consent=True,version='guest-v1')


def access(body):
    return {k:body[k] for k in ('session','client')}


def join(client,body):
    result=client.post(API+'/guest/invite/claim',json=body)
    assert result.status_code==200,result.text
    return access(body)|{'token':result.json()['token'],'inspection_id':result.json()['inspection_id']}


def counts(client,owner):
    d=client.get(API+'/shop/guests',headers=owner).json()
    return d['used'],d['reserved'],d['available']


@pytest.mark.parametrize('limit',[100,150])
def test_guest_cycle(client,monkeypatch,user,limit):
    owner,admin,shop=setup(client,monkeypatch,limit)
    if limit==150:
        monkeypatch.setattr(settings,'require_cosmetic',True)
        assert client.post(API+'/shop/guests',headers=owner,json={}).status_code==409
        monkeypatch.setattr(settings,'guest_functional_only',True)
    old=invitation(client,owner)
    body=invitation(client,owner,replace=old['session'])
    assert client.post(API+'/guest/invite/claim',json=old).status_code==404
    assert counts(client,owner)==(0,0,limit)
    code=body['code'].lower()
    assert client.post(API+'/guest/invite/preview',json={'code':code[:4]+' - '+code[4:]}).json()['shop']=='sponsor'
    assert client.post(API+'/guest/invite/preview',json={'code':'A'*20}).status_code==422
    assert client.post(API+'/guest/invite/claim',json=body|{'consent':False}).status_code==409
    guest=join(client,body)
    assert client.post(API+'/guest/invite/claim',json=body).status_code==404
    assert counts(client,owner)==(0,1,limit-1)
    assert client.get(API+'/billing/entitlements',headers=owner).json()['remaining']==limit-1
    assert client.post(API+'/guest/resume',json=access(body)).json()['token']==guest['token']
    assert client.get(API+'/auth/me',headers={'Authorization':'Bearer '+guest['token']}).status_code==401
    path=API+'/shop/guests/'+body['session']+'/cancel'
    assert client.post(path,headers=user).status_code==403
    assert client.post(path,headers=owner).status_code==200
    assert counts(client,owner)==(0,0,limit)
    ref,profile=create(client,user)
    profile['device']={'model':'Fixture'}
    for used in (1,2):
        body=invitation(client,owner)
        guest=join(client,body)
        rows=results_for(client,user,ref,profile)
        data=guest|{'profile':profile,'results':rows}
        assert client.post(API+'/guest/finish',json=data|{'results':rows+[rows[0]]}).status_code==422
        status=client.post(API+'/guest/progress',json=access(body)|{'token':guest['token'],'progress':5,'total':12})
        assert status.json()['progress']==5
        assert client.get(API+'/shop/guests',headers=owner).json()['open'][0]['progress']==5
        assert client.post(API+'/guest/finish',json=data|{'results':rows[:1]}).status_code==409
        assert client.post(API+'/guest/finish',json=data|{'client':secrets.token_hex(32)}).status_code==410
        assert client.post(API+'/guest/finish',json=data|{'inspection_id':str(uuid4())}).status_code==403
        with monkeypatch.context() as m:
            m.setattr(reports,'signing_key',lambda: (_ for _ in ()).throw(RuntimeError('fixture')))
            with pytest.raises(RuntimeError):
                client.post(API+'/guest/finish',json=data)
        assert counts(client,owner)==(used-1,1,limit-used)
        result=client.post(API+'/guest/finish',json=data)
        assert result.status_code==200,result.text
        assert client.post(API+'/guest/finish',json=data).json()==result.json()
        assert client.post(API+'/guest/resume',json=access(body)).status_code==410
        path=API+'/shop/sessions/'+body['session']
        assert client.get(path,headers=owner).json()['report']['status']=='VALID'
        assert client.get(path+'/pdf',headers=user).status_code==403
        for _ in range(5):
            assert client.get(path+'/pdf',headers=owner).content.startswith(b'%PDF')
        assert counts(client,owner)==(used,0,limit-used)
        assert client.get(API+'/shop/customers',headers=owner).json()==[]
        with SessionLocal() as db:
            report=db.get(Report,result.json()['report_id'])
            assert report.payload['cosmetic']['score'] is None
            assert 'Guest functional inspection only' in report.payload['disclaimer']
            assert client.get(API+'/verify/'+report.public_token).status_code==200
            assert db.get(Usage,report.inspection_id).user_id==db.get(Shop,shop).owner_id


def test_last_unit_and_revocation(client,monkeypatch):
    owner,admin,shop=setup(client,monkeypatch,1)
    first,second=invitation(client,owner),invitation(client,owner)
    with ThreadPoolExecutor(2) as pool:
        attempts=list(pool.map(lambda d:client.post(API+'/guest/invite/claim',json=d),[first,second]))
    assert sorted(r.status_code for r in attempts)==[200,409]
    body=[first,second][next(i for i,r in enumerate(attempts) if r.status_code==200)]
    a=access(body)
    token=client.post(API+'/guest/resume',json=a).json()['token']
    assert client.post(API+'/guest/withdraw',json=a|{'token':token}).status_code==200
    assert counts(client,owner)==(0,0,1)
    body=invitation(client,owner)
    assert client.post(API+'/guest/invite/decline',json={'code':body['code']}).status_code==200
    assert client.post(API+'/guest/invite/claim',json=body).status_code==404
    body=invitation(client,owner)
    join(client,body)
    with SessionLocal.begin() as db:
        db.get(GuestHold,body['session']).until=utcnow()-timedelta(seconds=1)
    assert counts(client,owner)==(0,0,1)
    assert client.post(API+'/guest/resume',json=access(body)).status_code==410
    body=invitation(client,owner)
    join(client,body)
    assert client.post(API+'/admin/shops/'+shop+'/decision',headers=admin,json=dict(status='SUSPENDED',reason='fixture')).status_code==200
    assert client.post(API+'/guest/resume',json=access(body)).status_code==410
