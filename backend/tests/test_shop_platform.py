from datetime import timedelta
from uuid import uuid4
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
import cv2
import numpy as np
from pypdf import PdfReader
from sqlalchemy import select
from app.db import SessionLocal,utcnow
from app.models import PdfDelivery, User
from app.shop_models import ShopSession
from app.config import settings
from .test_platform import API,create,batch,results_for


def account(client,label,admin=False):
    email=label+'@example.com'
    credentials={'email':email,'password':'platform-test-password'}
    result=client.post(API+'/auth/register',json=credentials)
    assert result.status_code==201,result.text
    if admin:
        with SessionLocal.begin() as db:
            db.scalar(select(User).where(User.email==email)).role='system_admin'
    return {'Authorization':'Bearer '+result.json()['access_token']}


def approved(client,admin,label):
    owner=account(client,label)
    app=client.post(API+'/shop/application',headers=owner,json={'name':label,'city':'Lahore'})
    assert app.status_code==201,app.text
    shop=app.json()['id']
    assert client.get(API+'/shop/overview',headers=owner).status_code==403
    assert client.post(f'{API}/admin/shops/{shop}/decision',headers=admin,json={'status':'APPROVED'}).status_code==200
    return owner,shop


def pair(client,shop,customer,inspection):
    invitation=client.post(API+'/shop/sessions',headers=shop).json()
    code={'code':invitation['code']}
    assert client.post(API+'/shop-pairing/preview',headers=customer,json=code).status_code==200
    body=code|{'inspection_id':inspection,'consent':True}
    assert client.post(API+'/shop-pairing/consent',headers=customer,json=body).status_code==200
    assert client.post(API+'/shop-pairing/consent',headers=customer,json=body).status_code==404
    return '/shop/sessions/'+invitation['id']


def buy(client,owner,plan,outcome='PAID'):
    payload={'provider':'development','plan_id':plan,'idempotency_key':str(uuid4())}
    result=client.post(API+'/payments/create',headers=owner,json=payload)
    assert result.status_code==200,result.text
    tx=result.json()
    assert client.post(API+'/payments/create',headers=owner,json=payload).json()['id']==tx['id']
    for _ in range(2):
        settled=client.post(f"{API}/payments/{tx['id']}/development-settle",headers=owner,json={'outcome':outcome})
        assert settled.status_code==200,settled.text
    return tx


def test_shop_end_to_end(client,user,monkeypatch):
    monkeypatch.setattr(settings,'require_cosmetic',False)
    admin=account(client,'operator',True)
    owner,shop_id=approved(client,admin,'shop-a')
    other,_=approved(client,admin,'shop-b')
    inspection,profile=create(client,user)
    path=pair(client,owner,user,inspection)
    assert client.get(API+path,headers=other).status_code==404
    assert client.get(API+path).status_code==401
    assert client.get(API+'/admin/shops',headers=owner).status_code==403
    assert client.get(API+'/inspections/'+inspection,headers=owner).status_code==404
    batch(client,user,inspection,results_for(client,user,inspection,profile))
    assert client.get(API+path,headers=owner).json()['checks']
    assert client.post(API+path+'/finalize',headers=owner).status_code==402
    buy(client,owner,'business-basic-v1','FAILED')
    buy(client,owner,'business-basic-v1','CANCELLED')
    wallet=API+'/credits/wallet?audience=SHOP'
    assert client.get(wallet,headers=owner).json()['balance']==0
    purchase=buy(client,owner,'business-basic-v1')
    assert purchase['plan_snapshot']['amount_minor']==200000
    assert client.get(wallet,headers=owner).json()['balance']==100
    totals=client.get(API+'/admin/platform',headers=admin).json()['collection_totals']
    assert totals['sandbox']=={'gross_minor':200000,'refunded_minor':0,'net_collected_minor':200000}
    assert totals['verified']['gross_minor']==0
    result=client.post(API+path+'/finalize',headers=owner)
    assert result.status_code==200,result.text
    report=result.json()
    assert client.post(API+path+'/finalize',headers=owner).json()['id']==report['id']
    from app import reports
    render=reports.generate_pdf
    def fail_pdf(*args):
        raise ValueError('Injected renderer failure')
    monkeypatch.setattr(reports,'generate_pdf',fail_pdf)
    assert client.get(API+path+'/pdf',headers=owner).status_code==503
    with SessionLocal() as db:
        assert db.get(PdfDelivery,report['id']).status=='FAILED'
    monkeypatch.setattr(reports,'generate_pdf',render)
    pdf=client.get(API+path+'/pdf',headers=owner)
    assert pdf.content.startswith(b'%PDF')
    links=[]
    reader=PdfReader(BytesIO(pdf.content))
    for page in reader.pages:
        for image in page.images:
            pixels=cv2.imdecode(np.frombuffer(image.data,np.uint8),cv2.IMREAD_GRAYSCALE)
            url,_,_=cv2.QRCodeDetector().detectAndDecode(pixels)
            if url: links.append(url)
    assert links==[report['verification_url']]
    assert client.get(API+path+'/pdf',headers=owner).content==pdf.content
    assert client.get(API+path+'/pdf',headers=other).status_code==404
    assert client.get(wallet,headers=owner).json()['balance']==99
    assert client.get(API+'/reports/'+report['id'],headers=user).json()['hash']==report['hash']
    assert client.get(f'{API}/inspections/{inspection}/report',headers=user).json()['id']==report['id']
    assert client.get(f'{API}/inspections/{inspection}/report',headers=other).status_code==404
    public=client.get(API+'/verify/'+report['public_token']).json()
    assert public['status']=='VALID'
    assert 'masked_imei' not in public['payload']
    assert client.get(API+'/shop/overview',headers=owner).json()['score_samples']==1
    assert client.get(API+'/admin/inspections/'+inspection,headers=admin).json()['report']['signature_valid']
    refund=client.post(API+'/transactions/'+purchase['id']+'/refund',headers=owner,json={'reason':'Sandbox return request'}).json()
    assert client.post(API+'/admin/refunds/'+refund['id']+'/approve',headers=admin).status_code==409
    assert client.post(API+'/admin/reports/'+report['id']+'/revoke',headers=admin,json={'reason':'Test revocation'}).status_code==200
    assert client.get(API+path,headers=owner).json()['report']['status']=='REVOKED'
    assert client.get(API+path+'/pdf',headers=owner).content!=pdf.content
    assert client.post(f'{API}/admin/shops/{shop_id}/decision',headers=admin,json={'status':'SUSPENDED','reason':'Under review'}).status_code==200
    assert client.get(API+path,headers=owner).status_code==403
    assert client.post(API+'/shop/sessions',headers=owner).status_code==403


def test_supersession_preserves_signed_evidence_and_scope(client,user,monkeypatch):
    monkeypatch.setattr(settings,'require_cosmetic',False)
    admin=account(client,'reviewer',True)
    reports=[]
    for _ in range(2):
        buy(client,user,'individual-v1')
        inspection,profile=create(client,user)
        batch(client,user,inspection,results_for(client,user,inspection,profile))
        issued=client.post(f'{API}/inspections/{inspection}/finalize',headers=user)
        assert issued.status_code==200,issued.text
        reports.append(issued.json())
    a,b=reports
    body={'replacement_id':b['id'],'reason':'Customer requested a second inspection'}
    route=f"{API}/admin/reports/{a['id']}/supersede"
    assert client.post(route,headers=user,json=body).status_code==403
    assert client.post(route,headers=admin,json=body).status_code==200
    prior=client.get(f"{API}/reports/{a['id']}",headers=user).json()
    assert prior['status']=='SUPERSEDED'
    assert prior['hash']==a['hash'] and prior['payload']==a['payload']
    assert client.get(f"{API}/verify/{a['public_token']}").json()['replacement_id']==b['id']


def test_browser_session_requires_origin_and_uses_separate_credentials(client):
    origin={'Origin':'http://testserver','X-PhoneProof-Request':'dashboard'}
    registration={'email':'browser-user@example.com','password':'browser-test-password'}
    assert client.post('/web/auth/shop/register',json=registration).status_code==403
    result=client.post('/web/auth/shop/register',headers=origin,json=registration)
    assert result.status_code==201,result.text
    assert 'HttpOnly' in result.headers['set-cookie'] and 'SameSite=strict' in result.headers['set-cookie']
    assert 'refresh_token' not in result.json()
    cookie=client.cookies.get('pp_web')
    assert client.post(API+'/auth/refresh',headers=origin,json={'refresh_token':cookie}).status_code==401
    assert client.post(API+'/shop/application',headers={**origin,'Origin':'http://example.com'},
                       json={'name':'Denied Shop','city':'Lahore'}).status_code==403
    assert client.get(API+'/admin/platform').status_code==403
    assert client.post('/web/auth/logout',headers=origin,json={}).status_code==200
    client.cookies.set('pp_web',cookie)
    assert client.get(API+'/auth/me').status_code==401


def test_refused_expired_and_withdrawn_consent(client,user):
    admin=account(client,'admin',True)
    owner,_=approved(client,admin,'retailer')
    inspection,_=create(client,user)
    code=client.post(API+'/shop/sessions',headers=owner).json()['code']
    assert client.post(API+'/shop-pairing/decline',headers=user,json={'code':code}).status_code==200
    assert client.post(API+'/shop-pairing/preview',headers=user,json={'code':code}).status_code==404
    invitation=client.post(API+'/shop/sessions',headers=owner).json()
    with SessionLocal.begin() as db: db.get(ShopSession,invitation['id']).expires_at=utcnow()-timedelta(minutes=1)
    assert client.post(API+'/shop-pairing/preview',headers=user,json={'code':invitation['code']}).status_code==404
    path=pair(client,owner,user,inspection)
    assert client.post(API+'/inspections/'+inspection+'/shop/withdraw',headers=user).status_code==200
    assert client.get(API+path,headers=owner).json()['inspection_id'] is None
    assert client.post(API+path+'/finalize',headers=owner).status_code==409


def test_concurrent_personal_credit_and_refund(client,user,monkeypatch):
    monkeypatch.setattr(settings,'require_cosmetic',False)
    monkeypatch.setattr(settings,'trial_enabled',False)
    buy(client,user,'individual-v1')
    targets=[]
    for _ in range(2):
        i,p=create(client,user)
        batch(client,user,i,results_for(client,user,i,p));targets.append(i)
    def finalize(i):return client.post(API+'/inspections/'+i+'/finalize',headers=user).status_code
    with ThreadPoolExecutor(2) as pool: assert sorted(pool.map(finalize,targets))==[200,402]
    assert client.get(API+'/credits/wallet',headers=user).json()['balance']==0
    admin=account(client,'refund-admin',True)
    purchase=buy(client,user,'individual-v1')
    refund=client.post(API+'/transactions/'+purchase['id']+'/refund',headers=user,json={'reason':'Unused sandbox credit'}).json()
    assert client.post(API+'/admin/refunds/'+refund['id']+'/approve',headers=admin).status_code==200
    assert client.get(API+'/credits/wallet',headers=user).json()['balance']==0
