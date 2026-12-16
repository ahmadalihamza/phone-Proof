from datetime import timedelta
from pathlib import Path
import pytest
from fastapi import HTTPException
from sqlalchemy import select
from app import billing, erasure
from app.config import settings
from app.db import SessionLocal, utcnow
from app.models import User, Inspection, RefreshToken
from app.media import InspectionImage
from app.shop_models import Ticket


def test_public_links(client):
    for section in ('privacy','terms','pricing','support','delete-account','download'):
        page = client.get('/'+section)
        assert page.status_code == 200 and page.text.count('<h1>') == 1
        assert 'frame-ancestors' in page.headers['content-security-policy']


def test_account_erasure(client, user, monkeypatch):
    path = '/api/v1/auth/delete-account'
    proof = {'confirm':'DELETE','password':'PhoneProof-test-2026'}
    assert client.post(path, json=proof).status_code == 401
    assert client.post(path, headers=user, json=dict(proof,confirm='NO')).status_code == 422
    assert client.post(path, headers=user, json=dict(proof,password='wrong-password')).status_code == 403
    with SessionLocal.begin() as db:
        owner = db.scalar(select(User))
        item = Inspection(owner_id=owner.id, device_profile={'serial':'private'})
        db.add(item)
        db.flush()
        key = item.id+'/test.jpg'
        db.add(Ticket(user_id=owner.id,kind='help',message='personal'))
        db.add(InspectionImage(inspection_id=item.id, view='back',object_key=key,sha256='abc',
                               phash='def',quality={},captured_at=utcnow()))
    file = Path(settings.media_dir)/key
    file.parent.mkdir(parents=True)
    file.write_bytes(b'evidence')
    result = client.post(path, headers=user, json=proof)
    assert result.json() == {'status':'account_erased','evidence':'queued'}, result.text
    assert client.get('/api/v1/auth/me',headers=user).status_code == 401
    with SessionLocal() as db:
        erased = db.get(User,owner.id)
        assert erased.google_subject is None and erased.email != owner.email
        assert not db.get(Inspection,item.id).device_profile
        for model in (Ticket, InspectionImage, RefreshToken):
            assert db.scalar(select(model)) is None
    with monkeypatch.context() as patch:
        patch.setattr(erasure,'remove_prefix',lambda job: 1/0)
        erasure.cleanup()
        assert file.exists()
    erasure.cleanup()
    assert not file.exists()
    with SessionLocal() as db:
        assert db.scalar(select(erasure.EvidencePurge)) is None


def test_monthly_allowance(client,user,monkeypatch):
    monkeypatch.setattr(settings,'trial_enabled',False)
    monkeypatch.setattr(settings,'monthly_free_reports',1)
    with SessionLocal.begin() as db:
        owner=db.scalar(select(User))
        assert billing.entitlement(db,owner)['verification_required']
        owner.email_verified_at=utcnow()
        owner.email='foo.bar+tag@gmail.com'
        first=Inspection(owner_id=owner.id)
        second=Inspection(owner_id=owner.id)
        db.add_all([first,second])
        db.flush()
        billing.consume_report_entitlement(db,owner,first)
        billing.consume_report_entitlement(db,owner,first)
        assert first.commercial_status=='FREE'
        owner.email='foobar@googlemail.com'
        assert billing.entitlement(db,owner)['remaining']==0
        with pytest.raises(HTTPException) as exc:
            billing.consume_report_entitlement(db,owner,second)
        assert exc.value.status_code==402
        future=utcnow()+timedelta(days=32)
        monkeypatch.setattr(billing,'utcnow',lambda:future)
        assert billing.entitlement(db,owner)['remaining']==1
