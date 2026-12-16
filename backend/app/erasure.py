"""Erase mutable account data in one transaction. Retry evidence cleanup after commit."""
import logging
import secrets
import shutil
from pathlib import Path
from typing import Literal
from uuid import UUID

from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, ConfigDict, Field, SecretStr
from sqlalchemy import DateTime, String, delete, select, update
from sqlalchemy.orm import Mapped, mapped_column

from . import auth, google_auth, media
from .audit import audit
from .billing import MonthlyClaim
from .config import settings
from .db import Base, SessionLocal, begin_write, get_db, utcnow
from .models import (AccountAction, GoogleChallenge, Inspection, MailOutbox, PdfDelivery,
                     RefreshToken, Report, User)
from .shop_models import Notice, Shop, ShopSession, Ticket

router = APIRouter(prefix='/auth', tags=['Account deletion'])


class EvidencePurge(Base):
    __tablename__ = 'evidence_purges'
    inspection_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    bucket: Mapped[str] = mapped_column(String(255))
    queued_at: Mapped[object] = mapped_column(DateTime(timezone=True), default=utcnow)


class Confirmation(BaseModel):
    model_config = ConfigDict(extra='forbid')
    confirm: Literal['DELETE']
    password: SecretStr | None = Field(default=None, min_length=12, max_length=128)
    id_token: SecretStr | None = Field(default=None, min_length=32, max_length=8192)


@router.post('/delete-account')
def erase(data: Confirmation, response: Response, user=Depends(auth.current_user),
          db=Depends(get_db, scope='function')):
    if bool(data.password) == bool(data.id_token):
        raise HTTPException(422, 'Confirm with a password or Google')
    if user.role == 'system_admin' or user.mfa_secret:
        raise HTTPException(403, 'Contact support for assisted deletion of this protected account')
    claims = None
    if data.id_token:
        claims = google_auth.verified_claims(google_auth.GoogleExchange(id_token=data.id_token),
                                             google_auth.audience())
    version = user.session_version
    user = db.scalar(select(User).where(User.id == user.id).with_for_update()
                     .execution_options(populate_existing=True))
    if user.suspended or user.session_version != version or user.mfa_secret or user.role == 'system_admin':
        raise HTTPException(401, 'Sign in again')
    if claims:
        consumed = db.execute(delete(GoogleChallenge).where(
            GoogleChallenge.nonce_hash == auth.digest(claims['nonce']), GoogleChallenge.expires_at > utcnow()))
        if consumed.rowcount != 1 or claims['sub'] != user.google_subject:
            raise HTTPException(403, 'Choose the linked Google account and try again')
    else:
        try:
            auth.hasher.verify(user.password_hash, data.password.get_secret_value())
        except (InvalidHashError, VerificationError):
            raise HTTPException(403, 'Check the password or use the linked Google account') from None

    from .transfers import Transfer
    if db.scalar(select(Transfer.id).where(Transfer.pending_owner==user.id)):
        raise HTTPException(409,'Contact support to resolve your pending transfer before deletion')
    for model in (AccountAction, RefreshToken, MailOutbox, Ticket, Notice):
        db.execute(delete(model).where(model.user_id == user.id))
    shop = db.scalar(select(Shop).where(Shop.owner_id == user.id).with_for_update())
    if shop:
        shop.name, shop.city, shop.reason, shop.status = 'Deleted shop', '', '', 'SUSPENDED'
        db.execute(update(ShopSession).where(ShopSession.shop_id == shop.id)
                   .values(state='WITHDRAWN', token_hash=None))
    ids = select(Inspection.id).where(Inspection.owner_id == user.id)
    db.execute(update(ShopSession).where(ShopSession.inspection_id.in_(ids))
               .values(state='WITHDRAWN', token_hash=None))
    db.execute(delete(PdfDelivery).where(PdfDelivery.report_id.in_(
        select(Report.id).where(Report.inspection_id.in_(ids)))))
    pending = False
    for inspection in db.scalars(select(Inspection).where(Inspection.owner_id == user.id).with_for_update()):
        if inspection.status != 'FINALIZED':
            inspection.status = 'CANCELLED'
        inspection.imei_hash = inspection.imei_last4 = inspection.scanner_device_id = None
        inspection.pairing_hash = inspection.pairing_expiry = inspection.capture_nonce = None
        inspection.device_profile, inspection.capabilities = {}, {}
        inspection.pta_status = 'NOT_VERIFIED'
        if db.scalar(select(media.InspectionImage.id).where(media.InspectionImage.inspection_id == inspection.id)):
            db.add(EvidencePurge(inspection_id=inspection.id, bucket=settings.s3_bucket))
            pending = True
        for model in (media.CosmeticReview, media.MLJob, media.InspectionImage):
            db.execute(delete(model).where(model.inspection_id == inspection.id))
    # Keep a random, non-login reference for append-only records and financial foreign keys.
    user.email = secrets.token_hex(24) + '@deleted.invalid'
    user.display_name = user.email_verified_at = user.google_subject = user.organization_id = None
    user.password_hash, user.suspended, user.role = '!', 1, 'buyer'
    user.session_version += 1
    audit(db, user.id, 'ACCOUNT_ERASED')
    response.delete_cookie('pp_web', path='/')
    return {'status': 'account_erased', 'evidence': 'queued' if pending else 'none'}


def remove_prefix(job):
    prefix = str(UUID(job.inspection_id)) + '/'
    if job.bucket:
        if settings.s3_bucket != job.bucket:
            raise RuntimeError('Evidence bucket changed')
        client = media.storage_client()
        # Include replaced captures, old versions and delete markers.
        for page in client.get_paginator('list_object_versions').paginate(Bucket=job.bucket, Prefix=prefix):
            for item in page.get('Versions', []) + page.get('DeleteMarkers', []):
                client.delete_object(Bucket=job.bucket, Key=item['Key'], VersionId=item['VersionId'])
        remaining = client.list_object_versions(Bucket=job.bucket, Prefix=prefix, MaxKeys=1)
        if remaining.get('Versions') or remaining.get('DeleteMarkers'):
            raise RuntimeError('Evidence still present')
    else:
        path = Path(settings.media_dir) / prefix
        if path.exists():
            shutil.rmtree(path)


def cleanup():
    with SessionLocal.begin() as db:
        begin_write(db)
        db.execute(delete(MonthlyClaim).where(MonthlyClaim.expires_at <= utcnow()))
        jobs = db.scalars(select(EvidencePurge).order_by(EvidencePurge.queued_at)
                          .limit(10).with_for_update(skip_locked=True)).all()
        for job in jobs:
            try:
                remove_prefix(job)
            except Exception:
                job.queued_at = utcnow()
                logging.warning('Private evidence cleanup incomplete. Retrying.')
            else:
                db.delete(job)
