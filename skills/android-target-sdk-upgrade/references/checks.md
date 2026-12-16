# Checks reference

Generated from the mvpsync 0.1.0 recipes; don't edit by hand. Regenerate with `mvpsync skill --out <folder>`.

A check applies when the app's target SDK is at or above the level where the change starts, or will be once it's raised to the required level (default 37). Code patterns are regular expressions. Skip test source sets, test helper modules, import lines and comments when searching.

## SDK levels

### SDK-001: Target SDK is below the required level

- **Starts at:** any target. **Severity:** high. **Autofix:** yes.
- **Found when:**
  - the app's target SDK is below the required level

Google Play rejects app updates whose target SDK is below the yearly requirement.

**Fix:** Raise targetSdk to the required level, then work through the behaviour-change findings below, which only take effect once the target is raised.

Docs: https://developer.android.com/google/play/requirements/target-sdk

### SDK-002: Compile SDK is below the required level

- **Starts at:** any target. **Severity:** medium. **Autofix:** yes.
- **Found when:**
  - the app's compile SDK is below the required level

The new platform APIs and lint checks are only available when compiling against the new SDK.

**Fix:** Raise compileSdk to at least the required level. This may need a newer Android Gradle Plugin.

Docs: https://developer.android.com/build/releases/gradle-plugin

## API 35

### CAP-010: No safe-area insets in the web content

- **Starts at:** API 35. **Severity:** medium. **Autofix:** partial. **Needs review:** yes.
- **App types:** Capacitor, Cordova.
- **Found when:**
  - none of `safe-area-inset` or `SafeArea` or `ion-safe-area` appears in wrapper files

From API 35 the WebView is drawn edge-to-edge, so web content without safe-area padding slides under the system bars.

**Fix:** Pad the page with env(safe-area-inset-top) and friends, and add viewport-fit=cover to the viewport meta tag.

Docs: https://developer.mozilla.org/docs/Web/CSS/env

### E2E-010: No edge-to-edge or window insets handling found

- **Starts at:** API 35. **Severity:** high. **Autofix:** partial. **Needs review:** yes.
- **App types:** XML views, Compose, Compose + views, WebView, unknown.
- **Found when:**
  - none of `enableEdgeToEdge` or `setDecorFitsSystemWindows` or `setOnApplyWindowInsetsListener` or `WindowInsetsCompat` or `WindowInsets\b` or `fitsSystemWindows` or `windowInsetsPadding` or `safeDrawing` or `systemBarsPadding` or `statusBarsPadding` or `navigationBarsPadding` or `\bScaffold\s*\(` or `imePadding` or `consumeWindowInsets` or `safeContent` appears in code, layout, resource files

From API 35 every screen is drawn edge-to-edge, so content without insets handling slides under the status and navigation bars.

**Fix:** Call enableEdgeToEdge() and pad content with window insets (ViewCompat.setOnApplyWindowInsetsListener for views, Scaffold or windowInsetsPadding for Compose). For simple screens, android:fitsSystemWindows="true" on the root view is a quick fix.

Docs: https://developer.android.com/develop/ui/views/layout/edge-to-edge, https://developer.android.com/develop/ui/compose/layouts/insets

### E2E-011: Deprecated status or navigation bar colour calls

- **Starts at:** API 35. **Severity:** medium. **Autofix:** partial.
- **Found when:**
  - Kotlin or Java source matches `\.set(?:StatusBarColor|NavigationBarColor|NavigationBarDividerColor)\s*\(|\b(?:window|getWindow\(\))\.(?:statusBarColor|navigationBarColor|navigationBarDividerColor)\s*=`

Window.setStatusBarColor, setNavigationBarColor and setNavigationBarDividerColor do nothing on API 35 edge-to-edge screens, and Play Console flags them as deprecated edge-to-edge APIs.

**Fix:** Remove the calls and draw a background behind the bars with insets instead. Use WindowInsetsControllerCompat to set light or dark bar icons.

Docs: https://developer.android.com/about/versions/15/behavior-changes-15#edge-to-edge

### E2E-012: Deprecated bar colour attributes in themes

- **Starts at:** API 35. **Severity:** low. **Autofix:** partial.
- **Found when:**
  - a res/values file matches `name="android:(?:statusBarColor|navigationBarColor|navigationBarDividerColor)"`

android:statusBarColor, android:navigationBarColor and android:navigationBarDividerColor have no effect on API 35 edge-to-edge screens.

**Fix:** They do nothing from API 35 on. Remove them once every screen handles insets, or keep them for devices on Android 14 and lower, where they still set the bar colours.

Docs: https://developer.android.com/about/versions/15/behavior-changes-15#edge-to-edge

### E2E-013: Display cutout mode that API 35 overrides

- **Starts at:** API 35. **Severity:** low. **Autofix:** no.
- **Found when any of these:**
  - Kotlin or Java source matches `LAYOUT_IN_DISPLAY_CUTOUT_MODE_(?:SHORT_EDGES|NEVER|DEFAULT)\b`
  - a res/values file matches `windowLayoutInDisplayCutoutMode">\s*(?:shortEdges|never|default)`

On API 35 the shortEdges, never and default cutout modes are treated as always, so content can sit under a camera cutout.

**Fix:** Use LAYOUT_IN_DISPLAY_CUTOUT_MODE_ALWAYS and keep important content clear of the cutout with displayCutout insets.

Docs: https://developer.android.com/develop/ui/views/layout/display-cutout

### FGS-001: dataSync foreground service has a 6-hour daily limit

- **Starts at:** API 35. **Severity:** medium. **Autofix:** no.
- **Found when:**
  - AndroidManifest.xml matches `foregroundServiceType="[^"]*dataSync`
- **Not a problem when:**
  - Kotlin or Java source matches `\bfun\s+onTimeout\s*\(|\bvoid\s+onTimeout\s*\(`

From API 35 a dataSync foreground service may run for about 6 hours in each 24, then the system calls Service.onTimeout() and the app must stop it.

**Fix:** Implement Service.onTimeout(int, int) and stop the service there. Move long transfers to WorkManager or the user-initiated data transfer API.

Docs: https://developer.android.com/about/versions/15/behavior-changes-15#datasync-timeout

### FGS-002: BOOT_COMPLETED receiver with restricted foreground service types

- **Starts at:** API 35. **Severity:** medium. **Autofix:** no. **Needs review:** yes.
- **Found when all of these:**
  - AndroidManifest.xml matches `android\.intent\.action\.BOOT_COMPLETED`
  - AndroidManifest.xml matches `foregroundServiceType="[^"]*(?:dataSync|camera|mediaPlayback|phoneCall|mediaProjection|microphone)`

From API 35 a BOOT_COMPLETED receiver may not start dataSync, camera, mediaPlayback, phoneCall, mediaProjection or microphone foreground services. Doing so throws ForegroundServiceStartNotAllowedException.

**Fix:** Check whether the boot receiver starts one of these services. If it does, schedule the work with WorkManager instead.

Docs: https://developer.android.com/about/versions/15/behavior-changes-15#fgs-boot-completed

### FL-010: No safe-area handling in the Flutter code

- **Starts at:** API 35. **Severity:** medium. **Autofix:** partial. **Needs review:** yes.
- **App types:** Flutter.
- **Found when:**
  - none of `SafeArea\s*\(` or `MediaQuery\.(?:of\(context\)\.)?(?:padding|viewPadding)` or `paddingOf\(` or `viewPaddingOf\(` or `\bAppBar\s*\(` or `SliverAppBar\s*\(` appears in wrapper files

From API 35 Flutter apps are drawn edge-to-edge, so screens without SafeArea or AppBar padding slide under the system bars.

**Fix:** Wrap screen bodies in SafeArea, or use MediaQuery.paddingOf(context) for custom layouts.

Docs: https://docs.flutter.dev/release/breaking-changes/default-systemuimode-edge-to-edge

### FL-011: System bar colours set from Dart

- **Starts at:** API 35. **Severity:** low. **Autofix:** partial.
- **App types:** Flutter.
- **Found when:**
  - JS, TS, Dart or web source outside android/ matches `\b(?:statusBarColor|systemNavigationBarColor|systemNavigationBarDividerColor)\s*:`

statusBarColor and systemNavigationBarColor in SystemUiOverlayStyle map to deprecated window calls that do nothing on API 35.

**Fix:** Keep only the icon brightness settings and draw colours behind the bars inside the app.

Docs: https://docs.flutter.dev/release/breaking-changes/default-systemuimode-edge-to-edge

### RN-010: No safe-area handling in the React Native code

- **Starts at:** API 35. **Severity:** high. **Autofix:** partial. **Needs review:** yes.
- **App types:** React Native, Expo.
- **Found when:**
  - none of `SafeAreaView` or `SafeAreaProvider` or `useSafeAreaInsets` or `react-native-safe-area-context` or `react-native-edge-to-edge` appears in wrapper, package files

From API 35 the app is drawn edge-to-edge, so screens without safe-area padding slide under the status and navigation bars.

**Fix:** Wrap the app in SafeAreaProvider from react-native-safe-area-context and pad screens with useSafeAreaInsets or SafeAreaView. react-native-edge-to-edge sets the native side up.

Docs: https://github.com/AppAndFlow/react-native-safe-area-context, https://developer.android.com/develop/ui/views/layout/edge-to-edge

### RN-011: StatusBar background colour set from React Native

- **Starts at:** API 35. **Severity:** medium. **Autofix:** partial.
- **App types:** React Native, Expo.
- **Found when:**
  - JS, TS, Dart or web source outside android/ matches `StatusBar[^>]*\bbackgroundColor\s*=|StatusBar\.setBackgroundColor\s*\(`

StatusBar backgroundColor and StatusBar.setBackgroundColor call the deprecated Window.setStatusBarColor, which does nothing on API 35 and is flagged by Play Console.

**Fix:** Remove backgroundColor and draw a coloured view behind the status bar using the safe-area top inset.

Docs: https://reactnative.dev/docs/statusbar

## API 36

### E2E-020: Edge-to-edge opt-out stops working

- **Starts at:** API 36. **Severity:** high. **Autofix:** partial.
- **Found when:**
  - a res/values file matches `windowOptOutEdgeToEdgeEnforcement`

windowOptOutEdgeToEdgeEnforcement is ignored on Android 16 for apps targeting API 36, so screens that relied on it are drawn under the system bars.

**Fix:** Remove the attribute and handle window insets on every screen.

Docs: https://developer.android.com/about/versions/16/behavior-changes-16#edge-to-edge

### HLT-001: BODY_SENSORS permissions are replaced

- **Starts at:** API 36. **Severity:** medium. **Autofix:** no.
- **Found when:**
  - AndroidManifest.xml matches `android\.permission\.BODY_SENSORS`

For API 36, BODY_SENSORS and BODY_SENSORS_BACKGROUND are replaced by READ_HEART_RATE and READ_HEALTH_DATA_IN_BACKGROUND, and the app must show a privacy policy activity.

**Fix:** Request the new android.permission.health permissions and declare the privacy policy activity.

Docs: https://developer.android.com/about/versions/16/behavior-changes-16#health-fitness-permissions

### LS-001: Orientation lock is ignored on large screens

- **Starts at:** API 36. **Severity:** medium. **Autofix:** yes.
- **Found when any of these:**
  - manifest `<activity>/<activity-alias>` has `android:screenOrientation` set to any of `portrait`, `reversePortrait`, `sensorPortrait`, `userPortrait`, `landscape`, `reverseLandscape`, `sensorLandscape`, `userLandscape`
  - Kotlin or Java source matches `\bsetRequestedOrientation\s*\(|\brequestedOrientation\s*=`
- **Not a problem when:**
  - manifest `<application>` has `android:appCategory` set to any of `game`

On tablets, foldables and Chromebooks (smallest width 600dp or more) Android 16 ignores screenOrientation and setRequestedOrientation for apps targeting API 36, so locked screens get rotated and stretched.

**Fix:** Remove the lock and make the layouts work in both orientations. Save UI state so rotation doesn't lose it.

Docs: https://developer.android.com/about/versions/16/behavior-changes-16#ignore-orientation

### LS-002: resizeableActivity="false" is ignored on large screens

- **Starts at:** API 36. **Severity:** medium. **Autofix:** yes.
- **Found when:**
  - manifest `<application>/<activity>/<activity-alias>` has `android:resizeableActivity` set to any of `false`
- **Not a problem when:**
  - manifest `<application>` has `android:appCategory` set to any of `game`

Android 16 ignores android:resizeableActivity="false" on large screens for apps targeting API 36, so the app is shown full size in multi-window and on tablets.

**Fix:** Remove the attribute and check the screens at tablet and split-screen sizes.

Docs: https://developer.android.com/about/versions/16/behavior-changes-16#ignore-orientation

### LS-003: Aspect ratio limits are ignored on large screens

- **Starts at:** API 36. **Severity:** low. **Autofix:** yes.
- **Found when any of these:**
  - manifest `<application>/<activity>/<activity-alias>` has `android:maxAspectRatio` set to any value
  - manifest `<application>/<activity>/<activity-alias>` has `android:minAspectRatio` set to any value
- **Not a problem when:**
  - manifest `<application>` has `android:appCategory` set to any of `game`

Android 16 ignores android:minAspectRatio and android:maxAspectRatio on large screens for apps targeting API 36.

**Fix:** Remove the limits and make layouts adapt to wide windows.

Docs: https://developer.android.com/about/versions/16/behavior-changes-16#ignore-orientation

### PB-001: onBackPressed() is no longer called

- **Starts at:** API 36. **Severity:** high. **Autofix:** no.
- **Found when:**
  - Kotlin or Java source matches `\bfun\s+onBackPressed\s*\(|\bvoid\s+onBackPressed\s*\(`

With predictive back on by default for API 36, the system stops calling onBackPressed(), so custom back handling silently stops working.

**Fix:** Move the logic to an OnBackPressedCallback (AndroidX) or OnBackInvokedCallback. android:enableOnBackInvokedCallback="false" is only a temporary opt-out.

Docs: https://developer.android.com/about/versions/16/behavior-changes-16#predictive-back, https://developer.android.com/guide/navigation/custom-back/predictive-back-gesture

### PB-002: KEYCODE_BACK is no longer dispatched

- **Starts at:** API 36. **Severity:** medium. **Autofix:** no. **Needs review:** yes.
- **Found when:**
  - Kotlin or Java source matches `\bKEYCODE_BACK\b`

With predictive back on by default for API 36, KeyEvent.KEYCODE_BACK no longer reaches the app.

**Fix:** Handle back with OnBackPressedCallback or OnBackInvokedCallback instead of key events.

Docs: https://developer.android.com/about/versions/16/behavior-changes-16#predictive-back

### PB-003: Predictive back is switched off in the manifest

- **Starts at:** API 36. **Severity:** low. **Autofix:** no.
- **Found when:**
  - manifest `<application>/<activity>` has `android:enableOnBackInvokedCallback` set to any of `false`

android:enableOnBackInvokedCallback="false" is a temporary opt-out from predictive back. Plan to migrate before it is removed.

**Fix:** Migrate back handling to the new APIs, then remove the attribute.

Docs: https://developer.android.com/about/versions/16/behavior-changes-16#predictive-back

### TXT-001: elegantTextHeight is ignored

- **Starts at:** API 36. **Severity:** low. **Autofix:** no.
- **Found when any of these:**
  - Kotlin or Java source matches `\b(?:setElegantTextHeight\s*\(|elegantTextHeight\s*=)`
  - a res/values file matches `elegantTextHeight`
  - a res/layout file matches `android:elegantTextHeight`

elegantTextHeight is deprecated and ignored for apps targeting API 36, which can change line heights for some scripts.

**Fix:** Remove the setting and check text in Arabic, Thai, Tamil and the other affected scripts.

Docs: https://developer.android.com/about/versions/16/behavior-changes-16#elegant-font

## API 37

### AUD-001: Background audio needs a foreground service

- **Starts at:** API 37. **Severity:** medium. **Autofix:** no. **Needs review:** yes.
- **Found when:**
  - Kotlin or Java source matches `\bMediaPlayer\b|\bExoPlayer\b|\bAudioTrack\b|requestAudioFocus|AudioFocusRequest|setStreamVolume|adjustStreamVolume`
- **Not a problem when:**
  - AndroidManifest.xml matches `foregroundServiceType="[^"]*mediaPlayback`

For apps targeting API 37, playing audio, requesting audio focus or changing volume from the background requires a running foreground service.

**Fix:** Play background audio from a mediaPlayback foreground service (Media3 MediaSessionService does this), or stop playback when the app leaves the foreground.

Docs: https://developer.android.com/about/versions/17/behavior-changes-17

### BAL-001: MODE_BACKGROUND_ACTIVITY_START_ALLOWED is narrowed

- **Starts at:** API 37. **Severity:** medium. **Autofix:** partial.
- **Found when:**
  - Kotlin or Java source matches `MODE_BACKGROUND_ACTIVITY_START_ALLOWED\b`

API 37 extends background activity launch limits to IntentSender. MODE_BACKGROUND_ACTIVITY_START_ALLOWED should become MODE_BACKGROUND_ACTIVITY_START_ALLOW_IF_VISIBLE.

**Fix:** Use ActivityOptions.MODE_BACKGROUND_ACTIVITY_START_ALLOW_IF_VISIBLE and test launches from notifications and widgets.

Docs: https://developer.android.com/about/versions/17/behavior-changes-17

### BT-001: RFCOMM socket reads return -1 on disconnect

- **Starts at:** API 37. **Severity:** low. **Autofix:** no. **Needs review:** yes.
- **Found when:**
  - Kotlin or Java source matches `create(?:Insecure)?RfcommSocketToServiceRecord|listenUsing(?:Insecure)?RfcommWithServiceRecord`

For API 37, read() on an RFCOMM BluetoothSocket stream returns -1 when the link drops. Loops that only exit on IOException may spin forever.

**Fix:** Check for -1 in every read loop and close the socket when it appears.

Docs: https://developer.android.com/about/versions/17/behavior-changes-17

### CC-001: setContentCaptureEnabled(false) no longer works

- **Starts at:** API 37. **Severity:** medium. **Autofix:** partial.
- **Found when:**
  - Kotlin or Java source matches `setContentCaptureEnabled\s*\(\s*false|isContentCaptureEnabled\s*=\s*false`

For API 37, ContentCaptureManager.setContentCaptureEnabled(false) no longer disables content capture.

**Fix:** Set WindowManager.LayoutParams.FLAG_SECURE on the windows that must stay private.

Docs: https://developer.android.com/about/versions/17/behavior-changes-17

### CP2-001: Contacts data view drops account columns

- **Starts at:** API 37. **Severity:** medium. **Autofix:** no. **Needs review:** yes.
- **Found when:**
  - Kotlin or Java source matches `ACCOUNT_TYPE_AND_DATA_SET|ContactsContract\.Data[^\n]{0,200}ACCOUNT_(?:NAME|TYPE)\b`

For API 37 the Contacts data view no longer returns ACCOUNT_NAME, ACCOUNT_TYPE or ACCOUNT_TYPE_AND_DATA_SET, and queries without READ_CONTACTS get strict SQL checks.

**Fix:** Read the account columns from ContactsContract.RawContacts by joining on RAW_CONTACT_ID.

Docs: https://developer.android.com/about/versions/17/behavior-changes-17

### DCL-001: Native libraries loaded from writable files fail

- **Starts at:** API 37. **Severity:** medium. **Autofix:** no. **Needs review:** yes.
- **Found when:**
  - Kotlin or Java source matches `\bSystem\.load\s*\(`

For API 37, every file passed to System.load() must be read-only, or the app gets UnsatisfiedLinkError.

**Fix:** Prefer System.loadLibrary() with bundled libraries. If a file must be loaded, mark it read-only before loading.

Docs: https://developer.android.com/about/versions/17/behavior-changes-17

### LS-010: Large-screen opt-out stops working

- **Starts at:** API 37. **Severity:** high. **Autofix:** partial.
- **Found when:**
  - AndroidManifest.xml matches `PROPERTY_COMPAT_ALLOW_RESTRICTED_RESIZABILITY`

PROPERTY_COMPAT_ALLOW_RESTRICTED_RESIZABILITY kept orientation and resizability locks working on large screens for API 36. It has no effect for apps targeting API 37.

**Fix:** Remove the property and fix the locked screens: allow rotation, resizing and wide layouts.

Docs: https://developer.android.com/about/versions/17/behavior-changes-17, https://developer.android.com/about/versions/16/behavior-changes-16#ignore-orientation

### MQ-001: Reflection on MessageQueue internals breaks

- **Starts at:** API 37. **Severity:** medium. **Autofix:** no. **Needs review:** yes.
- **Found when:**
  - Kotlin or Java source matches `MessageQueue[^\n]{0,120}getDeclared(?:Field|Method)|getDeclared(?:Field|Method)\(\s*"m(?:Messages|Quitting|Ptr|Blocked|IdleHandlers)"`

Apps targeting API 37 get a new lock-free MessageQueue. Code that reflects on its private fields or methods may break.

**Fix:** Remove the reflection and use public Looper and Handler APIs.

Docs: https://developer.android.com/about/versions/17/changes/messagequeue

### NET-001: Local network access needs ACCESS_LOCAL_NETWORK

- **Starts at:** API 37. **Severity:** high. **Autofix:** partial. **Needs review:** yes.
- **Found when any of these:**
  - Kotlin or Java source matches `\bNsdManager\b|\bMulticastSocket\b|\bMulticastLock\b|\bJmDNS\b|"(?:192\.168|10\.0)\.\d|\.local"`
  - package.json or pubspec.yaml matches `react-native-zeroconf|react-native-udp|react-native-tcp-socket|multicast_dns|\bnsd\b|bonsoir|network_info_plus`
- **Not a problem when:**
  - AndroidManifest.xml matches `ACCESS_LOCAL_NETWORK`

Apps targeting API 37 need the ACCESS_LOCAL_NETWORK runtime permission (Nearby devices group) to reach devices on the local network. Without it, discovery and connections fail.

**Fix:** Declare ACCESS_LOCAL_NETWORK and request it before local-network features, or use a system device picker that needs no permission.

Docs: https://developer.android.com/about/versions/17/behavior-changes-17

### NSC-001: Certificate transparency is on by default

- **Starts at:** API 37. **Severity:** low. **Autofix:** no. **Needs review:** yes.
- **Found when any of these:**
  - Kotlin or Java source matches `\bX509TrustManager\b`
  - a res/xml file matches `<pin-set\b`

Apps targeting API 37 enforce certificate transparency by default. Custom trust managers, pinned or private certificates may start failing.

**Fix:** Test every backend, including staging and on-premise servers with private certificates, and adjust the network security config.

Docs: https://developer.android.com/privacy-and-security/security-config

### REF-001: Writing static final fields now fails

- **Starts at:** API 37. **Severity:** high. **Autofix:** no. **Needs review:** yes.
- **Found when any of these:**
  - Kotlin or Java source matches `getDeclaredField\(\s*"(?:modifiers|accessFlags)"\s*\)`
  - C or C++ source matches `\bSetStatic\w+Field\s*\(`

Apps targeting API 37 can't change static final fields. Reflection throws IllegalAccessException and JNI SetStatic*Field crashes the app.

**Fix:** Remove the hack. Make the field non-final or pass the value another way.

Docs: https://developer.android.com/about/versions/17/behavior-changes-17

### SMS-001: One-time codes in SMS are held back for 3 hours

- **Starts at:** API 37. **Severity:** high. **Autofix:** no.
- **Found when any of these:**
  - Kotlin or Java source matches `SMS_RECEIVED_ACTION|android\.provider\.Telephony\.SMS_RECEIVED|Telephony\.Sms\b`
  - AndroidManifest.xml matches `android\.permission\.(?:RECEIVE_SMS|READ_SMS)|android\.provider\.Telephony\.SMS_RECEIVED`
- **Not a problem when:**
  - Kotlin or Java source matches `SmsRetriever`

For apps targeting API 37, standard SMS messages containing a one-time code reach the app only after three hours. The SMS_RECEIVED broadcast is withheld and SMS provider queries are filtered.

**Fix:** Switch code reading to the SMS Retriever API or SMS User Consent API.

Docs: https://developer.android.com/about/versions/17/behavior-changes-17, https://developer.android.com/identity/sms-retriever

### WID-001: Home screen widget updates with large bitmaps are rejected

- **Starts at:** API 37. **Severity:** medium. **Autofix:** no. **Needs review:** yes.
- **Found when all of these:**
  - Kotlin or Java source matches `\b(?:partiallyU|u)pdateAppWidget\s*\(|GlanceAppWidget`
  - Kotlin or Java source matches `setImageViewBitmap\s*\(|Icon\.createWith(?:Adaptive)?Bitmap\s*\(|ImageProvider\s*\(\s*bitmap`

For API 37, widget updates whose bitmaps exceed the memory budget throw IllegalArgumentException instead of logging a warning.

**Fix:** Size bitmaps to the widget's bounds, decode with inSampleSize or RGB_565, or use content URIs.

Docs: https://developer.android.com/about/versions/17/behavior-changes-17
