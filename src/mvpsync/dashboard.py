"""Static dashboard: `mvpsync dashboard reports/ --out site/`.

Reads the report.json that `mvpsync scan --out` writes, plus any fix summaries that
`mvpsync fix --ai --json` wrote next to it, and turns them into plain HTML pages:
one portfolio page and one page per app. No server, no JavaScript, no build step.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from mvpsync.report import CSS, READINESS, STATUS, _e

SEVERITIES = ("high", "medium", "low")
READINESS_ORDER = ("at-risk", "needs-work", "minor", "bump-only", "ready")

DASH_CSS = CSS + """
.bar { display: flex; height: 14px; border-radius: 7px; overflow: hidden; background: var(--panel); margin: 8px 0 4px; }
.bar span { display: block; height: 100%; }
.bar .at-risk, .legend .at-risk { background: var(--high); }
.bar .needs-work, .legend .needs-work { background: var(--medium); }
.bar .minor, .bar .bump-only, .legend .minor, .legend .bump-only { background: #9ab8a6; }
.bar .ready, .legend .ready { background: var(--ok); }
.legend { display: flex; flex-wrap: wrap; gap: 4px 16px; font-size: 13px; color: var(--muted); }
.legend i { display: inline-block; width: 10px; height: 10px; border-radius: 2px; margin-right: 6px; }
.state { font-size: 12px; font-weight: 600; border-radius: 999px; padding: 1px 8px; white-space: nowrap; }
.state.rule, .state.ai { background: #e6f4ea; color: var(--ok); }
.state.human { background: #fdecea; color: var(--high); }
.state.open { background: var(--panel); color: var(--muted); }
nav { font-size: 14px; margin-bottom: 16px; }
pre.diff { max-height: 420px; overflow: auto; }
"""


@dataclass
class AppView:
    """One app as the dashboard shows it: its scan plus what the fix run did."""

    report: dict
    generated_at: str
    target_sdk: int
    source: str
    fixes: dict | None = None          # the app's entry in a fix summary
    run: dict | None = None            # the fix summary's header (provider, model, tokens)
    slug: str = ""
    states: dict[str, str] = field(default_factory=dict)

    @property
    def name(self) -> str:
        return self.report["name"]

    def finding_state(self, finding_id: str) -> str:
        return self.states.get(finding_id, "open")

    def count(self, state: str) -> int:
        return sum(self.finding_state(f["id"]) == state for f in self.report["findings"])


STATE_LABEL = {"rule": "fixed by a rule", "ai": "fixed by AI", "human": "needs a human",
               "open": "open"}


def _states(fixes: dict | None) -> dict[str, str]:
    if not fixes:
        return {}
    states: dict[str, str] = {}
    for r in fixes.get("rule_fixes", []):
        if r.get("applied"):
            states[r["id"]] = "rule"
    for a in fixes.get("ai_fixes", []):
        if a.get("status") == "fixed":
            states[a["id"]] = "ai"
        elif (a.get("fallback") or {}).get("applied"):
            states[a["id"]] = "rule"
        else:
            states[a["id"]] = "human"
    for fid in fixes.get("left", []):
        states.setdefault(fid, "human")
    return states


def _is_fix_summary(data: object) -> bool:
    return (isinstance(data, dict) and data.get("version") == 1 and "provider" in data
            and isinstance(data.get("apps"), list))


def _is_report(data: object) -> bool:
    return isinstance(data, dict) and data.get("tool") == "mvpsync" and isinstance(data.get("apps"), list)


def _load_json(path: Path) -> object:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _json_files(source: Path) -> list[Path]:
    if source.is_file():
        return [source]
    return sorted(p for p in source.rglob("*.json") if p.is_file())


def slugify(name: str, taken: set[str]) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "app"
    slug, n = base, 2
    while slug in taken:
        slug, n = f"{base}-{n}", n + 1
    taken.add(slug)
    return slug


def collect(sources: list[Path]) -> tuple[list[AppView], list[str]]:
    """Read every report and fix summary under `sources`.

    When an app shows up in more than one report, the newest scan wins. Fix summaries
    attach to the app with the same name, newest-first by file order.
    """
    views: dict[str, AppView] = {}
    summaries: list[tuple[dict, str]] = []
    problems: list[str] = []
    for source in sources:
        if not source.exists():
            problems.append(f"{source} does not exist")
            continue
        files = _json_files(source)
        found = False
        for path in files:
            data = _load_json(path)
            if _is_report(data):
                found = True
                for app in data["apps"]:
                    view = AppView(app, data.get("generated_at", ""), data.get("target_sdk"), path.name)
                    old = views.get(app["name"])
                    if old is None or view.generated_at >= old.generated_at:
                        views[app["name"]] = view
            elif _is_fix_summary(data):
                found = True
                summaries.append((data, str(path)))
        if not found:
            problems.append(f"no report.json or fix summary found in {source}")
    by_tail = {Path(name).name: name for name in views}
    for data, _path in summaries:
        run = {k: data.get(k) for k in ("provider", "model", "tokens")}
        for entry in data["apps"]:
            name = entry.get("app", "")
            key = name if name in views else by_tail.get(Path(name).name)
            if key is None:
                problems.append(f"fix summary names {name!r}, which no report covers")
                continue
            views[key].fixes, views[key].run = entry, run
    taken: set[str] = set()
    out = sorted(views.values(), key=lambda v: (READINESS_ORDER.index(v.report["readiness"])
                                                if v.report["readiness"] in READINESS_ORDER else 99,
                                                v.name.lower()))
    for v in out:
        v.slug = slugify(v.name, taken)
        v.states = _states(v.fixes)
    return out, problems


def _page(title: str, body: str, root: str = "") -> str:
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{_e(title)}</title><link rel="stylesheet" href="{root}style.css"></head>
<body><main>
{body}
<footer>Built by mvpsync dashboard from scan reports and fix summaries. Each page is static HTML.</footer>
</main></body></html>
"""


def _readiness_bar(views: list[AppView]) -> str:
    total = len(views) or 1
    counts = {r: sum(v.report["readiness"] == r for v in views) for r in READINESS_ORDER}
    spans = "".join(f'<span class="{r}" style="width:{100 * n / total:.2f}%" title="{READINESS[r]}: {n}"></span>'
                    for r, n in counts.items() if n)
    legend = "".join(f'<span><i class="{r}"></i>'
                     f"{READINESS[r]}: {n}</span>" for r, n in counts.items())
    return f'<div class="bar">{spans}</div><div class="legend">{legend}</div>'


def _run_line(views: list[AppView]) -> str:
    runs = {json.dumps(v.run, sort_keys=True): v.run for v in views if v.run}
    if not runs:
        return '<p class="muted">No fix summaries found, so every finding shows as open.</p>'
    lines = []
    for run in runs.values():
        who = "a fake model (canned replies)" if run.get("provider") == "fake" else _e(run.get("model"))
        t = run.get("tokens") or {}
        lines.append(f"<li>AI fixes by {who}: {t.get('input', 0):,} tokens in, {t.get('output', 0):,} out, "
                     f"{t.get('calls', 0)} call(s), cap {t.get('cap', 0):,}.</li>")
    return f"<ul>{''.join(lines)}</ul>"


def render_portfolio(views: list[AppView], problems: list[str]) -> str:
    findings = [f for v in views for f in v.report["findings"]]
    sev = {s: sum(f["severity"] == s for f in findings) for s in SEVERITIES}
    fixed_rule = sum(v.count("rule") for v in views)
    fixed_ai = sum(v.count("ai") for v in views)
    human = sum(v.count("human") for v in views)
    open_ = sum(v.count("open") for v in views)
    targets = sorted({v.target_sdk for v in views if v.target_sdk})
    target = ", ".join(str(t) for t in targets) or "unknown"
    rows = []
    for v in views:
        a = v.report
        c = a["counts"]
        tgt = a["target_sdk"]["value"] if a.get("target_sdk") else None
        rows.append(
            f'<tr><td><a href="apps/{v.slug}.html">{_e(v.name)}</a></td><td>{_e(a["type_label"])}</td>'
            f'<td>{_e(tgt if tgt is not None else "unknown")}</td>'
            f'<td><span class="pill {a["readiness"]}">{READINESS.get(a["readiness"], a["readiness"])}</span></td>'
            f'<td class="high">{c["high"] or ""}</td><td class="medium">{c["medium"] or ""}</td>'
            f'<td class="low">{c["low"] or ""}</td>'
            f'<td>{v.count("rule") or ""}</td><td>{v.count("ai") or ""}</td>'
            f'<td class="high">{v.count("human") or ""}</td><td>{v.count("open") or ""}</td>'
            f'<td class="muted">{_e((v.fixes or {}).get("verified_by", ""))}</td></tr>')
    warn = ""
    if problems:
        warn = "<h2>Not shown</h2><ul>" + "".join(f"<li>{_e(p)}</li>" for p in problems) + "</ul>"
    body = f"""<h1>Portfolio readiness for target SDK {_e(target)}</h1>
<div class="muted">{len(views)} app(s) · {len(findings)} finding(s)</div>
<div class="tiles">
<div class="tile"><b class="high">{sev['high']}</b>high-severity findings</div>
<div class="tile"><b>{fixed_rule}</b>fixed by rules</div>
<div class="tile"><b class="ready">{fixed_ai}</b>fixed by AI</div>
<div class="tile"><b class="high">{human}</b>need a human</div>
<div class="tile"><b>{open_}</b>open (no fix run yet)</div>
</div>
<h2>Readiness</h2>
{_readiness_bar(views)}
<h2>Apps</h2>
<table><thead><tr><th>App</th><th>Type</th><th>Target</th><th>Readiness</th>
<th>High</th><th>Medium</th><th>Low</th><th>By rule</th><th>By AI</th><th>Human</th><th>Open</th>
<th>Checked by</th></tr></thead>
<tbody>{''.join(rows)}</tbody></table>
<h2>Fix runs</h2>
{_run_line(views)}
{warn}"""
    return _page(f"Portfolio readiness for target SDK {target}", body)


def _ai_block(fix: dict) -> str:
    attempts = fix.get("attempts") or []
    tries = "".join(f"<li>Attempt {a.get('number')}: {_e(a.get('outcome'))}"
                    f"{' · ' + _e(a.get('detail')) if a.get('detail') else ''}</li>" for a in attempts)
    files = ", ".join(f"<code>{_e(f)}</code>" for f in fix.get("files") or [])
    fallback = fix.get("fallback") or {}
    fb = (f"<p><b>Rule fix instead:</b> {_e(fallback.get('note'))}</p>" if fallback.get("applied") else "")
    diff = (f"<details><summary>Show the change</summary><pre class=\"diff\">{_e(fix['diff'])}</pre></details>"
            if fix.get("diff") else "")
    return (f"<p><b>AI fix:</b> {_e(fix.get('summary'))}</p>"
            f"{'<p><b>Files:</b> ' + files + '</p>' if files else ''}"
            f"{'<ul>' + tries + '</ul>' if tries else ''}{fb}{diff}")


def render_app(v: AppView) -> str:
    a = v.report
    tgt = a["target_sdk"]["value"] if a.get("target_sdk") else None
    fixes = v.fixes or {}
    ai = {x["id"]: x for x in fixes.get("ai_fixes", [])}
    rule = {x["id"]: x for x in fixes.get("rule_fixes", [])}
    items = []
    for f in a["findings"]:
        state = v.finding_state(f["id"])
        locs = "".join(f"<pre>{_e(loc['file'])}{':' + str(loc['line']) if loc.get('line') else ''}  "
                       f"{_e(loc.get('snippet'))}</pre>" for loc in f["locations"][:5])
        extra = ""
        if f["id"] in ai:
            extra = _ai_block(ai[f["id"]])
        elif f["id"] in rule and rule[f["id"]].get("applied"):
            files = ", ".join(f"<code>{_e(x)}</code>" for x in rule[f["id"]].get("files") or [])
            extra = f"<p><b>Rule fix:</b> {_e(rule[f['id']].get('note'))} {files}</p>"
        level = f"API {f['introduced_in']}" if f.get("introduced_in") else "Play requirement"
        items.append(
            f'<div class="finding"><h4><span class="pill {f["severity"]}">{f["severity"]}</span> '
            f'{_e(f["title"])} <span class="meta">{_e(f["id"])}</span> '
            f'<span class="state {state}">{STATE_LABEL[state]}</span></h4>'
            f'<div class="meta">{level} · {STATUS.get(f["status"], f["status"])}</div>'
            f"<p>{_e(f['summary'])}</p>{extra}"
            f"{'' if state in ('rule', 'ai') else '<p><b>Fix:</b> ' + _e(f['fix']) + '</p>'}{locs}</div>")
    if not items:
        items.append('<div class="finding ready">No gaps found.</div>')
    fw = f" · {_e(a['framework_version'])}" if a.get("framework_version") else ""
    checked = ""
    if fixes:
        checked = f"<p><b>Fixes checked by:</b> {_e(fixes.get('verified_by'))}</p>"
        if fixes.get("note"):
            checked += f"<p>{_e(fixes['note'])}</p>"
    body = f"""<nav><a href="../index.html">← Portfolio</a></nav>
<h1>{_e(v.name)}</h1>
<div class="muted">{_e(a['type_label'])}{fw} · target {_e(tgt if tgt is not None else 'unknown')} → {_e(v.target_sdk)}
 · scanned {_e(v.generated_at)}</div>
<div class="tiles">
<div class="tile"><b><span class="pill {a['readiness']}">{READINESS.get(a['readiness'], a['readiness'])}</span></b>readiness</div>
<div class="tile"><b>{v.count('rule')}</b>fixed by rules</div>
<div class="tile"><b class="ready">{v.count('ai')}</b>fixed by AI</div>
<div class="tile"><b class="high">{v.count('human')}</b>need a human</div>
</div>
{checked}
<h2>Findings</h2>
{''.join(items)}"""
    return _page(f"{v.name} · readiness", body, root="../")


def build_site(sources: list[Path], out: Path) -> tuple[list[Path], list[str]]:
    views, problems = collect(sources)
    out.mkdir(parents=True, exist_ok=True)
    (out / "apps").mkdir(exist_ok=True)
    written = []
    style = out / "style.css"
    style.write_text(DASH_CSS, encoding="utf-8")
    index = out / "index.html"
    index.write_text(render_portfolio(views, problems), encoding="utf-8")
    written += [index, style]
    for v in views:
        page = out / "apps" / f"{v.slug}.html"
        page.write_text(render_app(v), encoding="utf-8")
        written.append(page)
    data = out / "data.json"
    data.write_text(json.dumps({"apps": [{"name": v.name, "slug": v.slug, "readiness": v.report["readiness"],
                                          "states": v.states, "source": v.source} for v in views],
                                "problems": problems}, indent=2), encoding="utf-8")
    written.append(data)
    return written, problems
