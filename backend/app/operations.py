"""Scoped support, administration and operational reporting."""
from datetime import date, datetime, time, timedelta, timezone
from uuid import UUID
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import Field
from sqlalchemy import select, func, update
from .auth import current_user, require_admin
from .audit import audit
from .db import get_db, utcnow
from .inspections import Strict, latest
from .models import Inspection, Report, User, RefreshToken
from .billing import Refund, Transaction
from .shop_models import Shop, ShopSession, CreditEntry, Notice, Ticket
from .scoring import CURRENT_RULE_VERSION
from .config import settings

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
    if target.suspended!=int(data.suspended):
        target.suspended=int(data.suspended);target.session_version+=1
        db.execute(update(RefreshToken).where(RefreshToken.user_id==target.id).values(revoked=1))
        audit(db,user.id,'ACCOUNT_STATUS_CHANGED',data={'target':target.id,'suspended':data.suspended,'reason':data.reason})
    return {'suspended':bool(target.suspended)}


@router.get('/admin/platform')
def platform(user=Depends(require_admin),db=DB):
    sales=db.execute(select(Transaction.provider,Transaction.status,func.count(),func.sum(Transaction.amount))
        .where(Transaction.currency=='PKR').group_by(Transaction.provider,Transaction.status)).all()
    totals={}
    for provider,operation in ((Transaction.provider=='development','sandbox'),(Transaction.provider!='development','verified')):
        gross=db.scalar(select(func.coalesce(func.sum(Transaction.amount),0)).where(
            provider,Transaction.currency=='PKR',Transaction.status.in_(['PAID','REFUNDED'])))
        refunded=db.scalar(select(func.coalesce(func.sum(Refund.amount),0)).join(Transaction).where(
            provider,Transaction.currency=='PKR',Refund.status=='REFUNDED'))
        totals[operation]={'gross_minor':int(gross*100),'refunded_minor':int(refunded*100),
                           'net_collected_minor':int((gross-refunded)*100)}
    return {'shop_states':dict(db.execute(select(Shop.status,func.count()).group_by(Shop.status)).all()),
            'inspection_states':dict(db.execute(select(Inspection.status,func.count()).group_by(Inspection.status)).all()),
            'credit_movements':dict(db.execute(select(CreditEntry.kind,func.sum(CreditEntry.quantity)).group_by(CreditEntry.kind)).all()),
            'transactions':[{'provider':p,'status':s,'orders':n,'amount_minor':int(amount*100)} for p,s,n,amount in sales],
            'collection_totals':totals,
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
