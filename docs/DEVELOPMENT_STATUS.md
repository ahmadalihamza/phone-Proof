# Development status

## December 14, 2026 — Hosted release preparation

- The owner confirmed Google sign-in and Creem Test Mode worked on the installed APK. Added production-only Creem Live checkout with a separate offer, credentials, provider and webhook; the Android `direct` variant can use the live offer. The Play variant keeps external checkout controls disabled. The administrator Overview and Payments pages distinguish USD and PKR and separate live from sandbox amounts. Live activation awaits merchant approval, live credentials, durable production hosting, direct APK signing, and a verified refund and dispute process. [Live deployment steps](deployment.md#creem-live-and-the-direct-apk)

- The account dashboard exposes personal activity, reports, credit balances, subscriptions and receipts. The administrator dashboard reads paginated accounts and subscription records from the same database. Filters apply before paging.
- The Render blueprint accepts Google Web client ID, authorized browser origins and SMTP configuration. The public probe returned HTTP 404 for the proposed Render address. The owner confirmed hosting needs provisioning. Once an approved origin exists, run `python tools/check_hosted_backend.py ORIGIN --require-google` and complete browser and Play-signed Android sign-in.
- Production Google activation still requires the registered host origin and the app-signing fingerprint. The APK's previous physical QA sign-in evidence applies to the QA build.
- Safepay checkout is sandbox-only. Independent tracker and order verification still governs fulfillment. Merchant sandbox acceptance requires real sandbox credentials and a reachable HTTPS webhook. Live charges and confirmation of Safepay refunds remain disabled. Sandbox receipts and amounts are excluded from live totals.
- The owner approved a separate USD or EUR offer for Creem. Created **PhoneProof Report Credit (Test)** in the PhoneProof store's Test Mode catalog. It is one USD 1.00 one-time purchase, with inclusive test tax settings and cart recovery off. Product ID `prod_4zKX6ik0QJUz6BkgpO3ArM`. Hosted secret entries, webhook and end-to-end provider acceptance remain open. Pakistan appears on its merchant list with payout restrictions. [Creem product currency](https://docs.creem.io/api-reference/endpoint/create-product) · [Creem payout eligibility](https://docs.creem.io/merchant-of-record/supported-countries)
- The [deployment runbook](deployment.md#first-hosted-release) covers the first hosted release, Google configuration and the first sideloaded sandbox transaction.
- Verification used the Android Platform QA build and JVM tasks, the browser flow across all three dashboard roles, and eight focused API tests. Creem tests simulated the provider transport and checked that a wrong amount granted zero credits and a retried verified order granted one. The PostgreSQL service suite passed all seven cases and the restore drill, then reported a Windows file-lock error during temporary-directory cleanup.
- A follow-up PostgreSQL run passed eight tests. The added test registers through the actual browser-session endpoint, signs back in, reads a saved inspection and sandbox subscription, then confirms the same account and order appear in administrator queries. The backend dependency audit also passed after updating `filelock`. The Render blueprint passed the currently published schema.
- Render now sees the linked GitHub repository. The `phoneproof-production` blueprint draft targets `codex/shop-platform`, and Render estimates $58.50 per month for its API, PostgreSQL and Key Value services. Private S3 storage is provisioned separately. The draft awaits approval of recurring hosting costs and storage configuration. [GitHub Actions](https://github.com/ahmadalihamza/phone-Proof/actions/runs/49223846519) passed for the release branch.
- The owner declined recurring costs. Added `render.sandbox.yaml` for a separate all-Free HTTPS API, PostgreSQL and private Key Value instance. Its startup launcher applies migrations and derives stable test-only signing and auth keys. The sandbox requires hosted security defaults and rejects photo evidence until private storage is configured. The first 10 GB of Backblaze B2 storage is free. [Deployment steps](deployment.md#free-https-sandbox-on-render)
- The [Render Free sandbox](https://phoneproof-sandbox.onrender.com/ready) is live with reachable PostgreSQL, Redis and report signing. Hosted smoke tests verified account registration, password login, user activity, administrator access denial for ordinary users, and refresh-token revocation. Photo storage and email recovery are pending.
- The sandbox HTTPS origin is configured on the Google Web client. Google accepted the Platform QA package and signing fingerprint. The backend advertises Google login, and the Platform QA APK was built and installed over USB with the hosted endpoint. A real Google account selection and session exchange on the phone are pending.
- Registered the `checkout.completed` webhook in Creem Test Mode and installed its signing secret and a restricted product-read and checkout-read/write API key in Render. Hosted testing found that Creem's checkout lookup omitted the URL. Commit `b264639` saved the validated link from creation in the payment attempt and deployed an additive migration. Hosted verification confirmed a real checkout page returned HTTP 200, repeated requests returned the same transaction and link, and the unpaid wallet remained at zero. A paid sandbox checkout, webhook delivery and exactly-one-credit receipt check remain pending.

## November 28, 2026 · shop platform

Working branch `codex/shop-platform` starts at `6242ce0`. The worktree was clean. The full master plan was reviewed. Baseline preservation and inventory checks passed before implementation. The full baseline API suite and Android QA build were started with output under `output/platform/`.

**First workflow** — shop application → admin review → shop issues invitation → Android customer reviews the shop and consents → both portals show actual synchronized inspection results. Second workflow adds paid issuance and a shared signed report.

**Existing evidence** — Google registration on a TECNO CK6n, verified backend identity, and successful cold-start restoration were observed on November 19. That evidence applies to the QA package and USB API. The Play signing identity and hosted production API remain unverified.

See [repository audit](REPOSITORY_AUDIT.md) for the phase-zero inventory and decisions. Keep local configuration, account identifiers, tokens, device output and runtime databases out of source control.

The baseline backend run finished with 175 passed, 8 skipped and two dependency warnings. The Android verification build and JVM tasks succeeded. The first three new integration scenarios passed on SQLite (5.20 s). They cover invitation/refusal/withdrawal, cross-shop restrictions, sandbox settlement, credit contention, refund and repeated issuance. Automated report tests use labeled measurement fixtures. Results are in `output/platform/{baseline,shop}.xml`.

Implementation includes `app/shops.py`, `shop_models.py`, `credits.py`, `operations.py`, `portals.py`, changes to the shared account/payment/report services and two additive November 28 migrations. Android's inspection menu opens `ShopSharing.kt`.

### Integrated workflow verified

- Chrome on a real migrated SQLite backend verified shop signup, pending-role denial, admin sign-in with TOTP, application approval, a 100-credit development order, a QR invitation, a 390 px shop viewport and sign-out. The suite lives in `tools/verify_platform_browser.py`.
- On the TECNO CK6n, Platform QA instrumentation executed the real storage checksum, saved the draft, created a real account, synced the exact result, previewed the browser-generated invite and consented. Both dashboards displayed the recorded result. The app restored its encrypted session after a process restart. `output/platform/device/result.json` contains the evidence summary.
- Backend regression passed 181 tests with 10 opt-in service skips and two dependency warnings. The focused report, credit, scoring and reference regression passed all 25 tests. Separate PostgreSQL and MinIO runs passed the 7 and 3 opt-in tests respectively. PostgreSQL covered concurrent password registration (one success and one conflict), concurrent shop credit issuance, Alembic validation, the immutable ledger and the disposable dump/restore and signing-key recovery rehearsal.
- The report delivery migration adds independently retryable PDF delivery and audited supersession. The private Android report lookup now scopes retrieval by inspection. Finalized inspections disable the invitation action. Public verification omits masked IMEI and image evidence hashes. The report and credit tests inject a render failure and check that retries do not spend credits again.
- Android files added report-credit, notification, profile and support views, Quick and Comprehensive stages, and bounded graphics observations. The original registry and scoring fingerprint check passed. Catalog v1 has one exact manufacturer reference for Pixel 8 `shiba`.
- The final Platform QA APK and instrumentation APK assembled successfully. Android lint and 101 JVM tests passed. The updated TECNO CK6n (Android 14, API 34) run repeated the browser and Android workflow and reported `READBACK_MATCHED` for the offscreen graphics observation, with four timed samples. Final device evidence is under `output/platform/release-device/`. MinIO's first invocation exceeded its version check timeout while the build was running. The retry completed.
- The USB demo launcher started both dashboards against an isolated migrated database and enabled development payment settlement using the explicit sandbox flag. The demo instructions document the optional interactive TOTP provisioning step.
- GitHub Actions passed on the initial integrated commit `f185976`. The next run hit HTTP 429 from Maven Central while retrieving Gradle dependencies. Local Android assembly and lint passed on the updated files.
- A later Linux run failed a report QR test using OpenCV. The follow-up widened the actual PDF QR and its quiet zone and switched the PDF tests to ZXing. ZXing decoded 400 randomly generated verification URLs. The CI Android job now retries once on HTTP 429 and overlapping runs on a branch are cancelled.
- GitHub Actions passed all four jobs on `0e76b93`. The final Android onboarding and privacy increment rebuilt and passed lint, the 101 JVM tests, and all five UI instrumentation tests on the TECNO. This included fullscreen touch/display exit, unconfirmed manual checks, ownership, navigation and offline draft recovery. Evidence is in `output/platform/{guide-build,ux-regression}.log`.

### Remaining release dependencies

- Hosted HTTPS API and trusted proxy configuration. Test secure cookie origin, SMTP delivery, object storage, hosted migrations and backups against that environment.
- Approved Play Console release and app-signing fingerprint, registered production Android client plus a shop browser Authorized JavaScript origin. Repeat genuine Google sign-in, sign-out and return on the final signed package.
- Approved payment provider and commercial terms, production webhook or Play purchase verification, and live settlement acceptance. The current sandbox is strictly local and is disabled in production.
- Wider physical testing across devices, complete two-phone photo and guided customer checks, and a physical PDF-QR scan of a completed report.
- Operator policy for resolving account-removal requests and retention periods. Ads and Play Integrity stay disabled pending configuration. Expand the manufacturer catalog using region-specific, attributable sources.

See [acceptance matrix](TEST_REPORT.md), [demo and physical checklist](DEMO_SCRIPT.md) and [deployment](deployment.md). Use `--browser-only` when ADB is unavailable. The `platformQa` package is separate from the earlier QA and the regular app.

### Source map

| Area | Source |
|---|---|
| Dashboards and browser sessions | `backend/app/web/`, `portals.py`, `admin.py`, `operations.py`, `auth.py`, `main.py` |
| Pairing and credits | `shops.py`, `shop_models.py`, `credits.py`, `billing.py`, `payments.py` |
| Reports and manufacturer reference | `reports.py`, `inspections.py`, `reference_specs.py`, `contracts/reference-specs.json` |
| Schema | `models.py`, `backend/migrations/env.py`, November 28 shop platform and report delivery revisions |
| Android | `MainActivity.kt`, `ShopSharing.kt`, `InspectionStages.kt`, `PlatformAccount.kt`, `AccountReports.kt`, `SyncWorker.kt`, `GraphicsObservation.kt`, `AdvancedObservations.kt`, `DiagnosticsEngine.kt` |
| Verification and CI | `test_shop_platform.py`, `test_reference_specs.py`, `test_postgresql.py`, `AuthBackendAcceptanceTest.kt`, `verify_android_backend.py`, `verify_platform_browser.py`, `.github/workflows/ci.yml` |
