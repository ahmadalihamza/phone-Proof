"""Exchange Google ID tokens for ordinary PhoneProof sessions."""
import secrets
from datetime import timedelta

import jwt
from argon2.exceptions import VerificationError, InvalidHashError
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, EmailStr, Field, SecretStr, TypeAdapter, ValidationError
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError

from .audit import audit
from .auth import digest, hasher, issue
from .config import settings
from .db import get_db, utcnow
from .models import GoogleChallenge, User

router = APIRouter(prefix='/auth/google', tags=['Authentication'])
keys = jwt.PyJWKClient('https://www.googleapis.com/oauth2/v3/certs', timeout=5)
email_address = TypeAdapter(EmailStr)


class GoogleExchange(BaseModel):
    model_config = ConfigDict(extra='forbid')
    id_token: SecretStr = Field(min_length=32, max_length=8192)
    password: SecretStr | None = Field(default=None, min_length=12, max_length=128)


def audience():
    if not settings.google_web_client_id:
        raise HTTPException(503, 'Google sign-in is unavailable on this server')
    return settings.google_web_client_id


@router.post('/challenge')
def challenge(client_id=Depends(audience), db=Depends(get_db, scope='function')):
    now = utcnow()
    db.execute(delete(GoogleChallenge).where(GoogleChallenge.expires_at <= now))
    nonce = secrets.token_urlsafe(32)
    db.add(GoogleChallenge(nonce_hash=digest(nonce), expires_at=now + timedelta(minutes=5)))
    return {'nonce': nonce, 'client_id': client_id}


def verified_claims(data: GoogleExchange, client_id):
    token = data.id_token.get_secret_value()
    try:
        header = jwt.get_unverified_header(token)
        if header.get('alg') != 'RS256' or not isinstance(header.get('kid'), str):
            raise ValueError()
        key = keys.get_signing_key(header['kid'])
        claims = jwt.decode(token, key.key, algorithms=['RS256'], audience=client_id,
                            issuer=['https://accounts.google.com', 'accounts.google.com'],
                            options={'strict_aud': True, 'require': ['iss', 'aud', 'exp', 'iat', 'sub', 'nonce', 'email']})
        if (not isinstance(claims['nonce'], str) or len(claims['nonce']) != 43
                or not 1 <= len(claims['sub']) <= 255 or claims.get('email_verified') is not True):
            raise ValueError()
        claims['email'] = str(email_address.validate_python(claims['email'])).lower()
        return claims
    except jwt.PyJWKClientConnectionError:
        raise HTTPException(503, 'Google verification is temporarily unavailable') from None
    except (jwt.PyJWTError, ValidationError, ValueError, TypeError):
        raise HTTPException(401, 'Google sign-in could not be verified') from None


def verify_request(data: GoogleExchange, client_id=Depends(audience)):
    # Complete network verification before acquiring SQLite's writer lock.
    return verified_claims(data, client_id), data.password


@router.post('')
def exchange(verified=Depends(verify_request), db=Depends(get_db, scope='function')):
    claims, password = verified
    consumed = db.execute(delete(GoogleChallenge).where(
        GoogleChallenge.nonce_hash == digest(claims['nonce']), GoogleChallenge.expires_at > utcnow()))
    if consumed.rowcount != 1:
        raise HTTPException(401, 'Google sign-in expired. Try again.')
    subject, email = claims['sub'], claims['email']
    user = db.scalar(select(User).where(User.google_subject == subject).with_for_update())
    created = False
    if user is None:
        user = db.scalar(select(User).where(User.email == email).with_for_update())
        if user is None:
            try:
                with db.begin_nested():
                    user = User(email=email, google_subject=subject, password_hash='!')
                    if email.endswith('@gmail.com') or claims.get('hd'):
                        user.email_verified_at = utcnow()
                    db.add(user)
                    db.flush()
                created = True
                audit(db, user.id, 'ACCOUNT_CREATED')
            except IntegrityError:
                # A simultaneous first sign-in or password registration won the insert.
                user = db.scalar(select(User).where(User.google_subject == subject).with_for_update())
                if user is None:
                    raise HTTPException(409, 'Account changed. Start Google sign-in again.') from None
        elif user.google_subject != subject:
            if user.role == 'system_admin' or user.google_subject is not None:
                raise HTTPException(403, 'Use your existing sign-in method for this account')
            if password is None:
                raise HTTPException(409, {'reason': 'google_link_password_required'})
            try:
                hasher.verify(user.password_hash, password.get_secret_value())
            except (VerificationError, InvalidHashError):
                raise HTTPException(401, 'Invalid email or password') from None
            user.google_subject = subject
            db.flush()
            audit(db, user.id, 'GOOGLE_ACCOUNT_LINKED')
    if user.role == 'system_admin':
        raise HTTPException(403, 'Use your existing sign-in method for this account')
    audit(db, user.id, 'GOOGLE_LOGIN')
    return issue(db, user) | {'account_created': created}
