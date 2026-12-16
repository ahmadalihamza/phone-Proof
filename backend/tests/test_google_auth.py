import time
from types import SimpleNamespace

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from sqlalchemy import select

from app import google_auth
from app.config import settings
from app.db import SessionLocal
from app.models import User

AUTH = '/api/v1/auth'
AUDIENCE = '12345-test.apps.googleusercontent.com'
PASSWORD = 'original-account-password'


@pytest.fixture
def identity_provider(monkeypatch):
    # Only key discovery is replaced. The real endpoint verifies every signed test token.
    private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    monkeypatch.setattr(settings, 'google_web_client_id', AUDIENCE)
    monkeypatch.setattr(google_auth.keys, 'get_signing_key',
                        lambda kid: SimpleNamespace(key=private.public_key()))

    def sign(nonce, **overrides):
        now = int(time.time())
        claims = {'iss': 'https://accounts.google.com', 'aud': AUDIENCE, 'iat': now, 'exp': now + 300,
                  'nonce': nonce, 'sub': 'stable-google-subject', 'email': 'buyer@gmail.com', 'email_verified': True}
        return jwt.encode(claims | overrides, private, algorithm='RS256', headers={'kid': 'test'})
    return sign


def challenge(client):
    response = client.post(AUTH + '/google/challenge')
    assert response.status_code == 200
    assert response.json()['client_id'] == AUDIENCE
    return response.json()['nonce']


def exchange(client, token, **fields):
    return client.post(AUTH + '/google', json={'id_token': token, **fields})


def account(client, tokens):
    return client.get(AUTH + '/me', headers={'Authorization': 'Bearer ' + tokens['access_token']}).json()


def test_signup_repeat_login_and_session_rotation(client, identity_provider):
    token = identity_provider(challenge(client))
    first = exchange(client, token)
    assert first.status_code == 200 and first.json()['account_created'] is True
    owner = account(client, first.json())
    assert owner['email_verified'] and owner['role'] == 'buyer'
    assert exchange(client, token).status_code == 401
    again = exchange(client, identity_provider(challenge(client), email='changed@gmail.com'))
    assert again.status_code == 200 and again.json()['account_created'] is False
    assert account(client, again.json())['id'] == owner['id']
    rotated = client.post(AUTH + '/refresh', json={'refresh_token': again.json()['refresh_token']})
    assert rotated.status_code == 200 and account(client, rotated.json())['id'] == owner['id']


def test_existing_account_requires_its_password_before_link(client, identity_provider):
    original = client.post(AUTH + '/register', json={'email': 'buyer@gmail.com', 'password': PASSWORD})
    token = identity_provider(challenge(client))
    assert exchange(client, token).json()['detail']['reason'] == 'google_link_password_required'
    assert exchange(client, token, password='incorrect-password').status_code == 401
    linked = exchange(client, token, password=PASSWORD)
    assert linked.status_code == 200
    assert account(client, linked.json()) == account(client, original.json())
    assert exchange(client, identity_provider(challenge(client))).status_code == 200
    assert client.post(AUTH + '/login', json={'email': 'buyer@gmail.com', 'password': PASSWORD}).status_code == 200
    assert exchange(client, identity_provider(challenge(client), sub='another-subject'), password=PASSWORD).status_code == 403


def test_admin_accounts_require_the_existing_mfa_flow(client, identity_provider):
    client.post(AUTH + '/register', json={'email': 'buyer@gmail.com', 'password': PASSWORD})
    with SessionLocal.begin() as db:
        db.scalar(select(User)).role = 'system_admin'
    assert exchange(client, identity_provider(challenge(client)), password=PASSWORD).status_code == 403
    with SessionLocal.begin() as db:
        db.scalar(select(User)).google_subject = 'stable-google-subject'
    assert exchange(client, identity_provider(challenge(client))).status_code == 403


@pytest.mark.parametrize('changes', [
    {'aud': 'unrelated-client'}, {'iss': 'another-issuer'}, {'exp': 1},
    {'nonce': 'unissued'.ljust(43, '_')}, {'email_verified': False}, {'sub': ''},
])
def test_rejected_identity_has_no_account(client, identity_provider, changes):
    nonce = challenge(client)
    token = identity_provider(changes.get('nonce', nonce), **{k: v for k, v in changes.items() if k != 'nonce'})
    assert exchange(client, token).status_code == 401
    with SessionLocal() as db:
        assert db.scalar(select(User)) is None


def test_google_only_account_has_no_password_recovery_path(client, identity_provider, monkeypatch):
    tokens = exchange(client, identity_provider(challenge(client), email='buyer@example.com')).json()
    assert account(client, tokens)['email_verified'] is False
    monkeypatch.setattr(settings, 'smtp_host', 'smtp.example.invalid')
    monkeypatch.setattr(settings, 'smtp_from', 'support@example.invalid')
    assert client.post(AUTH + '/recovery/request', json={'email': 'buyer@example.com'}).status_code == 202
    from app.models import AccountAction
    with SessionLocal() as db:
        assert db.scalar(select(AccountAction)) is None


def test_google_disabled_and_verifier_unavailable(client, identity_provider, monkeypatch):
    def offline(kid):
        raise jwt.PyJWKClientConnectionError('offline')
    monkeypatch.setattr(google_auth.keys, 'get_signing_key', offline)
    assert exchange(client, identity_provider(challenge(client))).status_code == 503
    monkeypatch.setattr(settings, 'google_web_client_id', '')
    assert client.get(AUTH + '/capabilities').json()['google_sign_in_available'] is False
    assert client.post(AUTH + '/google/challenge').status_code == 503


def test_invalid_signature_and_validation_errors(client, identity_provider, monkeypatch):
    another_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    monkeypatch.setattr(google_auth.keys, 'get_signing_key', lambda kid: SimpleNamespace(key=another_key.public_key()))
    assert exchange(client, identity_provider(challenge(client))).status_code == 401
    invalid = exchange(client, 'short-private-value')
    assert invalid.status_code == 422 and 'short-private-value' not in invalid.text


def test_google_deletion_needs_fresh_matching_subject(client, identity_provider):
    token = identity_provider(challenge(client))
    headers = {'Authorization':'Bearer '+exchange(client, token).json()['access_token']}
    def erase(proof):
        return client.post(AUTH+'/delete-account', headers=headers, json={'confirm':'DELETE','id_token':proof})
    assert erase(token).status_code == 403
    assert erase(identity_provider(challenge(client), sub='someone-else')).status_code == 403
    assert erase(identity_provider(challenge(client))).status_code == 200
    assert client.get(AUTH+'/me',headers=headers).status_code == 401
    with SessionLocal() as db:
        assert db.scalar(select(User).where(User.google_subject=='stable-google-subject')) is None
