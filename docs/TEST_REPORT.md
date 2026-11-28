# Platform acceptance

November 28, 2026. The platform branch starts at `6242ce0`. Each test uses an isolated local environment. Measurement fixtures identify themselves and are limited to automation.

| ID | Environment | Steps and observed result | Status |
|---|---|---|---|
| E01 | Android JDK 17/SDK 36, registry verifier and TECNO CK6n | QA build, lint, 101 JVM tests and five on-device UI tests passed. The original definition hashes confirm 376 definitions, 326 enabled templates and 61 weighted checks. | Verified |
| E02 | Prior QA device run | Google sign-in and cold start were observed November 19 using the registered QA package. Browser Google on a registered hosted origin and a Play-signed build remain release gates. | QA evidence |
| E03 | Physical TECNO CK6n, Android 14 | App-private storage checksum completed. A real backend returned the observation and both dashboards rendered it. The 16 × 16 OpenGL ES readbacks matched and four samples were timed after warm-up. A complete physical condition inspection requires guided checks and a second phone. | Partial physical verification |
| E04 | SQLite integration | Verified local sandbox order grants one individual credit. Repeated and concurrent issuance consumes at most one credit. | Verified with fixtures |
| E05 | Chrome and SQLite | Submitted application, signed into the administrator dashboard with TOTP and approved. API probes reject pending and suspended shops. | Verified |
| E06 | Chrome and SQLite | Sandbox Basic order completed. The wallet returned 100 credits. | Verified |
| E07 | Chrome and physical TECNO CK6n | Created the invitation in the shop dashboard. Android previewed the shop, consented and used its normal local queue and upload path. Both dashboards showed the same storage result. | Verified via instrumentation and browser |
| E08 | SQLite integration | Issued a signed report from prepared evidence. Shop balance moved from 100 to 99. Android owner endpoint, shop and administrator resolve the same report. | Verified with fixtures |
| E09 | SQLite integration | Decoded the embedded QR, matched the verification URL, downloaded the same PDF again and retried an injected render failure. The same debit remained. | Verified with fixtures |
| E10 | SQLite integration | Another shop and anonymous clients could not open the tenant's inspection. Cross-shop PDF returned 404. | Verified |
| E11 | SQLite integration | Expired, declined, consumed and withdrawn invitations refused reuse. | Verified |
| E12 | Backend and physical TECNO CK6n | Replayed settlements and report requests kept one credit grant and debit. A repeated physical upload kept one stored observation. Existing webhook tests exercise provider replay. | Verified |
| E13 | SQLite and PostgreSQL | Two issuances with one credit returned one success and one 402. PostgreSQL rejected raw SQL mutation of a ledger entry. | Verified with fixtures |
| E14 | SQLite integration | Failed settlement granted zero. Refund tests cover unused credits, insufficient balances and provider settlement. | Verified in development sandbox |
| E15 | Android diagnostic tests | Unknown capability, absence and permission-gate outcomes remain individually represented. Repeat permission checks on target devices. | Automated verification |
| E16 | Physical TECNO CK6n | Guest draft persisted locally. Signed-in sync acknowledged exactly one observation. After an app process restart the dashboard and Android session remained usable. | Verified for storage observation |
| E17 | Chrome and API | Real admin counts and approval rendered. Audited state changes and tenant denial were tested through APIs. | Verified |
| E18 | SQLite integration | Revoked and superseded documents changed verification status. Original signed payload and hash remained identical after supersession. | Verified |
| E19 | Regression and browser API | TOTP, strict cookie, exact browser origin, role rejection, malformed input and rate limits exercised. | Verified locally |
| E20 | Disposable SQLite and PostgreSQL 16.15 | Fresh Alembic migrations, schema check, PostgreSQL dump/restore and restored-signature validation. Staging deployment and hosted recovery are pending. | Local verification |

## Reproduce

From the repository root, using the Python and Gradle environments from the README.

```powershell
.venv/Scripts/python.exe tools/check_diagnostic_preservation.py
.venv/Scripts/python.exe tools/generate_workflow_inventory.py --check
.venv/Scripts/python.exe tools/verify_services.py --postgres-bin .tools/postgresql-16.15/pgsql/bin --backup-restore
.venv/Scripts/python.exe -m pip install playwright==1.65.2
.venv/Scripts/python.exe tools/verify_android_backend.py --browser-only --output output/platform/browser
```

From `backend/`, run `../.venv/Scripts/python.exe -m pytest -q` and `../.venv/Scripts/python.exe -m ruff check app tests`. PostgreSQL and S3-compatible tests are opt-in. Run the service verifier with `--object-store PATH_TO_MINIO` for storage acceptance.

Build the QA packages with `gradlew.bat -PdeviceTestBuildType=platformQa :app:assemblePlatformQa :app:assemblePlatformQaAndroidTest :app:testPlatformQaUnitTest :diagnostics:testDebugUnitTest :app:lintPlatformQa` from `android/`. Install both Platform QA APKs on an authorized Android phone. From the root run `tools/verify_android_backend.py --shop-platform --output output/platform/device` via the Python environment. The harness runs actual Android diagnostics, uses one-off identities and destroys its backend state on exit.

Use the [physical-device checklist](DEMO_SCRIPT.md#physical-checks) on additional phones. Exact run totals and release dependencies are recorded in the [development ledger](DEVELOPMENT_STATUS.md).
