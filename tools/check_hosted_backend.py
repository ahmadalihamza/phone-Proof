"""Check public readiness and dashboard wiring on an approved HTTPS origin."""
import argparse
import sys
from urllib.parse import urlsplit

import httpx


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('origin')
    parser.add_argument('--require-google', action='store_true')
    args = parser.parse_args()
    origin = args.origin.rstrip('/')
    url = urlsplit(origin)
    if url.scheme != 'https' or not url.hostname or url.username or url.password or url.path or url.query or url.fragment:
        parser.error('Provide an HTTPS origin without a path, credentials or query')
    try:
        with httpx.Client(base_url=origin, timeout=15, follow_redirects=False) as client:
            ready = client.get('/ready')
            if ready.status_code != 200 or ready.json().get('status') != 'ready':
                raise ValueError(f'/ready did not report readiness (HTTP {ready.status_code})')
            for page in ('/admin', '/user', '/shop'):
                response = client.get(page)
                if response.status_code != 200 or 'Content-Security-Policy' not in response.headers:
                    raise ValueError(f'Dashboard unavailable or missing CSP at {page}')
            if client.get('/api/v1/admin/users').status_code != 401:
                raise ValueError('Anonymous administrator access gate did not return 401')
            catalog = client.get('/api/v1/plans').raise_for_status().json()
            if 'development' in catalog['providers']:
                raise ValueError('Local payment simulator is enabled')
            if args.require_google:
                options = client.get('/web/auth/options').raise_for_status().json()
                auth = client.get('/api/v1/auth/capabilities').raise_for_status().json()
                if not options.get('google_enabled') or not auth.get('google_sign_in_available'):
                    raise ValueError('Google sign-in is not enabled for this HTTPS origin')
    except (httpx.HTTPError, ValueError, AttributeError, KeyError) as error:
        print(f'FAIL: {error}', file=sys.stderr)
        return 1
    print('PASS: HTTPS readiness, dashboards, anonymous access gate and catalog configuration')
    if args.require_google:
        print('PASS: Google settings advertised. Complete sign-in on the browser and signed APK separately.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
