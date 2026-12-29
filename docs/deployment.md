# Local and hosted deployment

For the 29 December 2026 Northflank release, follow the [paused Creem rollout](upgrade/CREEM_LIVE.md) before using any older payment instructions.

## First hosted release

1. In your Render workspace, create a Blueprint from the GitHub branch `codex/shop-platform` and review the service plans. The Blueprint provisions the API, PostgreSQL and private Key Value service. Keep a separate staging database and keys. [Render Blueprint reference](https://render.com/docs/blueprint-spec)
2. Set `PUBLIC_REPORT_BASE_URL` to the actual HTTPS origin and `ALLOWED_HOSTS` to the corresponding hostnames without scheme or path. Configure `TRUSTED_PROXY_IPS` for the hosting proxy. Set stable `JWT_SECRET` and `MFA_ENCRYPTION_KEY`, configure a private S3-compatible bucket with scoped credentials, and mount `report-signing.pem`. Render injects the database and cache connection strings. Start with payment credentials unset. [Render environment variables and secret files](https://render.com/docs/configure-environment-variables)
3. Deploy the branch and run `python tools/check_hosted_backend.py https://YOUR_HOST` from the project root. Open the API service shell and run `python -m app.provision_admin admin@YOUR_DOMAIN`. Enrol TOTP privately. Open `/admin` and review Accounts and Subscriptions. Use another browser profile to register at `/user` and check that activity belongs to that account. Deploy the mail worker and confirm actual verification and reset messages with a staging inbox before offering password recovery.
4. In Google Auth Platform, configure branding and consent, register the exact HTTPS origin under the Web client's Authorized JavaScript origins and set `GOOGLE_WEB_CLIENT_ID` and `GOOGLE_BROWSER_ORIGINS` on the backend. Use a separate test client and origin for staging. Register a separate Android OAuth client with package `pk.phoneproof.app` and the certificate SHA-1 for the APK being installed. For a Play-signed installation use the Play **app-signing** certificate SHA-1. Run the HTTPS checker with `--require-google`, then complete a real sign-in, logout and retry on both browser and actual signed build. [Web sign-in setup](https://developers.google.com/identity/gsi/web/guides/get-google-api-clientid) · [Android sign-in setup](https://codelabs.developers.google.com/sign-in-with-google-android)
5. Build the release bundle with `gradlew.bat :app:bundleRelease -PapiBaseUrl=https://YOUR_HOST/api/v1/` from `android/` using the authorized release signing environment. Use Play Internal Testing before public distribution. The app uses the configured hosted service for registration and uploads.

## First payment test from an APK

### Free HTTPS sandbox on Render

1. Create a Blueprint from `codex/shop-platform`. Set the Blueprint Path to `render.sandbox.yaml` and verify each of the three services is Free before submitting. The Free database expires after 30 days, the web service sleeps after 15 minutes of inactivity and the cache is volatile. Use test accounts and test data. Keep the workspace within its free usage allowance. [Render Free limits](https://render.com/docs/free)
2. The sandbox starts with the assigned Render HTTPS hostname and private PostgreSQL and Redis connections. It derives stable, sandbox-only keys from a Render-generated secret and applies migrations before opening the HTTP port. Add `GOOGLE_WEB_CLIENT_ID` in Render after registering the exact HTTPS origin in Google, then register the QA package and signing SHA-1. Add the Creem test credentials after creating the webhook below.
3. Checkout and Google sign-in work independently of photo storage. Without a bucket, the service refuses photo evidence uploads. For a private evidence test, Backblaze B2 includes the first 10 GB of storage. Configure the S3-compatible endpoint, region, private bucket and bucket-scoped key in Render, then verify `/ready` and an upload and readback. Keep production data in a separately provisioned service. [Backblaze B2 pricing](https://www.backblaze.com/cloud-storage/pricing)

### Always-on HTTPS sandbox on Northflank

1. Use the Developer Sandbox plan on Northflank Cloud. The plan includes two services and one database add-on. Owner card verification is required to create resources even on the Free plan. Keep test data in this project and leave Render running until the new endpoint passes acceptance. [Sandbox limits and verification](https://northflank.com/docs/v1/application/billing/pricing-on-northflank)
2. Create a private PostgreSQL 16 add-on. Link its internal `POSTGRES_URI` as `DATABASE_URL` only to the API via a runtime secret group. For Redis use the second service with the official `redis:7-alpine` image and private TCP port 6379. Set a random `PHONEPROOF_REDIS_PASSWORD` runtime secret. Override the entrypoint with `sh -c` and the command with `'exec redis-server --requirepass "${PHONEPROOF_REDIS_PASSWORD:?missing Redis password}" --maxmemory 24mb --maxmemory-policy noeviction'`. Save the authenticated URI using the service's assigned internal hostname as `REDIS_URL` for the API. Keep the database and cache ports off public ingress. [Private networking](https://northflank.com/docs/v1/application/network/networking-on-northflank) · [Database secret injection](https://northflank.com/docs/v1/application/databases-and-persistence/connect-database-secrets-to-workloads)
3. Create a combined Docker service from `codex/shop-platform` with build context `.` and Dockerfile `backend/Dockerfile`. Expose only HTTP port 8000 via Northflank's public HTTPS address. Supply `APP_ENV=hosted-sandbox`, `DEVELOPMENT_PAYMENTS=false`, `SAFEPAY_ENVIRONMENT=sandbox`, `CREEM_LIVE_ENABLED=false`, `REDIS_MAX_CONNECTIONS=12`, and a stable test-only `JWT_SECRET` and `MFA_ENCRYPTION_KEY`. Generate a separate signing key, mount it as a runtime secret file, and set `SIGNING_KEY_PATH` to its mount path. Set `PUBLIC_REPORT_BASE_URL` to the assigned HTTPS origin and `ALLOWED_HOSTS` to its exact hostname. [Docker deployment](https://northflank.com/docs/v1/application/getting-started/build-and-deploy-your-code) · [Secret files](https://northflank.com/docs/v1/application/run/inject-runtime-variables)
4. The Docker startup command applies migrations before serving. Verify `python tools/check_hosted_backend.py https://YOUR_HOST`, then add the sandbox Web OAuth origin and Creem Test Mode webhook for the new hostname. Build a separate QA APK for that URL and verify sign-in, one test credit, one receipt, and unchanged order and credit counts after a restart. Keep the rendering and payment integrations for the existing Render sandbox enabled until the new APK and webhook have been accepted.

For the assigned `code.run` hostname, the service can instead use the custom command `python -m app.render_sandbox`. Supply the exact HTTPS origin as `PUBLIC_REPORT_BASE_URL` and a dedicated, persistent `PHONEPROOF_SANDBOX_SEED` containing 32 random bytes encoded in standard Base64. The launcher derives the sandbox signing and session keys from that secret and validates the origin against `NF_HOSTS`. Keep the seed in Northflank's runtime secrets and retain it on redeploys. `DATABASE_URL` and `REDIS_URL` are still required. Keep `CREEM_LIVE_ENABLED=false`.

### Creem Test Mode

1. In the [Creem dashboard](https://www.creem.io/dashboard/home), use the existing Test Mode product **PhoneProof Report Credit (Test)**, `prod_4zKX6ik0QJUz6BkgpO3ArM`, for one report credit at USD 1.00. For another store use the same one-time package with tax included in the price. Keep discounts and recurring payments off. The existing PKR catalog remains available.
2. Configure `CREEM_TEST_PRODUCT_ID`, `CREEM_TEST_API_KEY` and `CREEM_TEST_WEBHOOK_SECRET` on the HTTPS staging API. In Creem Test Mode register `https://YOUR_STAGING_HOST/api/v1/payments/webhooks/creem` for `checkout.completed`. Store keys directly in the host's secret manager.
3. Sideload the `platformQa` build pointed at staging as shown below. Under **Account → Report credits**, choose **Pay with Creem in test mode**. Alternatively use **User → Plans & credits** on the web. Complete checkout with a test instrument. Verify the order in Creem and check the app's order status. One credit and a test receipt should appear after the backend verifies the checkout ID, product, amount and currency. [Creem API](https://docs.creem.io/skills/creem-api/REFERENCE) · [Creem webhooks](https://docs.creem.io/skills/creem-api/WEBHOOKS)
4. On a hosted sandbox, **Pro** provides 100 signed inspection reports for USD 5.42 and **Pro Plus** provides 150 for USD 7.23. Each successful checkout buys one prepaid 30-day term. Set `CREEM_TEST_PRO_PRODUCT_ID` and `CREEM_TEST_PRO_PLUS_PRODUCT_ID` to distinct one-time Test Mode products using the exact USD prices. Purchases are under **Account → Billing & plans → Plans**. The earlier report credit remains under **Report credits**. The PKR references are 1,500 and 2,000, converted using the National Bank of Pakistan's December 14 transfer selling rate of PKR 276.65 per USD. [Exchange-rate sheet](https://www.nbp.com.pk/RateSheetFiles/NBP-RateSheet-14-12-2026.pdf#page=1)

### Creem Live and the direct APK

1. The store owner completes the Creem live account review and confirms payouts. Before activation, verify the refund and dispute process with the merchant account. PhoneProof does not initiate or automatically import Creem refunds yet. Create a separate live product for one PhoneProof report credit. This offer expects USD 1.00, one-time billing, tax included, and no discounts or variable pricing. Confirm those terms before enabling sales. [Creem merchant documentation](https://docs.creem.io/)
2. On the durable production HTTPS deployment, register `/api/v1/payments/webhooks/creem_live` in Creem Live for `checkout.completed`. Store `CREEM_LIVE_API_KEY` and `CREEM_LIVE_WEBHOOK_SECRET` in the hosting secret manager. A scoped key needs product read and checkout read/write. The standalone report credit uses `CREEM_LIVE_PRODUCT_ID`, which can be left empty for a plans-only release. Configure the two fixed-price, tax-inclusive prepaid offers below. Keep `CREEM_LIVE_ENABLED=false` until the product, HTTPS endpoints, merchant status and operator access have been reviewed. Use distinct live and test products and credentials.
3. To build the directly distributed APK, run `gradlew.bat :app:assembleDirect -PapiBaseUrl=https://YOUR_PRODUCTION_HOST/api/v1/` from `android/` with the approved signing environment. Register `pk.phoneproof.app.direct` and that APK certificate's SHA-1 in Google Cloud. The Play `release` variant keeps the external checkout controls disabled. Digital report sales in the Play-distributed app require an eligible Play billing path. [Google Play payments policy](https://support.google.com/googleplay/android-developer/answer/9858738)
4. Provision a separate administrator account with `python -m app.provision_admin ADMIN_EMAIL` from a trusted host shell and enroll its TOTP. Use `/admin` → **Accounts**, **Subscriptions** and **Payments**. Overview totals separate sandbox and live receipts by currency. When the owner performs an approved live purchase, verify the provider payment, signed webhook, one wallet credit and one live receipt. Refresh twice and verify the credit is recorded only once.

| Hosting setting | Live product | Term |
|---|---|---|
| `CREEM_LIVE_PRO_PRODUCT_ID` | `prod_VkIzFMgVcin4JqA1gkjHI` | USD 5.42 · 100 reports · 30 days |
| `CREEM_LIVE_PRO_PLUS_PRODUCT_ID` | `prod_2nCs0g5ixsKsVmM6ryGPYB` | USD 7.23 · 150 reports · 30 days |

These are one-time Creem checkouts for prepaid terms. For a plan purchase, verify that the signed webhook produces exactly one active subscription with the appropriate report allowance and one receipt. The Northflank dashboard deployment can remain on the Sandbox tier. Live checkout requires the production backend configuration and approved credentials. The purchase entry is **Account → Billing → Plans** in PhoneProof Direct.

For merchant review, use the Creem Live dashboard and choose **Get verified**, or open **Balance → Payout Account → Set up Payout Account**. The owner chooses their actual entity type and enters the requested tax, business and identity details directly in Creem. The public website must use a domain the owner controls and show the working product, pricing, privacy policy, terms of service and matching support email. A free platform's default subdomain is suitable for testing only. Eligible students can check GitHub Education for first-year domain offers and review renewal prices before claiming one. [Creem account review](https://docs.creem.io/merchant-of-record/account-reviews/account-reviews) · [GitHub Education domain offers](https://education.github.com/pack?sort=az&tag=Domains)

### Safepay sandbox

1. Create a Safepay **sandbox** merchant account under the account owner's access. In the staging API secret manager configure `SAFEPAY_ENVIRONMENT=sandbox`, `SAFEPAY_API_KEY`, `SAFEPAY_SECRET_KEY` and `SAFEPAY_WEBHOOK_SECRET`. Register `https://YOUR_STAGING_HOST/api/v1/payments/webhooks/safepay` in its sandbox. [Safepay onboarding](https://safepay.helpscoutdocs.com/article/50-starting-with-safepay-step-by-step-guide) · [Safepay integration guide](https://safepay.helpscoutdocs.com/article/173-asp-net-integration-guide)
2. Build and sideload `gradlew.bat :app:assemblePlatformQa -PapiBaseUrl=https://YOUR_STAGING_HOST/api/v1/`. Sign in, open **Account → Report credits**, select the PKR 50 package, and choose **Buy with Safepay (Sandbox)**. Use only the gateway's test payment instrument. After returning to the app use **Check payment**.
3. Verify the provider tracker, amount, currency and order in Safepay Sandbox and in **Administrator → Payments**. Confirm the user gets one credit and a test receipt. Reopen or reconcile the same order and check that no second credit was created. Repeat with a declined payment. Safepay sandbox traffic uses the provider's actual test service and transfers no money. PhoneProof's local simulator tests a different path.
4. A first money-moving private APK test requires a merchant-approved live account and explicit approval for the channel and test charge. This branch keeps Safepay test-only pending confirmation of settlement, tracker creation retries and refund semantics. For digital reports in the Play build, implement and verify Google Play Billing with license testers before switching to live transactions. [Play payments policy](https://support.google.com/googleplay/android-developer/answer/9858738) · [Play Billing test guide](https://developer.android.com/google/play/billing/test)

## Local Python

From repository root (PowerShell):

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -c backend\requirements-tested.txt -r backend\requirements-dev.txt
Copy-Item backend\.env.example backend\.env
Set-Location backend
..\.venv\Scripts\python.exe -m alembic upgrade head
..\.venv\Scripts\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8000
```

For two phones on the same LAN, set PUBLIC_REPORT_BASE_URL=http://COMPUTER_LAN_IP:8000 before startup, and set that host plus `/api/v1/` in each debug app's Account connection screen. Allow the selected private-network port in the host firewall. Never use local HTTP for production or real customer data.

## Docker with PostgreSQL and Redis

```powershell
Copy-Item infra\.env.example infra\.env
# Replace the example passwords/secrets and set the public report origin.
docker compose --env-file infra/.env -f infra/docker-compose.yml up --build -d
docker compose --env-file infra/.env -f infra/docker-compose.yml logs api
```

The API performs migrations before serving; PostgreSQL and Redis health checks gate startup. The API container probes `/ready` using an allowed Host header; `/health` remains a DB smoke check. Images persist in a named volume in local development. The optional `ml` profile starts a worker only after its dependencies and actual validated model image/weights are configured; the base worker image deliberately does not include generic YOLO weights.

## Selected hosting path: Render

The repository already included Render; it remains the proposed host. `render.yaml` now describes an API, PostgreSQL 16 and a persistent Redis-compatible Key Value service in Singapore. Database and cache public access are blocked. Plans in the template are paid starting configurations, subject to load testing and account review. Automatic deployment is off. No account, paid resource or public deployment was created. The file passes the [published Render schema](https://render.com/schema/render.yaml.json); account-side validation and deployment remain separate. See [Blueprints](https://render.com/docs/blueprint-spec), [Postgres](https://render.com/docs/postgresql-creating-connecting) and [Key Value](https://render.com/docs/key-value).

1. Connect the reviewed Git repository to an authorized Render workspace. Review the proposed resources and charges before creating the Blueprint. Use separate staging and production resources.
2. Supply a stable random `JWT_SECRET` of at least 48 characters and a separate 64-hex-character `MFA_ENCRYPTION_KEY` through secret management. Do not use Blueprint `generateValue` for the hex key. Both must be backed up.
3. Generate an Ed25519 key with `python tools/create_signing_key.py PRIVATE_PATH`. Add it as a Render secret file named `report-signing.pem`; the configured path is `/etc/secrets/report-signing.pem`. Preserve this key across deployments. The private file is intentionally absent from YAML/Git. See [Render secrets](https://render.com/docs/configure-environment-variables).
4. Use a private AWS S3 bucket, initially in the same region as the API. Set `S3_BUCKET`, `S3_REGION` and protected access credentials; leave `S3_ENDPOINT` empty for AWS. Enable [Block Public Access](https://docs.aws.amazon.com/AmazonS3/latest/userguide/access-control-block-public-access.html). The application requests [AES256 server-side encryption](https://docs.aws.amazon.com/AmazonS3/latest/userguide/serv-side-encryption.html). Grant only the required object read/write/delete permissions, including `healthcheck/*`. Other S3-compatible providers require their own acceptance with these exact operations; local MinIO success does not certify an untested provider.
5. Set `PUBLIC_REPORT_BASE_URL` to the owned HTTPS origin and `ALLOWED_HOSTS` to its exact hostname plus the Render hostname needed for platform probes. Set `TRUSTED_PROXY_IPS` to verified ingress proxy addresses/networks. Confirm two separate clients retain distinct rate-limit identities. Do not guess a proxy allowlist or turn on blanket trust.
6. Deploy staging, confirm `/live` and `/ready`, then register/login, sync real observations and finish the two-phone report/revocation journey. The managed PostgreSQL URL is normalized to the installed psycopg driver automatically. The Render pre-deploy command performs migrations before API startup. See [Docker deployment](https://render.com/docs/docker).
7. Add supervised workers using the same image, database, stable JWT/MFA keys, public origin and signing-key secret file. Mail command: `python -m app.mail_delivery --watch --interval 60`. Payment reconciliation command: `python -m app.reconcile_payments --watch --interval 60`. Enable mail only after SMTP acceptance, and payment reconciliation only after a real provider adapter passes its sandbox contract. Compose contains equivalent opt-in profiles.

`/live` checks the process. `/ready` checks database, Redis, storage write/read/delete and signing, with bounded probe timeouts. Legacy `/health` remains a database smoke endpoint. Configure load-balancer health against `/ready`; monitor worker exits and dependency failures separately. `HEALTHCHECK_HOST` can override the internal Host header when needed.

Enable encrypted DB backups/PITR, object versioning/lifecycle, and independent signing-key backups. Restore all three into an isolated hosted environment and verify historical report signatures before releasing. A local synthetic PostgreSQL dump/restore drill is available through `tools/verify_services.py --postgres-bin PATH --backup-restore`; it does not establish hosted RPO/RTO. Target RPO 24 hours/RTO 4 hours remains an operational target.

No production deployment occurred in this workspace: host credentials, domain configuration, storage and release signing were not supplied. Do not promote the development runtime or test fixtures into customer reports.

## Email recovery and verification

Set `SMTP_HOST`, `SMTP_FROM`, `SMTP_PORT` and, when required, `SMTP_USERNAME`/`SMTP_PASSWORD` through the secret manager. SMTP always verifies TLS certificates: port 587 uses STARTTLS by default; use `SMTP_IMPLICIT_TLS=true` for an implicit TLS endpoint such as port 465. The API queues an encrypted message in the account transaction and never sends email during that transaction. Both API and mail worker must share the same stable `MFA_ENCRYPTION_KEY`; protect it with backups and do not replace it while encrypted messages or administrator seeds still depend on it.

From the backend directory, deliver one bounded batch with `python -m app.mail_delivery`, or run `python -m app.mail_delivery --watch --interval 60` as a separate supervised process. Compose enables the optional worker with `docker compose --env-file infra/.env -f infra/docker-compose.yml --profile mail up --build -d`. Hosted containers need the same command, database, secrets and signing-key mount as the API. Do not start the worker until SMTP is configured. Monitor pending/retry/failed queue counts and worker exits; SMTP acceptance does not guarantee arrival in an inbox. Rehearse delivery, expiry and resend with a controlled staging inbox before enabling customer recovery.

## Payment reconciliation

The opt-in `payments` Compose profile runs `python -m app.reconcile_payments --watch --interval 60`. Run a bounded local batch from backend with `python -m app.reconcile_payments --limit 100`. It uses a separate database transaction per candidate and reuses the immutable transaction ID for uncertain provider initiation. Monitor pending age, attempt errors, fulfillment review and worker failures. Starting the worker does not enable merchant payments. See payment-readiness.md for sandbox acceptance and historical-record handling. The Compose profile has not been started against production services here.
# Connected dashboard configuration

Serve `/shop`, `/admin`, `/portal-assets/` and `/api/v1/` on one HTTPS origin. Preserve the public Host and configure trusted proxy handling so the app observes the HTTPS scheme. Dashboard writes check the exact request Origin. Use a dedicated administrator account with TOTP. Confirm the HTTPS `pp_web` cookie has Secure, HttpOnly and SameSite=Strict attributes in staging.

To activate shop Google sign-in, set `GOOGLE_WEB_CLIENT_ID` and configure the same browser origin in Google's **Authorized JavaScript origins** and in `GOOGLE_BROWSER_ORIGINS`. The latter takes a comma-separated list of origins without paths. Android keeps its existing Google account exchange and requires its own package and certificate registration. The production Android artifact requires the approved API origin and release signing configuration.

The November 28 migrations add scope, credit history, PDF delivery and report supersession tables. Rehearse migration and restore using a disposable copy. Issued reports and private PDF cache rows live in PostgreSQL and must be covered by the database backup. Cosmetic evidence and signing keys have separate backup procedures. Download retries refresh a failed render record independently of the report and credits transaction.

Set `DEVELOPMENT_PAYMENTS=true` only for local demos. The application rejects that setting in production. Enable customer purchases only after the approved merchant or store integration is configured, tested and supported. There is no approved expiry, tax treatment or live refund policy in the current configuration.
