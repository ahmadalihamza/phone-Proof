import io
from PIL import Image
from sqlalchemy import select
from app.config import settings
from app.db import SessionLocal
from app.billing import Subscription,Transaction,PaymentReceipt,seed_plans
from app.models import User


def test_review(client,user,monkeypatch):
    monkeypatch.setattr(settings,'easypaisa_number','03000000000')
    api='/api/v1/'
    def register(name):
        r=client.post(api+'auth/register',json={'email':name+'@example.com','password':'only-fixture-123'})
        return {'Authorization':'Bearer '+r.json()['access_token']}
    admin=register('review')
    other=register('buyer2')
    with SessionLocal.begin() as db:
        seed_plans(db)
        db.scalar(select(User).where(User.email=='review@example.com')).role='system_admin'
    # A paid manual term can replace only a known Creem sandbox subscription.
    from app.billing import Plan
    from app.db import utcnow
    from datetime import timedelta
    with SessionLocal.begin() as db:
        owner=db.scalar(select(User).where(User.email=='inspector@example.com'))
        demo=Plan(id='creem-pro-30d-v1',name='Demo',price=5,currency='USD',report_limit=100)
        db.add(demo)
        db.flush()
        tx=Transaction(user_id=owner.id,plan_id=demo.id,provider='creem',status='PAID',
                       amount=5,currency='USD',kind='SUBSCRIPTION_PURCHASE',idempotency_key='demo-test')
        db.add(tx)
        db.flush()
        db.add(Subscription(user_id=owner.id,plan_id=demo.id,transaction_id=tx.id,
                            report_limit=100,current_period_end=utcnow()+timedelta(days=30)))
    assert not client.get(api+'transfers',headers=user).json()['active']
    plan=client.get(api+'transfers',headers=user).json()['plans'][0]
    img=io.BytesIO()
    Image.new('RGB',(300,400)).save(img,'PNG')
    def submit(headers,ref='12345678',file=img.getvalue()):
        return client.post(api+'transfers',headers=headers,data={'reference':ref,'plan_id':plan['id'],'terms':plan['terms']},
                           files={'proof':('proof.png',file,'image/png')})
    assert submit(user,file=b'bad').status_code==422
    first=submit(user).json()['latest']
    assert submit(user).json()['latest']==first
    assert submit(other,'012345678').status_code==409
    base=api+'admin/transfers/'
    path=base+first['id']
    assert client.get(path+'/proof',headers=other).status_code==403
    assert client.get(path+'/proof',headers=admin).content.startswith(b'\xff\xd8')
    assert client.get(base+'summary',headers=admin).json()['PENDING']==1
    assert client.get(base.rstrip('/'),headers=admin).json()[0]['id']==first['id']
    approve={'action':'APPROVED','received':True,'reference':'12345678'}
    assert client.post(path+'/review',headers=user,json=approve).status_code==403
    assert client.post(path+'/review',headers=admin,json=dict(approve,received=False)).status_code==422
    for _ in range(2):
        assert client.post(path+'/review',headers=admin,json=approve).status_code==200
    assert client.get(path+'/proof',headers=admin).status_code==404
    assert submit(other).status_code==409
    assert client.get(api+'transfers',headers=user).json()['active']
    assert client.get(api+'billing/entitlements',headers=user).json()['remaining']==100
    second=submit(other,'56789123').json()['latest']
    assert client.post(base+second['id']+'/review',headers=admin,json={'action':'REJECTED','reason':'Deposit missing'}).status_code==200
    assert submit(other,'56789123').status_code==200
    with SessionLocal() as db:
        assert db.scalars(select(Transaction).where(Transaction.provider=='easypaisa_manual')).one().status=='PAID'
        assert db.scalars(select(Subscription).where(Subscription.status=='ACTIVE')).one().report_limit==100
        assert db.scalars(select(Subscription).where(Subscription.status=='CANCELLED')).one().plan_id=='creem-pro-30d-v1'
        assert db.scalars(select(PaymentReceipt)).one().document['development'] is False


def test_admin_account_and_plan_management(client,user,monkeypatch):
    root='/api/v1/admin/'
    data={'email':'invited@example.com','display_name':'Invited'}
    assert client.post(root+'users/invite',headers=user,json=data).status_code==403
    with SessionLocal.begin() as db:
        db.scalar(select(User)).role='system_admin'
    monkeypatch.setattr(settings,'smtp_host','localhost')
    monkeypatch.setattr(settings,'smtp_from','test@example.com')
    created=client.post(root+'users/invite',headers=user,json=data)
    assert created.status_code==201,created.text
    assert client.post(root+'users/invite',headers=user,json=data).status_code==409
    path=root+'users/'+created.json()['id']+'/manage'
    assert client.post(path,headers=user,json={'display_name':'Updated'}).status_code==200
    assert client.post(path,headers=user,json={'display_name':'','revoke':True}).status_code==200
    with SessionLocal() as db:
        target=db.get(User,created.json()['id'])
        assert target.display_name=='Updated' and target.session_version==1
    plan=dict(id='ep-unique',name='Extended',price='1500',report_limit=100,period_days=30,create_only=True)
    assert client.post(root+'plans',json=plan,headers=user).status_code==200
    assert client.post(root+'plans',json=plan,headers=user).status_code==409
    for active in [False,True]:
        assert client.post(root+'plans',json=dict(plan,create_only=False,active=active),headers=user).status_code==200
        assert next(p for p in client.get(root+'plans',headers=user).json() if p['id']==plan['id'])['active']==active
