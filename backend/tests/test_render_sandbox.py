import pytest

from app.config import Settings, settings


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
