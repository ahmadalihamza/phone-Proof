# Prepaid Play Billing implementation gates

Checkout is disabled. The free Play screen reads only report access. No Play purchase has been verified.

| Product | Prepaid base term | Target price | Reports |
|---|---|---|---|
| phoneproof_pro_30d | 30 days | PKR 1,500 | 100 |
| phoneproof_pro_plus_30d | 30 days | PKR 2,000 | 150 |

Confirm durations in Console. Never silently substitute a calendar month for 30 days. Display the localized price from ProductDetails. [Integration reference](https://developer.android.com/google/play/billing/integrate) and [release notes](https://developer.android.com/google/play/billing/release-notes).

1. Set up the merchant profile, subscription products, prepaid base plans, regions, license testers, Android Publisher access and authenticated Pub/Sub push.
2. Add the Billing client only to Play. Connect on foreground, query SUBS offers, set an opaque server-issued account binding, handle cancellation and pending payments and query existing purchases after reconnection.
3. Verify each purchase token server-side through [subscriptionsv2](https://developers.google.com/android-publisher/api-ref/rest/v3/purchases.subscriptionsv2). Validate package, account binding, product, order, expiry, status and prepaid plan. Do not grant on pending, test or ambiguous purchases.
4. In one transaction lock the user and enforce unique purchase token and order. Record the term and allowance exactly once. Link replacements and handle [prepaid top-ups](https://developer.android.com/google/play/billing/subscriptions). Acknowledge each verified purchase and retry failed acknowledgements durably.
5. Verify Pub/Sub issuer, audience and service identity. Deduplicate messages. Treat [RTDN](https://developer.android.com/google/play/billing/rtdn-reference) as an instruction to fetch the authoritative purchase again. Reconcile expiry, refunds, voids and revocations. Never delete old reports.
6. Verify purchase, pending, cancellation, restore, replay, top-up, replacement, expiry, refund and downtime recovery in Play testing before enabling a sale.
