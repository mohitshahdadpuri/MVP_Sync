---
name: android-target-sdk-upgrade
description: Upgrade an Android app to a new target SDK (API 35, 36 or 37) without breaking it. Use when asked to raise targetSdk or compileSdk, clear Play Console target API warnings, fix edge-to-edge, predictive back, large-screen orientation or other behaviour changes, or check an app or a whole portfolio of apps for upgrade gaps. Works for XML views, Jetpack Compose, React Native, Expo, Flutter, Capacitor and Cordova apps.
---

# Android target SDK upgrade

This skill finds what breaks when an app raises its target SDK, fixes it, and
proves the fix with a build and screenshots. Every check comes from the
mvpsync recipes; `references/checks.md` lists all of them with the patterns
that reveal each one and how to fix it.

## 1. Scan

Prefer the scanner, because it reads build files the way Gradle does
(version catalogs, convention plugins, `apply from` scripts, `buildSrc`
constants):

```sh
pip install "git+https://github.com/mohitshahdadpuri/MVP_Sync"
mvpsync scan path/to/app-or-portfolio --target-sdk 37 --out reports
```

Read `reports/report.json`. Each finding has an id, severity, whether it
already affects users or starts when the target is raised, the files and
lines that matched, and the fix.

If you can't install it, do the scan by hand: find the target, compile and
min SDK of each app module, work out the app type (section 3), then search
the code for each check in `references/checks.md` that applies to that type
and target level. Skip test source sets (`src/test*`, `src/androidTest*`),
test helper modules, import lines and comments.

## 2. Plan

- One pull request per app. Keep each PR to the upgrade: no unrelated
  refactors, formatting changes or dependency bumps.
- Order: SDK-002 (compile SDK, plus the Android Gradle Plugin version it
  needs), then SDK-001 (target SDK), then high-severity gaps, then the rest.
- Findings marked `review` are pattern matches that need judgment. Read the
  code before changing it, and list in the PR the ones you left alone and why.
- If a fix needs a product decision (for example, a game that must stay in
  landscape on tablets), stop and ask instead of guessing.

## 3. Fix, by app type

Find the type from the build: Compose (`buildFeatures { compose = true }` or
the Compose compiler plugin), XML views (`res/layout` files), React Native or
Expo (`package.json` with `react-native`/`expo`, Android build in `android/`),
Flutter (`pubspec.yaml`), Capacitor (`capacitor.config.*`), Cordova
(`config.xml`).

**Edge-to-edge (API 35, opt-out removed at 36).** Content now draws behind
the status and navigation bars.
- Compose: call `enableEdgeToEdge()` in `onCreate`, and pad with
  `WindowInsets.safeDrawing` / `Modifier.safeDrawingPadding()` or the
  `Scaffold` content padding.
- XML views: `ViewCompat.setOnApplyWindowInsetsListener` on the root or the
  scrolling view and apply `WindowInsetsCompat.Type.systemBars()` (and
  `displayCutout()`) as padding. Use `clipToPadding="false"` on lists.
- React Native / Expo: wrap screens with `react-native-safe-area-context`
  (`SafeAreaProvider`, `useSafeAreaInsets`). `StatusBar backgroundColor` and
  `translucent` no longer have an effect.
- Flutter: wrap content in `SafeArea` or read `MediaQuery.paddingOf`. Bar
  colours set with `SystemUiOverlayStyle` are ignored.
- Capacitor / Cordova: add `viewport-fit=cover` to the viewport meta tag and
  pad with `env(safe-area-inset-top)` and friends in CSS.
- Remove `windowOptOutEdgeToEdgeEnforcement`; it stops working at API 36.
- `setStatusBarColor`, `setNavigationBarColor` and the matching theme items
  do nothing at API 35+. Delete them, or draw a background behind the bar
  area instead.

**Predictive back (API 36).** `onBackPressed()` is no longer called and
`KEYCODE_BACK` is no longer dispatched. Move the logic to
`onBackPressedDispatcher.addCallback(...)` (or `BackHandler` in Compose).
Don't leave `android:enableOnBackInvokedCallback="false"` as a fix.

**Large screens (API 36).** On screens 600dp and wider, orientation locks,
`resizeableActivity="false"` and aspect-ratio limits are ignored. Remove
them and make the layouts work in both orientations, saving UI state across
rotation. Games (`android:appCategory="game"`) are exempt.

**API 37 changes.** Local network access, SMS access, background audio,
background activity starts, static final field writes, Message queue,
dynamic code loading, contacts, certificate transparency, widget bitmaps,
Bluetooth and others are listed in `references/checks.md`. Most are
`review`: confirm the code path is affected before changing it.

**Foreground services (API 35).** `dataSync` services time out after six
hours a day; override `Service.onTimeout(int, int)` and stop the service.
Services started from `BOOT_COMPLETED` can't use the restricted types.

## 4. Verify

A fix isn't done until it's shown to work:

1. Build: `./gradlew assembleDebug` and `./gradlew lint` (or the
   framework's build: `npx expo prebuild` then Gradle, `flutter build apk`,
   `npx cap sync android` then Gradle). Both must pass.
2. Run the app's own tests if it has any.
3. Screenshots before and after on an emulator at the new API level, on a
   phone and on a tablet or foldable size. Check that nothing sits under the
   status bar, navigation bar or display cutout, back works, and rotation on
   the tablet keeps state.
4. Rerun the scan. The fixed findings should be gone.

## 5. Write the pull request

- **Before:** what users saw or would see at the new target (with the
  before screenshots).
- **After:** what they see now (with the after screenshots).
- The findings fixed, by id, and the ones left for review with the reason.
- Build, lint and test results.

Never skip, disable or delete a test or a lint check to make the build pass.
