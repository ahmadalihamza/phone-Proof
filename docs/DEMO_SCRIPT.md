# PhoneProof demonstration

## Prepare

For a USB demo on Windows, start the API and create the first administrator in a separate local state directory. Replace `ADB_SERIAL` with the device listed by `adb devices`. Omit `--provision-admin` on subsequent starts.

```powershell
.venv/Scripts/python.exe tools/run_demo_backend.py --serial ADB_SERIAL --state-dir runtime/platform-demo --sandbox-payments --provision-admin admin@example.com
```

1. For a manually hosted demo, start the API with a migrated development database. Set `DEVELOPMENT_PAYMENTS=true` only in the isolated demonstration environment. Set `PUBLIC_REPORT_BASE_URL` to a URL reachable by the phone that will scan the final QR.
2. Enrol the administrator TOTP secret privately. For manual setup run `python -m app.provision_admin admin@example.com` from the backend directory. Open `/admin` and `/shop` in separate browser profiles so each keeps its own session.
3. Install the QA application and set the API address in Account → Connection. Use the Android API address printed by the USB launcher. For manual USB setup on port 8000 use `adb reverse tcp:8000 tcp:8000` and `http://127.0.0.1:8000/api/v1/`. For two phones, give them both access to the same approved LAN staging address.
4. Open the app and sign in. Use Google only in an environment and build registered for that OAuth client. Email/password accounts use the same shared backend.

## Present

1. Start an inspection. Show Device self-checks, one genuinely observed result, and the difference between a Quick review and Comprehensive stages.
2. Open the shop dashboard. Create a shop account and submit its name and city. Show the pending state. In the administrator dashboard, approve the application. Refresh the shop status.
3. Buy Business Basic in the development sandbox. Show the credit entry and balance of 100.
4. Open New inspection in the shop dashboard. Create the invitation. In Android open the inspection menu, select Share with a shop, scan the QR or enter the code, review the shop name and consent. Open the shop's session and show the actual check result.
5. Complete the required functional inspections and the paired photo review. In the shop session, refresh results and issue the report. Compare the signed report ID on Android, in the shop dashboard and in the administrator's inspection view. Show the resulting shop balance of 99.
6. Download the PDF twice. Scan the report QR. Check the live verification status and match the report ID. To demonstrate revocation, use a disposable report and enter a reason in the administrator dashboard.
7. Show the coverage percentage, critical failures and the inspection time. Explain that measured checks, OS-reported information and manual observations are recorded separately.

## Physical checks

- Verify wide, black, white, RGB and grayscale patterns across the available display. Use the touchscreen flow to include the accessible perimeter, corners and multi-touch. Test gesture and three-button navigation if available.
- Try the invitation with camera permission denied and enter the code manually. Decline an invitation and try the code again. Withdraw consent before issuing a report and check that the shop can no longer open the results.
- Turn off connectivity with a draft, run a safe self-check, close and reopen the app and reconnect. Verify that the same result is acknowledged once. Test runtime permission denial and an unavailable optional sensor.
- Complete the photo workflow with a second phone. Check camera focus, microphone, speaker, vibration, buttons and other subjective checks by direct physical observation.
- Run the graphics observation on compatible devices and inspect the recorded renderer and readback result. An emulator can check code paths. Record actual make, model and Android API for hardware results.
