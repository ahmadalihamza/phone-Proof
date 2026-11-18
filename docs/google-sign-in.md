# Google sign-in

The Google Cloud project `phoneproof-pk` has a Web client named **PhoneProof Backend** and an Android client named **PhoneProof Android QA**. The QA client is registered for `pk.phoneproof.app.verification` and certificate SHA-1 `6E:BA:8C:D4:47:FA:D3:0C:FF:62:13:38:CB:FB:0A:57:55:7C:69:2C`.

Set `GOOGLE_WEB_CLIENT_ID` in the backend environment to the Web client’s public ID.

```dotenv
GOOGLE_WEB_CLIENT_ID=522891808806-hct7f67obi2ji8sjsfkuko16075r7vcg.apps.googleusercontent.com
```

Apply `alembic upgrade head` before starting the API. The USB demo helper applies migrations and reads `backend/.env`. Check `GET /api/v1/auth/capabilities` for `google_sign_in_available`.

In the Android **Account** tab, **Continue with Google** opens the system account chooser. The API issues a five-minute, single-use challenge and verifies the Google ID token before creating a PhoneProof session. A returning Google user is identified by Google's stable subject ID. An existing password account must confirm its password to link Google and retain its reports. Administrator accounts continue to use the administrator sign-in flow. Google-only accounts use Google's account recovery.

For a release build, register a separate Android client for `pk.phoneproof.app` and its distribution signing certificate. With Play App Signing, use the app-signing SHA-1 from Play Console. Build the app with the deployed HTTPS API URL in `-PapiBaseUrl`. The USB QA build also accepts an explicit loopback demo URL. Manage clients in [Google Cloud](https://console.cloud.google.com/auth/clients?project=phoneproof-pk).
