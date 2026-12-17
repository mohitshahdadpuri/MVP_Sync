# Dashboard

`mvpsync dashboard` turns scan reports and AI fix results into a small static site:
plain HTML and one stylesheet, with no server and no JavaScript. Open `index.html`
in a browser, attach the folder to an email, or host it anywhere that serves files.

## Build one

```bash
mvpsync scan path/to/portfolio --out reports                 # writes reports/report.json
mvpsync fix path/to/portfolio/app-a --ai --json reports/app-a-fixes.json
mvpsync fix path/to/portfolio/app-b --ai --json reports/app-b-fixes.json
mvpsync dashboard reports --out site
```

`mvpsync dashboard` reads every `.json` file in the folders you give it (and their
subfolders). A file is used if it's a scan report (`report.json` from `mvpsync scan`)
or a fix summary (from `mvpsync fix --ai --json`); anything else is skipped. You can
pass several folders. When the same app appears in more than one scan, the newest
scan is shown and the older ones make its history. A fix summary attaches to the app with the same name.

To see one without an API key, run `scripts/demo_dashboard.sh site`. It scans copies of
the four demo apps, runs the AI fixes with the fake model (canned replies, no build) and
builds the site. CI does the same on every pull request and uploads the result as the
`sample-dashboard` artifact.

## What it shows

**Portfolio page** (`index.html`)

- How many high-severity findings there are, and how many were fixed by rules, fixed
  by AI, need a human, or are still open because no fix run covered them.
- A readiness bar: at risk, needs work, minor fixes, version bump only, ready.
- One row per app, worst first: type, current target, readiness, findings by
  severity, the fix counts above, and how the fixes were checked (build, lint and
  tests, or re-scan only).
- Each fix run: which model made the fixes and the tokens it used against the cap.
  Runs made with the fake model say so.

**App page** (`apps/<app>.html`)

- Every finding with its severity, the API level it starts at and where it is in the
  code, tagged with what happened to it:
  - *fixed by a rule*: `mvpsync fix` changed it deterministically;
  - *fixed by AI*: the model's edit passed the re-scan and the checks; the page shows
    its summary, the files it changed, each attempt, and the change itself;
  - *needs a human*: the model's edit failed twice, or no fix exists yet; if a rule fix
    was applied instead, the page says so;
  - *open*: no fix run covered this app.

`data.json` in the site folder has the same per-app states for other tools, plus each
app's history and screenshot paths.

## History

Keep each scan's report in its own folder and pass them all:

```bash
mvpsync dashboard reports/2026-12-01 reports/2026-12-08 reports/2026-12-15 --out site
```

The newest scan of each app is the one shown. When there's more than one scan, the
portfolio page gets a History table (one row per scan: apps, how many are at risk or
need work, high findings, all findings) and each app page gets its own (readiness and
findings by severity per scan). A count that went up since the scan before is red, and
one that went down is green.

## Screenshots

Put images in a folder per app, named like the app in the report, and pass the parent:

```
shots/
  notes-xml/before.png
  notes-xml/bumped.png
  notes-xml/ai-fixed.png
```

```bash
mvpsync dashboard reports --screenshots shots --out site
```

A `screenshots` folder inside a report folder is picked up without the option.
`before`, `bumped`, `fixed` and `ai-fixed` come first, in that order, with captions
("Before: as written", "Only the target SDK raised", "After the rule fixes", "After the
AI fixes"); other images follow, captioned with their file name. The images are copied
into the site. `scripts/demo_screenshots.sh` writes them in this layout.

## In CI

- Every pull request: the `sample-dashboard` artifact (demo apps, fake model, no build).
- The `ai-fix-demo` workflow: after the AI fix and screenshot jobs, a `dashboard` job
  builds the `ai-fix-dashboard` artifact from that run's real evidence: a scan of the
  four demo apps as written, the AI fix results from the verified builds, and the API 37
  emulator screenshots before, with only the SDK raised, and after the AI fixes. When the
  run used the real model (the `ai-fix` label), the dashboard shows that model and its
  token use.

## Publishing to GitHub Pages

`.github/workflows/dashboard-pages.yml` publishes a dashboard to GitHub Pages. It only
runs when started by hand (Actions > dashboard-pages > Run workflow), and it needs Pages
turned on first with **Settings > Pages > Source: GitHub Actions**; the workflow doesn't
change any setting. Leave `run_id` empty to publish the sample dashboard, or give the id
of an `ai-fix-demo` run (the number in its URL) to publish that run's dashboard. In a
public repository the site is public.

## Safety

Every value from a report or a fix summary is HTML-escaped, so code snippets and model
output show as text and never run. The site holds file paths relative to each app and
no absolute paths from the machine that built it. Nothing in the site comes from a
network call.
