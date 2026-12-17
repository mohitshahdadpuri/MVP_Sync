# AI fixes

`mvpsync fix` makes the edits that need no judgment. Some findings do need
judgment, such as padding each screen by the window insets so content stays
clear of the system bars. `mvpsync fix --ai` hands those findings to a model,
one finding at a time, after the rule fixes have run.

This page grows with each MVP 2 pull request. This first step builds the
pieces and lets you preview every prompt; nothing is sent to a model yet.

## Preview what would be sent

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

So far E2E-010 (no window insets handling) has an `[ai]` table, for XML views
apps. React Native, Flutter and Compose follow in later steps.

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
