# PhoneProof 1.0.1 • internal release packet

## Current public release | 30 December 2026

[Direct 1.0.4](https://phoneoof.site/download) is published with [release assets and checksum](https://github.com/ahmadalihamza/phone-Proof/releases/tag/direct-1.0.4). The APK is version code 5. Android 14 emulator checks confirmed a clean launch and in-place upgrade preserving an offline draft. Physical-device migration with completed reports remains unverified. See [deployment evidence](PROGRESS.md) and [card activation gates](CREEM_LIVE.md). Entries below record earlier checkpoints.

**Direct 1.0.1 published on owner request.** Android source at 53687dd, [release revision](https://github.com/ahmadalihamza/phone-Proof/commit/c7368d76ce096c6e0819ec92a44e0edb2da47c01), [CI passed](https://github.com/ahmadalihamza/phone-Proof/actions/runs/50744871011). Release metadata commit c0058b2 was pushed to codex/astra-readiness and codex/shop-platform. No DNS changes, paid services, real transactions, changes to prices or Play submission.

The [Direct APK](https://github.com/ahmadalihamza/phone-Proof/releases/download/direct-1.0.1/app-direct.apk) is 70,522,137 bytes, code 2, SHA-256 `2cce26aaa128d88d444166c097d7e25475b176d14121404e422225bcfddbabe3`. GitHub reported the same digest. Verified matching prior Direct signer, package name, API 29 minimum, target 36, four ABIs and 10 aligned libraries. A real in-place 1.0.0 upgrade with saved reports remains unverified. The installed owner Direct package was left alone. Copy at output/astra/rc-1.0.1/PhoneProof-Direct-1.0.1.apk.

Cloudflare Pages phoneproof-direct reported success. All three HTTPS names phoneoof.site, www.phoneoof.site and phoneproof-direct.pages.dev returned 200 and the new APK link and checksum. Prior Pages deployment 4d6e1e17 remains the rollback reference.

Northflank combined service phoneproof-api built revision c0058b2da8b17be73e4760f9252512144c3f02ad as steep-pen-1511. Deployment completed 11:55 PKT on 21 Dec 2026. Initial 503s during rollout cleared. All three dashboard routes and readiness returned 200, and all six JavaScript and CSS assets matched source after normalizing line endings. [Deployment branch CI](https://github.com/ahmadalihamza/phone-Proof/actions/runs/50746194385) passed. The public download independently matched the local SHA-256. Authenticated workflows were exercised only on disposable data.

## Pre-release baseline and rollback references

- [Repository](https://github.com/ahmadalihamza/phone-Proof) · [base run](https://github.com/ahmadalihamza/phone-Proof/actions/runs/49724579457) passed · [older run](https://github.com/ahmadalihamza/phone-Proof/actions/runs/49816528802) failed Android and backend jobs, PostgreSQL succeeded. [Existing PR 1](https://github.com/ahmadalihamza/phone-Proof/pull/1) is a separate workstream. Review overlap and hosting triggers before push.
- [Public site](https://phoneoof.site/) and [Direct download](https://github.com/ahmadalihamza/phone-Proof/releases/download/direct-1.0.0/app-direct.apk) stay at 1.0.0 code 1. The original local artifact matched the published digest. SHA-256 `e4cdfff4f31f9848c9b57c6195a8ce79879ca70be9ece098364160cdb8c4f180`. Direct signer SHA-256 `bff845dd1caefb9f248e02384802e3623ef36d79f94ace4ba111d4e1d702e462`. Package pk.phoneproof.app.direct, API 29–36 (minimum and target). Signature and native alignment checks in output/astra/direct-original.json. Tag direct-1.0.0 points to 2404411. The exact build source is unproven. Keep the prior binary and tag intact.
- [Readiness](https://http--phoneproof-api--2lsx9bz6l89b.code.run/ready) reported 1.0.0, database, Redis and signing reachable, storage not configured at approximately 11:02 PKT on 21 Dec 2026. GET /api/v1/auth/capabilities advertised Google, email recovery and verification. Earlier `python tools/check_hosted_backend.py https://http--phoneproof-api--2lsx9bz6l89b.code.run --require-google` passed. Subsequent plans request timed out. Public versions do not identify a deployed Git revision. Obtain the build SHA and deployment records from the host before rollout.
- [User](https://http--phoneproof-api--2lsx9bz6l89b.code.run/user) · [Shop](https://http--phoneproof-api--2lsx9bz6l89b.code.run/shop) · [Admin](https://http--phoneproof-api--2lsx9bz6l89b.code.run/admin). No real account data used. No live Creem, Asaan, Safepay, Play, SMTP inbox delivery or production Google sign-in verification in this run. Do not equate profile verification with merchant approval.

## Candidate builds

Use Windows under the key owner account. Run the commands sequentially from repository root. Existing encrypted key material remains outside the project. Do not replace it. Never attach the environment or signing logs.

```powershell
./tools/build-staging.ps1 -Channel direct -Offline -Candidate
./tools/build-staging.ps1 -Channel upload -Offline -Candidate
$apk='android/app/build/candidate/outputs/apk/direct/app-direct.apk'
$aab='android/app/build/candidate/outputs/bundle/release/app-release.aab'
.venv/Scripts/python.exe tools/verify_android_artifacts.py --apk $apk --output output/astra/rc.json
Get-FileHash $apk,$aab
```

Verify APK with Android SDK apksigner verify --print-certs and aapt dump badging. Verify upload signature with JDK jarsigner -verify and keytool -printcert -jarfile. Direct must use its prior signer, code 2, name 1.0.1 and HTTPS. Play uses pk.phoneproof.app and an independent upload certificate. The Play signing certificate still needs console verification. Never use one variant as the upgrade for the other.

## Staging and rollback sequence

1. **P0** Independent review of the feature branch, build inputs and payment contract. Validate host revisions and deployment triggers. Confirm free quotas and an approved private storage provider. Rehearse migrations on an isolated PostgreSQL restore and verify object denial, Redis recovery, key backup and PDF/QR validation. No schema change in this increment. Existing head 20261216_transfers.
2. **P0** On a disposable second device install the exact 1.0.0 APK, create synthetic local data, leave partial touch and pending results, then update in place with the signed Direct APK using adb install -r. Verify draft, pending IDs, local report hashes, server/account scope, login, offline resumption, one-time acknowledgement and historical PDF. Never replace the owner's installed Direct to perform this test. Repeat on Android 10, 16 and 16 KB page devices. Keep camera and mic excluded unless explicitly authorized.
3. **P0** Validate current plans and MFA review with the same backend and portal release. Confirm old pending transfers and new v2 claims. Reconcile against the actual wallet before an owner approves any live payment. Check verified sender delivery in an approved disposable inbox. Match Google OAuth IDs to exact package, certificate and HTTPS origin. Play paid flow remains gated on policy, products, server verification and entitlement reconciliation. No substitute external checkout.
4. **P0** Request separate owner approval for the exact host, source SHA, image digest, no-cost resources, rollback SHA, candidate hash, website, distribution channel and downtime. Keep current server and download available until checks pass. After approved staging, verify readiness, sign-in, ownership, receipts, pending counts, mobile layout, signing and the public file hash. Stop on any loss, duplicate grant, missing provider or signer mismatch.
5. **Rollback** Pause reviews and checkout during a rollback. Older backend code may not enforce the v2 ledger fields. Retain pending claims, audit history and financial rows. Roll back backend and matching portals as a pair only after protecting those claims. Keep DNS unchanged. Restore the previous static site and immutable download link for new installs. Devices already on code 2 require a forward fix signed with the same Direct key and a higher code. Never uninstall, clear data, force a downgrade or restore a stale database over live payments. Any emergency restore needs a separate owner-approved isolated reconciliation.

## Release notes for review

Search checks by name, category or ID. See units and inspector confirmations. Recover a draft after leaving touch examination. Browse paginated inspection and report history. Easypaisa reviewers must check the wallet transaction, amount and parties. Advanced sensor timing is descriptive. PhoneProof cannot certify physical screen quality, original parts or guaranteed battery health.

## 29 December 2026 | Direct 1.0.3 (4) | Local review only

Code 225b432 on codex/creem-live-readiness. Signed output/astra/PhoneProof-Direct-1.0.3.apk matches the public signer. SHA-256 0E675B17A98AD7233E5CC61E8852BC15C40373EF1ED506A0D5FF95C23A19F235. No publication approval. Public version remains 1.0.1. output/astra/creem-final.zip contains the previous public APK and the proposed Pages routing, not the new candidate. Follow [production gates](CREEM_LIVE.md) before any distribution or payment activation. Recheck on an authorized device without clearing storage, replacing signing material, accessing private reports or running camera or microphone tests.

## Direct 1.0.4 / versionCode 5

Review only, no new release tag. Adds guest QR and manual entry, isolated resume and sharing, one reservation against the owner plan and shop progress. Includes earlier paused Creem work. See [operator guide](GUEST_INSPECTIONS.md) for deployment, rollback and limitations. Keep the existing 1.0.1 download and manifest intact. CI for e7e2967 passed Android, dashboards, PostgreSQL and backend tests. Strict dependency audit failed for Pillow. A production restore, storage, independent review, provider acceptance and clean install/upgrade demonstration remain mandatory.

Local output/astra/PhoneProof-Direct-1.0.4.apk from e7e2967. 70,554,905 bytes. SHA-256 F4C032FA961B7DC2AE9E8360E1E7ADFCBE2BA529D79764FA71532AD244C8AB91. apksigner verified the same certificate as 1.0.1, SHA-256 bff845dd1caefb9f248e02384802e3623ef36d79f94ace4ba111d4e1d702e462. aapt confirmed pk.phoneproof.app.direct, code 5, API 29 to target 36, no debuggable flag. tools/verify_android_artifacts.py passed ZIP and 10 native library alignment checks. This does not verify runtime on a 16 KiB phone.
