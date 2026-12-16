"""Turn scan results into a portfolio report: JSON for tools, HTML for clients."""

from __future__ import annotations

import html
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from mvpsync import __version__
from mvpsync.checks import SEVERITIES, Finding
from mvpsync.detect import App
from mvpsync.gradle import SdkValue

READINESS = {
    "ready": "Ready",
    "bump-only": "Version bump only",
    "minor": "Minor fixes",
    "needs-work": "Needs work",
    "at-risk": "At risk",
}
STATUS = {"live": "Affects users now", "upcoming": "Starts when the target is raised",
          "unknown": "Target unknown"}


@dataclass
class AppResult:
    app: App
    findings: list[Finding]

    @property
    def readiness(self) -> str:
        behaviour = [f for f in self.findings if not f.id.startswith("SDK-")]
        sev = {f.recipe.severity for f in behaviour}
        if not behaviour and self.findings:
            return "bump-only"
        if "high" in sev:
            return "at-risk"
        if "medium" in sev:
            return "needs-work"
        if "low" in sev:
            return "minor"
        return "ready"

    def counts(self) -> dict[str, int]:
        return {s: sum(f.recipe.severity == s for f in self.findings) for s in SEVERITIES}


def _sdk(v: SdkValue) -> dict:
    return {"value": v.value, "expression": v.raw, "source": v.source, "note": v.note}


def _rel(path: Path, base: Path) -> str:
    try:
        rel = path.resolve().relative_to(base.resolve())
        return str(rel) or "."
    except ValueError:
        return path.name


def build_report(results: list[AppResult], target_sdk: int, portfolio: Path,
                 skipped: list[dict] | None = None) -> dict:
    apps = []
    for r in results:
        a = r.app
        p = a.primary
        apps.append({
            "name": a.name,
            "path": _rel(a.root, portfolio),
            "type": a.app_type,
            "type_label": a.type_label,
            "framework_version": a.framework_version,
            "target_sdk": _sdk(a.target_sdk),
            "compile_sdk": _sdk(p.compile_sdk) if p else None,
            "min_sdk": _sdk(p.min_sdk) if p else None,
            "modules": {"app": len(a.app_modules), "library": len(a.modules) - len(a.app_modules)},
            "readiness": r.readiness,
            "counts": r.counts(),
            "findings": [{
                "id": f.id,
                "title": f.recipe.title,
                "severity": f.recipe.severity,
                "introduced_in": f.recipe.introduced_in or None,
                "status": f.status,
                "autofix": f.recipe.autofix,
                "confidence": f.recipe.confidence,
                "summary": f.recipe.summary,
                "fix": f.recipe.fix,
                "docs": f.recipe.docs,
                "detail": f.detail,
                "locations": [{"file": loc.file, "line": loc.line, "snippet": loc.snippet}
                              for loc in f.locations],
            } for f in r.findings],
        })
    all_findings = [f for r in results for f in r.findings]
    return {
        "tool": "mvpsync",
        "version": __version__,
        "generated_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "target_sdk": target_sdk,
        "summary": {
            "apps": len(results),
            "readiness": {k: sum(r.readiness == k for r in results) for k in READINESS},
            "findings": {s: sum(f.recipe.severity == s for f in all_findings) for s in SEVERITIES},
            "autofix": {k: sum(f.recipe.autofix == k for f in all_findings) for k in ("yes", "partial", "no")},
        },
        "apps": apps,
        "skipped": [{"name": s["name"], "reason": s["reason"]} for s in (skipped or [])],
    }


def write_json(report: dict, path: Path) -> None:
    path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


# ---- HTML ---------------------------------------------------------------------

CSS = """
:root { --fg:#1d2433; --muted:#5b6475; --line:#e3e6ec; --bg:#fff; --panel:#f6f7f9;
  --high:#b42318; --medium:#b54708; --low:#475467; --ok:#067647; }
* { box-sizing: border-box; }
body { font: 15px/1.5 -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
  color: var(--fg); background: var(--bg); margin: 0; }
main { max-width: 1040px; margin: 0 auto; padding: 32px 20px 64px; }
h1 { font-size: 26px; margin: 0 0 4px; } h2 { font-size: 20px; margin: 40px 0 8px; }
.muted { color: var(--muted); }
.tiles { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 12px; margin: 24px 0; }
.tile { background: var(--panel); border-radius: 10px; padding: 14px 16px; }
.tile b { display: block; font-size: 26px; font-variant-numeric: tabular-nums; }
table { width: 100%; border-collapse: collapse; font-variant-numeric: tabular-nums; }
th, td { text-align: left; padding: 8px 10px; border-bottom: 1px solid var(--line); vertical-align: top; }
th { font-size: 13px; color: var(--muted); font-weight: 600; }
.pill { display: inline-block; border-radius: 999px; padding: 1px 10px; font-size: 12px; font-weight: 600;
  border: 1px solid currentColor; white-space: nowrap; }
.high, .at-risk { color: var(--high); } .medium, .needs-work { color: var(--medium); }
.low, .minor { color: var(--low); } .ready, .bump-only { color: var(--ok); }
details.app { border: 1px solid var(--line); border-radius: 10px; margin: 12px 0; padding: 0 16px; }
details.app > summary { cursor: pointer; padding: 14px 0; font-weight: 600; list-style: none; }
details.app > summary::-webkit-details-marker { display: none; }
.finding { border-top: 1px solid var(--line); padding: 14px 0; }
.finding h4 { margin: 0 0 4px; font-size: 15px; }
.meta { font-size: 13px; color: var(--muted); }
code, pre { font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 12.5px; }
pre { background: var(--panel); padding: 8px 10px; border-radius: 6px; overflow-x: auto; margin: 6px 0 0; }
a { color: #175cd3; }
footer { margin-top: 48px; font-size: 13px; color: var(--muted); }
"""


def _e(text) -> str:
    return html.escape("" if text is None else str(text))


def _sdk_cell(sdk: dict | None, target: int | None = None) -> str:
    if not sdk or sdk["value"] is None:
        note = sdk["note"] if sdk else ""
        return f'<span class="muted" title="{_e(note)}">unknown</span>'
    val = sdk["value"]
    cls = "" if target is None or val >= target else ' class="high"'
    return f"<span{cls}>{val}</span>"


def render_html(report: dict) -> str:
    s = report["summary"]
    t = report["target_sdk"]
    rows, sections = [], []
    for a in report["apps"]:
        c = a["counts"]
        auto = sum(f["autofix"] == "yes" for f in a["findings"])
        rows.append(
            f"<tr><td><a href=\"#{_e(a['name'])}\">{_e(a['name'])}</a></td><td>{_e(a['type_label'])}</td>"
            f"<td>{_sdk_cell(a['target_sdk'], t)}</td>"
            f"<td><span class=\"pill {a['readiness']}\">{READINESS[a['readiness']]}</span></td>"
            f"<td class=\"high\">{c['high'] or ''}</td><td class=\"medium\">{c['medium'] or ''}</td>"
            f"<td class=\"low\">{c['low'] or ''}</td><td>{auto or ''}</td></tr>")
        items = []
        for f in a["findings"]:
            locs = "".join(
                f"<pre>{_e(loc['file'])}{':' + str(loc['line']) if loc['line'] else ''}  {_e(loc['snippet'])}</pre>"
                for loc in f["locations"][:5])
            more = (f'<div class="meta">and {len(f["locations"]) - 5} more places</div>'
                    if len(f["locations"]) > 5 else "")
            docs = " · ".join(f'<a href="{_e(d)}">docs</a>' for d in f["docs"][:2])
            level = f"API {f['introduced_in']}" if f["introduced_in"] else "Play requirement"
            review = " · needs review" if f["confidence"] == "review" else ""
            detail = f"<div>{_e(f['detail'])}</div>" if f["detail"] else ""
            items.append(
                f'<div class="finding"><h4><span class="pill {f["severity"]}">{f["severity"]}</span> '
                f'{_e(f["title"])} <span class="meta">{_e(f["id"])}</span></h4>'
                f'<div class="meta">{level} · {STATUS[f["status"]]} · automatic fix: {f["autofix"]}{review} · {docs}</div>'
                f"<p>{_e(f['summary'])}</p>{detail}<p><b>Fix:</b> {_e(f['fix'])}</p>{locs}{more}</div>")
        if not items:
            items.append('<div class="finding ready">No gaps found.</div>')
        fw = f" · {_e(a['framework_version'])}" if a["framework_version"] else ""
        note = a["target_sdk"]["note"]
        note_html = f'<div class="meta">Target SDK: {_e(note)}</div>' if note else ""
        sections.append(
            f'<details class="app" id="{_e(a["name"])}" {"open" if a["readiness"] != "ready" else ""}>'
            f'<summary>{_e(a["name"])} <span class="muted">· {_e(a["type_label"])}{fw} · target '
            f'{_e(a["target_sdk"]["value"] or "unknown")} → {t}</span> '
            f'<span class="pill {a["readiness"]}">{READINESS[a["readiness"]]}</span></summary>'
            f'{note_html}{"".join(items)}</details>')
    r = s["readiness"]
    skipped = report.get("skipped") or []
    skipped_html = ""
    if skipped:
        items = "".join(f"<li>{_e(x['name'])}: {_e(x['reason'])}</li>" for x in skipped)
        skipped_html = f"<h2>Not checked</h2><ul>{items}</ul>"
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Target SDK {t} readiness report</title><style>{CSS}</style></head>
<body><main>
<h1>Target SDK {t} readiness report</h1>
<div class="muted">{s['apps']} app(s) scanned · generated {_e(report['generated_at'])}</div>
<div class="tiles">
<div class="tile"><b class="at-risk">{r['at-risk']}</b>at risk</div>
<div class="tile"><b class="needs-work">{r['needs-work']}</b>need work</div>
<div class="tile"><b class="ready">{r['ready'] + r['bump-only'] + r['minor']}</b>ready, bump only or minor fixes</div>
<div class="tile"><b>{s['autofix']['yes'] + s['autofix']['partial']}</b>gaps we can fix fully or partly</div>
</div>
<h2>Apps</h2>
<table><thead><tr><th>App</th><th>Type</th><th>Target</th><th>Readiness</th>
<th>High</th><th>Medium</th><th>Low</th><th>Auto-fixable</th></tr></thead>
<tbody>{''.join(rows)}</tbody></table>
<h2>Details</h2>
{''.join(sections)}
{skipped_html}
<footer>"Affects users now" means the app already targets the level where the change starts.
"Needs review" marks gaps found by code patterns that a developer should confirm.
Generated by mvpsync {_e(report['version'])}.</footer>
</main></body></html>
"""


def write_html(report: dict, path: Path) -> None:
    path.write_text(render_html(report), encoding="utf-8")
