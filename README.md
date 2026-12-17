# MVP_Sync

A readiness scanner for Android target-SDK upgrades, and the first step towards
verified migration pull requests.

Google Play raises the required target API level every year. Moving an app up is
more than a version bump: each level brings behaviour changes (edge-to-edge
layouts, ignored orientation locks, predictive back) that break screens. MVP_Sync
scans a whole portfolio of apps, of any kind, and lists what each one needs.

## Status

MVP 1 is being built in steps, one pull request each:

1. Repo skeleton, CLI and CI
2. App detection: build files, manifest, app type and SDK levels
3. Gap checks for API 35, 36 and 37, written as recipes
4. Portfolio report in HTML and JSON
5. Accuracy run on public open-source apps ([results](docs/accuracy/README.md))
6. Recipes packaged as an agent skill for Claude Code, Codex and Gemini CLI ([how to use it](docs/agent-skill.md))
7. One verified fix on a demo app: `mvpsync fix`, built, linted and screenshotted in CI ([demo](demo-apps/notes-xml))
8. Phone E2E checks for Android 17 phones: a demo app with one screen per check and an adb PowerShell script ([how to run it](docs/phone-e2e.md))

MVP 2 adds AI-written fixes and a dashboard, also one pull request each
([how AI fixes work](docs/ai-fixes.md)):

1. AI fix groundwork: model client, settings, token cap, prompt preview, safe edits
2. AI fixes for XML views apps: build, lint and re-scan after each fix, one retry, CI on the demo app
3. React Native demo app and AI fixes for RN-010 and RN-011 ([demo](demo-apps/notes-rn))
4. Flutter demo app and AI fixes for FL-010 and FL-011 ([demo](demo-apps/notes-flutter))
5. Compose demo app and AI fixes for E2E-010 and PB-001 ([demo](demo-apps/notes-compose))
6. Static dashboard: a portfolio page and one page per app, built from scan reports and fix summaries ([how it works](docs/dashboard.md))
7. Dashboard history across scans, screenshots on app pages, an evidence dashboard from each AI fix run, and an optional GitHub Pages publish

## Usage

```bash
pip install -e ".[dev]"
mvpsync scan path/to/portfolio            # one app, or a folder of many
mvpsync scan path/to/portfolio --target-sdk 36   # default is 37
mvpsync scan path/to/portfolio --out reports      # writes report.html and report.json
mvpsync recipes                                   # list every check
mvpsync fix path/to/app --dry-run                 # show the safe fixes it would make
mvpsync fix path/to/app --summary fixes.md        # make them and write a summary
mvpsync skill                                     # export the checks as an agent skill
mvpsync fix path/to/app --ai --print-prompts      # show what an AI fix would send; sends nothing
mvpsync fix path/to/app --ai --summary fixes.md   # rule fixes, then AI fixes checked by a build
mvpsync fix path/to/app --ai --json reports/app-fixes.json   # also keep the results for the dashboard
mvpsync dashboard reports --out site              # static portfolio and app pages
mvpsync dashboard reports/week1 reports/week2 --screenshots shots --out site   # with history and screenshots
```

`mvpsync fix` only makes edits that need no judgment: raising the target and
compile SDK where they're written, removing the edge-to-edge opt-out, orientation
locks, `resizeableActivity="false"` and aspect-ratio limits, deleting single-line
bar colour calls, and padding activity layouts with `fitsSystemWindows`. A layout whose
root has its own padding gets a wrapper, so it keeps it. When every screen is clearly
light, it also sets dark bar icons for API 35 and up. Everything else is listed as left
for review.

The HTML report is for clients: a summary of how many apps are at risk, then each
app's gaps with severity, the API level they start at, whether they already affect
users, whether we can fix them automatically, and the file and line. The JSON
report has the same data for tools. CI uploads a sample report built from the test
fixtures as the `sample-report` artifact.

## Recipes

Each check is one TOML file in `src/mvpsync/recipes/`. A recipe says which target
level the behaviour change starts at, how severe it is, whether it can be fixed
automatically, and the patterns that reveal it: manifest attributes, Kotlin and
Java code, resources, layouts, or JS/TS/Dart sources for cross-platform apps.
`mvpsync recipes` lists them. These files are the part meant to become the free,
public recipe set.

Findings are marked **upcoming** (starts when you raise the target), **live**
(already affecting users because the app targets that level) or **review**
(a pattern that needs a human to confirm, such as local network use).

## Development

```bash
pytest -q
```

Test fixtures in `tests/fixtures/portfolio/` are small fake projects of each app
type: XML views (Java), Jetpack Compose (Kotlin DSL and version catalog), React
Native, Flutter and Capacitor.
