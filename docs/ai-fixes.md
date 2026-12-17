# AI fixes

`mvpsync fix` makes the edits that need no judgment. Some findings do need
judgment, such as padding each screen by the window insets so content stays
clear of the system bars. `mvpsync fix --ai` hands those findings to a model,
one finding at a time, after the rule fixes have run.

This page grows with each MVP 2 pull request.

## Run it

```bash
pip install -e ".[ai]"
export ANTHROPIC_API_KEY=...          # read from the environment only
mvpsync fix path/to/app --ai --summary fixes.md --json fixes.json
```

For each app it:

1. makes the rule fixes, holding back the ones the AI owns for this app type
   (for XML views apps, E2E-010);
2. builds the app once (`assembleDebug`, plus `testDebugUnitTest` when the app
   has unit tests; React Native apps run `npm install`, and `tsc --noEmit` when
   they use TypeScript, first; Flutter apps run `flutter pub get`,
   `flutter analyze` (errors only), `flutter test` when the app has tests, then
   `flutter build apk --debug`), then runs `lintDebug` (not for Flutter) and
   remembers the lint errors it reports. If the app doesn't build yet, no model
   is called. Lint errors that are already there don't stop the run: after the
   target is raised, lint often flags the very gap the AI is about to fix
   (`onBackPressed` under API 36, for example). The summary lists them;
3. for each finding the AI may try, sends one prompt, checks and writes the
   edits, re-scans (the finding must be gone and no new high-severity finding
   may appear), then builds and tests again and runs lint, which fails the fix
   only if it reports an error that wasn't there before;
4. undoes a fix that fails and sends it back once with the error;
5. if it still fails, marks it for a human and applies the rule fix instead,
   so the app is never left worse than `mvpsync fix` alone.

`--verify-cmd` replaces the build commands (repeat it for several),
`--no-build` checks by re-scanning only (the summary says so), and `--only`
limits the run to some checks. The summary lists every rule and AI fix, the
attempts, the files changed and each AI diff; the JSON has the same data for
the dashboard.

## Preview what would be sent (no key needed)

```bash
mvpsync fix path/to/app --ai --print-prompts
```

This plans the rule fixes without writing them, then prints the system prompt
and the prompt for each finding the AI would try, with a token estimate for
each and for the run. The app's files don't change.

## Which findings, and what the model sees

A recipe opts in with an `[ai]` table:

```toml
[ai]
app_types = ["xml-views"]   # app types the AI may fix
replaces_rule = true        # hold back the rule fix while the AI tries
may_create = false          # may the model add files?
context = ["**/src/main/AndroidManifest.xml", "**/src/main/java/**/*Activity.java"]
guide = "How to fix it well for this kind of app."
```

The prompt holds the recipe's summary and advice, the guide for the app type,
the files the finding points at and the files matched by `context`. Build
output, `node_modules`, hidden folders and any file over the size limits are
left out, and the prompt says which files were left out.

Recipes with an `[ai]` table so far:

| Check | App types | What the AI does |
|---|---|---|
| E2E-010 no window insets handling | XML views | pads each activity's root view by the system bar insets |
| E2E-010 no window insets handling | Compose | turns on edge-to-edge and pads each screen with WindowInsets.safeDrawing |
| PB-001 onBackPressed() no longer called | Compose | moves the back logic into a BackHandler enabled only when needed |
| RN-010 no safe-area handling | React Native, Expo | adds react-native-safe-area-context, a provider and inset padding |
| RN-011 StatusBar background colour | React Native, Expo | removes the ignored colour; the screen shows behind the bar |
| FL-010 no safe-area handling | Flutter | wraps screens without an AppBar in SafeArea or pads them by the insets |
| FL-011 system bar colours from Dart | Flutter | removes the ignored colours and keeps the icon brightness |

A recipe can give one app type its own settings with an `[ai.by_type.<app type>]`
table (E2E-010 does this for Compose); it also lets the AI try that app type.

## What a reply may change

The model answers with JSON: a short summary and a list of search/replace
edits. Before anything is written, every edit is checked:

- the file must be inside the app, and not in `.git`, `.github`, build output,
  the Gradle wrapper, `local.properties` or a signing key;
- the search text must match exactly once;
- new files only where the recipe allows them.

If one edit fails, none are written. Each change keeps the original text, so a
fix that later fails its build or re-scan is undone.

## Settings

Settings come from, lowest priority first: built-in defaults, an `[ai]` table in
`mvpsync.toml` (or `--config`), `MVPSYNC_AI_<NAME>` environment variables, then
command-line flags.

| Setting | Default | Meaning |
|---|---|---|
| `provider` | `anthropic` | `anthropic`, or `fake` for canned replies in tests and CI |
| `model` | `claude-opus-5-5` | model name |
| `api_key_env` | `ANTHROPIC_API_KEY` | the environment variable that holds the key |
| `max_tokens` | `200000` | token cap for one run, input and output together |
| `max_output_tokens` | `16000` | longest reply for one call |
| `effort` | `high` | how hard the model works on each fix |
| `retries` | `1` | how many times a failed fix goes back with its error |
| `fallbacks` | `true` | if the model declines, retry on a fallback model (server side) |
| `fake_replies` | none | folder of canned replies for the fake provider |
| `max_file_chars` / `max_context_chars` | `30000` / `80000` | prompt size limits |

The API key is never a setting. Put it in the environment variable named by
`api_key_env`, or in a GitHub Actions secret of that name. A config file that
holds `api_key` is refused, so a settings file is always safe to commit.

## Cost

Before each call the prompt's size is estimated (about four characters a
token) and the call is refused if it would take the run past `max_tokens`.
After each call the real token counts replace the estimate. One reply can go
past the cap by at most `max_output_tokens`; after that nothing more is sent.
This cap is per run. Set a monthly spend limit on the API account as well.

## Install

```bash
pip install -e ".[ai]"
```

The `anthropic` package is only needed to call the real API. Previews and the
fake provider work without it.

## In CI

The `ai-fix-demo` workflow runs `mvpsync fix --ai` on the demo apps, builds and
lints the result and screenshots it on an API 37 phone emulator.

- On every pull request that touches the code or demo apps, it uses the fake
  model: canned replies in `scripts/ai-fake-replies/<app>/<CHECK>.json`. They
  were written by hand as stand-ins, so this proves the pipeline (prompt,
  edits, re-scan, build, lint, screenshots), not the quality of a model's fixes.
- Adding the `ai-fix` label to a pull request runs the same job once with the
  real model. Remove and add the label to run it again. Pushes to a labelled
  pull request go back to the fake model, so nothing is spent without a label.

To turn the real run on, a repository admin adds:

| Where | Name | Value |
|---|---|---|
| Settings > Secrets and variables > Actions > Secrets | `ANTHROPIC_API_KEY` | an API key from the Anthropic Console |
| Settings > Secrets and variables > Actions > Variables (optional) | `MVPSYNC_AI_MAX_TOKENS` | token cap per run, default 200000 |

and sets a monthly spend limit for that key's workspace in the Anthropic
Console. Without the secret, the labelled run stops with a message saying so.
