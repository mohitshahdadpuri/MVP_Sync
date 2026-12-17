# notes-compose

A small Jetpack Compose demo app for MVP_Sync's AI fixes. It targets API 34 and,
like many Compose apps written before API 35 and 36, has no window insets handling
and handles Back by overriding `onBackPressed()`. MVP_Sync flags both:

- **E2E-010**: no edge-to-edge or insets handling, so the title and the Add button
  slide under the system bars once the app targets API 35 or later.
- **PB-001**: `onBackPressed()` is no longer called once predictive back is on
  (API 36), so Back leaves the app instead of closing an open note.

Fix it with the fake model (no API key needed, nothing is sent anywhere):

    mvpsync fix demo-apps/notes-compose --ai --provider fake \
      --fake-replies scripts/ai-fake-replies/notes-compose

Built with AGP 9.5.3, Kotlin 2.5.0 and the Compose BOM 2024.12.01.
