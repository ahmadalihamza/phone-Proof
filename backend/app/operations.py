"""Scoped support, administration and operational reporting."""
from datetime import date, datetime, time, timedelta, timezone
from uuid import UUID
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import Field, EmailStr
from sqlalchemy import select, func, update
from .auth import current_user, require_admin
from .audit import audit
from .db import get_db, utcnow
from .inspections import Strict, latest, owned
from .models import Inspection, Report, User, RefreshToken
from .billing import Plan, Refund, Subscription, Transaction, Usage, entitlement, subscription, purchased_plan_name
from .shop_models import Shop, ShopSession, CreditEntry, Notice, Ticket
from .scoring import CURRENT_RULE_VERSION
from .config import settings
from .payment_providers import TEST_PROVIDERS

router=APIRouter(tags=['Platform operations'])
DB=Depends(get_db,scope='function')


class Profile(Strict):
    display_name:str=Field(max_length=80)


@router.post('/account/profile')
def update_profile(data:Profile,user=Depends(current_user),db=DB):
    user.display_name=data.display_name.strip() or None
    return {'display_name':user.display_name}


@router.get('/account/notices')
def notices(offset:int=Query(0,ge=0),user=Depends(current_user),db=DB):
    rows=db.scalars(select(Notice).where(Notice.user_id==user.id).order_by(Notice.created_at.desc(),Notice.id).offset(offset).limit(50))
    return [{'id':n.id,'message':n.message,'seen':n.seen,'created_at':n.created_at} for n in rows]


@router.post('/account/notices/{notice_id}/read')
def read_notice(notice_id:UUID,user=Depends(current_user),db=DB):
    item=db.scalar(select(Notice).where(Notice.id==str(notice_id),Notice.user_id==user.id))
    if not item: raise HTTPException(404,'Notice not found')
    item.seen=True
    return {'seen':True}


class RequestTicket(Strict):
    kind:Literal['SUPPORT','ACCOUNT_REMOVAL']
    message:str=Field(min_length=2,max_length=500,pattern=r'\S')


def ticket_row(t):
    return {k:getattr(t,k) for k in ('id','kind','message','resolution','created_at')}


@router.post('/account/tickets',status_code=201)
def open_ticket(data:RequestTicket,user=Depends(current_user),db=DB):
    t=Ticket(user_id=user.id,kind=data.kind,message=data.message.strip())
    db.add(t);db.flush()
    audit(db,user.id,'SUPPORT_REQUESTED',data={'ticket_id':t.id,'kind':t.kind})
    return ticket_row(t)


@router.get('/account/tickets')
def my_tickets(user=Depends(current_user),db=DB):
    return [ticket_row(t) for t in db.scalars(select(Ticket).where(Ticket.user_id==user.id).order_by(Ticket.created_at.desc()).limit(50))]


@router.get('/account/activity')
def my_activity(user=Depends(current_user),db=DB):
    from .credits import balance
    from .payment_providers import available_providers, safepay_configured
    ent=entitlement(db,user)
    sub=subscription(db,user)
    sub_info=None
    if sub:
        name=db.scalar(select(purchased_plan_name()).select_from(Plan)
                       .outerjoin(Transaction,Transaction.id==sub.transaction_id).where(Plan.id==sub.plan_id))
        used=db.scalar(select(func.count()).select_from(Usage).where(Usage.subscription_id==sub.id)) or 0
        from .guests import reservations
        held=reservations(db,sub.id)
        sub_info={'reserved':held,'id':sub.id,'plan_id':sub.plan_id,'plan_name':name or sub.plan_id,
                  'status':sub.status,'current_period_start':sub.current_period_start,
                  'current_period_end':sub.current_period_end,'cancel_at_period_end':sub.cancel_at_period_end,
                  'next_plan_id':sub.next_plan_id,'report_limit':sub.report_limit,
                  'reports_used':used,'reports_remaining':max(0,sub.report_limit-used-held)}
    inspections_total=db.scalar(select(func.count()).select_from(Inspection).where(Inspection.owner_id==user.id)) or 0
    reports_total=db.scalar(select(func.count()).select_from(Report).join(Inspection,Report.inspection_id==Inspection.id).where(Inspection.owner_id==user.id)) or 0
    pending_tx=db.scalar(select(func.count()).select_from(Transaction).where(Transaction.user_id==user.id,Transaction.status=='PENDING',
        Transaction.provider.not_in(TEST_PROVIDERS) if settings.app_env=='production' else True)) or 0
    unread_notices=db.scalar(select(func.count()).select_from(Notice).where(Notice.user_id==user.id,Notice.seen.is_(False))) or 0
    recent=db.execute(select(Inspection,Report.id,Report.public_token,Shop.name)
        .outerjoin(Report,Report.inspection_id==Inspection.id)
        .outerjoin(ShopSession,ShopSession.inspection_id==Inspection.id)
        .outerjoin(Shop,ShopSession.shop_id==Shop.id)
        .where(Inspection.owner_id==user.id).order_by(Inspection.created_at.desc()).limit(10)).all()
    recent_items=[{'id':i.id,'status':i.status,'model':i.device_profile.get('model'),'manufacturer':i.device_profile.get('manufacturer'),
                   'created_at':i.created_at,'finalized_at':i.finalized_at,'report_id':rid,
                   'verification_url':(settings.public_report_base_url.rstrip('/')+'/r/'+ptok) if ptok else None,
                   'shared_shop':shop_name} for i,rid,ptok,shop_name in recent]
    return {'shop_status':db.scalar(select(Shop.status).where(Shop.owner_id==user.id)),
            'account':{'id':user.id,'email':user.email,'display_name':user.display_name,'role':user.role,
                       'email_verified':user.email_verified_at is not None,'created_at':user.created_at},
            'stats':{'inspections':inspections_total,'finalized_reports':reports_total,
                     'credit_balance':balance(db,'user:'+user.id),'pending_transactions':pending_tx,
                     'unread_notices':unread_notices},
            'entitlement':ent,'active_subscription':sub_info,'recent_inspections':recent_items,
            'providers':available_providers(),
            'safepay_environment':settings.safepay_environment if safepay_configured() else None}


@router.get('/account/inspections')
def my_inspections(q:str='',status:str='',offset:int=Query(0,ge=0),limit:int=Query(50,ge=1,le=100),user=Depends(current_user),db=DB):
    query=(select(Inspection,Report.id,Report.public_token,Shop.name)
           .outerjoin(Report,Report.inspection_id==Inspection.id)
           .outerjoin(ShopSession,ShopSession.inspection_id==Inspection.id)
           .outerjoin(Shop,ShopSession.shop_id==Shop.id)
           .where(Inspection.owner_id==user.id))
    if q:
        term=q[:100]
        query=query.where(Inspection.id.contains(term,autoescape=True) | Report.id.contains(term,autoescape=True) |
                          Inspection.device_profile['model'].as_string().icontains(term,autoescape=True))
    if status:
        query=query.where(Inspection.status==status)
    rows=db.execute(query.order_by(Inspection.created_at.desc(),Inspection.id).offset(offset).limit(limit)).all()
    return [{'id':i.id,'status':i.status,'commercial_status':i.commercial_status,
             'model':i.device_profile.get('model'),'manufacturer':i.device_profile.get('manufacturer'),
             'created_at':i.created_at,'finalized_at':i.finalized_at,'report_id':rid,
             'verification_url':(settings.public_report_base_url.rstrip('/')+'/r/'+ptok) if ptok else None,
             'shared_shop':shop_name} for i,rid,ptok,shop_name in rows]


@router.get('/account/inspections/{inspection_id}')
def my_inspection_detail(inspection_id:UUID,user=Depends(current_user),db=DB):
    from .registry import score
    from .reports import report_state
    from .media import evidence_summary
    i=owned(db,user,inspection_id)
    rows=latest(db,i)
    titles={d['id']:d['title'] for d in i.definitions or []}
    report=db.scalar(select(Report).where(Report.inspection_id==i.id))
    report_summary=None
    if report:
        info=report_state(db,report)
        report_summary={k:info[k] for k in ('id','status','verification_url')}
    grant=db.scalar(select(ShopSession,Shop.name).join(Shop,ShopSession.shop_id==Shop.id).where(ShopSession.inspection_id==i.id))
    return {'id':i.id,'inspection_id':i.id,'status':i.status,'state':i.status,'commercial_status':i.commercial_status,
            'model':i.device_profile.get('model'),'device_profile':i.device_profile,
            'checks':[{'id':r['check_id'],'title':titles.get(r['check_id'],r['check_id']),'status':r['status'],'completed_at':r['completed_at']} for r in rows],
            'score':score(i.definitions,rows,i.score_rule_version) if i.definitions else None,
            'cosmetic':evidence_summary(db,i),
            'condition_min_coverage':settings.condition_min_coverage,
            'shared_shop':grant[1] if grant else None,'report':report_summary}


@router.get('/admin/tickets')
def tickets(offset:int=Query(0,ge=0),user=Depends(require_admin),db=DB):
    return [ticket_row(t)|{'account_id':t.user_id} for t in db.scalars(
        select(Ticket).order_by(Ticket.created_at.desc(),Ticket.id).offset(offset).limit(100))]


class Reason(Strict):
    reason:str=Field(min_length=3,max_length=300,pattern=r'\S')


@router.post('/admin/tickets/{ticket_id}/resolve')
def resolve(ticket_id:UUID,data:Reason,user=Depends(require_admin),db=DB):
    t=db.scalar(select(Ticket).where(Ticket.id==str(ticket_id)).with_for_update())
    if not t: raise HTTPException(404,'Ticket not found')
    if t.resolution: raise HTTPException(409,'Ticket already resolved')
    t.resolution=data.reason.strip()
    db.add(Notice(user_id=t.user_id,message='Your support request has a reply.'))
    audit(db,user.id,'TICKET_RESOLVED',data={'ticket_id':t.id})
    return ticket_row(t)


class AccountState(Reason):
    suspended:bool


@router.post('/admin/users/{account_id}/status')
def account_status(account_id:UUID,data:AccountState,user=Depends(require_admin),db=DB):
    target=db.scalar(select(User).where(User.id==str(account_id)).with_for_update())
    if not target: raise HTTPException(404,'Account not found')
    if target.role=='system_admin': raise HTTPException(403,'Administrator accounts require operator review')
    if target.email.endswith('@deleted.invalid'): raise HTTPException(409,'Account erased')
    if target.suspended!=int(data.suspended):
        target.suspended=int(data.suspended);target.session_version+=1
        if target.suspended:
            from .guests import revoke_shop
            shop=db.scalar(select(Shop).where(Shop.owner_id==target.id).with_for_update())
            if shop:
                revoke_shop(db,shop)
        db.execute(update(RefreshToken).where(RefreshToken.user_id==target.id).values(revoked=1))
        audit(db,user.id,'ACCOUNT_STATUS_CHANGED',data={'target':target.id,'suspended':data.suspended,'reason':data.reason})
    return {'suspended':bool(target.suspended)}


@router.get('/admin/platform')
def platform(user=Depends(require_admin),db=DB):
    # Refund.transaction_id is unique. Aggregate orders and confirmed refunds in
    # one database snapshot so a concurrent settlement cannot skew net collected.
    sales=db.execute(select(Transaction.provider,Transaction.status,Transaction.currency,
                            func.count(),func.sum(Transaction.amount),func.coalesce(func.sum(Refund.amount),0))
        .outerjoin(Refund,(Refund.transaction_id==Transaction.id) & (Refund.status.in_(['REFUNDED','PARTIAL'])))
        .group_by(Transaction.provider,Transaction.status,Transaction.currency)
        .order_by(Transaction.currency,Transaction.provider,Transaction.status)).all()
    totals_by_currency={
        currency:{mode:dict(gross_minor=0,refunded_minor=0,net_collected_minor=0) for mode in ('sandbox','verified')}
        for currency in sorted({'PKR','USD'} | {r.currency for r in sales})}
    for provider,status,currency,_,amount,refunded in sales:
        if status not in ('PAID','REFUNDED'):
            continue
        mode='sandbox' if provider in TEST_PROVIDERS else 'verified'
        totals=totals_by_currency[currency][mode]
        totals['gross_minor']+=int(amount*100)
        totals['refunded_minor']+=int(refunded*100)
        totals['net_collected_minor']+=int((amount-refunded)*100)
    return {'shop_states':dict(db.execute(select(Shop.status,func.count()).group_by(Shop.status)).all()),
            'inspection_states':dict(db.execute(select(Inspection.status,func.count()).group_by(Inspection.status)).all()),
            'credit_movements':dict(db.execute(select(CreditEntry.kind,func.sum(CreditEntry.quantity)).group_by(CreditEntry.kind)).all()),
            'transactions':[{'provider':p,'status':s,'currency':c,'orders':n,'amount_minor':int(amount*100)} for p,s,c,n,amount,_ in sales],
            'collection_totals':totals_by_currency['PKR'],'collection_totals_by_currency':totals_by_currency,
            'rubric_version':CURRENT_RULE_VERSION,'sandbox_payments':settings.development_payments,
            'advertising_enabled':False,'environment':settings.app_env}


@router.get('/admin/activity')
def admin_activity(days:int=Query(30,ge=1,le=90),user=Depends(require_admin),db=DB):
    start=datetime.combine(utcnow().date()-timedelta(days=days-1),time.min,timezone.utc)
    day=func.date(Inspection.created_at)
    rows=db.execute(select(day,func.count()).where(Inspection.created_at>=start).group_by(day).order_by(day))
    return [{'day':str(d),'inspections':n} for d,n in rows]


@router.get('/admin/inspections')
def inspections(q:str='',status:str='',shop_id:UUID|None=None,start:date|None=None,end:date|None=None,
                offset:int=Query(0,ge=0),user=Depends(require_admin),db=DB):
    query=select(Inspection,Shop.name,Report.id).outerjoin(ShopSession,ShopSession.inspection_id==Inspection.id).outerjoin(
        Shop,ShopSession.shop_id==Shop.id).outerjoin(Report,Report.inspection_id==Inspection.id)
    if q:
        query=query.where(Inspection.id.contains(q[:100],autoescape=True) | Report.id.contains(q[:100],autoescape=True) |
                          Inspection.device_profile['model'].as_string().icontains(q[:100],autoescape=True))
    if status: query=query.where(Inspection.status==status)
    if shop_id: query=query.where(Shop.id==str(shop_id))
    if start: query=query.where(Inspection.created_at>=datetime.combine(start,time.min,timezone.utc))
    if end: query=query.where(Inspection.created_at<=datetime.combine(end,time.max,timezone.utc))
    return [{'id':i.id,'state':i.status,'model':i.device_profile.get('model'),'shop':s,'report_id':r,'created_at':i.created_at}
            for i,s,r in db.execute(query.order_by(Inspection.created_at.desc(),Inspection.id).offset(offset).limit(50))]


@router.get('/admin/inspections/{inspection_id}')
def inspect_support(inspection_id:UUID,user=Depends(require_admin),db=DB):
    from .registry import score
    from .reports import report_state, verify_signature
    i=db.get(Inspection,str(inspection_id))
    if not i: raise HTTPException(404,'Inspection not found')
    rows=latest(db,i)
    report=db.scalar(select(Report).where(Report.inspection_id==i.id))
    audit(db,user.id,'INSPECTION_SUPPORT_VIEWED',i.id)
    report_summary=None
    if report:
        state=report_state(db,report)['status']
        report_summary={'id':report.id,'status':state,'signature_valid':verify_signature(report),'revoked':state=='REVOKED'}
    titles={d['id']:d['title'] for d in i.definitions or []}
    return {'id':i.id,'model':i.device_profile.get('model'),'status':i.status,
            'score':score(i.definitions,rows,i.score_rule_version),
            'checks':[{'id':r['check_id'],'title':titles.get(r['check_id'],r['check_id']),'status':r['status']} for r in rows],
            'condition_min_coverage':settings.condition_min_coverage,
            'report':report_summary}


class Invite(Profile):
    email: EmailStr


@router.post('/admin/users/invite',status_code=201)
def invite(data:Invite,admin=Depends(require_admin),db=DB):
    import secrets
    from .account_recovery import mail_available, enqueue_action
    from .auth import hasher
    from sqlalchemy.exc import IntegrityError
    if not mail_available():
        raise HTTPException(503,'Configure email before invitations')
    email=str(data.email).lower()
    if db.scalar(select(User.id).where(User.email==email)):
        raise HTTPException(409,'Already registered')
    account=User(email=email,display_name=data.display_name.strip() or None,
                 password_hash=hasher.hash(secrets.token_urlsafe(48)))
    db.add(account)
    try:
        db.flush()
    except IntegrityError:
        raise HTTPException(409,'Already registered') from None
    enqueue_action(db,account,'PASSWORD_RESET')
    audit(db,admin.id,'BUYER_INVITED',data={'target':account.id})
    return {'id':account.id}


class Manage(Profile):
    revoke:bool=False


@router.post('/admin/users/{account_id}/manage')
def manage(account_id:UUID,data:Manage,admin=Depends(require_admin),db=DB):
    target=db.scalar(select(User).where(User.id==str(account_id)).with_for_update())
    if not target or target.role=='system_admin' or target.email.endswith('@deleted.invalid'):
        raise HTTPException(403,'Account cannot be edited')
    if data.revoke:
        target.session_version+=1
        db.execute(update(RefreshToken).where(RefreshToken.user_id==target.id).values(revoked=1))
    else:
        target.display_name=data.display_name.strip() or None
    audit(db,admin.id,'ACCOUNT_SESSIONS_REVOKED' if data.revoke else 'ACCOUNT_RENAMED',data={'target':target.id})
    return {'id':target.id}
