# Accuracy run on public apps

We ran `mvpsync scan` (target API 37) over 13 public Android apps, pinned to
exact commits, and checked the output by hand. The goal was to find false
alarms and missed setups before anyone relies on the report.

Reproduce it with:

```sh
pip install -e .
python scripts/accuracy_run.py --cache .cache/accuracy --out reports/accuracy
```

The script fetches each app at its pinned commit (listed in
`scripts/accuracy_run.py`), scans the set and prints the table below.

## The apps

The set covers the app types an agency is likely to have: XML views, Compose,
mixed Compose and views, Flutter and React Native (Expo). It also covers the
ways teams set SDK levels: plain literals, version catalogs, convention
plugins, `apply from` scripts, `buildSrc` constants and the new AGP block form.

| App | Type | Target | Readiness | High | Medium | Low |
|---|---|---|---|---|---|---|
| AmazeFileManager | XML views | 36 | at-risk | 3 | 5 | 0 |
| Anki-Android | XML views | 36 | needs-work | 1 | 5 | 1 |
| AntennaPod | Compose + XML views | 36 | needs-work | 1 | 4 | 2 |
| Calculator (Fossify) | Compose + XML views | 36 | needs-work | 1 | 2 | 0 |
| Gallery (Fossify) | XML views | 36 | needs-work | 1 | 5 | 1 |
| NewPipe | Compose + XML views | 35 | at-risk | 3 | 4 | 2 |
| Obtainium | Flutter | unknown | minor | 1 | 0 | 1 |
| ReadYou | Jetpack Compose | 34 | needs-work | 1 | 2 | 2 |
| StreetComplete | Jetpack Compose | 37 | needs-work | 0 | 1 | 0 |
| localsend/app | Flutter | 37 | needs-work | 0 | 2 | 1 |
| mattermost-mobile | React Native (Expo) | 36 | needs-work | 1 | 2 | 0 |
| nowinandroid | Jetpack Compose | 36 | bump-only | 1 | 0 | 0 |
| sunflower | Compose + XML views | 34 | bump-only | 1 | 1 | 0 |
| rust_builder (in localsend) | not checked | | library or plugin build, no app | | | |

Obtainium's target is "unknown" on purpose: it uses `flutter.targetSdkVersion`,
which only the installed Flutter SDK can answer.

## SDK levels

All 13 target SDK values were checked against the build files by hand, and
all 13 now match. Before the fixes below, 4 were wrong or missing (AntennaPod,
NewPipe, Fossify Calculator and Fossify Gallery).

## Problems found and fixed

Each fix has a regression test in `tests/test_accuracy_fixes.py`.

| What went wrong | Seen in | Fix |
|---|---|---|
| Unit and instrumented tests were scanned, so test-only code raised alarms (NET-001, LS-001) | AntennaPod, AmazeFileManager | Skip `test*`, `androidTest*`, `sharedTest` and `*Test` source sets |
| A test helper module was scanned (REF-001 on reflection in test utilities) | AmazeFileManager (`testShared`) | Skip modules named like test helpers, benchmarks and baseline profiles |
| Import lines and comments matched code patterns (NET-001 on `import android.net.nsd.NsdManager` and KDoc) | AmazeFileManager | Ignore import, package and comment lines in source files |
| No app module found, because the plugin was `alias(libs.plugins.android)` | Fossify Calculator, Fossify Gallery | Resolve plugin aliases from the version catalog; `applicationId` also marks an app module |
| Target "not set", because SDK levels live in `apply from: "../common.gradle"` | AntennaPod | Follow `apply from` scripts |
| Target not found in the new AGP block form `targetSdk { version = release(X) }` | NewPipe, StreetComplete (compile SDK) | Parse the block form and resolve `X`, including `buildSrc` constants |
| A Flutter plugin's helper build was reported as an app; the real app showed as just "app" | localsend | Skip builds with no app module and list them as not checked; name apps in generic folders by their path |
| FGS-001 fired even when the service already handles the timeout | (found while reviewing) | FGS-001 is skipped when `onTimeout()` is overridden |

## Findings after the fixes

58 findings in total: 19 are the SDK level checks (SDK-001, SDK-002), 27 more
are pattern matches we treat as certain, and 12 are marked "needs review".

- **Checked and correct:** every SDK-001 and SDK-002 finding; FGS-001 on all
  seven apps (each declares a `dataSync` foreground service); E2E-011 in
  Anki-Android and NewPipe; LS-001 in AntennaPod (`sensorLandscape`); PB-003
  and WID-001 in ReadYou (widget built from a bitmap); E2E-020 and PB-001 in
  NewPipe.
- **Correct but worth a second look:** AUD-001 fires on any `MediaPlayer` or
  ExoPlayer use (Anki-Android card audio, Gallery video). The API 37 rule only
  bites when audio starts from the background, so these stay "needs review".
  NSC-001 fires on custom `X509TrustManager` code (AntennaPod, ReadYou); it
  tells the developer to test against certificate transparency, not that the
  code is broken.
- **Known limits:** checks are pattern based. They don't follow code across
  files, so they can't tell whether a flagged call is reachable, and they
  can't see code generated at build time.

No finding left in the final run was a confirmed false alarm, but we did not
check every one of the 58 by hand. The "needs review" label exists for the
ones that need a developer's judgment.
