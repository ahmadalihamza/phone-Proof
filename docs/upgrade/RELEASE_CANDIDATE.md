# PhoneProof 1.0.1 • internal release packet

**Hold distribution.** Use branch codex/astra-readiness. Android source at 53687dd. Resolve the exact local tip with `git rev-parse HEAD` and review `git diff de9d919...HEAD` before handoff. No push, DNS change, deployment, paid service, customer transaction, publishing or change to live prices.

## Provenance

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
