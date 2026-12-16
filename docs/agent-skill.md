# Using the checks as an agent skill

The recipes are also packaged as an agent skill, so a coding agent can scan,
fix and verify a target SDK upgrade the same way the scanner does. The skill
is in [`skills/android-target-sdk-upgrade`](../skills/android-target-sdk-upgrade):

- `SKILL.md`: when to use the skill and the workflow (scan, plan, fix by app
  type, verify with a build and screenshots, write the pull request)
- `references/checks.md`: every check, generated from the recipe files, with
  the patterns that find it and how to fix it

The folder follows the Agent Skills layout (a `SKILL.md` with `name` and
`description` front matter), which Claude Code, Codex and Gemini CLI all read.

## Install

Copy the folder into the app's repository, or into your home folder to use
it everywhere.

| Agent | In one repository | For all your projects |
|---|---|---|
| Claude Code | `.claude/skills/android-target-sdk-upgrade/` | `~/.claude/skills/android-target-sdk-upgrade/` |
| Codex | `.agents/skills/android-target-sdk-upgrade/` | `~/.agents/skills/android-target-sdk-upgrade/` |
| Gemini CLI | `.agents/skills/android-target-sdk-upgrade/` (or `.gemini/skills/`) | `~/.agents/skills/android-target-sdk-upgrade/` (or `~/.gemini/skills/`) |

For example, from the app's repository:

```sh
git clone --depth 1 https://github.com/mohitshahdadpuri/MVP_Sync /tmp/mvp_sync
mkdir -p .claude/skills .agents/skills
cp -r /tmp/mvp_sync/skills/android-target-sdk-upgrade .claude/skills/
cp -r /tmp/mvp_sync/skills/android-target-sdk-upgrade .agents/skills/
```

Gemini CLI can also install it straight from GitHub:

```sh
gemini skills install https://github.com/mohitshahdadpuri/MVP_Sync.git --path skills/android-target-sdk-upgrade
```

Then ask the agent something like "Upgrade this app to target SDK 37" or
"Check this app for Android 16 behaviour changes". The agent picks the skill
from its description.

## Keeping it in sync

`references/checks.md` is generated. After changing a recipe, regenerate it:

```sh
mvpsync skill            # writes skills/android-target-sdk-upgrade/
mvpsync skill --out DIR  # or anywhere else
```

A test fails if the committed skill doesn't match the recipes.
