# Google sign-in

The Google Cloud project `phoneproof-pk` has a Web client named **PhoneProof Backend** and an Android client named **PhoneProof Android QA**. The QA client is registered for `pk.phoneproof.app.verification` and certificate SHA-1 `6E:BA:8C:D4:47:FA:D3:0C:FF:62:13:38:CB:FB:0A:57:55:7C:69:2C`.

Set `GOOGLE_WEB_CLIENT_ID` in the backend environment to the Web client’s public ID.

```dotenv
GOOGLE_WEB_CLIENT_ID=522891808806-hct7f67obi2ji8sjsfkuko16075r7vcg.apps.googleusercontent.com
```

Apply `alembic upgrade head` before starting the API. The USB demo helper applies migrations and reads `backend/.env`. Check `GET /api/v1/auth/capabilities` for `google_sign_in_available`.

In the Android **Account** tab, **Continue with Google** opens the system account chooser. The API issues a five-minute, single-use challenge and verifies the Google ID token before creating a PhoneProof session. A returning Google user is identified by Google's stable subject ID. An existing password account must confirm its password to link Google and retain its reports. Administrator accounts continue to use the administrator sign-in flow. Google-only accounts use Google's account recovery.

For a release build, register a separate Android client for `pk.phoneproof.app` and its distribution signing certificate. With Play App Signing, use the app-signing SHA-1 from Play Console. Build the app with the deployed HTTPS API URL in `-PapiBaseUrl`. The USB QA build also accepts an explicit loopback demo URL. Manage clients in [Google Cloud](https://console.cloud.google.com/auth/clients?project=phoneproof-pk).

## Console check on 15 December 2026

The PhoneProof Backend web client includes the exact Northflank JavaScript origin. The hosted options endpoint returns google_enabled. Audience is External / Testing. Branding uses PhoneProof and the owner support email. Home, privacy and terms links were blank. Render was the listed authorized domain. No scopes appeared in the three Data access tables. Finish verified domain branding before production. Do not publish consent without review.

| Android client | Package | SHA-1 |
| --- | --- | --- |
| PhoneProof Direct | pk.phoneproof.app.direct | B6:46:A0:F1:1B:7A:DC:13:2B:4F:37:46:6A:DE:DD:CD:33:87:F9:B1 |
| PhoneProof Local Release | pk.phoneproof.app | A2:0B:26:FE:AE:A1:70:AA:4F:38:ED:3A:7C:60:0C:2E:02:2D:74:EA |

Google confirmed both creations in phoneproof-pk. Keep the existing QA clients. After enrolling in Play App Signing, register another client with the Play app-signing SHA-1. Test the Play-installed build separately.
