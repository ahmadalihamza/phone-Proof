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
    assert client.post(path+'/review',headers=admin,json=approve).status_code==422
    approve.update(amount='1500.00',currency='PKR',matched_parties=True)
    for mismatch in [dict(amount='1499'),dict(currency='USD'),dict(matched_parties=False),
                     dict(received='true'),dict(reference='12345679')]:
        assert client.post(path+'/review',headers=admin,json=approve|mismatch).status_code==422
    with monkeypatch.context() as changed:
        changed.setattr(settings,'easypaisa_number','03000000001')
        assert client.post(path+'/review',headers=admin,json=approve).status_code==409
    assert not client.get(api+'transfers',headers=user).json()['active']
    # Editing a plan cannot alter a customer's pending payment or historical records.
    with SessionLocal.begin() as db:
        saved=db.get(Plan,plan['id'])
        saved.name='New offer'
        saved.price=1700
        saved.report_limit=105
    for _ in range(2):
        assert client.post(path+'/review',headers=admin,json=approve).status_code==200
    sub=client.get(api+'admin/subscriptions?q=Pro',headers=admin).json()
    assert [(s['plan_name'],s['amount']) for s in sub if s['status']=='ACTIVE']==[('Pro','1500.00')]
    assert client.get(api+'account/activity',headers=user).json()['active_subscription']['plan_name']=='Pro'
    assert client.get(api+'admin/users?q=inspector',headers=admin).json()[0]['active_subscription']['plan_name']=='Pro'
    totals=client.get(api+'admin/platform',headers=admin).json()['collection_totals_by_currency']
    assert totals['PKR']['verified']['gross_minor']==150000
    assert totals['USD']['sandbox']['gross_minor']==500
    assert totals['USD']['verified']['gross_minor']==0
    with SessionLocal.begin() as db:
        saved=db.get(Plan,plan['id'])
        saved.name=plan['name']
        saved.price=plan['price']
        saved.report_limit=plan['report_limit']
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
    for reserved in ('ep-invalid','creem-pro-30d-live-v1'):
        assert client.post(root+'credit-offers',headers=user,json=dict(
            id=reserved,name="Credits",audience="PERSONAL",amount_minor=2000,quantity=5)).status_code==422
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


def test_pending_subscription_blocks_competing_payment_channel(client,user,monkeypatch):
    from .test_billing import checkout,settle
    monkeypatch.setattr(settings,'easypaisa_number','03000000000')
    with SessionLocal.begin() as db:
        seed_plans(db)
    base='/api/v1/'
    plan=client.get(base+'transfers',headers=user).json()['plans'][0]
    pending=checkout(client,user)
    assert client.get(base+'transfers',headers=user).json()['plans']==[]
    proof=io.BytesIO()
    Image.new('RGB',(200,300)).save(proof,'PNG')
    def submit():
        return client.post(base+'transfers',headers=user,
                           data=dict(plan_id=plan['id'],terms=plan['terms'],reference='123456789'),
                           files={'proof':('proof.png',proof.getvalue(),'image/png')})
    assert submit().status_code==409
    settle(client,user,pending,'FAILED')
    assert submit().status_code==200
    conflict=client.post(base+'payments/create',headers=user,json=dict(
        plan_id='dealer',provider='development',idempotency_key='new-attempt-01'))
    assert conflict.status_code==409
    assert 'transfer' in conflict.json()['detail'].lower()
