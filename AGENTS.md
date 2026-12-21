# PhoneProof engineering rules

- Continue this product. Inspect scoped instructions, source, contracts and tests first. Work on an isolated feature branch, preserve all uncommitted files and history, and commit small validated changes. Never reset, force push, auto-merge or auto-deploy.
- Keep Kotlin/Compose/Room/WorkManager, FastAPI/PostgreSQL/Redis and existing web stack. Pin compatible dependencies, check official version docs, read relevant plugin skills and record usage or limitations. No customer data, credentials or private artifacts in plugins, logs or commits.
- Maintain diagnostic IDs, evidence, supported workflows, versioned scoring, historical reports and entitlements. Show every test by name. Distinguish unsupported, skipped, unknown, failed and manual results. Document source, units, limitations, applicability and budget. Never infer hardware originality or invent health, settlement or ML results.
- Keep APIs backward-compatible and migrations additive and tested. Protect offline drafts, encrypted sessions, retry idempotency, account and server scope and server acknowledgement. No destructive fallback.
- Enforce server validation, consent, least privilege, tenant checks, admin MFA, audit trails and safe logging. Use disposable synthetic data. Payments must be independently verified, atomic, idempotent and server-authoritative. Separate test/live and Direct/Play. Preserve app IDs and signing keys, never replace or expose keys.
- Preserve accessible responsive branding for Pakistani buyers and shops. Use actual data, short copy, clear focus and recovery states. No mock operations or unnecessary rewrites.
- Require explicit approval for production, external publication, DNS, customer data, financial, credential, infrastructure and paid actions. Check deployment triggers before pushing.
- Establish baselines, add regressions and record commands, exits, counts and limitations in docs/upgrade after each phase. Update decisions, blockers and release readiness. Distinguish hardware, emulator and fixtures. Never weaken tests or claim unobserved outcomes.

## Review before commit
- Android (android/) run gradle :app:testDebugUnitTest :diagnostics:testDebugUnitTest :app:lintDebug :app:assembleDebug. Check Room upgrades, offline ownership, process death, permissions, truthful evidence, accessibility and variant separation. Use isolated test packages on authorized devices only.
- Registry (root) run python tools/check_diagnostic_preservation.py and python tools/generate_workflow_inventory.py --check. Review scoring and schema compatibility independently.
- Backend (backend/) run python -m ruff check app tests and python -m pytest -q. Check auth, privacy, tenant denial, replay, concurrency, migration and restoration on disposable stores. Never aim tests at production.
- Web run python tools/verify_android_backend.py --browser-only with a supported local browser. Check mobile layout, keyboard, errors, role isolation, APK checksum and links.
- Review git diff, git diff --cached and git diff --check for unrelated edits, sensitive material, regressions, maintainability and rollback. Get independent review before release.

## Current acceptance scope
- Read docs/upgrade/PROGRESS.md, ACCEPTANCE_MATRIX.md and RELEASE_CANDIDATE.md before resuming the Astra work. Preserve existing user edits listed in the ledger.
- The owner excluded camera and microphone tests. Do not use blanket device suites, automated grants or HardwareAcceptanceTest. Use the selected class list and verify isolated fixture package IDs before installation. Keep Direct data untouched.
- Use -Candidate when running tools/build-staging.ps1 for local review. Never overwrite the published 1.0.0 artifact or change website checksums before explicit distribution approval.
