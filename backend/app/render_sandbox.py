"""Start a hosted sandbox with stable, isolated keys."""
import base64
import hmac
import os
from pathlib import Path
import re
import subprocess
import sys
from urllib.parse import urlsplit

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey


def configure(*, write_signing_key=True):
    render_hostname = os.environ.get('RENDER_EXTERNAL_HOSTNAME')
    if render_hostname:
        hostname = render_hostname
        suffix, app_env, namespace, port = 'onrender.com', 'render-sandbox', 'render', '10000'
    else:
        url = urlsplit(os.environ['PUBLIC_REPORT_BASE_URL'])
        hostname = url.hostname or ''
        if url.scheme != 'https' or url.netloc != hostname or url.path not in ('', '/') or url.query or url.fragment:
            raise ValueError('Expected the assigned Northflank HTTPS origin')
        suffix, app_env, namespace, port = 'code.run', 'hosted-sandbox', 'northflank', '8000'
        if hostname not in os.environ['NF_HOSTS'].split(','):
            raise ValueError('The sandbox origin must match a Northflank public port')
    if not re.fullmatch(r'[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.' + re.escape(suffix), hostname):
        raise ValueError('Expected a specific hosted sandbox hostname')
    seed = base64.b64decode(os.environ['PHONEPROOF_SANDBOX_SEED'], validate=True)
    if len(seed) != 32:
        raise ValueError('Expected a 256-bit sandbox seed')
    origin = f'https://{hostname}'
    signing_path = Path('runtime/render-sandbox-signing.pem').resolve()
    signing_path.parent.mkdir(exist_ok=True)
    def derive(purpose):
        return hmac.digest(seed, f'phoneproof/{namespace}/{purpose}/v1'.encode(), 'sha256')

    signing_key = Ed25519PrivateKey.from_private_bytes(derive('report'))
    signing_data = signing_key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption(),
    )
    if write_signing_key:
        with os.fdopen(os.open(signing_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), 'wb') as key_file:
            key_file.write(signing_data)

    os.environ.update(
        APP_ENV=app_env, ALLOWED_HOSTS=hostname, PUBLIC_REPORT_BASE_URL=origin,
        GOOGLE_BROWSER_ORIGINS=origin, SIGNING_KEY_PATH=str(signing_path),
        JWT_SECRET=derive('jwt').hex(), MFA_ENCRYPTION_KEY=derive('mfa').hex(),
    )
    del os.environ['PHONEPROOF_SANDBOX_SEED']
    return port


def launch():
    port = configure()
    subprocess.run([sys.executable, '-m', 'alembic', 'upgrade', 'head'], check=True)
    os.execv(sys.executable, [
        sys.executable, '-m', 'uvicorn', 'app.main:app', '--host', '0.0.0.0',
        '--port', os.environ.get('PORT', port), '--workers', '1',
        '--limit-concurrency', '12', '--no-proxy-headers', '--no-access-log',
    ])


if __name__ == '__main__':
    launch()
