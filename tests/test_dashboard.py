import json
import shutil
from html.parser import HTMLParser
from pathlib import Path

from mvpsync.cli import main
from mvpsync.dashboard import build_site, collect, slugify

ROOT = Path(__file__).resolve().parents[1]


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.hrefs = []

    def handle_starttag(self, tag, attrs):
        if tag in ("a", "link"):
            self.hrefs += [v for k, v in attrs if k == "href"]


def scan(portfolio, out):
    assert main(["scan", str(portfolio), "--out", str(out), "--quiet"]) == 0


def fix_summary(app, ai_fixes, rule_fixes=(), left=(), provider="fake"):
    return {"version": 1, "provider": provider, "model": "fake",
            "tokens": {"input": 1200, "output": 300, "cap": 200000, "calls": 2},
            "apps": [{"app": app, "app_type": "xml-views", "target_sdk": 37,
                      "rule_fixes": list(rule_fixes), "ai_fixes": list(ai_fixes),
                      "left": list(left), "verified_by": "build, lint, unit tests and re-scan",
                      "note": ""}]}


def test_dashboard_from_a_scan_alone(portfolio, tmp_path):
    scan(portfolio, tmp_path / "reports")
    assert main(["dashboard", str(tmp_path / "reports"), "--out", str(tmp_path / "site")]) == 0
    site = tmp_path / "site"
    index = (site / "index.html").read_text()
    assert "Portfolio readiness for target SDK 37" in index
    assert "No fix summaries found" in index
    for name in ("xml-notes", "compose-shop", "capacitor-news"):
        assert f'href="apps/{name}.html"' in index
        assert (site / "apps" / f"{name}.html").is_file()
    data = json.loads((site / "data.json").read_text())
    assert len(data["apps"]) == 5
    # Worst readiness first, and no absolute paths leak into the site.
    assert data["apps"][0]["readiness"] == "at-risk"
    assert all(not a["source"].startswith("/") for a in data["apps"])


def test_every_link_in_the_site_resolves(portfolio, tmp_path):
    scan(portfolio, tmp_path / "reports")
    build_site([tmp_path / "reports"], tmp_path / "site")
    for page in (tmp_path / "site").rglob("*.html"):
        parser = Links()
        parser.feed(page.read_text())
        for href in parser.hrefs:
            if href.startswith(("http://", "https://", "#")):
                continue
            assert (page.parent / href).resolve().is_file(), f"{page.name} links to missing {href}"


def test_fix_summary_marks_each_finding(portfolio, tmp_path):
    reports = tmp_path / "reports"
    scan(portfolio, reports)
    report = json.loads((reports / "report.json").read_text())
    app = next(a for a in report["apps"] if a["name"] == "xml-notes")
    ids = [f["id"] for f in app["findings"]]
    assert len(ids) >= 4
    rule_id, ai_id, human_id, fallback_id = ids[:4]
    summary = fix_summary(
        "xml-notes",
        ai_fixes=[
            {"id": ai_id, "title": "t", "status": "fixed", "summary": "Padded the toolbar.",
             "files": ["app/src/main/res/layout/activity_main.xml"], "diff": "--- a\n+++ b\n+<pad/>",
             "attempts": [{"number": 1, "outcome": "fixed", "detail": "", "input_tokens": 1, "output_tokens": 1}],
             "fallback": None},
            {"id": human_id, "title": "t", "status": "needs-human", "summary": "Build failed twice.",
             "files": [], "diff": "", "attempts": [{"number": 1, "outcome": "build-failed", "detail": "x"},
                                                   {"number": 2, "outcome": "build-failed", "detail": "y"}],
             "fallback": None},
            {"id": fallback_id, "title": "t", "status": "needs-human", "summary": "Model gave up.",
             "files": [], "diff": "", "attempts": [], "fallback": {"id": fallback_id, "applied": True,
                                                                   "note": "rule fix", "files": []}},
        ],
        rule_fixes=[{"id": rule_id, "applied": True, "note": "Raised targetSdk.", "files": ["app/build.gradle"]}],
        left=[human_id])
    (reports / "xml-notes-fixes.json").write_text(json.dumps(summary))
    views, problems = collect([reports])
    assert problems == []
    view = next(v for v in views if v.name == "xml-notes")
    assert view.finding_state(rule_id) == "rule"
    assert view.finding_state(ai_id) == "ai"
    assert view.finding_state(human_id) == "human"
    assert view.finding_state(fallback_id) == "rule"
    assert all(view.finding_state(i) == "open" for i in ids[4:])

    build_site([reports], tmp_path / "site")
    page = (tmp_path / "site" / "apps" / "xml-notes.html").read_text()
    assert "Padded the toolbar." in page and "&lt;pad/&gt;" in page
    assert "Attempt 2: build-failed" in page
    assert "fixed by AI" in page and "needs a human" in page
    index = (tmp_path / "site" / "index.html").read_text()
    assert "AI fixes by a fake model (canned replies)" in index
    assert "1,200 tokens in" in index


def test_newest_scan_wins_and_unknown_apps_are_reported(portfolio, tmp_path):
    old, new = tmp_path / "old", tmp_path / "new"
    scan(portfolio, old)
    scan(portfolio, new)
    data = json.loads((old / "report.json").read_text())
    data["generated_at"] = "2000-01-01T00:00:00Z"
    (old / "report.json").write_text(json.dumps(data))
    (new / "stray-fixes.json").write_text(json.dumps(fix_summary("no-such-app", [])))
    views, problems = collect([old, new, tmp_path / "missing"])
    assert len(views) == 5
    assert all(v.generated_at != "2000-01-01T00:00:00Z" for v in views)
    assert any("no-such-app" in p for p in problems)
    assert any("missing" in p and "does not exist" in p for p in problems)


def test_html_is_escaped(portfolio, tmp_path):
    reports = tmp_path / "reports"
    scan(portfolio, reports)
    data = json.loads((reports / "report.json").read_text())
    data["apps"][0]["name"] = "<script>alert(1)</script>"
    (reports / "report.json").write_text(json.dumps(data))
    build_site([reports], tmp_path / "site")
    index = (tmp_path / "site" / "index.html").read_text()
    assert "<script>" not in index and "&lt;script&gt;" in index
    assert (tmp_path / "site" / "apps" / "script-alert-1-script.html").is_file()


def test_slugs_are_unique():
    taken = set()
    assert [slugify(n, taken) for n in ("Notes App", "notes-app", "", "apps/Notes")] == \
        ["notes-app", "notes-app-2", "app", "apps-notes"]


def test_dashboard_with_nothing_to_show(tmp_path, capsys):
    (tmp_path / "empty").mkdir()
    assert main(["dashboard", str(tmp_path / "empty"), "--out", str(tmp_path / "site")]) == 1
    assert "no report.json" in capsys.readouterr().err


def test_demo_apps_end_to_end_with_the_fake_model(tmp_path):
    apps = tmp_path / "apps"
    for name in ("notes-xml", "notes-rn"):
        shutil.copytree(ROOT / "demo-apps" / name, apps / name,
                        ignore=shutil.ignore_patterns("node_modules", "build", ".gradle"))
    reports = tmp_path / "reports"
    scan(apps, reports)
    for name in ("notes-xml", "notes-rn"):
        assert main(["fix", str(apps / name), "--ai", "--provider", "fake",
                     "--fake-replies", str(ROOT / "scripts" / "ai-fake-replies" / name),
                     "--no-build", "--json", str(reports / f"{name}-fixes.json")]) == 0
    views, problems = collect([reports])
    assert problems == []
    by_name = {v.name: v for v in views}
    assert by_name["notes-xml"].finding_state("E2E-010") == "ai"
    assert by_name["notes-rn"].finding_state("RN-010") == "ai"
    assert by_name["notes-rn"].finding_state("RN-011") == "ai"


def test_history_across_scans(portfolio, tmp_path):
    first, second = tmp_path / "week1", tmp_path / "week2"
    scan(portfolio, first)
    scan(portfolio, second)
    old = json.loads((first / "report.json").read_text())
    old["generated_at"] = "2026-12-01T09:00:00+00:00"
    # A week ago xml-notes had one more high finding.
    app = next(a for a in old["apps"] if a["name"] == "xml-notes")
    app["counts"]["high"] += 1
    (first / "report.json").write_text(json.dumps(old))
    build_site([first, second], tmp_path / "site")
    index = (tmp_path / "site" / "index.html").read_text()
    assert "<h2>History</h2>" in index and "2026-12-01 09:00" in index
    assert 'class="down"' in index      # high findings went down
    page = (tmp_path / "site" / "apps" / "xml-notes.html").read_text()
    assert "<h2>History</h2>" in page and 'class="down"' in page
    data = json.loads((tmp_path / "site" / "data.json").read_text())
    assert len(data["scans"]) == 2
    xml = next(a for a in data["apps"] if a["name"] == "xml-notes")
    assert [h["generated_at"][:10] for h in xml["history"]][0] == "2026-12-01"


def test_one_scan_has_no_history(portfolio, tmp_path):
    scan(portfolio, tmp_path / "reports")
    build_site([tmp_path / "reports"], tmp_path / "site")
    assert "History" not in (tmp_path / "site" / "index.html").read_text()


def test_screenshots_are_copied_and_shown_in_order(portfolio, tmp_path):
    reports = tmp_path / "reports"
    scan(portfolio, reports)
    shots = tmp_path / "shots" / "xml-notes"
    shots.mkdir(parents=True)
    for name in ("ai-fixed.png", "before.png", "bumped.png", "notes.txt", "tablet view.png"):
        (shots / name).write_bytes(b"\x89PNG fake")
    # Screenshots inside a report folder are found without --screenshots.
    (reports / "screenshots" / "compose-shop").mkdir(parents=True)
    (reports / "screenshots" / "compose-shop" / "before.png").write_bytes(b"\x89PNG")
    assert main(["dashboard", str(reports), "--out", str(tmp_path / "site"),
                 "--screenshots", str(tmp_path / "shots")]) == 0
    site = tmp_path / "site"
    page = (site / "apps" / "xml-notes.html").read_text()
    order = [page.index(c) for c in ("Before: as written", "Only the target SDK raised",
                                     "After the AI fixes", "tablet view")]
    assert order == sorted(order)
    assert 'src="xml-notes/tablet%20view.png"' in page
    assert (site / "apps" / "xml-notes" / "before.png").read_bytes() == b"\x89PNG fake"
    assert not (site / "apps" / "xml-notes" / "notes.txt").exists()
    assert (site / "apps" / "compose-shop" / "before.png").is_file()
    assert "Screenshots" not in (site / "apps" / "capacitor-news.html").read_text()
    for page in site.rglob("*.html"):
        parser = Links()
        parser.feed(page.read_text())
        for href in parser.hrefs:
            if not href.startswith(("http", "#")):
                assert (page.parent / href.replace("%20", " ")).is_file(), href


def test_an_app_name_cant_reach_outside_the_screenshots_folder(portfolio, tmp_path):
    reports = tmp_path / "reports"
    scan(portfolio, reports)
    data = json.loads((reports / "report.json").read_text())
    data["apps"][0]["name"] = "../secret"
    (reports / "report.json").write_text(json.dumps(data))
    (tmp_path / "secret").mkdir()
    (tmp_path / "secret" / "key.png").write_bytes(b"x")
    (tmp_path / "shots").mkdir()
    build_site([reports], tmp_path / "site", [tmp_path / "shots"])
    assert not list((tmp_path / "site").rglob("key.png"))
