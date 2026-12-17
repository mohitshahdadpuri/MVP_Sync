# notes-rn

A small React Native 0.89 app written the way many were before API 35: it
targets API 34, has no safe-area handling, and colours the status bar with
`<StatusBar backgroundColor>`. Raise the target to 35 or later and Android
draws it edge-to-edge, so the title slides under the status bar and the Add
button under the navigation bar.

`mvpsync scan` finds SDK-001, RN-010 (no safe-area handling) and RN-011
(StatusBar background colour). `mvpsync fix --ai` raises the target with a
rule fix, then hands RN-010 and RN-011 to the model. The `ai-fix-demo`
workflow builds the app as written, with only the SDK raised, and after the AI
fixes, and screenshots all three on an API 37 emulator.

The fake model's replies are in `scripts/ai-fake-replies/notes-rn/`.

Build it yourself:

```bash
npm install
gradle -p android assembleDebug     # Gradle 9.4.1, JDK 21, Android SDK 37
```

Debug builds bundle the JavaScript (`debuggableVariants = []`), so the APK runs
without Metro.
