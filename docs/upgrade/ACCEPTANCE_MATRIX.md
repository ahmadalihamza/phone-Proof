# PhoneProof acceptance record

## 30 December 2026 | Current status supersedes earlier checkpoints

| Check | Result |
|---|---|
| PR 2 and PR 3 independent review, strict dependency audit, merge CI | Passed |
| Private B2 and encrypted production restore before and after deployment | Passed with isolated restore limitations in PROGRESS.md |
| Direct 1.0.4 signature, download integrity, clean install and draft upgrade | Passed on Android 14 emulators. Main phone untouched |
| Guest report, retry and one quota deduction | Passed on disposable data. Live opt-in confirmed, authenticated production journey outstanding |
| Creem product preflight, webhook registration, invalid signature rejection and worker heartbeats | Passed |
| External checkout to verified entitlement | Passed on isolated Creem Test Mode with signed callbacks and replay. Live catalog enabled, genuine settlement untested |

## 22 Dec 2026 • verified downloads and dashboards

- Chrome, read only, with the computer-use skill. Both in-progress inspections matched across user and admin by model, time and status. Neither was finalized. No individual measurement audit. Applied Mobbin redesign and plain-writing guidance without sharing private screens with external design services.
- The original failed download had the right size but failed signature verification. The cause of the byte changes is unknown. Two independent release downloads matched the signed APK. `python tools/test_direct_site.py output/astra/verified-site.zip output/astra/remote-direct101.apk` exited 0. Chrome blocked same-length corruption, recovered on retry and saved an identical file. Public HTTPS checks on both hostnames and reassembly from all 17 apex parts exited 0. 70,522,137 bytes, SHA-256 `2cce26aaa128d88d444166c097d7e25475b176d14121404e422225bcfddbabe3`. Android browser save and installation from the new page remain untested.
- `python tools/verify_web_upgrade.py --apk output/astra/remote-direct101.apk --output output/astra/webnew` and `python tools/verify_android_backend.py --browser-only --output output/astra/browsernew` exited 0 on isolated fixtures. Mobile and keyboard navigation, role denial, MFA and synthetic transfer review passed. After rollout, GET /ready, /admin and /user returned 200. Both portal scripts, shared script and CSS matched source after line-ending normalization.
- Diagnostic preservation and workflow inventory checks exited 0 (376/326/61). Backend Ruff exited 0.
- Backend `python -m pytest -q` exited 0 on temporary SQLite with 205 passed, 11 skipped and 3 warnings including an unwritable pytest cache. PostgreSQL passed separately in CI. Strict pip-audit remains red, see PROGRESS.md.
- Android 1.0.2 `gradle --max-workers=2 --offline -PcomposePreview=false :app:assembleDebug :app:testDebugUnitTest :diagnostics:testDebugUnitTest :app:lintDebug --continue` exited 0. XML shows 59 app and 48 diagnostics tests passing, zero skips, lint 18 warnings and no errors. No device tests on this build.

## Previous acceptance runs

21 Dec 2026 PKT, Windows, branch codex/astra-readiness. Baseline de9d919. Worktree tested during implementation, code captured in 4ea0d14, 29d0d94, c9d7ffb and 53687dd. These are local results. No remote CI on this branch. Paths below are relative to the repository, short log names to output/astra. Keep local logs private. Use the repository .venv Python and bundled JDK 17 and Gradle 8.11.1. Each passing command returned 0 unless a separate runner criterion is given. Do not sum overlapping suites.

|Criterion|Status|How verified and limits|
|---|---|---|
|P0 scope and definitions|Implemented and verified|`python tools/check_diagnostic_preservation.py` and `python tools/generate_workflow_inventory.py --check` before and after. No lost, reweighted or newly enabled IDs.|
|P0 backend|Implemented and verified|From backend, `python -m pytest -q --junitxml=../output/astra/base.xml` baseline 201 passed, 11 opt-in service skips. Repeat with final.xml at 10:37 PKT, 205 passed, 11 skipped, zero failures or errors, 434 s. Two FastAPI/Starlette test-client deprecation warnings. Separate real service suites cover skips.|
|P0 auth and access|Implemented and verified locally|test_account_portal, test_account_recovery, test_google_auth, test_security_edges and test_platform cover authentication, validation, private responses and role rejection. Provider responses in unit tests cannot establish live OAuth or email delivery.|
|P0 sync efficiency and integrity|Implemented and verified|test_sync_batch_cost, test_sync_recovery, test_transaction_ack and test_platform. New performance assertion failed before, passed after. See before.log, after.log and PROGRESS.md. Rerun `python -m pytest -qs tests/test_sync_batch_cost.py` in backend.|
|P0 payments|Implemented and verified locally|Initial red cases in transfer-red.log. 49 targeted passes in commerce.xml and 3 transfer passes in transfer-final.xml. See test_transfers, test_billing, test_checkout_recovery, test_shop_platform, test_operations. Wrong ledger fields, owner denial, edited terms, competing purchase and duplicate approval. Default verified free quota 3 per month is configurable. Direct defaults Pro PKR 1,500 for 100 and Pro Plus PKR 2,000 for 150 reports over 30 days each. These are prepaid terms. Confirm current hosted catalog separately.|
|P0 HTTP and transactions|Implemented and verified|`python tools/smoke_backend.py` and again with `--development-payments` passed. Migrated local HTTP, auth, ownership, scoring, provider exclusion, synthetic purchase, repeated settlement, PDF receipt and refund request. See smoke.log. No external refund or charge.|
|P0 database, object access and restore|Implemented and verified in baseline drill|`python tools/verify_services.py --postgres-bin .tools/postgresql-16.15/pgsql/bin --backup-restore --object-store .tools/minio/minio.exe` ran 8 PostgreSQL and 3 MinIO tests, synthetic dump, key copy and restore. See services.log. Repeats under load exposed 90 s initdb timeouts, then services4.log showed 8 passes and successful restore followed by a cleanup failure on Windows. Increased initdb budget and made shutdown wait for the checkpoint before allowing directory removal. No durability options disabled.|
|P0 dependency checks|Implemented and verified for local Python environment|`python -m ruff check app tests` in backend, `python -m pip check`, `python -m pip_audit --strict --timeout 30` passed. Initial audit connection timed out. See audit2.log. Android dependency review and independent assessment pending.|
|P1 website and portals|Implemented and verified for fixtures|`python tools/verify_web_upgrade.py --apk android/app/build/outputs/apk/direct/app-direct.apk` passed on local Chrome fixtures. Download digest, responsive layout, links, keyboard and portal states. web/landing-{320,390,1360}.png. This checks 1.0.0.|
|P1 real portal workflows|Implemented and verified|`python tools/verify_android_backend.py --browser-only --output output/astra/browser2` passed against Uvicorn and migrated SQLite after initial bootstrap timeout. Shop application, MFA admin approval, credits, invitation, account, role denials, layout and logout. See browser2.log.|
|P0 Android build and JVM|Implemented and verified|`cd android`, then `../.tools/gradle-8.11.1/bin/gradle.bat --max-workers=2 --offline -PisolatedQA=true -PdeviceTestBuildType=verification :app:assembleVerification :app:assembleVerificationAndroidTest :app:testVerificationUnitTest :diagnostics:testDebugUnitTest`. fixture.log successful in 5m16s. XML under app/build/test-results/testVerificationUnitTest and diagnostics/build/test-results/testDebugUnitTest, 59 and 48 passed, zero failed or skipped.|
|P0 physical device software acceptance|Implemented and verified|TECNO CK6n, API 34. Verified both package IDs with aapt and installed only new fixture packages via adb install -r. 18 tests passed at 11:04, no negative instrumentation statuses, device.log. Fullscreen dimensions, 10 display patterns, unconfirmed outcomes, touch Back/save/resume/grid completion and multitouch workflow, local reports, legacy migrations and unsent evidence, scanner draft, bitmap and bounded hardware observations. Synthetic input cannot certify a working digitizer.|
|P0 process restart and queue|Implemented and verified|`python tools/verify_android_backend.py --isolated-qa --output output/astra/device-auth` passed on the same phone at 11:06. Register, duplicate and invalid login handling, refresh, force-stop/restore, real storage observation, ownership and durable queue retry. See device-auth/result.json. This exercises a temporary SQLite backend over ADB reverse.|
|P0 release sign-off|Blocked|Need independent reviewer, owner rollout authorization, disposable signed-update device and external service gates. See RELEASE_CANDIDATE.md.|
|P1 physical observations|Blocked|Owner excluded all camera and microphone tests. No broad connectedAndroidTest or HardwareAcceptanceTest. No second phone, other OEMs, API 29/36 device, 16 KB page device or physical cross-device QR validation.|
|P1 accessibility and resilience|Implemented — pending verification|Keyboard and viewport checks are partial. Need TalkBack, large font, dark/high contrast and real interruption checks, network loss during upload, actual long background restrictions and low storage.|
|P1 external integrations|Blocked|No disposable Redis executable or Docker, approved private production storage, approved delivery inbox or independent live settlement. Check real restore, alerting, SMTP and identity providers separately.|
|P3 ML|Not started|No suitable labeled data, validation set or device budgets. Preserve deterministic signals.|

## Follow-up runs

- **Implemented and verified** on the TECNO. Rebuilt with `--offline -PisolatedQA=true -PdeviceTestBuildType=platformQa :app:assemblePlatformQa :app:assemblePlatformQaAndroidTest` after isolating stale incremental asset and compressed asset caches from an interrupted build. No Room schemas changed. Verified both .fixture.platformqa package IDs before install. `python tools/verify_android_backend.py --isolated-qa --shop-platform --output output/astra/shop4` exit 0, shop4.log. Verified synthetic deposit review, platform invitation, Android pairing, sync, restart, shop and admin evidence, logout and mobile layout. No camera or mic.
- **Implemented and verified** for Android verification lint, zero errors and 18 warnings. 14 Kotlin suggestions plus KAPT, API-specific Bluetooth attribute, legacy backup rules and touch accessibility. See verify.log and lint-results-verification.xml. The interrupted local debug and repeat backend runs have no final result. GitHub run 50744871011 passed all four jobs including debug assembly, JVM tests, lint, backend, PostgreSQL and browser workflows. The local Play bundle build stopped during R8 and needs a rerun before Play review.
- Signed Direct build and artifact checks exited 0, see direct.log, artifacts.log and rc.json. Rechecked the updated website with `python tools/verify_web_upgrade.py --apk android/app/build/candidate/outputs/apk/direct/app-direct.apk`, exit 0 in web101.log.

- **Implemented and verified** at 11:13 PKT. Repeat the service command above with the changes in 99c1815. Exit 0, PostgreSQL 8 passed, restore passed, clean shutdown logged at 11:11:32, MinIO 3 passed. No skipped or failed service cases. See services5.log and output/service-acceptance-bk92rg7s. PostgreSQL confirmed the append-only guard during its negative test.
- **Implemented and verified** at 11:15 PKT. Run `python tools/verify_android_backend.py --browser-only --output output/astra/wallet2` using d9ec322. Exit 0. New synthetic wallet review exercises cookie-authenticated multipart upload, buyer denial, admin-only proof, wrong amount rejection, correct activation and subsequent proof removal. The first run timed out waiting for admin navigation. Generate the fixture MFA code just before sign-in so earlier startup time cannot expire it. Repeated portal checks also passed. See wallet2.log. This is a local test with an artificial receipt, never a real payment.
- Synthetic Android evidence from the isolated test cache is under output/astra/tecno. See home.png, inspection-stages.png and local-report-preview.pdf. No camera, microphone or customer reports used.

## Safe device command

Run only with owner-authorized, unlocked device and a fresh isolated package. First verify `pk.phoneproof.app.fixture.verification` and its `.test` sibling. No permission grants, uninstall or reset. Instrumentation shell status alone cannot establish success. Require the OK count and absence of failures or skips.

```powershell
$classes = 'pk.phoneproof.app.InspectionUxSmokeTest,pk.phoneproof.app.OfflinePersistenceTest,pk.phoneproof.app.LocalReportPersistenceTest,pk.phoneproof.app.ReviewBitmapTest,pk.phoneproof.app.ScannerDraftStoreTest,pk.phoneproof.app.AdvancedDiagnosticAcceptanceTest'
.tools/platform-tools/adb.exe shell am instrument --user 0 -w -r -e class $classes pk.phoneproof.app.fixture.verification.test/androidx.test.runner.AndroidJUnitRunner
```

## 28 Dec 2026 • domain routing

- node tools/test_site_gateway.mjs --live-read passed local request boundary checks and eight live upstream page reads. python tools/package_direct_site.py output/astra/remote-direct101.apk output/astra/phoneoof-domain.zip and python tools/test_direct_site.py output/astra/phoneoof-domain.zip output/astra/remote-direct101.apk passed including corruption and retry. python tools/verify_android_backend.py --browser-only --output output/astra/domain-browser exited 0 on isolated fixtures.
- Initial Cloudflare propagation mixed old redirects and new pages. Two subsequent HTTPS passes (exit 0) verified eight pages without redirects, six versioned assets identical to source, Google enabled and anonymous auth/me 401. www/user redirected to apex/user. Chrome rendered both user and shop forms including Google. Fresh authenticated login and real payments not performed. Creem status Under Review.


## 29 Dec 2026 | Creem gates

| Evidence | Status |
|---|---|
| Live merchant, exact product IDs, names, prices | Confirmed in dashboard. Payout setup unverified |
| Product API, shipping settings and effective gross | Blocked on scoped key and store defaults |
| Server settlement, replay, outage, pause, reversal | Local fixtures. Concurrent PostgreSQL race passed |
| Easypaisa, both web selections and APK 1.0.1 checksum | Local browser checks passed |
| Test Mode purchase against external Creem | Unverified. Requires separate isolated receiver and authorization |
| Live webhook, worker, private storage and production launch | Blocked. See [operator procedure](CREEM_LIVE.md) |
| Live customer settlement, device return, cross-device persistence | Unverified. Never initiate a live charge for acceptance |

## 1.0.4 guest addition

| Check | Evidence | Outcome |
|---|---|---|
| Owner, anonymous client and report | Disposable browser + service, model and progress, PDF, retry, quota 100 to 99 | PASS |
| Two phones, both plan sizes | API tests, 100 to 98 and 150 to 148 after two reports each, five repeated PDFs per report | PASS |
| Races | PostgreSQL, same/different invitations, personal spend, simultaneous cancellation and retry | PASS |
| Physical acceptance | No camera or microphone authorization. No clean Direct upgrade permitted on an owner's active package. | UNVERIFIED |
| Live rollout | Strict audit, service storage, actual backup and restore, credentials, webhook, independent review and external payment tests outstanding | BLOCKED |
