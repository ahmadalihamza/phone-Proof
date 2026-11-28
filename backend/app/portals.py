"""Same-origin browser sessions using the existing PhoneProof authentication authority."""
from datetime import timedelta
import secrets
from pathlib import Path
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import FileResponse
from sqlalchemy import select, update
from . import auth, google_auth
from .config import settings
from .db import get_db, utcnow
from .models import RefreshToken, User
from .audit import audit

router=APIRouter(tags=['Web dashboards'])
ASSETS=Path(__file__).with_name('web')
DB=Depends(get_db,scope='function')
CSP=("default-src 'self'; script-src 'self' https://accounts.google.com/gsi/client; "
     "style-src 'self' https://accounts.google.com/gsi/style; img-src 'self' data:; "
     "connect-src 'self' https://accounts.google.com; frame-src https://accounts.google.com; "
     "frame-ancestors 'none'; base-uri 'none'; form-action 'self'; object-src 'none'")


@router.get('/shop',include_in_schema=False)
@router.get('/admin',include_in_schema=False)
def dashboard():
    return FileResponse(ASSETS/'dashboard.html',media_type='text/html',headers={
        'Cache-Control':'no-store','Content-Security-Policy':CSP,'Referrer-Policy':'no-referrer',
        'X-Content-Type-Options':'nosniff','Cross-Origin-Opener-Policy':'same-origin-allow-popups'})


@router.get('/portal-assets/{asset}',include_in_schema=False)
def assets(asset:Literal['portal.css','portal.js','portal-ui.js','portal-shop.js','portal-admin.js']):
    return FileResponse(ASSETS/asset,headers={'X-Content-Type-Options':'nosniff'})


@router.get('/web/auth/options')
def options(request:Request):
    origins={origin.strip().rstrip('/') for origin in settings.google_browser_origins.split(',') if origin.strip()}
    return {'google_enabled':bool(settings.google_web_client_id and str(request.base_url).rstrip('/') in origins)}


def revoke_cookie(request,db):
    old=request.cookies.get('pp_web')
    if old:
        db.execute(update(RefreshToken).where(RefreshToken.token_hash==auth.digest(old)).values(revoked=1))


def web_session(request,response,db,tokens,portal):
    record=db.get(RefreshToken,auth.digest(tokens['refresh_token']))
    user=db.get(User,record.user_id)
    if portal=='admin' and user.role!='system_admin': raise HTTPException(403,'Administrator account required')
    revoke_cookie(request,db)
    lifetime=1800 if user.role=='system_admin' else 28800
    record.expires_at=utcnow()+timedelta(seconds=lifetime)
    browser_token='web.'+secrets.token_urlsafe(48)
    record.token_hash=auth.digest(browser_token)
    response.set_cookie('pp_web',browser_token,max_age=lifetime,httponly=True,secure=settings.app_env=='production' or request.url.scheme=='https',samesite='strict',path='/')
    response.headers['Cache-Control']='no-store'
    return {'role':user.role,'email':user.email}


@router.post('/web/auth/{portal}/password')
def password(portal:Literal['admin','shop'],data:auth.Credentials,request:Request,response:Response,db=DB):
    return web_session(request,response,db,auth.login(data,db),portal)


@router.post('/web/auth/shop/register',status_code=201)
def register(data:auth.Credentials,request:Request,response:Response,db=DB):
    return web_session(request,response,db,auth.register(data,db),'shop')


@router.post('/web/auth/shop/google')
def google(request:Request,response:Response,verified=Depends(google_auth.verify_request),db=DB):
    return web_session(request,response,db,google_auth.exchange(verified,db),'shop')


@router.post('/web/auth/logout')
def logout(request:Request,response:Response,db=DB):
    revoke_cookie(request,db)
    response.delete_cookie('pp_web',path='/',httponly=True,samesite='strict',
                           secure=settings.app_env=='production' or request.url.scheme=='https')
    return {'signed_out':True}
