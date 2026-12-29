"""Opt-in acceptance against PostgreSQL, using a new disposable schema per run.

Set TEST_POSTGRES_URL to a dedicated PostgreSQL test database. CI supplies one.
SQLite tests cannot establish the locking or PostgreSQL trigger guarantees here.
"""
import hashlib
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import subprocess
import sys
from threading import Barrier, Event, current_thread
from uuid import uuid4

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, func, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import sessionmaker

from app import auth, billing, credits, payments, reports
from app.config import settings
from app.db import utcnow
from app.models import Audit, Inspection, RefreshToken, Report, Result, User
from app.registry import DEFINITIONS
from app.shop_models import CreditEntry, Shop, ShopSession


pytestmark = pytest.mark.skipif(not os.environ.get('TEST_POSTGRES_URL'), reason='TEST_POSTGRES_URL is not configured')


@pytest.fixture(scope='module')
def postgres():
    url = make_url(os.environ['TEST_POSTGRES_URL'])
    assert url.get_backend_name() == 'postgresql', 'Use a dedicated PostgreSQL test database'
    schema = 'phoneproof_acceptance_' + uuid4().hex
    admin = create_engine(url)
    with admin.begin() as connection:
        connection.execute(text(f'CREATE SCHEMA "{schema}"'))
    scoped_url = url.update_query_dict({'options': f'-csearch_path={schema} -clock_timeout=10s -cstatement_timeout=15s'})
    engine = create_engine(scoped_url, pool_size=6)
    directory = Path(__file__).resolve().parents[1]
    try:
        environment = os.environ | {'DATABASE_URL': scoped_url.render_as_string(hide_password=False)}
        for args in [('upgrade', 'head'), ('check',)]:
            result = subprocess.run([sys.executable, '-m', 'alembic', *args], cwd=directory,
                env=environment, capture_output=True, text=True, timeout=120)
            assert result.returncode == 0, result.stdout + result.stderr
        yield engine, sessionmaker(engine, expire_on_commit=False)
    finally:
        engine.dispose()
        with admin.begin() as connection:
            connection.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
        admin.dispose()


def account(sessions):
    with sessions() as db:
        user = User(email=f'fixture-{uuid4().hex}@example.com', password_hash=auth.hasher.hash('Postgres-fixture-2026'))
        db.add(user)
        db.flush()
        identity = user.id
        billing.seed_plans(db)
        db.commit()
    return identity


def test_concurrent_password_signup_reports_duplicate(postgres):
    _,sessions=postgres
    data=auth.Credentials(email=f'register-{uuid4().hex}@example.com',password='Postgres-fixture-2026')
    gate=Barrier(2)

    def register():
        try:
            with sessions.begin() as db:
                gate.wait(timeout=5)
                auth.register(data,db)
            return 201
        except HTTPException as error:
            return error.status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        requests=[pool.submit(register) for _ in range(2)]
        assert sorted(request.result(timeout=20) for request in requests)==[201,409]


def test_dashboard_signup_login_and_subscription_persist_in_postgresql(postgres, monkeypatch):
    from app import db, main
    from .test_platform import create
    from .test_shop_platform import buy

    engine,sessions=postgres
    monkeypatch.setattr(db,'SessionLocal',sessions)
    monkeypatch.setattr(main,'SessionLocal',sessions)
    monkeypatch.setattr(main,'engine',engine)
    monkeypatch.setattr(settings,'database_url',engine.url.render_as_string(hide_password=False))
    origin={'Origin':'http://testserver','X-PhoneProof-Request':'dashboard'}
    customer={'email':f'portal-{uuid4().hex}@example.com','password':'Postgres-fixture-2026'}
    administrator={'email':f'operator-{uuid4().hex}@example.com','password':'Postgres-admin-fixture-2026'}
    with sessions.begin() as session:
        session.add(User(email=administrator['email'],password_hash=auth.hasher.hash(administrator['password']),
                         role='system_admin'))
    main.rate_events.clear()
    with TestClient(main.app) as browser:
        assert browser.post('/web/auth/user/register',json=customer,headers=origin).status_code==201
        identity=browser.get('/api/v1/auth/me').json()
        with sessions() as session:
            assert session.get(User,identity['id']).email==customer['email']
        token=browser.post('/api/v1/auth/login',json=customer,headers=origin).json()['access_token']
        bearer={'Authorization':'Bearer '+token}|origin
        create(browser,bearer)
        order=buy(browser,bearer,'dealer')
        assert browser.post('/web/auth/logout',json={},headers=origin).status_code==200
        assert browser.get('/api/v1/account/activity').status_code==401
        assert browser.post('/web/auth/user/password',json=customer,headers=origin).status_code==200
        activity=browser.get('/api/v1/account/activity').json()
        assert activity['stats']['inspections']==1
        assert activity['active_subscription']['plan_id']=='dealer'
        assert browser.get('/api/v1/admin/subscriptions').status_code==403
        assert browser.post('/web/auth/admin/password',json=administrator,headers=origin).status_code==200
        members=browser.get('/api/v1/admin/users',params={'q':customer['email']}).json()
        subscriptions=browser.get('/api/v1/admin/subscriptions',params={'q':customer['email'],'status':'ACTIVE'}).json()
        assert members[0]['id']==identity['id']
        assert subscriptions[0]['transaction_id']==order['id']


def inspection(sessions, owner_id):
    definition = next(d for d in DEFINITIONS if d['weight'] > 0 and d['implementation'] == 'ENABLED'
                      and '{camera_id}' not in d['id'])
    timestamp = utcnow().isoformat()
    payload = {'id': str(uuid4()), 'check_id': definition['id'], 'definition_version': definition['version'],
        'status': 'PASS', 'measured_value': {}, 'evidence': {'fixture': 'synthetic PostgreSQL acceptance'},
        'message': 'No real phone tested', 'app_version': 'acceptance', 'started_at': timestamp,
        'completed_at': timestamp}
    with sessions() as db:
        row = Inspection(owner_id=owner_id, definitions=[definition], score_rule_version=1)
        db.add(row)
        db.flush()
        db.add(Result(id=payload['id'], inspection_id=row.id, check_id=definition['id'], payload=payload,
            payload_hash=hashlib.sha256(reports.canonical(payload).encode()).hexdigest()))
        db.commit()
        return row.id


def test_postgresql_migrations_and_raw_sql_financial_guards(postgres):
    engine, sessions = postgres
    identity = account(sessions)
    with sessions() as db:
        tx = billing.Transaction(user_id=identity, idempotency_key=str(uuid4()), kind='SUBSCRIPTION_PURCHASE',
            plan_id='dealer', amount=2999, currency='PKR', provider='development')
        audit = Audit(actor_id=identity, event='POSTGRES_ACCEPTANCE')
        db.add_all([tx, audit])
        db.commit()
        transaction_id, audit_id = tx.id, audit.id
    for statement, values in [
        ('UPDATE transactions SET amount=1 WHERE id=:id', {'id': transaction_id}),
        ('DELETE FROM transactions WHERE id=:id', {'id': transaction_id}),
        ("UPDATE audit_events SET event='REWRITTEN' WHERE id=:id", {'id': audit_id}),
        ('DELETE FROM audit_events WHERE id=:id', {'id': audit_id}),
    ]:
        with pytest.raises(DBAPIError):
            with engine.begin() as connection:
                connection.execute(text(statement), values)


def test_postgresql_shop_wallet_debits_once_and_preserves_ledger(postgres,monkeypatch):
    engine,sessions=postgres
    customer,owner=account(sessions),account(sessions)
    targets=[inspection(sessions,customer) for _ in range(2)]
    monkeypatch.setattr(settings,'require_cosmetic',False)
    with sessions.begin() as db:
        shop=Shop(owner_id=owner,name='Postgres acceptance shop',city='Lahore',status='APPROVED')
        db.add(shop)
        db.flush()
        wallet='shop:'+shop.id
        invitations=[ShopSession(shop_id=shop.id,inspection_id=i,state='CONSENTED',
            expires_at=utcnow(),consented_at=utcnow()) for i in targets]
        transaction=billing.Transaction(user_id=owner,idempotency_key=str(uuid4()),kind='CREDIT_PURCHASE',
            plan_id='dealer',amount=50,currency='PKR',provider='development',status='PAID')
        db.add_all([transaction,*invitations])
        db.flush()
        ids=[row.id for row in invitations]
        credit=CreditEntry(wallet=wallet,kind='PURCHASE',quantity=1,transaction_id=transaction.id)
        db.add(credit)
        db.flush()
        credit_id=credit.id
    gate=Barrier(2)

    def issue(id):
        try:
            with sessions.begin() as db:
                user=db.get(User,owner)
                gate.wait(timeout=5)
                credits.shop_finalize(id,user=user,db=db)
            return 200
        except HTTPException as error:
            return error.status_code

    with ThreadPoolExecutor(max_workers=2) as executor:
        assert sorted(executor.map(issue,ids))==[200,402]
    with sessions() as db:
        assert credits.balance(db,wallet)==0
        assert db.scalar(select(func.count()).select_from(CreditEntry).where(
            CreditEntry.wallet==wallet,CreditEntry.kind=='CONSUME'))==1
    with pytest.raises(DBAPIError):
        with engine.begin() as db:
            db.execute(text("UPDATE credit_ledger SET quantity=2 WHERE id=:id"),{'id':credit_id})


def test_entitlement_and_finalize_overlap_without_lock_inversion(postgres, monkeypatch):
    engine, sessions = postgres
    identity = account(sessions)
    inspection_id = inspection(sessions, identity)
    monkeypatch.setattr(settings, 'require_cosmetic', False)
    account_locked, entitlement_requests_account = Event(), Event()

    def observe_account_request(connection, cursor, statement, parameters, context, executemany):
        if current_thread().name.startswith('entitlement') and 'FOR UPDATE' in statement and 'FROM users' in statement:
            entitlement_requests_account.set()

    def finalize():
        with sessions() as db:
            user = db.get(User, identity)
            billing.lock_account(db, user)
            account_locked.set()
            assert entitlement_requests_account.wait(5), 'Entitlement did not request its account lock'
            result = reports.finalize(inspection_id, user=user, db=db)
            db.commit()
            return result

    def entitlement():
        assert account_locked.wait(5)
        with sessions() as db:
            result = billing.report_entitlement(inspection_id, user=db.get(User, identity), db=db)
            db.commit()
            return result

    event.listen(engine, 'before_cursor_execute', observe_account_request)
    try:
        with ThreadPoolExecutor(max_workers=1) as finalizer, ThreadPoolExecutor(max_workers=1, thread_name_prefix='entitlement') as reader:
            signed, access = finalizer.submit(finalize), reader.submit(entitlement)
            assert signed.result(timeout=20)['status'] == 'VALID'
            assert access.result(timeout=20)['can_generate_verified_report'] is True
    finally:
        event.remove(engine, 'before_cursor_execute', observe_account_request)


def test_concurrent_finalization_cannot_overspend_one_trial_report(postgres, monkeypatch):
    _, sessions = postgres
    identity = account(sessions)
    ids = [inspection(sessions, identity) for _ in range(2)]
    monkeypatch.setattr(settings, 'require_cosmetic', False)
    monkeypatch.setattr(settings, 'trial_report_limit', 1)
    barrier = Barrier(2)
    def finalize(inspection_id):
        with sessions() as db:
            user = db.get(User, identity)
            barrier.wait(timeout=5)
            try:
                reports.finalize(inspection_id, user=user, db=db)
                db.commit()
                return 200
            except HTTPException as error:
                db.rollback()
                return error.status_code
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(finalize, ids)) == [200, 402]
    with sessions() as db:
        assert db.scalar(select(func.count()).select_from(billing.Usage).where(billing.Usage.user_id == identity)) == 1
        assert db.scalar(select(func.count()).select_from(Report).join(Inspection).where(Inspection.owner_id == identity)) == 1


def test_concurrent_refresh_reuse_revokes_entire_token_family(postgres):
    _, sessions = postgres
    identity = account(sessions)
    with sessions() as db:
        tokens = auth.issue(db, db.get(User, identity))
        db.commit()
    barrier = Barrier(2)
    def refresh(_):
        with sessions() as db:
            barrier.wait(timeout=5)
            try:
                auth.refresh(auth.RefreshInput(refresh_token=tokens['refresh_token']), db=db)
                db.commit()
                return 200
            except HTTPException as error:
                db.rollback()
                return error.status_code
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(refresh, range(2))) == [200, 401]
    with sessions() as db:
        family = list(db.scalars(select(RefreshToken).where(RefreshToken.user_id == identity)))
        assert len(family) == 2 and all(token.revoked for token in family)


def test_concurrent_checkout_and_settlement_are_idempotent(postgres):
    _, sessions = postgres
    identity = account(sessions)
    data = billing.Checkout(idempotency_key=str(uuid4()), plan_id='dealer', provider='development')
    barrier = Barrier(2)
    def checkout(_):
        with sessions() as db:
            user = db.get(User, identity)
            barrier.wait(timeout=5)
            result = payments.create_checkout(db, user, data)
            db.commit()
            return result
    with ThreadPoolExecutor(max_workers=2) as pool:
        transactions = list(pool.map(checkout, range(2)))
    assert transactions[0]['id'] == transactions[1]['id']
    barrier = Barrier(2)
    def settle(_):
        with sessions() as db:
            user = db.get(User, identity)
            barrier.wait(timeout=5)
            result = billing.settle(transactions[0]['id'], billing.DevelopmentSettlement(outcome='PAID'), user=user, db=db)
            db.commit()
            return result
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert all(result['status'] == 'PAID' for result in pool.map(settle, range(2)))
    with sessions() as db:
        assert db.scalar(select(func.count()).select_from(billing.Subscription).where(billing.Subscription.user_id == identity)) == 1
        assert db.scalar(select(func.count()).select_from(billing.PaymentReceipt).where(
            billing.PaymentReceipt.transaction_id == transactions[0]['id'])) == 1
        assert db.scalar(select(func.count()).select_from(billing.PaymentEvent).where(
            billing.PaymentEvent.transaction_id == transactions[0]['id'])) == 1


def test_creem_concurrent_delivery_and_reconciliation(postgres,monkeypatch):
    import hmac
    import json
    from app.creem import CreemPaymentProvider
    _,sessions=postgres
    for name,value in dict(app_env='production',creem_live_enabled=True,creem_live_sales_paused=False,
                           creem_live_pro_product_id='prod_pg',creem_live_webhook_secret='fixture').items():
        monkeypatch.setattr(settings,name,value)
    identity=account(sessions)
    posts=[]
    def transport(self,method,path,**kwargs):
        if path=='/v1/products':
            return dict(id='prod_pg',billing_type='onetime',currency='USD',price=542,
                        status='active',tax_mode='inclusive')
        assert path=='/v1/checkouts'
        if method=='POST':
            posts.append(kwargs['json']['request_id'])
        return dict(id='ch_pg',request_id=posts[0],product='prod_pg',units=1,mode='prod',
                    checkout_url='https://creem.io/checkout/pg',status='pending' if method=='POST' else 'completed',
                    order=dict(id='ord_pg',mode='prod',product='prod_pg',amount=542,amount_paid=542,
                               currency='USD',status='paid',type='onetime'))
    monkeypatch.setattr(CreemPaymentProvider,'_request',transport)
    barrier=Barrier(2)
    def start(_):
        with sessions() as db:
            data=billing.Checkout(provider='creem_live',plan_id='creem-pro-30d-live-v1',idempotency_key=str(uuid4()))
            barrier.wait(timeout=10)
            result=payments.create_checkout(db,db.get(User,identity),data)
            db.commit()
            return result['id']
    with ThreadPoolExecutor(max_workers=2) as pool:
        ids=list(pool.map(start,range(2)))
    assert ids==[ids[0]]*2 and posts==[ids[0]]
    raw=json.dumps(dict(id='evt_pg',eventType='checkout.completed',created_at=int(utcnow().timestamp()*1000),
                        object=dict(id='ch_pg',mode='prod',request_id=ids[0]))).encode()
    headers={'creem-signature':hmac.digest(b'fixture',raw,'sha256').hex()}
    barrier=Barrier(4)
    def settle(index):
        with sessions.begin() as db:
            barrier.wait(timeout=10)
            if index<2:
                return payments.process_webhook(db,'creem_live',raw,headers).get('duplicate',False)
            tx=db.get(billing.Transaction,ids[0])
            billing.lock_account(db,db.get(User,identity))
            db.refresh(tx)
            payments.reconcile_transaction(db,tx)
            return False
    with ThreadPoolExecutor(max_workers=4) as pool:
        assert sum(pool.map(settle,range(4)))==1
    with sessions() as db:
        for model in (billing.Subscription,billing.PaymentReceipt):
            assert db.scalar(select(func.count()).select_from(model).where(model.transaction_id==ids[0]))==1
        assert db.get(billing.Transaction,ids[0]).fulfillment_status=='FULFILLED'


@pytest.mark.parametrize("rival",["same","different","personal"])
def test_guest_last_unit(postgres,monkeypatch,rival):
    from app import guests
    from .test_guests import seed
    import secrets
    monkeypatch.setattr(settings,"require_cosmetic",False)
    _,sessions=postgres
    owner=account(sessions)
    personal=inspection(sessions,owner)
    with sessions.begin() as db:
        shop=Shop(owner_id=owner,name="Synthetic",city="Fixture",status="APPROVED")
        db.add(shop)
        db.flush()
        term=seed(db,shop.id,1)
        invites=[guests.invite(guests.New(),db.get(User,owner),db) for _ in range(2)]
    barrier=Barrier(2)
    def use(index):
        v=invites[index if rival=="different" else 0]
        with sessions.begin() as db:
            barrier.wait(timeout=10)
            try:
                if index and rival=="personal":
                    billing.consume_report_entitlement(db,db.get(User,owner),db.get(Inspection,personal))
                else:
                    guests.claim(guests.Claim(session=v["id"],client=secrets.token_hex(32),model="Fixture",
                                 consent=True,version="guest-v1",code=v["code"]),db)
                return 200
            except HTTPException as e:
                return e.status_code
    with ThreadPoolExecutor(2) as pool:
        statuses=sorted(pool.map(use,[0,1]))
    with sessions.begin() as db:
        _,info=guests.allowance(db,db.get(User,owner))
        assert info["used"]+guests.reservations(db,term)==1
        assert info["available"]==0
    assert statuses[0]==200
    if rival!="personal":
        assert statuses[1]==(404 if rival=="same" else 409)


@pytest.mark.parametrize("rival",["cancel","retry"])
def test_guest_atomic_report(postgres,monkeypatch,rival):
    from app import guests
    from app.registry import expand
    from .test_guests import seed
    import secrets
    monkeypatch.setattr(settings,"require_cosmetic",False)
    _,sessions=postgres
    owner=account(sessions)
    with sessions.begin() as db:
        shop=Shop(owner_id=owner,name="Fixture",city="Test",status="APPROVED")
        db.add(shop)
        db.flush()
        term=seed(db,shop.id,100)
        invite=guests.invite(guests.New(),db.get(User,owner),db)
    client=secrets.token_hex(32)
    with sessions.begin() as db:
        current=guests.claim(guests.Claim(session=invite["id"],client=client,model="Fixture",
                             consent=True,version="guest-v1",code=invite["code"]),db)
    features={cap:False for d in DEFINITIONS for cap in d["capabilities"]}
    features["touchscreen"]=True
    profile=dict(api=36,features=features,cameras=[],device={"model":"Fixture"},sensors={},limitations=[])
    stamp=utcnow().isoformat()
    results=[dict(id=str(uuid4()),check_id=d["id"],definition_version=d["version"],
        status="NOT_SUPPORTED" if any(not features.get(c,True) for c in d["capabilities"]) else "FAIL",
        measured_value={"fixture":"synthetic only"},evidence={"fixture":"PostgreSQL race"},
        message="Synthetic fixture only",started_at=stamp,completed_at=stamp,
        app_version="fixture",method=d["handler"]) for d in expand(profile) if d["weight"]>0]
    payload=guests.Finish(session=invite["id"],client=client,token=current["token"],
                          inspection_id=current["inspection_id"],profile=profile,results=results)
    barrier=Barrier(2)
    def run(index):
        try:
            with sessions.begin() as db:
                barrier.wait(timeout=10)
                if index and rival=="cancel":
                    return guests.cancel(payload.session,db.get(User,owner),db)["state"]
                return guests.finish(payload,db)["report_id"]
        except HTTPException as e:
            return e.status_code
    with ThreadPoolExecutor(2) as pool:
        first,second=pool.map(run,[0,1])
    with sessions.begin() as db:
        receipt=db.scalar(select(Report.id).where(Report.inspection_id==current["inspection_id"]))
        assert db.scalar(select(func.count()).select_from(billing.Usage).where(
            billing.Usage.subscription_id==term))==int(receipt is not None)
        assert guests.reservations(db,term)==0
        if rival=="retry":
            assert receipt and first==second==receipt
        else:
            assert (first,second)==((receipt,409) if receipt else (410,"CANCELLED"))
