# Repository audit · November 28, 2026

Baseline `6242ce0`. The 40% evaluation is professor feedback. Acceptance is tracked per workflow.

| Area | Baseline status | Implementation and gap |
|---|---|---|
| Android | Working on QA hardware | Kotlin/Compose, CameraX, Room, WorkManager. Inspection, Reports and Account navigation and fullscreen guided tests retained. |
| Diagnostics | Working with device-dependent coverage | [Per-definition inventory](diagnostic-workflow-inventory.md), [sources, prerequisites and handlers](diagnostic-registry.md), [advanced evidence](advanced-diagnostics-mvp.md). All 376 definitions, 326 enabled, 61 weighted. Disabled or inaccessible checks provide no positive evidence. |
| Auth | Working on QA | Google Credential Manager, RS256 and nonce verification, password linking, recovery and admin MFA. Web Google consent requires an authorized origin. |
| Identity and tenancy | Partial | Owner UUID protects inspections and reports. Existing scanner pairing is specifically for a secondary device signed into the same account. No shop membership or cross-account consent grant existed. |
| Operations | Partial | FastAPI admin read APIs have genuine counts and operational actions. Existing HTML required choosing routes and entering JSON. No shopkeeper portal. |
| Scoring | Working | Shared versioned weights, coverage, critical caps, advisory rules and golden fixtures. Preserve historical scores and signed JSON. |
| Commerce | Partial | Verified server reconciliation, idempotent orders, historical subscriptions and receipt/refund support. Development adapter only. No shop wallets or approved commercial gateway. |
| Reports | Working for owners | Immutable signed payload, QR verification, PDF, revocation, retryable download. Shop access absent. |
| Deployment | Partial | Alembic, PostgreSQL, SQLite local mode, Compose, Dockerfile, Render blueprint, CI, restore tools. A blueprint supplies no evidence of a running production deployment. |

## Architecture decision

Extend the existing FastAPI service and its database. Serve two same-origin web dashboards. Shop approval and single-inspection consent are independent authorizations. Use the existing Android upload path and report generator, preserving historical IDs, reports and scoring. The first release uses one owner per shop. Keep payment confirmations and credits transactional, with separate personal and shop scopes.

## Acceptance references

The phase and E01–E20 results are tracked in [development status](DEVELOPMENT_STATUS.md). Existing [architecture](architecture.md), [API](api.md), [security](security.md), [deployment](deployment.md), [testing](testing.md) and [scoring](scoring.md) cover the original components.
