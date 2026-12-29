"""Prepaid shop inspections. Only device progress leaves the phone before Finish."""
import base64
import hmac
import io
import secrets
from datetime import timedelta
from uuid import UUID

import qrcode
from fastapi import APIRouter, Depends, HTTPException
from pydantic import Field, StrictBool, field_validator
from sqlalchemy import func, select

from .audit import audit
from .auth import as_utc, current_user, digest
from .billing import Transaction, Usage, subscription
from .config import settings
from .db import SessionLocal, utcnow
from .inspections import Batch, Capabilities, DiagnosticResult, Strict, record_observations
from .models import Inspection, Report, User
from .registry import expand
from .reports import issue_report
from .scoring import CURRENT_RULE_VERSION
from .shop_models import GuestHold, Shop, ShopSession
from .shops import DB, shop_for

router = APIRouter(tags=['Guest inspections'])
VERSION = 'guest-v1'
OPEN = ('INVITED','CONNECTED')
PLANS = {'ep-pro':'easypaisa_manual','ep-plus':'easypaisa_manual',
         'creem-pro-30d-live-v1':'creem_live','creem-pro-plus-30d-live-v1':'creem_live'}


def reservations(db,term_id):
    return db.scalar(select(func.count()).select_from(GuestHold).join(ShopSession).where(
        GuestHold.term_id==term_id,GuestHold.until>utcnow(),ShopSession.state=='CONNECTED'))


def allowance(db,owner):
    term=subscription(db,owner)
    tx=db.get(Transaction,term.transaction_id) if term and term.transaction_id else None
    if (not tx or tx.user_id!=owner.id or tx.status!='PAID' or tx.fulfillment_status!='FULFILLED'
            or tx.plan_id!=term.plan_id or tx.provider!=PLANS.get(term.plan_id) or tx.amount<=0):
        return None,dict(available=0,reserved=0,used=0,reason='An active paid Pro or Pro Plus plan is required.')
    used=db.scalar(select(func.count()).select_from(Usage).where(Usage.subscription_id==term.id))
    held=reservations(db,term.id)
    free=max(0,term.report_limit-used-held)
    return term,dict(plan=(tx.plan_snapshot or {}).get('name',term.plan_id),expires=term.current_period_end,
                     available=free,reserved=held,used=used,reason=None if free else 'No inspections available.')


def sponsor(db,uid):
    owner=db.scalar(select(User).where(User.id==uid).with_for_update().execution_options(populate_existing=True))
    if not owner or owner.suspended:
        raise HTTPException(410,'Guest inspection unavailable')
    return owner


def lock_pair(db,sid,shop_id):
    pair=db.execute(select(ShopSession,GuestHold).join(GuestHold).where(
        ShopSession.id==str(sid),ShopSession.shop_id==shop_id).with_for_update()
        .execution_options(populate_existing=True)).first()
    if not pair:
        raise HTTPException(404,'Guest session unavailable')
    return pair


def end(db,s,h,state,actor=None):
    if s.state not in OPEN:
        return
    s.state=state
    s.token_hash=h.binding=None
    h.model=''
    audit(db,actor,'GUEST_'+state,data={'session_id':s.id,'term':h.term_id})


def revoke_shop(db,shop):
    for s,h in db.execute(select(ShopSession,GuestHold).join(GuestHold).where(
            ShopSession.shop_id==shop.id,ShopSession.state.in_(OPEN)).with_for_update()):
        end(db,s,h,'CANCELLED')


def cleanup():
    with SessionLocal.begin() as db:
        for s,h in db.execute(select(ShopSession,GuestHold).join(GuestHold).where(
                GuestHold.until<=utcnow(),ShopSession.state.in_(OPEN)).limit(100).with_for_update(skip_locked=True)):
            end(db,s,h,'EXPIRED')
        for hold in db.scalars(select(GuestHold).where(GuestHold.until<=utcnow(),
                GuestHold.binding.is_not(None)).limit(100).with_for_update(skip_locked=True)):
            hold.binding=None


class New(Strict):
    replace: UUID | None = None


@router.get('/shop/guests')
def balance(user=Depends(current_user),db=DB):
    owner=sponsor(db,user.id)
    shop=shop_for(db,owner)
    _,info=allowance(db,owner)
    if settings.require_cosmetic:
        info.update(reason='Photo review required. Use signed-in sharing.',available=0)
    rows=db.execute(select(ShopSession,GuestHold).join(GuestHold).where(ShopSession.shop_id==shop.id,
        ShopSession.state.in_(OPEN),GuestHold.until>utcnow())).all()
    return info | {'open':[status(s,h) for s,h in rows]}


@router.post('/shop/guests',status_code=201)
def invite(data:New,user=Depends(current_user),db=DB):
    owner=sponsor(db,user.id)
    shop=shop_for(db,owner)
    term,info=allowance(db,owner)
    if settings.require_cosmetic or not info['available']:
        raise HTTPException(409,info['reason'] or 'Use signed-in sharing for photo review')
    if data.replace:
        s,h=lock_pair(db,data.replace,shop.id)
        if s.state!='INVITED':
            raise HTTPException(409,'Invitation already closed or claimed')
        end(db,s,h,'CANCELLED',user.id)
    if db.scalar(select(func.count()).select_from(ShopSession).join(GuestHold).where(
            ShopSession.shop_id==shop.id,ShopSession.state.in_(OPEN),GuestHold.until>utcnow()))>=5:
        raise HTTPException(409,'Close an existing guest session first')
    code='G1'+base64.b32encode(secrets.token_bytes(12)).decode().rstrip('=')
    until=min(utcnow()+timedelta(minutes=10),as_utc(term.current_period_end))
    s=ShopSession(shop_id=shop.id,token_hash=digest(code),expires_at=until)
    db.add(s)
    db.flush()
    db.add(GuestHold(session_id=s.id,term_id=term.id,sponsor_id=owner.id,until=until))
    audit(db,user.id,'GUEST_INVITED',data={'session_id':s.id})
    stream=io.BytesIO()
    qrcode.make(code).save(stream,format='PNG')
    return dict(id=s.id,code=code,qr_png=base64.b64encode(stream.getvalue()).decode(),expires_at=until)


def status(s,h):
    state='EXPIRED' if s.state in OPEN and as_utc(h.until)<=utcnow() else s.state
    return dict(id=s.id,state='FINALIZED' if state=='CONSENTED' else state,model=h.model,
                progress=h.progress,total=h.total,expires_at=as_utc(h.until))


@router.post('/shop/guests/{sid}/cancel')
def cancel(sid:UUID,user=Depends(current_user),db=DB):
    shop=shop_for(db,sponsor(db,user.id))
    s,h=lock_pair(db,sid,shop.id)
    if s.state not in OPEN:
        raise HTTPException(409,'Session already closed')
    end(db,s,h,'CANCELLED',user.id)
    return status(s,h)


class Code(Strict):
    code:str=Field(pattern=r'^G1[A-Z2-7]{20}$')

    @field_validator('code',mode='before')
    @classmethod
    def normalize(cls,value):
        if not isinstance(value,str) or len(value)>50 or not value.isascii():
            raise ValueError('Invalid guest invitation')
        return value.replace(' ','').replace('-','').upper()


def lookup(db,code):
    invalid=HTTPException(404,'Invitation expired or unavailable')
    row=db.execute(select(GuestHold.sponsor_id,GuestHold.session_id).join(ShopSession).where(
        ShopSession.token_hash==digest(code))).first()
    if not row:
        raise invalid
    owner=sponsor(db,row.sponsor_id)
    shop=shop_for(db,owner)
    s,h=lock_pair(db,row.session_id,shop.id)
    if s.state!='INVITED' or s.token_hash!=digest(code) or as_utc(h.until)<=utcnow():
        raise invalid
    return owner,shop,s,h


@router.post('/guest/invite/preview')
def preview(data:Code,db=DB):
    _,shop,s,h=lookup(db,data.code)
    return dict(shop=shop.name,city=shop.city,id=s.id,version=VERSION,expires_at=h.until)


@router.post('/guest/invite/decline')
def decline(data:Code,db=DB):
    _,_,s,h=lookup(db,data.code)
    end(db,s,h,'DECLINED')
    return status(s,h)


class Device(Strict):
    session:UUID
    client:str=Field(pattern=r'^[a-f0-9]{64}$')


class Claim(Device,Code):
    consent:StrictBool
    version:str
    model:str=Field(min_length=1,max_length=100)


def credential(h,client):
    return hmac.digest(settings.jwt_secret.encode(),('guest:'+h.session_id+':'+client).encode(),'sha256').hex()


@router.post('/guest/invite/claim')
def claim(data:Claim,db=DB):
    if not data.consent or data.version!=VERSION or settings.require_cosmetic:
        raise HTTPException(409,'Review the current sharing terms')
    owner,shop,s,h=lookup(db,data.code)
    term,info=allowance(db,owner)
    if str(data.session)!=s.id or not term or term.id!=h.term_id or not info['available']:
        raise HTTPException(409,'Ask the shop for a new invitation')
    if db.scalar(select(GuestHold.session_id).where(GuestHold.binding==digest(data.client))):
        raise HTTPException(409,'Use a fresh guest session')
    s.state='CONNECTED'
    s.token_hash=None
    s.consented_at=utcnow()
    h.binding=digest(data.client)
    h.model=data.model
    h.consent_version=VERSION
    h.until=min(utcnow()+timedelta(hours=2),as_utc(term.current_period_end))
    audit(db,None,'GUEST_CONSENTED',data={'session_id':s.id,'term':term.id,'version':VERSION})
    return status(s,h) | dict(token=credential(h,data.client),inspection_id=h.inspection_key)


class Access(Device):
    token:str=Field(pattern=r'^[a-f0-9]{64}$')


def scope(db,data,*,repeat=False,withdraw=False):
    gone=HTTPException(410,'Guest inspection expired or closed')
    uid=db.scalar(select(GuestHold.sponsor_id).where(GuestHold.session_id==str(data.session),
                  GuestHold.binding==digest(data.client)))
    if not uid:
        raise gone
    owner=sponsor(db,uid)
    shop=shop_for(db,owner)
    s,h=lock_pair(db,data.session,shop.id)
    if (h.binding!=digest(data.client) or not s.consented_at or h.consent_version!=VERSION
            or as_utc(h.until)<=utcnow() or not hmac.compare_digest(data.token,credential(h,data.client))):
        raise gone
    if repeat and s.state=='CONSENTED':
        return owner,shop,s,h,None
    if s.state!='CONNECTED':
        raise gone
    term,_=allowance(db,owner)
    if not withdraw and (not term or h.term_id!=term.id):
        raise gone
    return owner,shop,s,h,term


@router.post('/guest/resume')
def resume(data:Device,db=DB):
    # Only the unpredictable original install secret can recover a lost claim reply.
    h=db.get(GuestHold,str(data.session))
    if not h or h.binding!=digest(data.client):
        raise HTTPException(410,'Guest session unavailable')
    token=credential(h,data.client)
    _,_,s,h,_=scope(db,Access(**data.model_dump(),token=token))
    return status(s,h) | dict(token=token,inspection_id=h.inspection_key)


class Progress(Access):
    progress:int=Field(ge=0,le=2000)
    total:int=Field(ge=1,le=2000)


@router.post('/guest/progress')
def progress(data:Progress,db=DB):
    _,_,s,h,_=scope(db,data)
    if data.progress>data.total:
        raise HTTPException(422,'Invalid progress')
    h.progress,h.total=data.progress,data.total
    return status(s,h)


@router.post('/guest/withdraw')
def withdraw(data:Access,db=DB):
    _,_,s,h,_=scope(db,data,withdraw=True)
    end(db,s,h,'WITHDRAWN')
    return status(s,h)


class Finish(Access):
    inspection_id:UUID
    profile:Capabilities
    results:list[DiagnosticResult]=Field(min_length=1,max_length=1500)


@router.post('/guest/finish')
def finish(data:Finish,db=DB):
    owner,shop,s,h,term=scope(db,data,repeat=True)
    if h.inspection_key!=str(data.inspection_id):
        raise HTTPException(403,'Incorrect guest inspection')
    if s.state!='CONSENTED':
        _,info=allowance(db,owner)
        if info['used']+info['reserved']>term.report_limit or settings.require_cosmetic:
            raise HTTPException(409,'Report unavailable. No inspection deducted.')
        if len({r.check_id for r in data.results})!=len(data.results):
            raise HTTPException(422,'Send the latest result for each diagnostic')
        profile=data.profile.model_dump()
        profile['device']={k:v[:100] for k,v in profile['device'].items() if k in ('manufacturer','model','api','release')}
        profile['sensors']={}
        profile['limitations']=[]
        if profile['device'].get('model')!=h.model:
            raise HTTPException(409,'Phone model changed')
        i=Inspection(id=h.inspection_key,owner_id=owner.id,device_profile=profile['device'],capabilities=profile,
                     definitions=expand(profile),score_rule_version=CURRENT_RULE_VERSION,status='DIAGNOSTICS_IN_PROGRESS')
        db.add(i)
        db.flush()
        for offset in range(0,len(data.results),100):
            record_observations(db,i,Batch(results=data.results[offset:offset+100]),None)
        db.flush()
        issue_report(db,owner,i,shop,guest_term=term)
        s.inspection_id=i.id
        s.state='CONSENTED'
        h.remaining=info['available']
        audit(db,None,'GUEST_FINISHED',i.id,{'session_id':s.id,'term':term.id})
        db.flush()
    report=db.scalar(select(Report).where(Report.inspection_id==h.inspection_key))
    return dict(state='FINALIZED',report_id=report.id,remaining=h.remaining)
