"""Browser acceptance used by verify_android_backend.py --shop-platform."""
import base64
import io
from pathlib import Path
import re
import secrets
import subprocess
import sys

from playwright.sync_api import expect, sync_playwright
from PIL import Image


def verify_wallet_review(origin, buyer, admin):
    """Use only the local synthetic ledger. Never submit a transfer to a remote service."""
    if not re.fullmatch(r'http://127\.0\.0\.1:\d+', origin):
        raise ValueError('Expected the loopback acceptance server')
    endpoint = origin + '/api/v1/transfers'
    catalog = buyer.get(endpoint).json()
    assert catalog['recipient'] == '03000000000'
    plan = next(p for p in catalog['plans'] if p['id'] == 'ep-pro')
    assert plan['currency'] == 'PKR' and plan['report_limit'] == 100
    proof = io.BytesIO()
    Image.new('RGB', (180, 240), 'gray').save(proof, 'PNG')
    reference = '12345678'
    response = buyer.post(endpoint, headers={'Origin': origin, 'X-PhoneProof-Request': 'dashboard'},
                          multipart={'plan_id': plan['id'], 'terms': plan['terms'], 'reference': reference,
                                     'proof': {'name': 'fixture.png', 'mimeType': 'image/png', 'buffer': proof.getvalue()}})
    assert response.status == 200, response.status
    claim = response.json()
    assert claim['latest']['status'] == 'PENDING' and not claim['active']
    path = origin + '/api/v1/admin/transfers/' + claim['latest']['id'] + '/proof'
    assert buyer.get(path).status == 403
    admin.get_by_role('navigation').get_by_role('link', name='Easypaisa review').click()
    admin.get_by_role('button', name='Review', exact=True).click()
    dialog = admin.get_by_role('dialog')
    expect(dialog.locator('img.proof')).to_have_js_property('naturalWidth', 180)
    dialog.get_by_label('Transaction ID from your wallet').fill(reference)
    dialog.get_by_role('checkbox').check()
    submit = dialog.get_by_role('button', name='Confirm deposit & activate')
    for amount, status in [('1499', 422), ('1500', 200)]:
        dialog.get_by_label('Amount received (PKR)').fill(amount)
        admin.once('dialog', lambda prompt: prompt.accept())
        with admin.expect_response(lambda r: r.url.endswith('/review') and r.request.method == 'POST') as result:
            submit.click()
        assert result.value.status == status
        assert buyer.get(endpoint).json()['active'] == (status == 200)
    expect(dialog).not_to_be_visible()
    assert admin.context.request.get(path).status == 404
    print('PASS: synthetic deposit held for review, mismatch denied, approval activated term and removed proof', flush=True)


def verify_platform(origin, env, output, run_device, browser_channel):
    email = 'platform-admin@example.com'
    password = secrets.token_urlsafe(24)
    secret = base64.b32encode(secrets.token_bytes(20)).decode()
    bootstrap = '''
import os, time
from app.auth import hasher
from app.db import SessionLocal
from app.mfa import code_at, encrypt_secret
from app.models import User
from app.audit import audit
secret=os.environ['QA_ADMIN_TOTP']
with SessionLocal.begin() as db:
    user=User(email=os.environ['QA_ADMIN_EMAIL'],password_hash=hasher.hash(os.environ['QA_ADMIN_PASSWORD']),
              role='system_admin',mfa_secret=encrypt_secret(secret))
    db.add(user)
    db.flush()
    audit(db,user.id,'ADMIN_PROVISIONED')
print(code_at(secret,int(time.time()//30)))
'''
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel=browser_channel)
        admin_context = browser.new_context(viewport={'width': 1360, 'height': 900})
        shop_context = browser.new_context(viewport={'width': 1280, 'height': 900})
        admin, shop = admin_context.new_page(), shop_context.new_page()
        page_errors = []
        for page in (admin,shop):
            page.set_default_timeout(10_000)
            page.on('pageerror',lambda error: page_errors.append(str(error)))

        shop.goto(origin + '/shop')
        shop.get_by_role('button',name='Create shop account').click()
        shop.get_by_label('Email').fill('platform-shop@example.com')
        shop.get_by_label('Password',exact=True).fill(secrets.token_urlsafe(24))
        shop.get_by_role('button',name='Create account').click()
        shop.get_by_label('Shop name').fill('Platform acceptance shop')
        shop.get_by_label('City').fill('Lahore')
        shop.get_by_role('button',name='Send application').click()
        expect(shop.get_by_text('Pending',exact=True)).to_be_visible()
        blocked = shop_context.request.post(origin + '/api/v1/shop/sessions', data={},
            headers={'Origin':origin,'X-PhoneProof-Request':'dashboard'})
        assert blocked.status == 403
        assert shop_context.request.get(origin + '/api/v1/admin/shops').status == 403

        admin.goto(origin + '/admin')
        admin.get_by_label('Email').fill(email)
        admin.get_by_label('Password',exact=True).fill(password)
        # Generate the fixture code at sign-in. Browser startup and shop
        # registration can outlast a TOTP window on busy build machines.
        otp = subprocess.check_output(
            [sys.executable, '-c', bootstrap], text=True, timeout=120,
            cwd=Path(__file__).resolve().parents[1] / 'backend',
            env=env | {'QA_ADMIN_EMAIL':email,'QA_ADMIN_PASSWORD':password,'QA_ADMIN_TOTP':secret},
        ).strip()
        admin.get_by_label('Authenticator code').fill(otp)
        admin.get_by_role('button',name='Sign in').click()
        admin.get_by_role('navigation').get_by_role('link',name='Shop applications').click()
        admin.get_by_role('button',name='Approve',exact=True).click()
        admin.get_by_role('dialog').get_by_role('button',name='Approve',exact=True).click()
        expect(admin.get_by_role('cell',name='Approved',exact=True)).to_be_visible()
        admin.screenshot(path=output / 'admin-shops.png')

        personal_context = browser.new_context()
        personal = personal_context.new_page()
        personal.on('pageerror',lambda error: page_errors.append(str(error)))
        personal.goto(origin+'/user')
        personal.get_by_role('button',name='Create user account').click()
        personal.get_by_label('Email').fill('platform-personal@example.com')
        personal.get_by_label('Password',exact=True).fill(secrets.token_urlsafe(24))
        personal.get_by_role('button',name='Create account').click()
        expect(personal.get_by_role('heading',name='Activity overview')).to_be_visible()
        expect(personal.get_by_text('No inspections synced from your phone yet.')).to_be_visible()
        for width in (1360,390):
            personal.set_viewport_size({'width':width,'height':820})
            nav=personal.get_by_role('navigation',name='My account')
            assert nav.evaluate("node => getComputedStyle(node).display")=='flex'
            assert personal.locator('.account-bar').bounding_box()['height']<160
            assert personal.evaluate('document.documentElement.scrollWidth === window.innerWidth')
        personal.get_by_role('link',name='Payments & receipts').click()
        expect(personal.get_by_role('heading',name='Payments & receipts',exact=True)).to_be_visible()
        assert personal_context.request.get(origin+'/api/v1/admin/subscriptions').status == 403
        admin.get_by_role('navigation').get_by_role('link',name='Accounts').click()
        expect(admin.get_by_role('cell',name='platform-personal@example.com')).to_be_visible()
        admin.get_by_role('navigation').get_by_role('link',name='Subscriptions').click()
        expect(admin.get_by_role('heading',name='Subscriptions',exact=True)).to_be_visible()
        verify_wallet_review(origin, personal_context.request, admin)
        personal_context.close()

        shop.get_by_role('button',name='Check status').click()
        shop.get_by_role('navigation').get_by_role('link',name='Credits & packages').click()
        shop.get_by_role('button',name='Order in sandbox').first.click()
        shop.get_by_role('button',name='Place sandbox order').click()
        expect(shop.get_by_text('100',exact=True).first).to_be_visible()
        assert shop_context.request.get(origin+'/api/v1/credits/wallet?audience=SHOP').json()['balance'] == 100

        shop.get_by_role('navigation').get_by_role('link',name='New inspection').click()
        shop.get_by_role('button',name='Create invitation').click()
        expect(shop.get_by_role('img',name='Shop pairing QR code')).to_be_visible()
        code = shop.locator('.code').inner_text()
        assert re.fullmatch(r'[A-Z2-7]{20}',code)
        if run_device:
            run_device(code)
            shop.get_by_role('button',name='Check connection').click()
            expect(shop.get_by_role('dialog').get_by_text('storage.checksum',exact=True)).to_be_visible()
            expect(shop.get_by_role('dialog').get_by_text('Pass',exact=True)).to_be_visible()
            shop.get_by_role('button',name='Close',exact=True).click()

            admin.get_by_role('navigation').get_by_role('link',name='Inspections',exact=True).click()
            admin.get_by_role('button',name='View evidence').click()
            expect(admin.get_by_role('dialog').get_by_text('storage.checksum',exact=True)).to_be_visible()
            admin.get_by_role('button',name='Close',exact=True).click()
        shop.set_viewport_size({'width':390,'height':844})
        shop.get_by_role('navigation').get_by_role('link',name='Inspection sessions').click()
        expect(shop.get_by_role('button',name='Open',exact=True)).to_be_visible()
        assert shop.evaluate('document.documentElement.scrollWidth === window.innerWidth')
        shop.screenshot(path=output / 'shop-mobile.png')
        shop.get_by_role('button',name='Sign out').click()
        expect(shop.get_by_role('button',name='Sign in',exact=True)).to_be_visible()
        assert shop_context.request.get(origin+'/api/v1/shop/overview').status == 401
        assert not page_errors, page_errors
        browser.close()
    print('PASS: separate dashboards, administrator MFA, approval, sandbox credits, mobile layout and logout',flush=True)
