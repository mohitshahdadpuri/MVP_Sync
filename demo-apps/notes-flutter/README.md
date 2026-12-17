# notes-flutter

A small Flutter demo app for MVP_Sync's AI fixes. It targets API 34 and, like many
apps written before API 35, has no `SafeArea` or `AppBar` and colours the status bar
from Dart. MVP_Sync flags both:

- **FL-010**: no safe-area handling, so the title and the Add button slide under the
  system bars once the app targets API 35 or later.
- **FL-011**: `statusBarColor` in `SystemUiOverlayStyle`, which does nothing on API 35.

Fix it with the fake model (no API key needed, nothing is sent anywhere):

    mvpsync fix demo-apps/notes-flutter --ai --provider fake \
      --fake-replies scripts/ai-fake-replies/notes-flutter

Built with Flutter 3.50.3.
