# Phone E2E checks (Android 17 / API 37)

This runs the mvpsync checks that can be seen on a phone, on a real phone, over adb. It was written for a Samsung Galaxy S24 on Android 17, but works on any phone running API 37 or newer.

It installs three builds of the demo app in [`demo-apps/phone-cases`](../demo-apps/phone-cases), one screen per check:

- **before:** the app as written, targeting API 35.
- **bumped:** only `targetSdk` and `compileSdk` raised to 37 (`mvpsync fix --only SDK-001,SDK-002`).
- **fixed:** after `mvpsync fix --target-sdk 37`.

For each check the script opens the screen, presses Back or Home if the check needs it, reads the one line the screen writes to logcat, and takes a screenshot. A check is **Confirmed** when the before build keeps the old behaviour, the bumped build shows the Android 17 change, and the fixed build behaves as mvpsync says it should.

## What the script does on your phone

- Installs `com.example.phonecases`, and uninstalls it at the end (keep it with `-KeepApp`).
- Grants that app `READ_CONTACTS`. The contacts check only asks whether a column exists. No contact is read or logged.
- Presses Back and Home, and turns its own cutout screen to landscape.
- Saves one screenshot at a time to `/data/local/tmp` and deletes it after copying it to your PC.

It changes no phone setting, clears no logs and needs no root.

## Run it on Windows

You need adb on your PATH (`adb devices` lists the phone) and USB debugging on.

1. Get the three APKs. Open the latest **phone-e2e** run under the repo's Actions tab, download the `phone-e2e-apks` artifact and unzip it, for example to `C:\phone-e2e\apks`. It holds `before.apk`, `bumped.apk` and `fixed.apk`.
2. Unlock the phone, connect it to Wi-Fi (the local network check needs a router), and set the screen timeout to a few minutes.
3. From the repo folder, in PowerShell:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\e2e\run-phone-e2e.ps1 -ApkDir C:\phone-e2e\apks
```

4. Press Enter when asked. A run takes about two minutes. Leave the phone alone while the screens open and close.

The report lands in a new `phone-e2e-<date>` folder: `report.md`, `results.json` and `screenshots\`.

Useful options:

| Option | What it does |
|---|---|
| `-Serial R5CX...` | Picks the phone when more than one device is connected. |
| `-Cases PB-001,NET-001` | Runs only these checks. |
| `-Variants before,bumped` | Runs only some builds. |
| `-Build` | Builds the APKs itself instead of `-ApkDir`. Needs Python with `pip install -e .`, JDK 21, the Android SDK and Gradle 9.7 on PATH. |
| `-KeepApp` | Leaves the demo app installed. |
| `-FailOnMismatch` | Exits with code 1 when a check isn't confirmed. |
| `-NoPrompt` | Starts without waiting for Enter. |

It runs in Windows PowerShell 5.1 and in PowerShell 7, and on macOS or Linux with `pwsh`.

## Reading the report

| Verdict | Meaning |
|---|---|
| Confirmed | All three builds behaved as the recipe says. |
| Not confirmed | A build showed the opposite behaviour. Worth a closer look: either the recipe or the phone's Android build differs from what Google documents. |
| Inconclusive | The screen gave no answer, or one that can't be judged (for example no Wi-Fi for the network check, or a phone with no cutout). |
| Needs newer Android | The phone runs an API level below the change. |

## The 35 checks

12 are automated, 2 are judged from the screenshots, 9 need a person, and 12 can't be tested on a phone. The list lives in [`scripts/e2e/cases.json`](../scripts/e2e/cases.json), and `tests/test_phone_cases.py` fails if a recipe is added without a case.

### Automated

| Check | What changes | What to look for |
|---|---|---|
| `SDK-001` | The installed app reports the target SDK the build should have. | dumpsys package shows targetSdk=35 for before, 37 for bumped and fixed. |
| `E2E-010` | The title sits under the status bar, or the bottom button under the navigation bar. | Bumped: the title runs under the clock and the button touches the gesture bar. Fixed: both clear, like before. |
| `E2E-020` | The theme's edge-to-edge opt-out stops working, so the same screen goes edge-to-edge. | Read from the E2E-010 screen: before keeps the old look only because of the opt-out. |
| `E2E-013` | The 'never' cutout mode is treated as 'always', so the label runs under the camera cutout in landscape. | Landscape screenshot: bumped shows the blue label reaching the camera hole. There is no automatic fix, so fixed is recorded but not judged. |
| `PB-001` | onBackPressed() is no longer called when the user goes back. | Before: Back is caught and the screen stays. Bumped: the screen closes. |
| `PB-002` | onKeyDown() no longer gets KEYCODE_BACK. | Before: Back is caught and the screen stays. Bumped: the screen closes. |
| `PB-003` | The manifest opt-out still keeps onBackPressed() working on API 36 and 37. | All three builds catch Back. This confirms the opt-out is still honoured, so the finding stays low severity. |
| `TXT-001` | elegantTextHeight=false is ignored, so tall scripts get the taller line height. | Before: the two Burmese lines have different heights. Bumped: the same height. |
| `MQ-001` | Reflection on MessageQueue.mMessages stops working with the new MessageQueue. | Logcat only. On the old queue the hack reads the pending message list. On the new one the field is still there but stays empty, so the hack silently reads nothing. |
| `REF-001` | Writing a static final field by reflection throws. | Logcat only. |
| `NET-001` | Connections to the Wi-Fi router fail without ACCESS_LOCAL_NETWORK. | Needs the phone on Wi-Fi. Before: the router answers or refuses at once. Bumped: the connection is blocked or never answered. |
| `CP2-001` | The contacts Data view no longer has the account columns. | Only checks whether the column exists. No contact is read. |

### From the screenshots

The script takes these screenshots, but a person judges them, because the difference is a colour, not a position.

| Check | What changes | What to look for |
|---|---|---|
| `E2E-011` | Window.setStatusBarColor() does nothing on an edge-to-edge screen. | Compare the status bar in the three insets screenshots. Before: a dark blue bar above the green title. Bumped: the bar is see-through and the green title runs under it. Fixed: the call is gone and the bar shows the white screen behind it, with a dark clock and icons. |
| `E2E-012` | statusBarColor and navigationBarColor in the theme do nothing on an edge-to-edge screen. | Same screenshots as E2E-011. mvpsync fix leaves these theme lines on purpose, for older phones. |

### Need a person

These can be seen on a phone, but need something the script can't or shouldn't do. Only AUD-001 has a screen in the demo app.

| Check | Why it isn't automated | How to check it by hand |
|---|---|---|
| `AUD-001` | On the API 37 emulator the target SDK made no difference: a background focus request was granted for every build after 3 seconds and refused for every build after 10. The demo app keeps its AudioActivity for a hand check. | Play audio from the app (or a build of your own app), press Home, start playback again from a notification or timer, and compare the before and bumped builds. |
| `SMS-001` | Needs a real SMS with a one-time code, sent from another phone. | Install an app that reads SMS codes, send yourself a code, and check it is held back. |
| `FGS-001` | The limit is 6 hours. Shortening it needs a device_config change, which this script won't make on your phone. | Android's docs give an adb device_config command that shortens the timeout for testing. Run it only if you're happy to change that setting, and reset it afterwards. |
| `FGS-002` | Needs a reboot, and BOOT_COMPLETED can't be sent from adb on a retail phone. | Install an app with the receiver, reboot, and check the foreground service doesn't start. |
| `HLT-001` | The new health permissions show a system dialog that needs a person to read and answer. | Request BODY_SENSORS from an API 36 build and check which permission dialog appears. |
| `BAL-001` | Needs a notification or widget tap that starts an activity from the background. | Tap a notification whose PendingIntent uses MODE_BACKGROUND_ACTIVITY_START_ALLOWED and check the activity still opens. |
| `WID-001` | Needs a home screen widget placed by hand. | Add the app's widget and check large-bitmap updates still show. |
| `BT-001` | Needs a paired Bluetooth Classic device. | Connect over RFCOMM, switch the other device off, and check the read loop ends. |
| `NSC-001` | Needs a server whose certificate isn't in the public CT logs, such as a private CA. | Point the app at that server and check the TLS connection fails. |

### Not tested on a phone

| Check | Why |
|---|---|
| `SDK-002` | Compile SDK only matters at build time. The build step checks it. |
| `LS-001` | Large screens only (600dp and wider). Needs a tablet or foldable. The tablet emulator in demo-verify covers it. |
| `LS-002` | Large screens only. Needs a tablet or foldable. |
| `LS-003` | Large screens only. Needs a tablet or foldable. |
| `LS-010` | Large screens only. Needs a tablet or foldable. |
| `CC-001` | Content capture has no visible effect. It only shows up in the system's capture service. |
| `DCL-001` | Phone-testable in principle, but needs native code in the demo app. Not in this PR. |
| `CAP-010` | Phone-testable, but needs a Capacitor or Cordova demo app. Not in this PR. |
| `FL-010` | Phone-testable, but needs a Flutter demo app. Not in this PR. |
| `FL-011` | Phone-testable, but needs a Flutter demo app. Not in this PR. |
| `RN-010` | Phone-testable, but needs a React Native demo app. Not in this PR. |
| `RN-011` | Phone-testable, but needs a React Native demo app. Not in this PR. |

## On a Galaxy S24 FE

On a Galaxy S24 FE with Android 17, all 12 automated checks were confirmed. The screenshots also showed two problems in the fixed build that the checks don't cover, and `mvpsync fix` now handles both. The notification icons are painted out in these images.

The clock and status icons were white on a white bar:

![Status bar: before, old mvpsync fix, mvpsync fix now](demo/s24fe-status-bar.png)

A screen whose root view has its own padding lost its margins:

![Margins: before, old mvpsync fix, mvpsync fix now](demo/s24fe-margins.png)

## In CI

The `phone-e2e` workflow builds and lints the three APKs, uploads them as `phone-e2e-apks`, then runs the same script with `pwsh` on an API 37 Pixel 7 emulator and puts `report.md` in the job summary. An emulator is not a phone: it has no Wi-Fi router, no camera cutout and a generic Android build, so a check can come out differently there. On the emulator all 12 automated checks were confirmed: the local network check passes because the emulator's gateway refuses at once for the API 35 build and never answers for the API 37 builds. The S24 run is the one that counts.
