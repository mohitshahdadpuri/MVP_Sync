# Notes (demo app)

A small XML-views app in the state many real apps are in: it targets API 35
and keeps its old look with the edge-to-edge opt-out, locks the screen to
portrait and refuses to resize. Raising its target to API 37 breaks all of
that. The `demo-verify` workflow builds it three ways and takes screenshots
on a phone and a tablet emulator:

1. **before**: as committed here (target 35)
2. **bumped**: only the SDK levels raised to 37, nothing else changed
3. **fixed**: after `mvpsync fix --target-sdk 37`

It uses only the Android framework (no AndroidX), so the build needs nothing
but the Android Gradle Plugin.

## Result (API 37 emulator, from the demo-verify workflow)

All three versions build and pass lint. On the phone, raising only the SDK
level pushes the title under the status bar and the button under the gesture
bar; after `mvpsync fix` the app looks as it did before. On the tablet, the
target-35 build is letterboxed in portrait (Android shows its own tip about
it); at target 37 it fills the screen, and after the fix the title and button
are clear of the system bars.

![Phone: before, SDK bump only, after mvpsync fix](../../docs/demo/phone.png)

![Tablet: before, SDK bump only, after mvpsync fix](../../docs/demo/tablet.png)
