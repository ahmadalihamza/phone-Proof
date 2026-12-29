from datetime import datetime, timedelta
from fastapi import APIRouter,Depends,HTTPException,Query
from fastapi.responses import HTMLResponse
from sqlalchemy import case,select,func
from .payment_providers import TEST_PROVIDERS
from pydantic import Field
from .db import get_db,utcnow
from .auth import require_admin,as_utc
from .models import User,Inspection,Report,Audit
from .billing import Plan,Subscription,Transaction,Refund,Promo,PaymentAttempt,Usage,purchased_plan_name
from .billing import eligible_term
from .inspections import Strict
from .audit import audit

router=APIRouter(prefix='/api/v1/admin',tags=['Administration'])
page_router=APIRouter()

SIGN_IN_EVENTS=('LOGIN','GOOGLE_LOGIN')

@router.get('/overview')
def overview(user=Depends(require_admin),db=Depends(get_db, scope='function')):
    since=utcnow()-timedelta(days=30)
    return {'users':db.scalar(select(func.count()).select_from(User)),
            'recently_signed_in_users':db.scalar(select(func.count(func.distinct(User.id))).select_from(User).join(
                Audit,Audit.actor_id==User.id).where(Audit.event.in_(SIGN_IN_EVENTS),Audit.created_at>=since,User.suspended==0)),
            'inspections':db.scalar(select(func.count()).select_from(Inspection)),
            'signed_reports':db.scalar(select(func.count()).select_from(Report)),
            'active_subscriptions':db.scalar(select(func.count()).select_from(Subscription).where(eligible_term(),Subscription.status=='ACTIVE',Subscription.current_period_end>utcnow())),
            'paid_total_pkr':str(db.scalar(select(func.coalesce(func.sum(Transaction.amount),0)).where(Transaction.status=='PAID',Transaction.currency=='PKR',Transaction.provider.not_in(TEST_PROVIDERS)))),
            'development_paid_total_pkr':str(db.scalar(select(func.coalesce(func.sum(Transaction.amount),0)).where(Transaction.status=='PAID',Transaction.currency=='PKR',Transaction.provider.in_(TEST_PROVIDERS)))),
            'development_payment_total_is_not_revenue':True}

@router.get('/users')
def users(q:str='',role:str='',activity:str='',offset:int=Query(0,ge=0),limit:int=Query(100,ge=1,le=200),user=Depends(require_admin),db=Depends(get_db, scope='function')):
    now=utcnow()
    logins=(select(Audit.actor_id,func.max(Audit.created_at).label('last_sign_in'))
            .where(Audit.event.in_(SIGN_IN_EVENTS)).group_by(Audit.actor_id).subquery())
    term=q.strip()[:100]
    query=select(User,logins.c.last_sign_in).outerjoin(logins,logins.c.actor_id==User.id)
    if term:
        query=query.where(User.email.icontains(term,autoescape=True) | User.display_name.icontains(term,autoescape=True))
    if role:
        query=query.where(User.role==role)
    if activity=='recent':
        query=query.where(logins.c.last_sign_in>=now-timedelta(days=30),User.suspended==0)
    elif activity=='never':
        query=query.where(logins.c.last_sign_in.is_(None))
    elif activity=='suspended':
        query=query.where(User.suspended!=0)
    rows=db.execute(query.order_by(User.email,User.id).offset(offset).limit(limit)).all()
    user_ids=[u.id for u,_ in rows]
    inspection_counts=dict(db.execute(select(Inspection.owner_id,func.count()).where(Inspection.owner_id.in_(user_ids)).group_by(Inspection.owner_id)).all()) if user_ids else {}
    wallet_keys=['user:'+uid for uid in user_ids]
    from .credits import balances
    credit_balances=balances(db,wallet_keys) if wallet_keys else {}
    subs_by_user={}
    if user_ids:
        active=(select(Subscription,purchased_plan_name()).join(Plan,Subscription.plan_id==Plan.id)
                .outerjoin(Transaction,Subscription.transaction_id==Transaction.id)
                .where(eligible_term(),Subscription.user_id.in_(user_ids),Subscription.status=='ACTIVE')
                .order_by(Subscription.current_period_start.desc()))
        for sub,plan_name in db.execute(active):
            if sub.user_id not in subs_by_user and as_utc(sub.current_period_end)>now:
                subs_by_user[sub.user_id]={'id':sub.id,'plan_id':sub.plan_id,'plan_name':plan_name,'current_period_end':sub.current_period_end,'report_limit':sub.report_limit}
    return [{'id':u.id,'email':u.email,'display_name':u.display_name,'role':u.role,'suspended':bool(u.suspended),
             'email_verified':u.email_verified_at is not None,'created_at':u.created_at,
             'last_sign_in_at':as_utc(last_sign_in) if last_sign_in else None,
             'inspections_count':inspection_counts.get(u.id,0),
             'credit_balance':credit_balances.get('user:'+u.id,0),
             'active_subscription':subs_by_user.get(u.id)} for u,last_sign_in in rows]


@router.get('/subscriptions')
def subscriptions(q:str='',status:str='',offset:int=Query(0,ge=0),limit:int=Query(50,ge=1,le=200),user=Depends(require_admin),db=Depends(get_db, scope='function')):
    now=utcnow()
    query=(select(Subscription,User.email,purchased_plan_name(),Transaction.provider,Transaction.amount,Transaction.currency)
           .join(User,Subscription.user_id==User.id)
           .join(Plan,Subscription.plan_id==Plan.id)
           .outerjoin(Transaction,Subscription.transaction_id==Transaction.id))
    if q:
        term=q[:100]
        query=query.where(User.email.icontains(term,autoescape=True) | Subscription.plan_id.icontains(term,autoescape=True) | purchased_plan_name().icontains(term,autoescape=True))
    effective=case(
        (Subscription.status=='ACTIVE',case(
            (Subscription.current_period_end>now,'ACTIVE'),
            (Subscription.cancel_at_period_end.is_(True),'CANCELLED'),
            else_='EXPIRED')),
        else_=Subscription.status)
    if status:
        query=query.where(effective==status)
        if status=='ACTIVE':
            query=query.where(eligible_term())
    rows=db.execute(query.add_columns(effective).order_by(
        Subscription.current_period_start.desc(),Subscription.id).offset(offset).limit(limit)).all()
    sub_ids=[sub.id for sub,*_ in rows]
    usage_counts=dict(db.execute(select(Usage.subscription_id,func.count()).where(Usage.subscription_id.in_(sub_ids)).group_by(Usage.subscription_id)).all()) if sub_ids else {}
    items=[]
    for sub,email,plan_name,provider,amount,currency,effective_status in rows:
        items.append({'id':sub.id,'user_id':sub.user_id,'user_email':email,'plan_id':sub.plan_id,'plan_name':plan_name,
                      'status':effective_status,'current_period_start':sub.current_period_start,'current_period_end':sub.current_period_end,
                      'cancel_at_period_end':sub.cancel_at_period_end,'next_plan_id':sub.next_plan_id,
                      'report_limit':sub.report_limit,'reports_used':usage_counts.get(sub.id,0),
                      'transaction_id':sub.transaction_id,'provider':provider,
                      'amount':str(amount) if amount is not None else None,'currency':currency})
    return items


@router.get('/plans')
def admin_plans(user=Depends(require_admin),db=Depends(get_db, scope='function')):
    from .shop_models import CreditOffer
    credit_ids=set(db.scalars(select(CreditOffer.plan_id)))
    return [{'id':p.id,'name':p.name,'price':str(p.price),'currency':p.currency,'report_limit':p.report_limit,
             'period_days':p.period_days,'active':p.active,'is_credit_offer':p.id in credit_ids}
            for p in db.scalars(select(Plan).order_by(Plan.period_days.desc(),Plan.id))]


@router.get('/billing')
def billing(user=Depends(require_admin),db=Depends(get_db, scope='function')):
    now=utcnow()
    tx_rows=db.execute(select(Transaction,User.email).join(User,Transaction.user_id==User.id).order_by(Transaction.created_at.desc()).limit(200)).all()
    sub_rows=db.execute(select(Subscription,User.email,purchased_plan_name(),Transaction.provider)
        .join(User,Subscription.user_id==User.id).join(Plan,Subscription.plan_id==Plan.id)
        .outerjoin(Transaction,Subscription.transaction_id==Transaction.id)
        .order_by(Subscription.current_period_start.desc(),Subscription.id).limit(200)).all()
    sub_ids=[s.id for s,*_ in sub_rows]
    usage_counts=dict(db.execute(select(Usage.subscription_id,func.count()).where(Usage.subscription_id.in_(sub_ids)).group_by(Usage.subscription_id)).all()) if sub_ids else {}
    return {'transactions':[{'id':t.id,'user_id':t.user_id,'user_email':email,'amount':str(t.amount),'currency':t.currency,'status':t.status,'provider':t.provider,'provider_reference':t.provider_reference,'fulfillment_status':t.fulfillment_status,'created_at':t.created_at} for t,email in tx_rows],
            'payment_attempts':[{'transaction_id':a.transaction_id,'order_id':a.provider_order_id,'provider':a.provider,'status':a.status,'verification_count':a.verification_count,'last_checked_at':a.last_checked_at,'last_error':a.last_error} for a in db.scalars(select(PaymentAttempt).order_by(PaymentAttempt.created_at.desc()).limit(200))],
            'refunds':[{'id':r.id,'transaction_id':r.transaction_id,'provider':provider,'amount':str(r.amount),'status':r.status,'reason':r.reason} for r,provider in db.execute(select(Refund,Transaction.provider).join(Transaction,Transaction.id==Refund.transaction_id).order_by(Refund.created_at.desc()).limit(100))],
            'subscriptions':[{'id':s.id,'user_id':s.user_id,'user_email':email,'plan_id':s.plan_id,'plan_name':plan_name,
                              'status':('CANCELLED' if s.cancel_at_period_end else 'EXPIRED') if s.status=='ACTIVE' and as_utc(s.current_period_end)<=now else s.status,
                              'current_period_start':s.current_period_start,'expires':s.current_period_end,
                              'cancel_at_period_end':s.cancel_at_period_end,'report_limit':s.report_limit,
                              'provider':provider,'reports_used':usage_counts.get(s.id,0)} for s,email,plan_name,provider in sub_rows]}

@router.get('/audit')
def audit_events(q:str='',offset:int=Query(0,ge=0),limit:int=Query(200,ge=1,le=200),user=Depends(require_admin),db=Depends(get_db, scope='function')):
    query=select(Audit).where(Audit.event.icontains(q[:100],autoescape=True)).order_by(Audit.created_at.desc(),Audit.id)
    return [{'id':a.id,'event':a.event,'actor_id':a.actor_id,'inspection_id':a.inspection_id,'created_at':a.created_at,'data':a.data} for a in db.scalars(query.offset(offset).limit(limit))]

class PromoConfig(Strict):
    code:str=Field(pattern=r'^[A-Z0-9_-]{3,40}$')
    max_redemptions:int=Field(ge=1,le=100000)
    expires_at:datetime
    active:bool=True

@router.post('/promotions')
def promotion(data:PromoConfig,user=Depends(require_admin),db=Depends(get_db, scope='function')):
    p=db.get(Promo,data.code)
    if not p:p=Promo(**data.model_dump());db.add(p)
    else:
        for key,value in data.model_dump().items():setattr(p,key,value)
    audit(db,user.id,'PROMOTION_CONFIGURED',data={'code':p.code})
    return {'code':p.code}

@page_router.get('/admin/tools',response_class=HTMLResponse)
def admin_page():
    # Tokens stay in memory and are discarded on reload. Every endpoint independently enforces RBAC/MFA.
    return HTMLResponse('''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>PhoneProof administration</title>
<style>body{font:16px system-ui;max-width:1000px;margin:32px auto;padding:20px;background:#f5f7f6;color:#183c32}input,button,textarea,select{font:inherit;padding:10px;margin:5px}button{cursor:pointer}pre{white-space:pre-wrap;overflow-wrap:anywhere;background:white;padding:20px}section{border-top:1px solid #bbb;margin-top:20px;padding-top:12px}label{display:block}textarea{width:90%;height:110px}.error{color:#ac2727}</style>
<h1>PhoneProof administration</h1><p>Authenticated operations and audit history. No payment provider is active until configured.</p>
<form id="login"><input id="email" type="email" placeholder="Admin email" required><input id="password" type="password" placeholder="Password" required><input id="otp" inputmode="numeric" placeholder="Authenticator code"><button>Sign in</button></form><p id="notice"></p>
<div id="panel" hidden><button id="logout">Sign out</button><section><h2>Read data</h2><select id="readpath"><option value="overview">Overview</option><option value="billing">Billing</option><option value="audit">Audit history</option><option value="users">Users</option></select><button id="load">Load</button><pre id="data"></pre></section>
<section><h2>Configure plan or promotion</h2><select id="configpath"><option value="plans">Plan</option><option value="promotions">Promotion</option></select><p>Plan fields: id, name, price (decimal string), report_limit, period_days, active. Promotion fields: code, max_redemptions, expires_at (ISO time), active.</p><textarea id="configjson" placeholder="Enter the complete configuration JSON"></textarea><button id="save">Validate & save</button></section>
<section><h2>Revoke a report</h2><input id="reportid" placeholder="Report UUID"><input id="reason" placeholder="Reason (required)"><button id="revoke">Revoke report</button></section>
<section><h2>Review a refund</h2><p>Development settlements only until a real provider adapter is installed.</p><input id="refundid" placeholder="Refund UUID"><button id="refund">Approve refund</button><input id="refundreason" placeholder="Reason for rejection"><button id="rejectrefund">Reject refund</button></section></div>
<script>
let token=null;const $=id=>document.getElementById(id);const notice=t=>{$('notice').textContent=t};
async function call(path,body){let response=await fetch('/api/v1/'+path,{method:body?'POST':'GET',headers:{'Content-Type':'application/json','X-PhoneProof-Request':'dashboard',...(token?{'Authorization':'Bearer '+token}:{})},...(body?{body:JSON.stringify(body)}:{})});let data=await response.json();if(!response.ok)throw Error(JSON.stringify(data.detail||data));return data}
function action(fn){return async e=>{e.preventDefault();try{await fn();}catch(err){notice(err.message)}}}
$('login').onsubmit=action(async()=>{let body={email:$('email').value,password:$('password').value};if($('otp').value)body.otp=$('otp').value;let data=await call('auth/login',body);token=data.access_token;await call('admin/overview');$('panel').hidden=false;$('password').value='';$('otp').value='';notice('Signed in. Access expires in fifteen minutes.');});
$('logout').onclick=()=>{token=null;$('panel').hidden=true;notice('Signed out');};
$('load').onclick=action(async()=>{$('data').textContent=JSON.stringify(await call('admin/'+$('readpath').value),null,2)});
$('save').onclick=action(async()=>{let result=await call('admin/'+$('configpath').value,JSON.parse($('configjson').value));notice('Saved '+JSON.stringify(result))});
$('revoke').onclick=action(async()=>{if(!confirm('Revoke this signed report? It will remain visible as revoked.'))return;await call('admin/reports/'+encodeURIComponent($('reportid').value)+'/revoke',{reason:$('reason').value});notice('Report revoked')});
$('refund').onclick=action(async()=>{await call('admin/refunds/'+encodeURIComponent($('refundid').value)+'/approve',{});notice('Refund settled')});
$('rejectrefund').onclick=action(async()=>{await call('admin/refunds/'+encodeURIComponent($('refundid').value)+'/reject',{reason:$('refundreason').value});notice('Refund rejected')});
</script></html>''',headers={'Cache-Control':'no-store','X-Content-Type-Options':'nosniff','Content-Security-Policy':"default-src 'self'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; frame-ancestors 'none'"})
