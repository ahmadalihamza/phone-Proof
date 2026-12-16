# Publish PhoneProof PK

Keep the initial Play release free. A staging build is for internal validation only.

1. Read [Google’s account requirements](https://support.google.com/googleplay/android-developer/answer/6112435). Register only when the owner authorizes the fee.
2. Choose the actual developer type and complete identity, contact and device verification.
3. Secure the developer account and save recovery methods privately.
4. Create an app named PhoneProof PK, choose English, app and free. Review the declarations personally.
5. Reserve pk.phoneproof.app with the first upload. Never upload pk.phoneproof.app.direct or a QA application.
6. Enroll in Play App Signing and keep the upload key under owner control.
7. In App integrity, record the Play app-signing certificate SHA-1 and SHA-256.
8. In [Google Cloud](https://console.cloud.google.com/auth/clients?project=phoneproof-pk), add the Play certificate for pk.phoneproof.app.
9. Verify the production domain and add its exact HTTPS origin to the web client. Complete branding, policy URLs and audience verification.
10. Provision isolated production PostgreSQL, Redis, private evidence storage, signing, mail and restore-tested backups. Confirm that sandbox keys are absent.
11. Deploy the backend and check liveness, dependency readiness, authentication, recovery and Google sign-in from each portal.
12. Confirm the public site, privacy, support, terms and account deletion routes from a signed-out browser.
13. Run the diagnostic inventory guard, Android unit and connected tests, API suite, real PostgreSQL and object storage tests.
14. Confirm no alternative billing calls, direct APK links or IMEI capture in the Play build. Test exhausted allowances offline.
15. Increment versionCode for each upload. Point apiBaseUrl at the production HTTPS /api/v1/ endpoint. Use only the upload signing environment.
16. Build :app:bundleRelease. Verify signing, bundletool validation, ABI coverage and [16 KB compatibility](https://developer.android.com/guide/practices/page-sizes).
17. Enter listing copy and support email from [the listing draft](play/listing.md). Select Tools if still accurate.
18. Upload icon and feature graphic. Retake screenshots on the final build. Check for personal data and stale controls.
19. Complete App access with a dedicated functional reviewer account in the private Console form. Test it without owner intervention.
20. Confirm ads, content rating, target audience, financial features and permissions against the final artifact.
21. Complete Data safety after a final network and SDK audit. Check [deletion requirements](https://support.google.com/googleplay/android-developer/answer/13327111) and test both entry points.
22. Create an internal test release. Upload the signed production candidate and review pre-launch findings.
23. Install from Play and repeat login, offline, inspection, sync, sharing, PDF verification, deletion, upgrade and crash checks.
24. Invite consenting testers by private opt-in link. Track opt-in dates, versions, devices, issues and fixes without publishing emails.
25. For affected new personal accounts, run [closed testing](https://support.google.com/googleplay/android-developer/answer/14151465) with at least 12 continuously opted-in testers for 14 days. Check Console for account-specific requirements.
26. Resolve failures and document meaningful feedback, engagement and the changes made.
27. Apply for production access when eligible. Answer using real testing evidence.
28. Select supported countries, confirm availability and review all changes before submitting.
29. Once approved, monitor Android vitals, server errors, sync backlog and mail delivery. Halt rollout when available if failures rise.
30. Recover using the last compatible backend and a corrected bundle with higher versionCode. Keep previous signing identities and historical report verification intact.
