"""Start the disposable Render sandbox with reproducible, isolated keys."""
import base64
import hmac
import os
from pathlib import Path
import re
import subprocess
import sys

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey


def launch():
    hostname = os.environ['RENDER_EXTERNAL_HOSTNAME']
    if not re.fullmatch(r'[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.onrender\.com', hostname):
        raise ValueError('Expected a specific Render HTTPS hostname')
    seed = base64.b64decode(os.environ['PHONEPROOF_SANDBOX_SEED'], validate=True)
    if len(seed) != 32:
        raise ValueError('Expected a Render-generated 256-bit sandbox seed')
    origin = f'https://{hostname}'
    signing_path = Path('runtime/render-sandbox-signing.pem').resolve()
    signing_path.parent.mkdir(exist_ok=True)
    signing_key = Ed25519PrivateKey.from_private_bytes(hmac.digest(seed, b'phoneproof/render/report/v1', 'sha256'))
    signing_data = signing_key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption(),
    )
    with os.fdopen(os.open(signing_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), 'wb') as key_file:
        key_file.write(signing_data)

    os.environ.update(
        APP_ENV='render-sandbox', ALLOWED_HOSTS=hostname, PUBLIC_REPORT_BASE_URL=origin,
        GOOGLE_BROWSER_ORIGINS=origin, SIGNING_KEY_PATH=str(signing_path),
        JWT_SECRET=hmac.digest(seed, b'phoneproof/render/jwt/v1', 'sha256').hex(),
        MFA_ENCRYPTION_KEY=hmac.digest(seed, b'phoneproof/render/mfa/v1', 'sha256').hex(),
    )
    del os.environ['PHONEPROOF_SANDBOX_SEED']
    subprocess.run([sys.executable, '-m', 'alembic', 'upgrade', 'head'], check=True)
    os.execv(sys.executable, [
        sys.executable, '-m', 'uvicorn', 'app.main:app', '--host', '0.0.0.0',
        '--port', os.environ.get('PORT', '10000'), '--workers', '1',
        '--limit-concurrency', '12', '--no-proxy-headers', '--no-access-log',
    ])


if __name__ == '__main__':
    launch()
