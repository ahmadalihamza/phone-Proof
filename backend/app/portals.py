"""Same-origin browser sessions using the existing PhoneProof authentication authority."""
from datetime import timedelta
from hashlib import sha256
import html
import secrets
from pathlib import Path
from typing import Literal, get_args
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import FileResponse, HTMLResponse
from sqlalchemy import select, update
from . import auth, google_auth
from .config import settings
from .db import get_db, utcnow
from .models import RefreshToken, User
from .audit import audit

router=APIRouter(tags=['Web dashboards'])
ASSETS=Path(__file__).with_name('web')
PortalAsset = Literal['portal.css','portal.js','portal-ui.js','portal-shop.js','portal-admin.js','portal-user.js']
PORTAL_ASSET_VERSION = sha256(b''.join(
    (ASSETS/name).read_bytes() for name in get_args(PortalAsset)
)).hexdigest()[:16]
DB=Depends(get_db,scope='function')
CSP=("default-src 'self'; script-src 'self' https://accounts.google.com/gsi/client; "
     "style-src 'self' https://accounts.google.com/gsi/style; img-src 'self' data:; "
     "connect-src 'self' https://accounts.google.com; frame-src https://accounts.google.com; "
     "frame-ancestors 'none'; base-uri 'none'; form-action 'self'; object-src 'none'")

@router.get('/',include_in_schema=False)
def product_website():
    return dashboard_page('product.html')


def product_section(name):
    def render():
        return dashboard_page('product.html', name)
    router.add_api_route('/' + name, render, methods=['GET'], include_in_schema=False, name=name)


for section in ('support', 'pricing', 'privacy', 'terms', 'download', 'delete-account'):
    product_section(section)


@router.get('/shop',include_in_schema=False)
def dashboard():
    return dashboard_page('dashboard.html')


@router.get('/admin',include_in_schema=False)
def administrator_dashboard():
    return dashboard_page('admin-dashboard.html')


@router.get('/user',include_in_schema=False)
@router.get('/account',include_in_schema=False)
def user_dashboard():
    return dashboard_page('user-dashboard.html')


def dashboard_page(template:str, section:str | None = None):
    page=(ASSETS/template).read_text(encoding='utf-8').replace(
        '"/portal-assets/',f'"/portal-assets/{PORTAL_ASSET_VERSION}/')
    if template=='product.html' and section in (None,'pricing'):
        from .creem import LIVE_SUBSCRIPTIONS, subscription_configured
        from .billing import Plan
        from .db import SessionLocal
        with SessionLocal() as db:
            if all(subscription_configured(key) and (item:=db.get(Plan,key)) and item.active
                   and (item.currency,item.price,item.report_limit,item.period_days)==('USD',price,limit,30)
                   for key,(_,price,limit,_) in LIVE_SUBSCRIPTIONS.items()):
                page=page.replace('Card payments are unavailable.', 'Pay by card through Creem in your account.')
    if section:
        start = page.index(f'<section id="{section}">')
        body = page[start:page.index('</section>', start)+10]
        title = body.split('<h2>')[1].split('</h2>')[0]
        page = page[:page.index('<section')] + body.replace('h2>', 'h1>') + page[page.index('<footer'):]
        page = page.replace('Android phone inspections</title>', title + '</title>')
    # Google checks the embedding origin. Keep unrelated pages private.
    google_page = template in ('user-dashboard.html', 'dashboard.html')
    return HTMLResponse(page,headers={
        'Cache-Control':'no-store','Content-Security-Policy':CSP,
        'Referrer-Policy':'strict-origin-when-cross-origin' if google_page else 'no-referrer',
        'X-Content-Type-Options':'nosniff','Cross-Origin-Opener-Policy':'same-origin-allow-popups'})


@router.get('/portal-assets/{asset}',include_in_schema=False)
def assets(asset:PortalAsset):
    return asset_response(asset,'no-cache')


@router.get('/portal-assets/{version}/{asset}',include_in_schema=False)
def versioned_assets(version:str,asset:PortalAsset):
    if version != PORTAL_ASSET_VERSION:
        raise HTTPException(404,'Dashboard asset version not found')
    return asset_response(asset,'public, max-age=31536000, immutable')


def asset_response(asset:PortalAsset,cache_control:str):
    media_type='text/css' if asset.endswith('.css') else 'text/javascript'
    return FileResponse(ASSETS/asset,media_type=media_type,headers={
        'Cache-Control':cache_control,'X-Content-Type-Options':'nosniff'})


@router.get('/payments/return',include_in_schema=False)
def payment_return(provider:str='safepay',transaction_id:str='',tracker:str='',cancelled:str=''):
    # Redirect parameters are informational only; fulfillment always happens via webhook/API verification.
    heading='Payment cancelled' if cancelled=='1' else 'Payment checkout finished'
    detail=('You cancelled the checkout session. Return to PhoneProof to retry or pick another package.'
            if cancelled=='1' else
            'Your checkout session returned from '+html.escape(provider.title())+'. Verification happens on the server via webhook or when you tap Check payment inside PhoneProof.')
    tx_line=f'<p class="mono">Transaction: {html.escape(transaction_id)}</p>' if transaction_id else ''
    tracker_line=f'<p class="mono">Reference: {html.escape(tracker)}</p>' if tracker else ''
    page=f'''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>PhoneProof payment return</title>
<style>body{{font:16px system-ui;margin:0;background:#f5f6f2;color:#1a211c}}main{{max-width:560px;margin:40px auto;padding:28px;background:#fff;border:1px solid #dce3db;border-radius:12px}}h1{{margin:0 0 12px;font-size:26px;color:#133f34}}.mono{{font:12px monospace;overflow-wrap:anywhere;color:#526157}}.actions{{display:flex;gap:10px;flex-wrap:wrap;margin-top:20px}}a{{background:#176b54;color:#fff;text-decoration:none;padding:10px 14px;border-radius:7px;font-weight:600;font-size:14px}}a.quiet{{background:#fff;color:#1f4d3c;border:1px solid #b1c3b7}}</style>
<main><p>PHONEPROOF PK</p><h1>{heading}</h1><p>{detail}</p>{tx_line}{tracker_line}
<p>If you started this payment from the Android app, switch back to the app and tap <strong>Check payment</strong>.</p>
<div class="actions"><a href="/user#payments">Open User dashboard</a><a class="quiet" href="/shop#transactions">Open Shop dashboard</a></div></main></html>'''
    return HTMLResponse(page,headers={
        'Cache-Control':'no-store','Content-Security-Policy':"default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'",
        'X-Content-Type-Options':'nosniff','Referrer-Policy':'no-referrer'})


@router.get('/web/auth/options')
def options(request:Request):
    origins={origin.strip().rstrip('/') for origin in settings.google_browser_origins.split(',') if origin.strip()}
    return {'google_enabled':bool(settings.google_web_client_id and dashboard_origin(request) in origins)}


def dashboard_origin(request: Request) -> str:
    # Hosted ingress terminates HTTPS. The sandbox pins its public origin and never
    # derives its browser security origin from a forwarded header.
    if settings.app_env=='production' and request.url.hostname=='http--phoneproof-api--2lsx9bz6l89b.code.run':
        return 'https://http--phoneproof-api--2lsx9bz6l89b.code.run'
    if settings.hosted_sandbox:
        return settings.public_report_base_url.rstrip('/')
    return str(request.base_url).rstrip('/')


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
    response.set_cookie('pp_web',browser_token,max_age=lifetime,httponly=True,secure=settings.hosted or request.url.scheme=='https',samesite='strict',path='/')
    response.headers['Cache-Control']='no-store'
    return {'role':user.role,'email':user.email}


@router.post('/web/auth/{portal}/password')
def password(portal:Literal['admin','shop','user'],data:auth.Credentials,request:Request,response:Response,db=DB):
    return web_session(request,response,db,auth.login(data,db),portal)


@router.post('/web/auth/{portal}/register',status_code=201)
def register(portal:Literal['shop','user'],data:auth.Credentials,request:Request,response:Response,db=DB):
    return web_session(request,response,db,auth.register(data,db),portal)


@router.post('/web/auth/{portal}/google')
def google(portal:Literal['shop','user'],request:Request,response:Response,verified=Depends(google_auth.verify_request),db=DB):
    return web_session(request,response,db,google_auth.exchange(verified,db),portal)


@router.post('/web/auth/logout')
def logout(request:Request,response:Response,db=DB):
    revoke_cookie(request,db)
    response.delete_cookie('pp_web',path='/',httponly=True,samesite='strict',
                           secure=settings.hosted or request.url.scheme=='https')
    return {'signed_out':True}
