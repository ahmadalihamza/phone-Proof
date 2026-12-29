"""No network or payment credentials. Exercise the production adapter boundary."""
import hashlib
import hmac
import json
import time
from decimal import Decimal
from uuid import uuid4
import pytest
from sqlalchemy import select
from app import creem
from app.config import settings
from app.billing import PaymentReceipt, Subscription, seed_plans, review_creem
from app.db import SessionLocal
from app.models import User
from app.payment_providers import ProviderUnavailable
from app.reconcile_payments import run_once

PLAN = "creem-pro-30d-live-v1"
PRODUCT = "prod_pro"
API = "/api/v1/"


@pytest.fixture
def gateway(client, user, monkeypatch):
    for k,v in dict(app_env="production",creem_live_enabled=True,creem_live_sales_paused=False,
                    creem_live_webhook_secret="isolated",creem_live_pro_product_id=PRODUCT,
                    public_report_base_url="https://phoneoof.site").items():
        monkeypatch.setattr(settings,k,v)
    with SessionLocal.begin() as db:
        seed_plans(db)
    record=dict(mode="prod",id="ch_demo",units=1,status="pending",product=PRODUCT)
    state={"record":record,"posts":0}

    def transport(self,method,path,**kwargs):
        assert self.mode=="prod"
        if path=="/v1/products":
            return dict(id=PRODUCT,status="active",billing_type="onetime",billing_period="once",currency="USD",tax_mode="inclusive",price=542)
        if path=="/v1/transactions":
            return state["provider_tx"]
        assert path=="/v1/checkouts"
        if method=="POST":
            state["posts"]+=1
            record["request_id"]=kwargs["json"]["request_id"]
            assert kwargs["json"]["success_url"]=="https://phoneoof.site/payments/return?provider=creem_live"
            if state.get("timeout"):
                raise ProviderUnavailable()
            return record | {"checkout_url":"https://creem.io/checkout/fixture"}
        assert kwargs["params"]["checkout_id"]=="ch_demo"
        if state.get("down"):
            raise ProviderUnavailable()
        return record

    monkeypatch.setattr(creem.CreemPaymentProvider,"_request",transport)
    return state


def start(client,user):
    return client.post(API+"payments/create",headers=user,json=dict(provider="creem_live",plan_id=PLAN,
                       idempotency_key=str(uuid4())))


def paid(g):
    g["record"].update(status="completed",order=dict(id="ord_demo",transaction="txn_demo",mode="prod",
        type="onetime",product=PRODUCT,status="paid",currency="USD",amount=542,amount_paid=542))


def test_recovered_pending_checkout_resumes_without_duplicate_post(client, user, gateway):
    from app.billing import recover_creem, RecoverCheckout
    gateway["timeout"] = True
    tx = start(client, user).json()
    assert tx["fulfillment_status"] == "REVIEW_REQUIRED"
    gateway["record"]["checkout_url"] = "https://creem.io/checkout/fixture"
    with SessionLocal.begin() as db:
        recovered = recover_creem(tx["id"], RecoverCheckout(checkout_id="ch_demo"), db.scalar(select(User)), db)
        assert recovered["fulfillment_status"] == "PENDING"
    resumed = start(client, user).json()
    assert resumed["id"] == tx["id"] and resumed["checkout_url"] == gateway["record"]["checkout_url"]
    assert gateway["posts"] == 1
    assert client.get(API+"subscriptions/current", headers=user).json() is None


def test_suspended_buyer_late_payment_requires_review(client, user, gateway):
    from app.billing import Transaction
    tx = start(client, user).json()
    with SessionLocal.begin() as db:
        db.get(User, db.get(Transaction, tx["id"]).user_id).suspended = 1
    paid(gateway)
    run_once(10)
    with SessionLocal() as db:
        order = db.get(Transaction, tx["id"])
        assert (order.status, order.fulfillment_status) == ("PAID", "REVIEW_REQUIRED")
        assert db.scalar(select(Subscription)) is None
        assert db.scalars(select(PaymentReceipt)).one().transaction_id == order.id


def deliver(client,g,age=7200):
    raw=json.dumps(dict(id="evt_delayed",eventType="checkout.completed",created_at=g.setdefault("ts",int(time.time()*1000))-age*1000,
                        object=g["record"])).encode()
    sig=hmac.new(b"isolated",raw,hashlib.sha256).hexdigest()
    return client.post(API+"payments/webhooks/creem_live",content=raw,headers={"creem-signature":sig})


def test_timeout_pause_recovery_and_review(client,user,gateway,monkeypatch):
    g=gateway
    g["timeout"]=True
    tx=start(client,user).json()
    assert tx["fulfillment_status"]=="REVIEW_REQUIRED"
    assert start(client,user).json()["id"]==tx["id"]
    run_once(10)
    assert g["posts"]==1
    paid(g)
    assert deliver(client,g,-900).status_code==401
    monkeypatch.setattr(settings,"creem_live_sales_paused",True)
    assert start(client,user).status_code==503
    assert "creem_live" not in client.get(API+"plans").json()["providers"]
    assert deliver(client,g).json()["status"]=="PENDING"
    assert deliver(client,g).json()["duplicate"]
    g["down"]=True
    run_once(10)
    assert client.get(API+"subscriptions/current",headers=user).json() is None
    g["down"]=False
    monkeypatch.setattr(settings,"creem_live_pro_product_id","prod_changed")
    run_once(10)
    assert run_once(10)["checked"]==0
    assert client.post(API+"admin/payments/"+tx["id"]+"/review-creem",headers=user).status_code==403
    with SessionLocal.begin() as db:
        sub=db.scalars(select(Subscription)).one()
        assert sub.report_limit==100
        receipt=db.scalars(select(PaymentReceipt)).one()
        assert receipt.transaction_id==tx["id"] and receipt.document["provider_order_id"]=="ord_demo"
        actor=db.scalar(select(User))
        provider=g["provider_tx"]=dict(id="txn_demo",order="ord_demo",type="payment",amount_paid=542,
                                      currency="USD",status="partialRefund",refunded_amount=200)
        for _ in range(2):
            assert review_creem(tx["id"],actor,db)["status"]=="PARTIAL"
            assert sub.status=="ACTIVE"
        provider.update(status="chargedBack")
        assert review_creem(tx["id"],actor,db)["status"]=="DISPUTED"
        provider.update(status="refunded",refunded_amount=542)
        for _ in range(2):
            assert review_creem(tx["id"],actor,db)["status"]=="REFUNDED"
        assert sub.status=="SUSPENDED"


@pytest.mark.parametrize("change",[{"amount_paid":541},{"currency":"EUR"},{"discount_amount":1},
    {"mode":"test"},{"product":"prod_wrong"},{"type":"recurring"},{"id":None},{"fx_currency":"EUR"}])
def test_live_wrong_order_never_grants(client,user,gateway,change):
    start(client,user)
    paid(gateway)
    gateway["record"]["order"].update(change)
    run_once(10)
    assert client.get(API+"subscriptions/current",headers=user).json() is None


def test_active_and_fixed_price(monkeypatch):
    adapter=creem.CreemPaymentProvider(live=True)
    record=dict(id=PRODUCT,billing_type="onetime",billing_period="once",currency="USD",tax_mode="inclusive",price=542,status="active")
    for patch in [{"status":"archived"},{"pay_what_you_want":True},{"price":543},{"addons":["a"]},
                  {"business_net_pricing":True},{"adaptive_pricing":True},{"billing_period":"every-month"}]:
        monkeypatch.setattr(adapter,"_request",lambda *a,**k:record|patch)
        with pytest.raises(ProviderUnavailable):
            adapter._product(PRODUCT,Decimal("5.42"))


def test_product_read_failure_allows_retry(client,user,gateway,monkeypatch):
    with monkeypatch.context() as patch:
        def unavailable(*args):
            raise ProviderUnavailable()
        patch.setattr(creem.CreemPaymentProvider,"_product",unavailable)
        assert start(client,user).status_code==503
    assert gateway["posts"]==0
    assert start(client,user).json()["checkout_url"]
    assert gateway["posts"]==1


def test_sandbox_history_never_blocks_production(client,user,gateway,monkeypatch):
    from .test_shop_platform import buy
    from app.billing import Transaction
    with monkeypatch.context() as patch:
        patch.setattr(settings,"app_env","development")
        patch.setattr(settings,"development_payments",True)
        buy(client,user,"dealer")
        buy(client,user,"individual-v1")
    with SessionLocal.begin() as db:
        uid=db.scalar(select(User.id))
        db.add(Transaction(user_id=uid,provider="creem",kind="SUBSCRIPTION_PURCHASE",
                           idempotency_key=str(uuid4()),amount=542,plan_id="dealer"))
    assert client.get(API+"subscriptions/current",headers=user).json() is None
    assert client.get(API+"subscriptions/history",headers=user).json()==[]
    assert client.get(API+"credits/wallet",headers=user).json()["balance"]==0
    assert start(client,user).json()["checkout_url"]
    paid(gateway)
    assert run_once(10)["checked"]==1
    assert client.get(API+"subscriptions/current",headers=user).json()["report_limit"]==100
    assert start(client,user).status_code==409
    with SessionLocal.begin() as db:
        assert len(db.scalars(select(Subscription)).all())==2


def test_expiration_late_event_and_conflict(client,user,gateway):
    order=start(client,user).json()
    gateway["record"]["status"]="expired"
    run_once(10)
    paid(gateway)
    assert deliver(client,gateway).json()["status"]=="EXPIRED"
    assert deliver(client,gateway,age=3600).status_code==409
    row=client.get(API+"transactions/"+order["id"],headers=user).json()
    assert row["fulfillment_status"]=="REVIEW_REQUIRED"
    assert client.get(API+"subscriptions/current",headers=user).json() is None


def test_preflight_gets_only(gateway,monkeypatch,capsys):
    from app.creem_preflight import main
    monkeypatch.setattr(settings,"creem_live_api_key","creem_fixture")
    monkeypatch.setattr(settings,"creem_live_pro_product_id","prod_VkIzFMgVcin4JqA1gkjHI")
    monkeypatch.setattr(settings,"creem_live_pro_plus_product_id","prod_2nCs0g5ixsKsVmM6ryGPYB")
    seen=[]
    def read(self,method,path,params):
        seen.append((method,path))
        return dict(id=params["product_id"],status="active",currency="USD",tax_mode="inclusive",
                    billing_period="once",billing_type="onetime",price=542 if len(seen)==1 else 723)
    monkeypatch.setattr(creem.CreemPaymentProvider,"_request",read)
    assert main()==0 and seen==[("GET","/v1/products")]*2
    monkeypatch.setattr(settings,"creem_live_webhook_secret","")
    assert main()==1 and len(seen)==2
    assert "creem_fixture" not in capsys.readouterr().out


def test_embedded_worker_retries_without_secret_logs(caplog, monkeypatch):
    import asyncio
    from app import reconcile_payments as worker
    calls=[]
    def check(limit,*,provider):
        calls.append((limit,provider))
        if len(calls)==1:
            raise RuntimeError("fixture-private")
        return {"checked":0}
    async def stop_after_retry(seconds):
        assert seconds==60
        if len(calls)==2:
            raise asyncio.CancelledError()
    monkeypatch.setattr(worker,"run_once",check)
    monkeypatch.setattr(asyncio,"sleep",stop_after_retry)
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(worker.watch_creem())
    assert calls==[(10,"creem_live")]*2
    assert "fixture-private" not in caplog.text

def test_account_lock_reloads_suspension(client, user, gateway):
    from app.billing import Transaction, lock_account
    order = start(client, user).json()
    with SessionLocal.begin() as db:
        owner = db.get(User, db.get(Transaction, order["id"]).user_id)
        assert not owner.suspended
        db.execute(User.__table__.update().where(User.id == owner.id).values(suspended=1))
        assert not owner.suspended
        lock_account(db, owner)
        assert owner.suspended
