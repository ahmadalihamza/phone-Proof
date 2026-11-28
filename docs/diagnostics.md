# Diagnostics and evidence

The engine dispatches registered handlers, applies API/capability/permission gates, bounds observation windows and records timestamps. Platform exceptions become an explained inaccessible/inconclusive state; there is no random result path. A disabled implementation is shown only as disabled/not tested.

Automatic observations include device/build/RAM/storage information, declared display modes, battery broadcast/properties, sensor metadata, Camera2 lens metadata, network state, connected audio/USB metadata, thermal APIs, Android Keystore round trips and bounded filesystem/database/compute operations. Information is deliberately excluded from functional scoring.

Interactive checks include display patterns and app-window brightness, a 6×8 touch grid, edge/corner/gesture/pointer observations, per-camera CameraX preview/capture, torch and tone playback with human confirmation, real AudioRecord samples, sensor events, charger transitions, BLE advertisements, fresh GPS fixes, volume/back input, vibration and BiometricPrompt authentication.

Only fresh events or successful operations justify automatic PASS. A quiet microphone, stationary sensor, missing BLE advertisement or indoor GPS timeout is inconclusive. Permission denial is NOT_ACCESSIBLE; optional hardware absence is NOT_SUPPORTED. Android battery current/counter sentinels are inaccessible. Battery health is the platform enum, not a percent or authenticity claim. Thermal headroom NaN is not interpreted as healthy. Storage tests use a 256 KiB private file and delete it in finally. CPU/memory operations are deliberately small. Raw audio and location coordinates are not retained.

Touch coverage describes the app interaction surface; system gesture/navigation insets are excluded. Position RMS includes finger movement and is not a laboratory jitter or sampling-rate measurement. CameraX may not expose every Camera2 physical lens for independent capture; an inaccessible initialization remains inconclusive and must be validated on actual phones. Metadata enumerates physical camera relationships separately.

See diagnostic-registry.md for every definition and limitation. ENABLED means executable code exists; it does not mean the check was exercised on a physical device in this workspace.
# Quick review and graphics evidence

Quick review presents the self-checks and guided display, touch, audio and controls first. It can save a partial local report. Switch to Comprehensive on the same inspection to continue the full workflow. Both routes retain the original diagnostic IDs, individual evidence and scoring contract.

The ABI details can include a supplemental graphics observation from a 16 × 16 offscreen OpenGL ES surface. On a compatible device the app alternates RGBA clear colors and checks a one-pixel readback. It records the renderer, driver version and mean clear/readback time from four observations following a warm-up. This is a narrow runtime compatibility result. The ABI check retains its original result. No display pixels or GPU lifespan are evaluated. CPU and graphics probes defer below 10% battery or during severe Android thermal pressure. [EGL14](https://developer.android.com/reference/android/opengl/EGL14) · [GLES20](https://developer.android.com/reference/android/opengl/GLES20)

The shared backend compares allowable capability flags with `contracts/reference-specs.json`. Catalog v1 covers only the Pixel 8 with the `shiba` identifier. Unknown models and missing fields have explicit states. A possible difference concerns reported availability and never changes a diagnostic result or the score. Signed reports retain the catalog version. [Google Pixel specifications](https://support.google.com/pixelphone/answer/7158570?hl=en) · [Google device identifiers](https://developers.google.com/android/drivers/)
