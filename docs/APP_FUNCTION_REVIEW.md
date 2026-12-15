# PhoneProof app function review

14 December 2026 · Android inspection workflow and additive diagnostic roadmap

PhoneProof records observations about a used Android phone, keeps inspections and reports on the device, and synchronizes them to the account backend. A second phone can collect photo evidence, a shop can receive an inspection with consent, and the backend can publish a scored report with QR verification. Inspectors perform the visual and physical checks that Android cannot measure reliably. The user, shop and admin portals support those workflows through the shared backend.

The registry contains 376 definitions, including 326 enabled templates and 61 weighted functional checks. The 50 disabled definitions remain disabled. Camera templates expand per exposed camera. The [workflow inventory](diagnostic-workflow-inventory.md) lists each existing definition and the activity behind it.

## Findings in priority order

| Priority | Workflow | Finding and improvement |
|---|---|---|
| P0 | Touchscreen | The input callback redrew the grid but never advanced the stage. Back opened controls or changed screens, and “Skip remaining” marked observed criteria skipped. The repair opens the review automatically on release after complete accessible coverage and two-finger input. Back stores measured outcomes and a local checkpoint for unfinished traces. Explicit review still allows recording a physical fault. |
| P1 | Inspect and resume | `InspectionStages` uses the presence of results to count a stage as reviewed. This can move the primary action past unresolved findings. Touchscreen drafts now remain in progress. Apply the same distinction to other stages and show the first actionable reason, such as a missing permission or an inconclusive observation. |
| P1 | Display patterns | `DisplayInspection` uses fullscreen patterns and inspector confirmation. Give the inspector a short one-line prompt before each group and make it possible to flag a defect while the relevant pattern is visible. Retain pattern-specific evidence. Render time cannot determine dead pixels, burn-in or backlight uniformity. |
| P1 | Hardware and sensor checks | Shared sound, storage and sensor operations already return independent results. Some inconclusive outcomes are hard to act on. Give a context-specific retry cue, such as rotating the phone or unplugging headphones, and distinguish a missing accessory from a failed measurement. |
| P1 | Local storage and sync | `SyncWorker` keeps unacknowledged attempts and checks the exact server acknowledgement IDs. Permanent HTTP rejections need a clear association with the affected inspection and a reason. This release changes sync writes to update only sync fields so a background sync cannot overwrite a newly saved touch checkpoint. Add coverage for intermittent connections during uploads and account/server changes with pending inspections. |
| P1 | Report and QR | Inspection evidence, local reports and finalized cloud reports have different states. Put the local draft and the published verification link next to explicit state labels and make the remaining steps visible when publication cannot proceed. Verify the complete two-phone journey on two devices, including an actual scan of the generated PDF QR. |
| P2 | Account, portals and payments | Android and browser sign-in use separate Google client settings. Verify both channels on the deployed environment with a test account, password recovery inbox delivery and a sandbox purchase. Show pending payment, a verified purchase and a credit balance as independent states. This review did not retest those hosted workflows. |
| P2 | Advanced interpretation | `AdvancedObservations` and the expert rules can expose useful evidence that users seldom see. Show the result, observed conditions and the reason for any confidence limit before showing raw telemetry. Version and field-validate scoring changes with reference phones. |

## Fifteen new diagnostic criteria

These are distinct proposals for new definitions. They fit existing stages or optional advanced workflows. The first increment should cover USB transfer integrity, wired charging recovery, camera recording integrity and audio route recovery. Capture evidence with model and Android version, and collect field baselines before assigning weights.

| # | Proposed criterion | What PhoneProof could actually verify |
|---:|---|---|
| 1 | USB accessory re-enumeration | A known accessory disappears and returns when deliberately unplugged and reconnected. Requires a compatible USB host phone and test accessory. [Android USB host](https://developer.android.com/develop/connectivity/usb/host) |
| 2 | USB transfer integrity | A paired test accessory returns the exact test payload after a real transfer. Requires a controlled accessory and USB permission. [Android USB host](https://developer.android.com/develop/connectivity/usb/host) |
| 3 | Wired charging recovery | Charging state recovers within a recorded interval after a controlled reconnect. Requires a known charger and cable. [Android BatteryManager](https://developer.android.com/reference/android/os/BatteryManager) |
| 4 | Bluetooth LE data exchange | Discover a known peripheral, connect and confirm an echoed GATT value. Requires a test peripheral and Bluetooth permission. |
| 5 | Wi-Fi traffic loss under load | Count failures in a bounded series of requests to a controlled local endpoint. Require a known network and record the conditions with the result. |
| 6 | Network failover | Measure whether an app-owned session reconnects after the tester changes transport. Requires two available transports and a reachable endpoint. |
| 7 | Camera video recording integrity | Record a short clip per supported lens, then decode it and validate the video track and timestamps. |
| 8 | Camera capture recovery | Time recovery after backgrounding a preview, then confirm a fresh frame and successful capture. |
| 9 | Audio output route recovery | Observe a controlled headset attach/detach and confirm the app can reopen the requested route. The inspector confirms sound. |
| 10 | Video playback and decoder stability | Decode a bundled known video and measure frame output during a bounded playback run. |
| 11 | App-private storage write/read throughput | Time a quota-limited, checksum-verified local batch with the test size and caching conditions recorded. |
| 12 | Sustained workload behavior | Repeat a bounded fixed workload and record timing and system thermal status, stopping early when thermal status rises. [Android PowerManager](https://developer.android.com/reference/android/os/PowerManager) |
| 13 | Notification delivery | With permission, post a local notification and ask the inspector to confirm appearance. Record blocked notification settings separately. |
| 14 | Bluetooth external microphone capture | During a supported headset route, collect real PCM samples and confirm the selected input route stayed active. Requires a test headset. |
| 15 | Accelerometer orientation consistency | Guide the user through opposite stationary orientations and compare the observed gravity-axis direction and magnitude across positions. |

NFC tag reading, camera autofocus transitions, Wi-Fi reconnect, stationary touchscreen noise and Play Integrity already have registry entries. Validate improvements to those entries separately from adding the 15 above. Battery capacity, component authenticity, liquid damage and panel calibration need independent equipment or trusted manufacturer evidence.

## Touchscreen acceptance

1. Trace a few tiles, press Back, and confirm the stages show **Progress saved · resume**. Reopen the app and confirm the same tiles remain covered.
2. Cover all accessible tiles, including edges and corners. With the grid complete, hold two separated fingers for about a second and lift them. The app should open **Touch observations** on its own.
3. Save and confirm the stage returns to the inspection. Check **Results & evidence** for measured multi-touch, coverage and unperformed gestures. Repeat with a deliberately omitted corner and check that grid coverage remains unverified.
4. Repeat a partial run offline, rotate the device, and exercise gesture navigation and three-button navigation on different phones. A different usable screen geometry requires fresh coverage.
