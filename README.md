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
5. Accuracy run on public open-source apps
6. Recipes packaged as an agent skill (Claude Code, Codex, Gemini)
7. One verified fix pull request on a demo app

## Usage

```bash
pip install -e ".[dev]"
mvpsync scan path/to/portfolio            # one app, or a folder of many
mvpsync scan path/to/portfolio --target-sdk 36   # default is 37
```

## Development

```bash
pytest -q
```

Test fixtures in `tests/fixtures/portfolio/` are small fake projects of each app
type: XML views (Java), Jetpack Compose (Kotlin DSL and version catalog), React
Native, Flutter and Capacitor.
