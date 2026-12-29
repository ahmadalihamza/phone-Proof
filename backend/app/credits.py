"""A wallet is either a customer account or an approved owner-operated shop."""
from decimal import Decimal
from uuid import UUID
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import Field
from sqlalchemy import select, func
from .auth import current_user, require_admin
from .billing import Plan, Transaction, Usage, lock_account
from .config import settings
from .db import get_db
from .inspections import Strict
from .models import Inspection, Report
from .shop_models import Shop, ShopSession, CreditOffer, CreditEntry, Notice
from .shops import shop_for, scoped_session
from .audit import audit

router=APIRouter(tags=['Report credits'])
DB=Depends(get_db, scope='function')
PACKAGES=(('individual-v1','Individual report','PERSONAL',5000,1),
          ('business-basic-v1','Business Basic','SHOP',200000,100),
          ('business-plus-v1','Business Plus','SHOP',300000,150))


def seed_offers(db):
    from .creem import PLAN_ID, LIVE_PLAN_ID, PRICE, CURRENCY, configured
    packages=[(*offer,'PKR') for offer in PACKAGES]
    if configured():
        packages.append((PLAN_ID,'Creem test report credit','PERSONAL',int(PRICE*100),1,CURRENCY))
    if configured('creem_live') and settings.creem_live_product_id:
        packages.append((LIVE_PLAN_ID,'PhoneProof report credit','PERSONAL',int(PRICE*100),1,CURRENCY))
    for plan_id,name,audience,minor,quantity,currency in packages:
        if not db.get(Plan,plan_id):
            db.add(Plan(id=plan_id,name=name,price=Decimal(minor)/100,currency=currency,report_limit=quantity,period_days=0))
            db.flush()
            db.add(CreditOffer(plan_id=plan_id,audience=audience))


def wallet_for(db,user,audience):
    return 'shop:'+shop_for(db,user).id if audience=='SHOP' else 'user:'+user.id


def balance(db,wallet):
    return balances(db,[wallet]).get(wallet,0)


def balances(db,wallets):
    if settings.app_env!='production':
        return dict(db.execute(select(CreditEntry.wallet,func.sum(CreditEntry.quantity)).where(
            CreditEntry.wallet.in_(wallets)).group_by(CreditEntry.wallet)).all())
    from .payment_providers import TEST_PROVIDERS
    # A debit paid for with sandbox credits cannot become debt against future purchases.
    # Reflect the running balance at zero without modifying historical ledger rows.
    rows=select(CreditEntry.wallet,CreditEntry.quantity,func.sum(CreditEntry.quantity).over(
        partition_by=CreditEntry.wallet,
        order_by=(CreditEntry.created_at,CreditEntry.id)).label('running')).where(
            CreditEntry.wallet.in_(wallets),
            CreditEntry.transaction_id.is_(None) | CreditEntry.transaction_id.not_in(
                select(Transaction.id).where(Transaction.provider.in_(TEST_PROVIDERS)))).subquery()
    totals=select(rows.c.wallet,func.sum(rows.c.quantity),func.min(rows.c.running)).group_by(rows.c.wallet)
    return {wallet:int(total)-min(0,int(low)) for wallet,total,low in db.execute(totals)}


def offer_info(plan,offer):
    return {'id':plan.id,'name':plan.name,'amount_minor':int(plan.price*100),'currency':plan.currency,
            'quantity':plan.report_limit,'audience':offer.audience,'active':plan.active}


@router.get('/credits/offers')
def offers(audience:Literal['SHOP','PERSONAL']='PERSONAL',user=Depends(current_user),db=DB):
    from .creem import OFFER_PROVIDERS, configured
    from .payment_providers import available_providers, safepay_configured
    wallet_for(db,user,audience)
    rows=db.execute(select(Plan,CreditOffer).join(CreditOffer).where(Plan.active.is_(True),
        CreditOffer.audience==audience).order_by(Plan.price)).all()
    return {'offers':[offer_info(p,o)|{'provider':OFFER_PROVIDERS[p.id]} if p.id in OFFER_PROVIDERS else offer_info(p,o)
                        for p,o in rows if p.id not in OFFER_PROVIDERS or (
                            configured(OFFER_PROVIDERS[p.id])
                            and (OFFER_PROVIDERS[p.id]!='creem_live' or (settings.creem_live_product_id and not settings.creem_live_sales_paused)))],
            'sandbox':settings.app_env=='development' and settings.development_payments,
            'providers':available_providers(),
            'safepay_environment':settings.safepay_environment if safepay_configured() else None}


@router.get('/credits/wallet')
def wallet(audience:Literal['SHOP','PERSONAL']='PERSONAL',offset:int=Query(0,ge=0),user=Depends(current_user),db=DB):
    key=wallet_for(db,user,audience)
    rows=db.scalars(select(CreditEntry).where(CreditEntry.wallet==key).order_by(CreditEntry.created_at.desc(),CreditEntry.id).offset(offset).limit(50))
    return {'balance':balance(db,key),'entries':[{k:getattr(row,k) for k in
        ('id','kind','quantity','transaction_id','inspection_id','created_at')} for row in rows]}


def post_purchase(db,transaction):
    terms=transaction.plan_snapshot
    db.add(CreditEntry(wallet=terms['wallet'],kind='PURCHASE',quantity=terms['report_limit'],transaction_id=transaction.id))
    db.add(Notice(user_id=transaction.user_id,message=f"{terms['report_limit']} report credits added."))
    transaction.fulfillment_status='FULFILLED'


@router.get('/shop/transactions')
def purchases(offset:int=Query(0,ge=0),user=Depends(current_user),db=DB):
    from .billing import serialize_transaction
    key=wallet_for(db,user,'SHOP')
    rows=db.scalars(select(Transaction).where(Transaction.user_id==user.id,
        Transaction.plan_snapshot['wallet'].as_string()==key).order_by(Transaction.created_at.desc(),Transaction.id).offset(offset).limit(50))
    return [serialize_transaction(t) for t in rows]


def refund_credits(db,transaction):
    terms=transaction.plan_snapshot
    key=terms['wallet']
    if key.startswith('shop:'):
        db.scalar(select(Shop).where(Shop.id==key[5:]).with_for_update())
    if balance(db,key)<terms['report_limit']:
        raise HTTPException(409,'Refund requires the full purchased credit quantity to remain available')
    db.add(CreditEntry(wallet=key,kind='REFUND',quantity=-terms['report_limit'],transaction_id=transaction.id))


def spend(db,wallet_key,inspection,payer):
    if balance(db,wallet_key)<1: raise HTTPException(402,'A report credit is required')
    db.add(CreditEntry(wallet=wallet_key,kind='CONSUME',quantity=-1,inspection_id=inspection.id))
    db.add(Usage(inspection_id=inspection.id,user_id=payer.id,source='credit_wallet'))
    inspection.commercial_status='PAID'
    audit(db,payer.id,'REPORT_CREDIT_CONSUMED',inspection.id)


@router.post('/shop/sessions/{session_id}/finalize')
def shop_finalize(session_id:UUID,user=Depends(current_user),db=DB):
    from .reports import issue_report
    lock_account(db,user)
    shop=shop_for(db,user)
    grant=scoped_session(db,shop,session_id)
    if not grant.inspection_id: raise HTTPException(409,'Customer consent is required')
    inspection=db.scalar(select(Inspection).where(Inspection.id==grant.inspection_id).with_for_update())
    db.refresh(grant)
    if grant.state!='CONSENTED': raise HTTPException(409,'Customer consent is required')
    return issue_report(db,user,inspection,shop)


@router.get('/shop/sessions/{session_id}/pdf')
def shop_pdf(session_id:UUID,user=Depends(current_user),db=DB):
    from .reports import pdf_response
    session=scoped_session(db,shop_for(db,user),session_id)
    if session.state!='CONSENTED': raise HTTPException(404,'Report not found')
    report=db.scalar(select(Report).where(Report.inspection_id==session.inspection_id))
    if not report: raise HTTPException(404,'Report not found')
    return pdf_response(report)


class NewOffer(Strict):
    id:str=Field(pattern=r'^[a-z0-9-]{3,48}$')
    name:str=Field(min_length=2,max_length=100)
    audience:Literal['PERSONAL','SHOP']
    amount_minor:int=Field(gt=0,le=999999999)
    quantity:int=Field(gt=0,le=10000)


@router.post('/admin/credit-offers',status_code=201)
def new_offer(data:NewOffer,user=Depends(require_admin),db=DB):
    from .creem import OFFER_PROVIDERS, SUBSCRIPTION_PROVIDERS
    if data.id.startswith('ep-') or data.id in OFFER_PROVIDERS or data.id in SUBSCRIPTION_PROVIDERS:
        raise HTTPException(422, 'Use a package ID outside reserved payment plans')
    if db.get(Plan,data.id): raise HTTPException(409,'Use a new package version ID')
    plan=Plan(id=data.id,name=data.name,price=Decimal(data.amount_minor)/100,report_limit=data.quantity,period_days=0,currency='PKR')
    db.add(plan);db.flush()
    offer=CreditOffer(plan_id=plan.id,audience=data.audience)
    db.add(offer)
    audit(db,user.id,'CREDIT_OFFER_CREATED',data={'plan_id':plan.id})
    return offer_info(plan,offer)


@router.get('/admin/credit-offers')
def all_offers(user=Depends(require_admin),db=DB):
    return [offer_info(p,o) for p,o in db.execute(select(Plan,CreditOffer).join(CreditOffer).order_by(Plan.id))]


class Availability(Strict):
    active:bool


@router.post('/admin/credit-offers/{plan_id}/availability')
def availability(plan_id:str,data:Availability,user=Depends(require_admin),db=DB):
    offer=db.get(CreditOffer,plan_id)
    if not offer: raise HTTPException(404,'Offer not found')
    plan=db.get(Plan,plan_id)
    plan.active=data.active
    audit(db,user.id,'CREDIT_OFFER_AVAILABILITY',data={'plan_id':plan_id,'active':data.active})
    return offer_info(plan,offer)
