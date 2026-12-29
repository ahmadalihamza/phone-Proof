# Sponsored phone inspections | 1.0.4 candidate

## Shop
Open My account or Shop â†’ Inspect another phone. Check plan, period end and remaining balance. Use Create guest QR for one device. Share the code privately for ten minutes. Regenerate revokes the old code. Offer https://phoneoof.site/download separately once 1.0.4 is published. A refresh cannot retrieve a secret code. Use Regenerate instead. Up to five open sessions per shop.

An approved shop needs a fulfilled, paid Pro or Pro Plus term on the owner's account (Easypaisa or live Creem). One reservation starts on acceptance. The shop sees the model and recorded/pending counts. Cancel before report issuance to free the reservation. Use Reports to look up the session or device and download a PDF again for free. Signed-in sharing is separate and uses the shop wallet. No fallback between balances.

## Customer
Open Inspect â†’ Join shop inspection. Scan the guest QR or enter the grouped code. No sign-in, clipboard reading or blanket permission grants. Check the shop identity. Decline or accept. Pause to return on this installation before the earlier of two hours and the term end. Reopen Join shop inspection to resume. Back â†’ Withdraw needs an online acknowledgement. The shop can also cancel.

Results stay in a separate local database until Finish and share. This sends the capability snapshot and latest observations, including evidence and failures, to the shop. Complete missing required checks when prompted. After connection loss reopen the guest flow and choose Check report. Confirm the same report ID with the shop. The signed report belongs to the sponsor. No personal login, public upload permission or shop access is given to the guest. The separate cosmetic scanner, public verification QR and signed-in invitation are different codes.

## Deployment and recovery
Use the existing JWT secret, database, report key, Redis and configured production object storage. No new credential. Keep CREEM_LIVE_SALES_PAUSED=true. Apply alembic upgrade head and alembic check on a disposable copy before promotion. The additive 20261230_guests migration follows 20261229_creem_order. Drain old writers before opening invitations. An older server does not account for holds. Never run mixed writers during an active hold.

With REQUIRE_COSMETIC=true, guest invitations stay closed by default. Set GUEST_FUNCTIONAL_ONLY=true to allow sponsored functional reports without photos. The signed disclaimer identifies this scope and cosmetics stay ungraded. Signed-in photo requirements remain unchanged. Drain outstanding guest sessions before removing this opt-in. The 150-unit fixture covers both refusal and opt-in.

For rollback close guest entry, drain or revoke outstanding reservations under the shop lock, reconcile report IDs with usage and preserve all rows. Restore a compatible application image with the new schema retained. Do not downgrade populated tables or restore over customer writes. Signed report retries are scoped to the initial client during the original session lifetime. Expired holds do not count toward availability. The maintenance task clears expired server bindings. Local cleanup occurs when an active guest flow observes closure or expiry, or on reopening a stale guest draft. No guarantee of deletion while Android is force-stopped.

## Verification
Run backend tests/test_guests.py and tests/test_postgresql.py on synthetic stores. Check 100 â†’ reserved 1, available 99 â†’ used 1, available 99 â†’ five downloads, available 99 â†’ second phone, available 98. Repeat from 150. Compare reports, signed verification, usage and dashboard ownership. Exercise consent refusal, cross-shop denial, replay, suspension, concurrent claims, simultaneous personal use, cancellation and failed signing. Never use customer data or collect real payment for acceptance.
