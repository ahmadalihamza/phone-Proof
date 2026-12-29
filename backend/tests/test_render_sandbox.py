import base64
import os

import pytest

from app.config import Settings, settings
from app import render_sandbox


@pytest.mark.parametrize('app_env', ['render-sandbox', 'hosted-sandbox'])
def test_sandbox_requires_hosted_security_and_test_payments(tmp_path,app_env):
    signing_key = tmp_path / 'report-signing.pem'
    signing_key.touch()
    secure = dict(
        _env_file=None, database_url='postgresql://localhost/phoneproof_sandbox',
        redis_url='redis://localhost', jwt_secret='a' * 64, mfa_encryption_key='ab' * 32,
        public_report_base_url='https://phoneproof.onrender.com', development_payments=False,
        allowed_hosts='phoneproof.onrender.com', signing_key_path=str(signing_key),
        safepay_environment='sandbox', s3_bucket='',
    )
    sandbox = Settings(app_env=app_env, **secure)
    assert sandbox.hosted
    assert not sandbox.evidence_storage_enabled
    for overrides in ({'allowed_hosts': '*'}, {'development_payments': True}, {'safepay_environment': 'production'}):
        with pytest.raises(ValueError):
            Settings(app_env=app_env, **(secure | overrides))
    with pytest.raises(ValueError, match='Live Creem requires production'):
        Settings(app_env=app_env, **secure, creem_live_enabled=True,
                 creem_live_api_key='creem_fixture', creem_live_product_id='prod_fixture',
                 creem_live_webhook_secret='fixture-only')
    with pytest.raises(ValueError, match='private S3'):
        Settings(app_env='production', **secure)


def test_sandbox_uses_configured_https_dashboard_origin(client, monkeypatch):
    origin = 'https://phoneproof.onrender.com'
    monkeypatch.setattr(settings, 'app_env', 'render-sandbox')
    monkeypatch.setattr(settings, 'public_report_base_url', origin)
    monkeypatch.setattr(settings, 'google_browser_origins', origin)
    monkeypatch.setattr(settings, 'google_web_client_id', '123-example.apps.googleusercontent.com')
    assert client.get('/web/auth/options').json() == {'google_enabled': True}
    headers = {'X-PhoneProof-Request': 'dashboard', 'Origin': 'http://testserver'}
    assert client.post('/web/auth/user/password', headers=headers, json={}).status_code == 403
    assert client.post('/web/auth/user/password', headers=headers | {'Origin': origin}, json={}).status_code == 422


@pytest.mark.parametrize('render', [True, False])
def test_hosted_launcher_pins_origin_and_stable_keys(tmp_path, monkeypatch, render):
    host = 'phoneproof.onrender.com' if render else 'http--phoneproof.code.run'
    monkeypatch.chdir(tmp_path)
    for name in ('RENDER_EXTERNAL_HOSTNAME', 'PORT', 'APP_ENV', 'ALLOWED_HOSTS', 'PUBLIC_REPORT_BASE_URL',
                 'GOOGLE_BROWSER_ORIGINS', 'SIGNING_KEY_PATH', 'JWT_SECRET', 'MFA_ENCRYPTION_KEY'):
        monkeypatch.delenv(name, raising=False)
    if render:
        monkeypatch.setenv('RENDER_EXTERNAL_HOSTNAME', host)
    else:
        monkeypatch.setenv('NF_HOSTS', host)
        monkeypatch.setenv('PUBLIC_REPORT_BASE_URL', f'https://{host}')
    monkeypatch.setattr(render_sandbox.subprocess, 'run', lambda *args, **kwargs: None)
    monkeypatch.setattr(render_sandbox.os, 'execv', lambda *args: None)
    for _ in range(2):
        monkeypatch.setenv('PHONEPROOF_SANDBOX_SEED', base64.b64encode(bytes(32)).decode())
        render_sandbox.launch()
        assert os.environ['GOOGLE_BROWSER_ORIGINS'] == f'https://{host}'
        assert os.environ['ALLOWED_HOSTS'] == host
        assert 'PHONEPROOF_SANDBOX_SEED' not in os.environ
        assert os.environ['JWT_SECRET'] != os.environ['MFA_ENCRYPTION_KEY']
        key = (tmp_path / 'runtime' / 'render-sandbox-signing.pem').read_bytes()
        if _ == 0:
            first_key = key
    assert key == first_key


def test_northflank_continuity(tmp_path,monkeypatch):
    from app import northflank
    monkeypatch.chdir(tmp_path)
    for key in ('RENDER_EXTERNAL_HOSTNAME','JWT_SECRET','MFA_ENCRYPTION_KEY','SIGNING_KEY_PATH',
                'ALLOWED_HOSTS','GOOGLE_BROWSER_ORIGINS','APP_ENV'):
        monkeypatch.delenv(key,raising=False)
    monkeypatch.setenv('NF_HOSTS',northflank.API_HOST)
    monkeypatch.setenv('PUBLIC_REPORT_BASE_URL','https://'+northflank.API_HOST)
    seed=base64.b64encode(os.urandom(32)).decode()
    monkeypatch.setenv('PHONEPROOF_SANDBOX_SEED',seed)
    render_sandbox.configure()
    keys=('JWT_SECRET','MFA_ENCRYPTION_KEY','SIGNING_KEY_PATH')
    identity=[os.environ.pop(key) for key in keys]
    pem=(tmp_path/'runtime/render-sandbox-signing.pem').read_bytes()
    with pytest.raises(ValueError):
        northflank.configure()
    monkeypatch.setenv('PHONEPROOF_SANDBOX_SEED',seed)
    monkeypatch.setenv('APP_ENV','production')
    monkeypatch.setenv('PUBLIC_REPORT_BASE_URL',northflank.PUBLIC)
    northflank.configure()
    assert all(os.environ[key]==old for key,old in zip(keys,identity))
    assert (tmp_path/'runtime/render-sandbox-signing.pem').read_bytes()==pem
    assert os.environ['APP_ENV']=='production'
    assert os.environ['PUBLIC_REPORT_BASE_URL']==northflank.PUBLIC
