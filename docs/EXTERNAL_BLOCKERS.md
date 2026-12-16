# Release dependencies

| Gate | Evidence and next action |
| --- | --- |
| Private evidence | Northflank reports storage not configured. Backblaze signup repeatedly failed its CAPTCHA. Use [B2 support](https://help.backblaze.com/) to finish signup. No payment method. Create a private, non-public bucket with no retention lock. Restrict a key to this bucket, including list versions, read, write and delete versions. Set S3_BUCKET, S3_REGION, S3_ENDPOINT (HTTPS regional endpoint without bucket), S3_ACCESS_KEY and S3_SECRET_KEY in Northflank. Test a sanitized JPEG round trip, anonymous denial, restart, replacement and erasure of all versions. Monitor the free cap. |
| Email | Brevo Free via Google. SMTP values saved in Northflank. Confirm restart, outbound STARTTLS, sender validation and arrival of verification and password reset mail. Monitor failed outbox rows without logging payloads. |
| Creem | Live console requested a custom production domain in place of code.run. No new domain purchased. [Student Pack](https://education.github.com/pack) lists a one-year .me offer, with eligibility and renewal to confirm. No acceptance guarantee. Update site, Google branding, webhook origin and store details, then request review. |
| Asaan Pay | Require approved Raast merchant access, rotated private credentials and documented unique order status, signature, amount, replay and reversal semantics. Never credit a screenshot or a return URL. |
| Play | No Play registration, app signing certificate, products, license testers or Android Publisher grant. Do not enable paid checkout or release publicly. |
| Physical | Connect an authorized phone. Verify clean install and upgrade, account flows, offline queue after restart, touch corners, multitouch, display exit, denial and recovery of permissions, microphone, camera, scanner, report sharing, TalkBack and low-memory restart. Use disposable accounts only for deletion. |
