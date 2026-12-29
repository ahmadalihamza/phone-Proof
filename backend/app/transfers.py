"""Direct distribution only. A proof is a claim until a reviewer matches the deposit."""
import hashlib
from decimal import Decimal
import io
import secrets
from typing import Literal
from uuid import UUID

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from fastapi import APIRouter, Depends, Form, HTTPException, Query, Response, UploadFile
from PIL import Image
from pydantic import Field
from sqlalchemy import Column, DateTime, ForeignKey, LargeBinary, String, JSON, select, func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import defer

from .audit import audit
from .auth import as_utc, current_user, require_admin
from .billing import Plan, Transaction, subscription
from .config import settings
from .creem import TEST_SUBSCRIPTIONS
from .db import Base, get_db, utcnow
from .inspections import Strict
from .mfa import encryption_key
from .models import User, uid
from .payments import fulfill, issue_receipt
from .shop_models import Notice

router = APIRouter(tags=['Manual transfers'])
DB = Depends(get_db, scope='function')


class Transfer(Base):
    __tablename__ = 'manual_transfers'
    id = Column(String(36), primary_key=True, default=uid)
    user_id = Column(ForeignKey('users.id'), nullable=False)
    pending_owner = Column(String(36), unique=True)
    reference = Column(String(30), nullable=False)
    reserved = Column(String(30), unique=True)
    terms = Column(JSON, nullable=False)
    proof = Column(LargeBinary)
    status = Column(String(16), nullable=False, default='PENDING')
    reason = Column(String(300), nullable=False, default='')
    reviewer = Column(ForeignKey('users.id'))
    transaction_id = Column(ForeignKey('transactions.id'), unique=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    reviewed_at = Column(DateTime(timezone=True))


def offer_digest(data):
    # Rebuild the original wire order, independent of database JSON key ordering.
    fields = ('id','name','price','report_limit','period_days','currency')
    original = {key:data[key] for key in fields}
    return hashlib.sha256((str(original)+settings.easypaisa_number).encode()).hexdigest()


def offer(p):
    data = dict(id=p.id, name=p.name, price=str(p.price), report_limit=p.report_limit,
                period_days=p.period_days, currency='PKR')
    data['terms'] = offer_digest(data)
    return data


def row(t):
    return dict(**{k:getattr(t,k) for k in ('id','reference','status','reason','transaction_id')},
                created_at=as_utc(t.created_at),reviewed_at=as_utc(t.reviewed_at) if t.reviewed_at else None,
                name=t.terms['name'], price=t.terms['price'], has_proof=t.status=="PENDING")


def is_test_term(db, sub):
    if not sub or sub.plan_id not in TEST_SUBSCRIPTIONS or not sub.transaction_id:
        return False
    payment = db.get(Transaction, sub.transaction_id)
    return bool(payment and payment.provider == 'creem' and payment.user_id == sub.user_id
                and payment.plan_id == sub.plan_id and payment.status == 'PAID'
                and payment.kind == 'SUBSCRIPTION_PURCHASE')


def checkout_pending(db, user):
    return db.scalar(select(Transaction.id).where(
        Transaction.user_id == user.id, Transaction.kind == 'SUBSCRIPTION_PURCHASE',
        Transaction.status == 'PENDING',
        Transaction.provider.not_in(['creem','development','safepay']) if settings.app_env=='production' else True).limit(1)) is not None


def transfer_plans():
    return select(Plan).where(Plan.id.like('ep-%'), Plan.currency=='PKR', Plan.active.is_(True),
                              Plan.price>0, Plan.period_days>0, Plan.report_limit>0)


@router.get('/transfers')
def catalog(user=Depends(current_user), db=DB):
    sub = subscription(db,user)
    last = db.scalar(select(Transfer).options(defer(Transfer.proof)).where(Transfer.user_id==user.id)
                     .order_by(Transfer.created_at.desc(),Transfer.id).limit(1))
    pending = checkout_pending(db, user)
    recipient = '' if pending else settings.easypaisa_number
    plans = db.scalars(transfer_plans().order_by(Plan.price,Plan.id)) if recipient else []
    return dict(recipient=recipient, active=bool(sub) and not is_test_term(db, sub),
                expires=as_utc(sub.current_period_end) if sub else None, checkout_pending=pending,
                latest=row(last) if last else None, plans=[offer(p) for p in plans])


def cipher():
    return AESGCM(hashlib.sha256(b'payment-proof-v1'+encryption_key()).digest())


def sanitize(file):
    raw = file.read(2_000_001)
    if len(raw)>2_000_000:
        raise HTTPException(413,'Screenshot too large')
    try:
        with Image.open(io.BytesIO(raw), formats=['PNG','JPEG','WEBP']) as im:
            if im.width*im.height>5000000 or min(im.size)<100:
                raise ValueError()
            im.thumbnail((1400,1400))
            out=io.BytesIO()
            img=im.convert('RGB')
            img.info.clear()
            img.save(out,'JPEG',quality=82)
            if out.tell()>600000:
                raise ValueError()
            return out.getvalue()
    except (ValueError,OSError,Image.DecompressionBombError):
        raise HTTPException(422,'Choose a clear receipt screenshot under 2 MB') from None


@router.post('/transfers')
def submit(proof:UploadFile, plan_id:str=Form(max_length=50), terms:str=Form(max_length=64),
           reference:str=Form(pattern=r'^[0-9]{6,30}$'), user=Depends(current_user), db=DB):
    if not settings.easypaisa_number or user.role=='system_admin':
        raise HTTPException(403,'Transfers unavailable')
    ref=reference.lstrip('0')
    if not ref:
        raise HTTPException(422,'Enter your transaction ID')
    if db.scalar(select(User.suspended).where(User.id==user.id).with_for_update())!=0:
        raise HTTPException(403,'Sign in again')
    old=db.scalar(select(Transfer).options(defer(Transfer.proof)).where(Transfer.reserved==ref))
    if old and old.user_id==user.id and old.terms['id']==plan_id:
        return catalog(user,db)
    if old or db.scalar(select(Transfer.id).where(Transfer.pending_owner==user.id)):
        raise HTTPException(409,'Already submitted. Refresh status or contact support.')
    if checkout_pending(db,user):
        raise HTTPException(409,'Resolve the pending checkout before submitting a transfer')
    p=db.scalar(transfer_plans().where(Plan.id==plan_id).with_for_update())
    if not p or offer(p)['terms']!=terms:
        raise HTTPException(409,'Plan changed. Refresh or contact support before paying.')
    current=subscription(db,user)
    if current and not is_test_term(db,current):
        raise HTTPException(409,'Subscription already active')
    item=Transfer(id=uid(),user_id=user.id,pending_owner=user.id,reference=reference,reserved=ref,
                  terms=offer(p)|{'review_version':2})
    nonce=secrets.token_bytes(12)
    item.proof=nonce+cipher().encrypt(nonce,sanitize(proof.file),item.id.encode())
    db.add(item)
    try:
        db.flush()
    except IntegrityError:
        raise HTTPException(409,'Already submitted. Refresh status.') from None
    audit(db,user.id,'TRANSFER_SUBMITTED',data={'target':item.id})
    return catalog(user,db)


@router.get('/admin/transfers')
def queue(q:str='',status:str='',offset:int=Query(0,ge=0),admin=Depends(require_admin),db=DB):
    stmt=select(Transfer,User.email).join(User,Transfer.user_id==User.id)
    stmt=stmt.options(defer(Transfer.proof))
    if status:
        stmt=stmt.where(Transfer.status==status)
    if q:
        stmt=stmt.where(User.email.icontains(q[:100],autoescape=True) | Transfer.reference.contains(q[:100],autoescape=True))
    return [row(t)|dict(email=email,reviewer=t.reviewer) for t,email in db.execute(
        stmt.order_by((Transfer.status=='PENDING').desc(),Transfer.created_at.desc(),Transfer.id).offset(offset).limit(40))]


@router.get('/admin/transfers/summary')
def summary(admin=Depends(require_admin),db=DB):
    return dict(db.execute(select(Transfer.status,func.count()).group_by(Transfer.status)).all())


@router.get('/admin/transfers/{key}/proof')
def view(key:UUID,admin=Depends(require_admin),db=DB):
    t=db.get(Transfer,str(key))
    if not t or not t.proof:
        raise HTTPException(404,'Proof unavailable')
    audit(db,admin.id,'TRANSFER_VIEWED',data={'target':t.id})
    return Response(cipher().decrypt(t.proof[:12],t.proof[12:],t.id.encode()),media_type='image/jpeg',
                    headers={'Cache-Control':'private, no-store','Cross-Origin-Resource-Policy':'same-origin'})


class Decision(Strict):
    action:Literal['APPROVED','REJECTED']
    reference:str=Field(default='',max_length=30)
    reason:str=Field(default='',max_length=300)
    received:bool=Field(default=False,strict=True)
    matched_parties:bool|None=Field(default=None,strict=True)
    amount:Decimal|None=Field(default=None,gt=0,max_digits=12,decimal_places=2)
    currency:Literal['PKR']|None=None


@router.post('/admin/transfers/{key}/review')
def review(key:UUID,data:Decision,admin=Depends(require_admin),db=DB):
    owner=db.scalar(select(Transfer.user_id).where(Transfer.id==str(key)))
    if not owner or owner==admin.id:
        raise HTTPException(404,'Request unavailable')
    user=db.scalar(select(User).where(User.id==owner).with_for_update())
    t=db.scalar(select(Transfer).where(Transfer.id==str(key)).with_for_update())
    if t.status!='PENDING':
        if t.status==data.action:
            return row(t)
        raise HTTPException(409,'Already reviewed')
    if data.action=='APPROVED':
        if not data.received or data.reference!=t.reference:
            raise HTTPException(422,'Confirm the actual deposit and match its ID')
        if (not settings.easypaisa_number or t.terms.get('currency')!='PKR'
                or t.terms.get('terms')!=offer_digest(t.terms) or t.terms['period_days']<=0):
            raise HTTPException(409,'Transfer destination or terms changed. Reconcile with support.')
        # Older pending claims retain their original review contract. All new claims
        # require an independent ledger amount and an explicit party match.
        if t.terms.get('review_version') or any(v is not None for v in
                                               (data.amount,data.currency,data.matched_parties)):
            if data.amount!=Decimal(t.terms['price']) or data.currency!='PKR' or not data.matched_parties:
                raise HTTPException(422,'Match the PKR deposit amount, sender and recipient with your wallet')
        if checkout_pending(db,user):
            raise HTTPException(409,'Resolve the pending checkout before approving this transfer')
        current=subscription(db,user)
        if user.suspended or (current and not is_test_term(db,current)) or not t.proof:
            raise HTTPException(409,'Resolve account or subscription conflict first')
        if current:
            current.status='CANCELLED'
            current.current_period_end=utcnow()
            db.flush()
            audit(db,admin.id,'SANDBOX_TERM_REPLACED',data={'target':current.id})
        tx=Transaction(user_id=owner,idempotency_key='ep-'+t.id,kind='SUBSCRIPTION_PURCHASE',
                       provider='easypaisa_manual',provider_reference='ep-'+t.reserved,
                       plan_id=t.terms['id'],amount=Decimal(t.terms['price']),currency='PKR',status='PAID',
                       paid_at=utcnow(),plan_snapshot=t.terms)
        db.add(tx)
        db.flush()
        fulfill(db,tx)
        if tx.fulfillment_status!='FULFILLED':
            raise HTTPException(409,'Subscription conflict')
        issue_receipt(db,tx)
        t.transaction_id=tx.id
        message=t.terms['name']+' activated for '+str(t.terms['period_days'])+' days.'
    else:
        if len(data.reason.strip())<5:
            raise HTTPException(422,'Explain the rejection')
        t.reason=data.reason.strip()
        t.reserved=None
        message='Payment rejected. '+t.reason[:270]
    t.status=data.action
    t.proof=t.pending_owner=None
    t.reviewer=admin.id
    t.reviewed_at=utcnow()
    db.add(Notice(user_id=owner,message=message))
    audit(db,admin.id,'TRANSFER_'+t.status,data={'target':t.id,'transaction_id':t.transaction_id,
                                                'ledger_checked':t.status=='APPROVED' and bool(data.matched_parties)})
    return row(t)
