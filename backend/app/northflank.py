"""Explicit production entry point for the existing Northflank service only."""
import os
import sys

API_HOST = 'http--phoneproof-api--2lsx9bz6l89b.code.run'
PUBLIC = 'https://phoneoof.site'


def configure():
    from .render_sandbox import configure as derive_existing_identity
    if (os.getenv('APP_ENV') != 'production' or os.getenv('PUBLIC_REPORT_BASE_URL') != PUBLIC
            or os.getenv('RENDER_EXTERNAL_HOSTNAME') or API_HOST not in os.getenv('NF_HOSTS','').split(',')
            or any(os.getenv(k) for k in ('JWT_SECRET','SIGNING_KEY_PATH','MFA_ENCRYPTION_KEY'))):
        raise ValueError('Expected the PhoneProof production origin and existing Northflank identity only')
    # Bootstrap with exactly the original identity. Never run sandbox migrations
    # or import settings until the final production environment is in place.
    os.environ['PUBLIC_REPORT_BASE_URL'] = 'https://' + API_HOST
    derive_existing_identity()
    os.environ.update(APP_ENV='production', PUBLIC_REPORT_BASE_URL=PUBLIC,
                      ALLOWED_HOSTS=API_HOST+',phoneoof.site,www.phoneoof.site',
                      GOOGLE_BROWSER_ORIGINS='https://'+API_HOST+','+PUBLIC+',https://www.phoneoof.site')


def main():
    try:
        configure()
        from .config import settings
        if settings.app_env != 'production':
            raise ValueError()
    except Exception:
        raise SystemExit('Production configuration rejected. Check runtime secrets and origin.') from None
    commands = {
        'preflight': ['app.creem_preflight'],
        'migrate': ['alembic','upgrade','head'],
        'worker': ['app.reconcile_payments','--watch','--interval','60'],
        'api': ['uvicorn','app.main:app','--host','0.0.0.0','--port',os.getenv('PORT','8000'),
                '--workers','1','--no-proxy-headers','--no-access-log'],
    }
    if len(sys.argv)!=2 or sys.argv[1] not in commands:
        raise SystemExit('Select preflight, migrate, worker or api')
    os.execv(sys.executable,[sys.executable,'-m',*commands[sys.argv[1]]])


if __name__=='__main__':
    main()
