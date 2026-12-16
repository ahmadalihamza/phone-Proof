# PhoneProof HTTP reference

Generated from FastAPI. See [the hosted contract](https://http--phoneproof-api--2lsx9bz6l89b.code.run/openapi.json) for deployed parameter and response schemas. Hosted interactive docs are disabled.

Use bearer access tokens for mobile. The web dashboards use the same authority with an HTTP-only cookie. State changes from the dashboard also require the exact Origin and X-PhoneProof-Request header. Role and ownership checks are enforced per endpoint.

| Method | Route | Operation | Responses |
|---|---|---|---|
| GET | `/admin/tools` | Admin Page | 200 |
| GET | `/api/v1/account/activity` | My Activity | 200 |
| GET | `/api/v1/account/inspections` | My Inspections | 200, 422 |
| GET | `/api/v1/account/inspections/{inspection_id}` | My Inspection Detail | 200, 422 |
| GET | `/api/v1/account/notices` | Notices | 200, 422 |
| POST | `/api/v1/account/notices/{notice_id}/read` | Read Notice | 200, 422 |
| POST | `/api/v1/account/profile` | Update Profile | 200, 422 |
| GET | `/api/v1/account/tickets` | My Tickets | 200 |
| POST | `/api/v1/account/tickets` | Open Ticket | 201, 422 |
| GET | `/api/v1/admin/activity` | Admin Activity | 200, 422 |
| GET | `/api/v1/admin/audit` | Audit Events | 200, 422 |
| GET | `/api/v1/admin/billing` | Billing | 200 |
| GET | `/api/v1/admin/credit-offers` | All Offers | 200 |
| POST | `/api/v1/admin/credit-offers` | New Offer | 201, 422 |
| POST | `/api/v1/admin/credit-offers/{plan_id}/availability` | Availability | 200, 422 |
| GET | `/api/v1/admin/inspections` | Inspections | 200, 422 |
| GET | `/api/v1/admin/inspections/{inspection_id}` | Inspect Support | 200, 422 |
| GET | `/api/v1/admin/overview` | Overview | 200 |
| POST | `/api/v1/admin/payments/{transaction_id}/reconcile` | Admin Reconcile | 200, 422 |
| GET | `/api/v1/admin/plans` | Admin Plans | 200 |
| POST | `/api/v1/admin/plans` | Configure Plan | 200, 422 |
| GET | `/api/v1/admin/platform` | Platform | 200 |
| POST | `/api/v1/admin/promotions` | Promotion | 200, 422 |
| POST | `/api/v1/admin/refunds/{refund_id}/approve` | Approve Refund | 200, 422 |
| POST | `/api/v1/admin/refunds/{refund_id}/reject` | Reject Refund | 200, 422 |
| POST | `/api/v1/admin/reports/{report_id}/revoke` | Revoke | 200, 422 |
| POST | `/api/v1/admin/reports/{report_id}/supersede` | Supersede | 200, 422 |
| GET | `/api/v1/admin/shops` | Admin Shops | 200, 422 |
| POST | `/api/v1/admin/shops/{shop_id}/decision` | Decide | 200, 422 |
| GET | `/api/v1/admin/subscriptions` | Subscriptions | 200, 422 |
| GET | `/api/v1/admin/tickets` | Tickets | 200, 422 |
| POST | `/api/v1/admin/tickets/{ticket_id}/resolve` | Resolve | 200, 422 |
| GET | `/api/v1/admin/users` | Users | 200, 422 |
| POST | `/api/v1/admin/users/{account_id}/status` | Account Status | 200, 422 |
| GET | `/api/v1/auth/capabilities` | Capabilities | 200 |
| POST | `/api/v1/auth/delete-account` | Erase | 200, 422 |
| POST | `/api/v1/auth/email/request-verification` | Request Verification | 202 |
| POST | `/api/v1/auth/email/verify` | Verify Email | 200, 422 |
| POST | `/api/v1/auth/google` | Exchange | 200, 422 |
| POST | `/api/v1/auth/google/challenge` | Challenge | 200 |
| POST | `/api/v1/auth/login` | Login | 200, 422 |
| POST | `/api/v1/auth/logout` | Logout | 200, 422 |
| GET | `/api/v1/auth/me` | Me | 200 |
| POST | `/api/v1/auth/recovery/complete` | Complete Recovery | 200, 422 |
| POST | `/api/v1/auth/recovery/request` | Request Recovery | 202, 422 |
| POST | `/api/v1/auth/refresh` | Refresh | 200, 422 |
| POST | `/api/v1/auth/register` | Register | 201, 422 |
| GET | `/api/v1/billing/entitlements` | Entitlements | 200 |
| GET | `/api/v1/billing/usage` | Entitlements | 200 |
| GET | `/api/v1/credits/offers` | Offers | 200, 422 |
| GET | `/api/v1/credits/wallet` | Wallet | 200, 422 |
| GET | `/api/v1/diagnostics/definitions` | Definitions | 200 |
| GET | `/api/v1/health` | Health | 200 |
| GET | `/api/v1/images/{image_id}` | Image Content | 200, 422 |
| GET | `/api/v1/inspections` | Inspections | 200 |
| POST | `/api/v1/inspections` | Create | 201, 422 |
| GET | `/api/v1/inspections/{inspection_id}` | Inspection | 200, 422 |
| GET | `/api/v1/inspections/{inspection_id}/analysis` | Analysis | 200, 422 |
| POST | `/api/v1/inspections/{inspection_id}/cancel` | Cancel | 200, 422 |
| POST | `/api/v1/inspections/{inspection_id}/capabilities` | Capabilities | 200, 422 |
| GET | `/api/v1/inspections/{inspection_id}/cosmetic` | Cosmetic | 200, 422 |
| POST | `/api/v1/inspections/{inspection_id}/cosmetic/review` | Review | 200, 422 |
| POST | `/api/v1/inspections/{inspection_id}/cv/analyze` | Analyze | 200, 422 |
| GET | `/api/v1/inspections/{inspection_id}/cv/results` | Cv Status | 200, 422 |
| GET | `/api/v1/inspections/{inspection_id}/cv/status` | Cv Status | 200, 422 |
| GET | `/api/v1/inspections/{inspection_id}/entitlement` | Report Entitlement | 200, 422 |
| POST | `/api/v1/inspections/{inspection_id}/finalize` | Finalize | 200, 422 |
| POST | `/api/v1/inspections/{inspection_id}/identity` | Identity | 200, 422 |
| POST | `/api/v1/inspections/{inspection_id}/images` | Upload | 201, 422 |
| GET | `/api/v1/inspections/{inspection_id}/images` | Images | 200, 422 |
| GET | `/api/v1/inspections/{inspection_id}/pairing-status` | Pairing Status | 200, 422 |
| POST | `/api/v1/inspections/{inspection_id}/pairing-token` | Pairing | 200, 422 |
| POST | `/api/v1/inspections/{inspection_id}/pause` | Pause | 200, 422 |
| GET | `/api/v1/inspections/{inspection_id}/report` | Inspection Report | 200, 422 |
| POST | `/api/v1/inspections/{inspection_id}/reports` | Finalize | 200, 422 |
| GET | `/api/v1/inspections/{inspection_id}/required-checks` | Required | 200, 422 |
| GET | `/api/v1/inspections/{inspection_id}/results` | Results | 200, 422 |
| POST | `/api/v1/inspections/{inspection_id}/results/batch` | Record | 200, 422 |
| POST | `/api/v1/inspections/{inspection_id}/resume` | Resume | 200, 422 |
| GET | `/api/v1/inspections/{inspection_id}/score` | Calculate | 200, 422 |
| POST | `/api/v1/inspections/{inspection_id}/score/recalculate` | Calculate | 200, 422 |
| GET | `/api/v1/inspections/{inspection_id}/shop` | Shared | 200, 422 |
| POST | `/api/v1/inspections/{inspection_id}/shop/withdraw` | Withdraw | 200, 422 |
| GET | `/api/v1/invoices` | Transactions | 200 |
| GET | `/api/v1/invoices/{transaction_id}` | Transaction | 200, 422 |
| GET | `/api/v1/invoices/{transaction_id}/pdf` | Download Receipt | 200, 422 |
| POST | `/api/v1/pairing/join` | Join | 200, 422 |
| POST | `/api/v1/payments/create` | Checkout | 200, 422 |
| POST | `/api/v1/payments/webhooks/{provider}` | Webhook | 200, 422 |
| POST | `/api/v1/payments/{transaction_id}/checkout-url` | Checkout Url | 200, 422 |
| POST | `/api/v1/payments/{transaction_id}/development-settle` | Settle | 200, 422 |
| POST | `/api/v1/payments/{transaction_id}/reconcile` | Reconcile | 200, 422 |
| GET | `/api/v1/payments/{transaction_id}/status` | Transaction | 200, 422 |
| GET | `/api/v1/plans` | Plans | 200 |
| POST | `/api/v1/promo/redeem` | Redeem | 200, 422 |
| POST | `/api/v1/promo/validate` | Validate Promo | 200, 422 |
| GET | `/api/v1/reports` | Reports | 200 |
| GET | `/api/v1/reports/{report_id}` | Report | 200, 422 |
| GET | `/api/v1/reports/{report_id}/pdf` | Pdf | 200, 422 |
| GET | `/api/v1/scanner/views` | Views | 200 |
| GET | `/api/v1/scoring/rules` | Scoring Rules | 200 |
| POST | `/api/v1/shop-pairing/consent` | Consent | 200, 422 |
| POST | `/api/v1/shop-pairing/decline` | Decline | 200, 422 |
| POST | `/api/v1/shop-pairing/preview` | Preview | 200, 422 |
| GET | `/api/v1/shop/activity` | Activity | 200, 422 |
| POST | `/api/v1/shop/application` | Apply | 201, 422 |
| GET | `/api/v1/shop/customers` | Customers | 200, 422 |
| GET | `/api/v1/shop/overview` | Overview | 200 |
| GET | `/api/v1/shop/profile` | Profile | 200 |
| POST | `/api/v1/shop/sessions` | Invite | 201 |
| GET | `/api/v1/shop/sessions` | Sessions | 200, 422 |
| GET | `/api/v1/shop/sessions/{session_id}` | Detail | 200, 422 |
| POST | `/api/v1/shop/sessions/{session_id}/cancel` | Cancel Invitation | 200, 422 |
| POST | `/api/v1/shop/sessions/{session_id}/finalize` | Shop Finalize | 200, 422 |
| GET | `/api/v1/shop/sessions/{session_id}/pdf` | Shop Pdf | 200, 422 |
| GET | `/api/v1/shop/transactions` | Purchases | 200, 422 |
| POST | `/api/v1/subscriptions` | Checkout | 200, 422 |
| GET | `/api/v1/subscriptions/current` | Current Subscription | 200 |
| GET | `/api/v1/subscriptions/history` | Subscription History | 200 |
| POST | `/api/v1/subscriptions/{subscription_id}/cancel` | Cancel | 200, 422 |
| POST | `/api/v1/subscriptions/{subscription_id}/change-plan` | Change | 200, 422 |
| POST | `/api/v1/subscriptions/{subscription_id}/renew` | Renew | 200, 422 |
| GET | `/api/v1/transactions` | Transactions | 200 |
| GET | `/api/v1/transactions/{transaction_id}` | Transaction | 200, 422 |
| GET | `/api/v1/transactions/{transaction_id}/receipt` | Receipt | 200, 422 |
| GET | `/api/v1/transactions/{transaction_id}/receipt/pdf` | Download Receipt | 200, 422 |
| POST | `/api/v1/transactions/{transaction_id}/refund` | Refund | 200, 422 |
| GET | `/api/v1/verify/{token}` | Public Verify | 200, 422 |
| GET | `/health` | Health | 200 |
| GET | `/r/{token}` | Verification Page | 200, 422 |
| POST | `/web/auth/logout` | Logout | 200 |
| GET | `/web/auth/options` | Options | 200 |
| POST | `/web/auth/{portal}/google` | Google | 200, 422 |
| POST | `/web/auth/{portal}/password` | Password | 200, 422 |
| POST | `/web/auth/{portal}/register` | Register | 201, 422 |
