# Development status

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
