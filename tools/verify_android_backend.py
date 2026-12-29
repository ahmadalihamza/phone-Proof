"""Exercise the isolated Android QA package against a migrated live local backend.

Build/install verification and verificationAndroidTest APKs first. This command
never installs, uninstalls, clears, or force-stops the user's regular/test app.
Credentials and signing material are ephemeral and never printed.
"""
import argparse
from contextlib import closing
import json
import os
from pathlib import Path
import re
import secrets
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request

from smoke_backend import temporary_state

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = 'pk.phoneproof.app.verification'
TEST_CLASS = 'pk.phoneproof.app.AuthBackendAcceptanceTest'
HIDDEN = subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--adb', type=Path, default=ROOT / '.tools/platform-tools/adb.exe')
    parser.add_argument('--serial', help='Authorized Android device serial; defaults to the sole connected device')
    parser.add_argument('--output', type=Path, default=ROOT / 'output/audit-20261027/android-backend')
    workflow=parser.add_mutually_exclusive_group()
    workflow.add_argument('--shop-platform', action='store_true', help='Also verify both dashboards with a physical Android result')
    workflow.add_argument('--browser-only', action='store_true', help='Verify dashboard approval, credits and invitations without ADB')
    parser.add_argument('--browser-channel', default='chrome', help='Installed Chromium browser channel for --shop-platform')
    parser.add_argument('--isolated-qa', action='store_true', help='Use the separate -PisolatedQA=true fixture package')
    args = parser.parse_args(argv)
    package='pk.phoneproof.app.platformqa' if args.shop_platform else PACKAGE
    if args.isolated_qa:
        package=package.replace('.app.', '.app.fixture.')
    runner=package+'.test/androidx.test.runner.AndroidJUnitRunner'
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    (output / 'result.json').unlink(missing_ok=True)
    adb = str(args.adb.resolve())
    if not args.browser_only:
        devices = subprocess.check_output([adb, 'devices'], text=True, creationflags=HIDDEN)
        authorized = [line.split()[0] for line in devices.splitlines() if re.fullmatch(r'\S+\s+device', line.strip())]
        serial = args.serial or (authorized[0] if len(authorized) == 1 else None)
        if serial not in authorized:
            raise RuntimeError('Select one connected, authorized Android device with --serial.')
        prefix = [adb, '-s', serial]

    def device(*command, timeout=45):
        return subprocess.run(prefix + list(command), check=True, capture_output=True, text=True,
                              timeout=timeout, creationflags=HIDDEN).stdout

    if not args.browser_only:
        installed = device('shell', 'pm', 'list', 'packages', '--user', '0')
        packages = {line.removeprefix('package:').strip() for line in installed.splitlines()}
        if not {package, package + '.test'} <= packages:
            raise RuntimeError('Install both APKs for the selected QA package first.')
    with temporary_state() as directory:
        temporary = Path(directory)
        with closing(socket.socket()) as available:
            available.bind(('127.0.0.1', 0))
            port = available.getsockname()[1]
        origin = f'http://127.0.0.1:{port}/api/v1/'
        environment = os.environ | {
            'APP_ENV': 'development', 'DATABASE_URL': 'sqlite:///' + (temporary / 'android.db').as_posix(),
            'JWT_SECRET': secrets.token_urlsafe(64), 'SIGNING_KEY_PATH': str(temporary / 'signing.pem'),
            'MEDIA_DIR': str(temporary / 'media'), 'PUBLIC_REPORT_BASE_URL': f'http://127.0.0.1:{port}',
            'DEVELOPMENT_PAYMENTS': 'true' if args.shop_platform or args.browser_only else 'false', 'REDIS_URL': '', 'MODEL_MANIFEST': '',
            'SMTP_HOST': '', 'SMTP_USERNAME': '', 'SMTP_PASSWORD': '', 'SMTP_FROM': '',
            'EASYPAISA_NUMBER': '03000000000' if args.shop_platform or args.browser_only else '',
            'S3_BUCKET': '', 'S3_ACCESS_KEY': '', 'S3_SECRET_KEY': '', 'MFA_ENCRYPTION_KEY': secrets.token_hex(32),
            'ALLOWED_HOSTS': 'localhost,127.0.0.1',
        }
        if args.browser_only:
            environment['REQUIRE_COSMETIC']='false'  # Functional-only guest fixture on loopback.
        with (output / 'migrations.log').open('w', encoding='utf-8') as log:
            subprocess.run([sys.executable, '-m', 'alembic', 'upgrade', 'head'], cwd=ROOT / 'backend',
                           env=environment, check=True, stdout=log, stderr=subprocess.STDOUT, timeout=120, creationflags=HIDDEN)
        with (output / 'server.log').open('w', encoding='utf-8') as log:
            process = subprocess.Popen([sys.executable, '-m', 'uvicorn', 'app.main:app', '--host', '127.0.0.1', '--port', str(port)],
                cwd=ROOT / 'backend', env=environment, stdout=log, stderr=subprocess.STDOUT, creationflags=HIDDEN)
            reversed_port = False
            completed = []
            try:
                for _ in range(100):
                    try:
                        with urllib.request.urlopen(f'http://127.0.0.1:{port}/health', timeout=2) as response:
                            assert json.load(response)['status'] == 'ok'
                        break
                    except (urllib.error.URLError, TimeoutError):
                        if process.poll() is not None:
                            raise RuntimeError('Backend exited before startup; inspect server.log')
                        time.sleep(0.2)
                else:
                    raise TimeoutError('Backend startup exceeded 20 seconds')
                if not args.browser_only:
                    device('reverse', f'tcp:{port}', f'tcp:{port}')
                    reversed_port = True
                def run_device(code=None):
                    for phase in ('journey', 'restore'):
                        if phase == 'restore':
                            device('shell', 'am', 'force-stop', '--user', '0', package)
                        invitation=['-e','shop_code',code] if code and phase=='journey' else []
                        result = device('shell', 'am', 'instrument', '--user', '0', '-w', '-r',
                            '-e', 'class', TEST_CLASS, '-e', 'phoneproof_test_origin', origin,
                            '-e', 'phoneproof_test_phase', phase, *invitation, runner, timeout=240)
                        (output / f'{phase}.log').write_text(result, encoding='utf-8')
                        skipped = re.search(r'INSTRUMENTATION_STATUS_CODE:\s*-[34]\b', result)
                        if not re.search(r'OK\s*\(1 test\)', result) or skipped or 'FAILURES!!!' in result or 'INSTRUMENTATION_FAILED' in result:
                            raise RuntimeError(f'Android {phase} failed; inspect {phase}.log')
                        completed.append(phase)
                        print(f'PASS: Android real-backend {phase}', flush=True)
                if args.shop_platform or args.browser_only:
                    from verify_platform_browser import verify_platform
                    verify_platform(origin.removesuffix('/api/v1/'),environment,output,
                                    None if args.browser_only else run_device,args.browser_channel)
                else:
                    run_device()
                (output / 'result.json').write_text(json.dumps({
                    'backend': 'real migrated SQLite and live Uvicorn', 'package': package,
                    'shop_portals_verified': args.shop_platform or args.browser_only,
                    'physical_shop_sync_verified': args.shop_platform,
                    'phases_passed': completed,
                    'android_authentication': 'real register, duplicate registration, invalid credentials, sign-in, rotating refresh, process restoration' if completed else 'Not run',
                    'sync': 'actual device storage observation, durable guest queue, exact acknowledgements, repeated sync without duplicate server results' if completed else 'Not run',
                    'physical_condition_certification': False,
                }, indent=2), encoding='utf-8')
            finally:
                if reversed_port:
                    try:
                        device('reverse', '--remove', f'tcp:{port}')
                    except (subprocess.SubprocessError, OSError):
                        # A disconnected phone must not leave the owned backend running.
                        print('ADB reverse removal unavailable after device disconnect.', file=sys.stderr)
                if os.name == 'nt':
                    subprocess.run(['taskkill', '/PID', str(process.pid), '/T', '/F'], capture_output=True, check=False, timeout=15, creationflags=HIDDEN)
                else:
                    process.terminate()
                try:
                    process.wait(timeout=15)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=5)
    print('PASS: isolated verification and temporary-state cleanup', flush=True)


if __name__ == '__main__':
    main()
