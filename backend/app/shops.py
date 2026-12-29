"""Owner-operated shops. A consent grant exposes exactly one customer inspection."""
import base64
import secrets
from datetime import date, datetime, time, timedelta, timezone
import hashlib
import hmac
from uuid import UUID
from typing import Literal

from .imaging import qr_png
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import Field
from sqlalchemy import select, func
from .auth import current_user, require_admin, digest, as_utc
from .audit import audit
from .db import get_db, utcnow
from .inspections import Strict, latest, owned
from .models import Inspection, Report, ReportSupersession, Revocation, User
from .media import evidence_summary
from .registry import score
from .scoring import incomplete_for_report
from .config import settings
from .shop_models import Shop, ShopSession, Notice

router = APIRouter(tags=['Shops'])
DB = Depends(get_db, scope='function')


def shop_for(db, user, approved=True):
    shop = db.scalar(select(Shop).where(Shop.owner_id == user.id).with_for_update())
    if approved and (not shop or shop.status != 'APPROVED'):
        raise HTTPException(403, 'An approved shop is required')
    return shop


def shop_info(shop):
    return {k: getattr(shop,k) for k in ('id','name','city','status','reason','created_at')}


class Application(Strict):
    name: str = Field(min_length=2, max_length=100, pattern=r'\S')
    city: str = Field(min_length=2, max_length=80, pattern=r'\S')


@router.post('/shop/application', status_code=201)
def apply(data: Application, user=Depends(current_user), db=DB):
    db.scalar(select(User).where(User.id==user.id).with_for_update())
    shop = shop_for(db,user,False)
    if shop:
        if shop.name == data.name.strip() and shop.city == data.city.strip():
            return shop_info(shop)
        raise HTTPException(409,'This account already has a shop application')
    shop = Shop(owner_id=user.id,name=data.name.strip(),city=data.city.strip())
    db.add(shop)
    db.flush()
    audit(db,user.id,'SHOP_APPLIED',data={'shop_id':shop.id})
    return shop_info(shop)


@router.get('/shop/profile')
def profile(user=Depends(current_user), db=DB):
    shop = shop_for(db,user,False)
    return {'shop':shop_info(shop) if shop else None}


@router.get('/admin/shops')
def admin_shops(status:str='', offset:int=Query(0,ge=0), user=Depends(require_admin), db=DB):
    query = select(Shop)
    if status: query=query.where(Shop.status==status)
    return [shop_info(s) for s in db.scalars(query.order_by(Shop.created_at.desc(),Shop.id).offset(offset).limit(100))]


class Decision(Strict):
    status: Literal['APPROVED','REJECTED','SUSPENDED']
    reason: str = Field(default='', max_length=300)


@router.post('/admin/shops/{shop_id}/decision')
def decide(shop_id:UUID,data:Decision,user=Depends(require_admin),db=DB):
    shop=db.scalar(select(Shop).where(Shop.id==str(shop_id)).with_for_update())
    if not shop: raise HTTPException(404,'Shop not found')
    if data.status!='APPROVED' and not data.reason.strip():
        raise HTTPException(422,'Enter the decision reason')
    if shop.status==data.status: return shop_info(shop)
    if data.status=='SUSPENDED' and shop.status!='APPROVED' or data.status=='REJECTED' and shop.status!='PENDING':
        raise HTTPException(409,'This decision is unavailable in the current state')
    previous=shop.status
    shop.status,shop.reason=data.status,data.reason.strip()
    if data.status=='SUSPENDED':
        from .guests import revoke_shop
        revoke_shop(db,shop)
        for invitation in db.scalars(select(ShopSession).where(ShopSession.shop_id==shop.id,ShopSession.state=='INVITED')):
            invitation.state='CANCELLED'
            invitation.token_hash=None
    db.add(Notice(user_id=shop.owner_id,message=f'Your shop application is {shop.status.lower()}.'))
    audit(db,user.id,'SHOP_STATUS_CHANGED',data={'shop_id':shop.id,'from':previous,'to':shop.status,'reason':shop.reason})
    return shop_info(shop)


def state(session, inspection=None):
    if session.state=='INVITED' and as_utc(session.expires_at)<=utcnow(): return 'EXPIRED'
    if session.state=='CONSENTED' and inspection: return inspection.status
    return session.state


@router.post('/shop/sessions',status_code=201)
def invite(user=Depends(current_user),db=DB):
    shop=shop_for(db,user)
    code=base64.b32encode(secrets.token_bytes(12)).decode().rstrip('=')
    session=ShopSession(shop_id=shop.id,token_hash=digest(code),expires_at=utcnow()+timedelta(minutes=10))
    db.add(session)
    db.flush()
    audit(db,user.id,'SHOP_INVITATION_CREATED',data={'session_id':session.id,'shop_id':shop.id})
    return {'id':session.id,'code':code,'qr_png':base64.b64encode(qr_png(code)).decode(),
            'expires_at':session.expires_at,'shop':shop.name}


class PairCode(Strict):
    code:str=Field(pattern='^[A-Z2-7]{20}$')


class Consent(PairCode):
    inspection_id:UUID
    consent:Literal[True]


def invitation(db,code):
    # Always lock the shop before its invitation, including suspension and cancellation.
    hashed=digest(code)
    shop_id=db.scalar(select(ShopSession.shop_id).where(ShopSession.token_hash==hashed))
    shop=db.scalar(select(Shop).where(Shop.id==shop_id).with_for_update()) if shop_id else None
    session=db.scalar(select(ShopSession).where(ShopSession.token_hash==hashed).with_for_update()) if shop else None
    if not session or shop.status!='APPROVED' or db.get(User,shop.owner_id).suspended or state(session)!='INVITED':
        raise HTTPException(404,'Invitation expired or unavailable')
    return session,shop


@router.post('/shop-pairing/preview')
def preview(data:PairCode,user=Depends(current_user),db=DB):
    session,shop=invitation(db,data.code)
    return {'shop':shop.name,'city':shop.city,'expires_at':session.expires_at,'id':session.id}


@router.post('/shop-pairing/consent')
def consent(data:Consent,user=Depends(current_user),db=DB):
    db.scalar(select(User).where(User.id==user.id).with_for_update())
    session,shop=invitation(db,data.code)
    inspection=owned(db,user,data.inspection_id,mutable=True)
    if db.scalar(select(ShopSession.id).where(ShopSession.inspection_id==inspection.id)):
        raise HTTPException(409,'This inspection already belongs to a shop session')
    session.inspection_id,session.state,session.token_hash=inspection.id,'CONSENTED',None
    session.consented_at=utcnow()
    db.add(Notice(user_id=shop.owner_id,message='A customer joined your inspection.'))
    audit(db,user.id,'SHOP_SHARING_ACCEPTED',inspection.id,{'session_id':session.id,'shop_id':shop.id})
    return {'id':session.id,'shop':shop.name,'inspection_id':inspection.id,'state':session.state}


@router.post('/shop-pairing/decline')
def decline(data:PairCode,user=Depends(current_user),db=DB):
    session,shop=invitation(db,data.code)
    session.state,session.token_hash='DECLINED',None
    audit(db,user.id,'SHOP_INVITATION_DECLINED',data={'session_id':session.id})
    return {'state':session.state}


@router.get('/inspections/{inspection_id}/shop')
def shared(inspection_id:UUID,user=Depends(current_user),db=DB):
    i=owned(db,user,inspection_id)
    grant=db.scalar(select(ShopSession).where(ShopSession.inspection_id==i.id))
    return {'shop':db.get(Shop,grant.shop_id).name,'state':state(grant,i)} if grant else {'shop':None}


@router.post('/inspections/{inspection_id}/shop/withdraw')
def withdraw(inspection_id:UUID,user=Depends(current_user),db=DB):
    # The inspection lock serializes withdrawal against issuance.
    i=owned(db,user,inspection_id,mutable=True)
    grant=db.scalar(select(ShopSession).where(ShopSession.inspection_id==i.id).with_for_update())
    if not grant: raise HTTPException(404,'Shared inspection not found')
    grant.state='WITHDRAWN'
    audit(db,user.id,'SHOP_CONSENT_WITHDRAWN',i.id,{'session_id':grant.id})
    return {'state':grant.state}


def scoped_session(db,shop,session_id):
    s=db.scalar(select(ShopSession).where(ShopSession.id==str(session_id),ShopSession.shop_id==shop.id))
    if not s: raise HTTPException(404,'Session not found')
    return s


def summary(db,s):
    i=db.get(Inspection,s.inspection_id) if s.inspection_id and s.state=='CONSENTED' else None
    return {'id':s.id,'inspection_id':i.id if i else None,'state':state(s,i),'created_at':s.created_at,
            'model':i.device_profile.get('model') if i else None,'expires_at':s.expires_at}


@router.get('/shop/sessions')
def sessions(q:str='',status:str='',start:date|None=None,end:date|None=None,offset:int=Query(0,ge=0),user=Depends(current_user),db=DB):
    shop=shop_for(db,user)
    query=select(ShopSession).outerjoin(Inspection,ShopSession.inspection_id==Inspection.id).where(ShopSession.shop_id==shop.id)
    if start: query=query.where(ShopSession.created_at>=datetime.combine(start,time.min,timezone.utc))
    if end: query=query.where(ShopSession.created_at<=datetime.combine(end,time.max,timezone.utc))
    if q:
        query=query.where(ShopSession.id.contains(q[:80],autoescape=True) |
                          ((ShopSession.state=='CONSENTED') & Inspection.device_profile['model'].as_string().icontains(q[:80],autoescape=True)))
    if status=='EXPIRED':
        query=query.where(ShopSession.state=='INVITED',ShopSession.expires_at<=utcnow())
    elif status=='INVITED':
        query=query.where(ShopSession.state=='INVITED',ShopSession.expires_at>utcnow())
    elif status:
        query=query.where((ShopSession.state==status) | ((ShopSession.state=='CONSENTED') & (Inspection.status==status)))
    return [summary(db,s) for s in db.scalars(query.order_by(ShopSession.created_at.desc(),ShopSession.id).offset(offset).limit(50))]


@router.get('/shop/sessions/{session_id}')
def detail(session_id:UUID,user=Depends(current_user),db=DB):
    session=scoped_session(db,shop_for(db,user),session_id)
    value=summary(db,session)
    from .shop_models import GuestHold
    value['guest']=db.get(GuestHold,session.id) is not None
    if value['inspection_id']:
        i=db.get(Inspection,session.inspection_id)
        rows=latest(db,i)
        titles={d['id']:d['title'] for d in i.definitions or []}
        value['checks']=[{'id':r['check_id'],'title':titles.get(r['check_id'],r['check_id']),
                          'status':r['status'],'completed_at':r['completed_at']} for r in rows]
        value['score']=score(i.definitions,rows,i.score_rule_version)
        value['condition_min_coverage']=settings.condition_min_coverage
        report=db.scalar(select(Report).where(Report.inspection_id==i.id))
        if report:
            from .reports import report_state
            info=report_state(db,report)
            value['report']={k:info[k] for k in ('id','status','verification_url')}
        elif i.status!='CANCELLED':
            if not i.definitions or incomplete_for_report(i.definitions,rows,i.score_rule_version):
                value['report_blocker']='Required checks are still incomplete.'
            elif value['score']['functional_score'] is None:
                value['report_blocker']='At least one conclusive check is required.'
            elif settings.require_cosmetic and not evidence_summary(db,i)['complete']:
                value['report_blocker']='The customer must finish the photo review.'
    return value


@router.post('/shop/sessions/{session_id}/cancel')
def cancel_invitation(session_id:UUID,user=Depends(current_user),db=DB):
    s=scoped_session(db,shop_for(db,user),session_id)
    from .shop_models import GuestHold
    if db.get(GuestHold,s.id):
        raise HTTPException(409,'Use the guest cancellation action')
    if s.state!='INVITED': raise HTTPException(409,'Only an open invitation can be cancelled')
    s.state,s.token_hash='CANCELLED',None
    audit(db,user.id,'SHOP_INVITATION_CANCELLED',data={'session_id':s.id})
    return {'state':s.state}


@router.get('/shop/overview')
def overview(user=Depends(current_user),db=DB):
    shop=shop_for(db,user)
    inspections=select(Inspection).join(ShopSession,ShopSession.inspection_id==Inspection.id).where(
        ShopSession.shop_id==shop.id,ShopSession.state=='CONSENTED')
    counts=dict(db.execute(inspections.with_only_columns(Inspection.status,func.count()).group_by(Inspection.status)).all())
    published=select(Report).join(ShopSession,ShopSession.inspection_id==Report.inspection_id).where(
        ShopSession.shop_id==shop.id,ShopSession.state=='CONSENTED',
        ~select(Revocation.report_id).where(Revocation.report_id==Report.id).exists(),
        ~select(ReportSupersession.report_id).where(ReportSupersession.report_id==Report.id).exists())
    query=published.with_only_columns(Report.payload['score']['functional_score'].as_float()).subquery()
    sample,mean=db.execute(select(func.count(query.c[0]),func.avg(query.c[0]))).one()
    return {'shop':shop_info(shop),'inspections':sum(counts.values()),'completed':counts.get('FINALIZED',0),
            'active':sum(n for k,n in counts.items() if k not in ('FINALIZED','CANCELLED')),
            'states':counts,'score_samples':sample,'mean_score':round(float(mean),1) if mean is not None else None}


@router.get('/shop/customers')
def customers(offset:int=Query(0,ge=0),user=Depends(current_user),db=DB):
    from .shop_models import GuestHold
    shop=shop_for(db,user)
    rows=db.execute(select(Inspection.owner_id,func.count(),func.max(ShopSession.consented_at))
        .join(ShopSession,ShopSession.inspection_id==Inspection.id)
        .where(ShopSession.shop_id==shop.id,ShopSession.state=='CONSENTED',
               ~select(GuestHold.session_id).where(GuestHold.session_id==ShopSession.id).exists())
        .group_by(Inspection.owner_id).order_by(func.max(ShopSession.consented_at).desc(),Inspection.owner_id)
        .offset(offset).limit(50))
    return [{'reference':hmac.new(settings.jwt_secret.encode(),(shop.id+':'+owner).encode(),hashlib.sha256).hexdigest()[:12],
             'inspections':count,'last_shared_at':last} for owner,count,last in rows]


@router.get('/shop/activity')
def activity(days:int=Query(30,ge=1,le=90),user=Depends(current_user),db=DB):
    shop=shop_for(db,user)
    today=utcnow().date()
    start=datetime.combine(today-timedelta(days=days-1),time.min,timezone.utc)
    day=func.date(ShopSession.consented_at)
    rows=db.execute(select(day,func.count()).where(ShopSession.shop_id==shop.id,
        ShopSession.state=='CONSENTED',ShopSession.consented_at>=start).group_by(day).order_by(day))
    return [{'day':str(d),'inspections':n} for d,n in rows]
