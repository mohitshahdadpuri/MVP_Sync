import json

from mvpsync.checks import load_recipes, run_checks
from mvpsync.cli import main
from mvpsync.detect import detect_app
from mvpsync.portfolio import discover_projects
from mvpsync.report import AppResult, build_report, render_html


def results_for(portfolio, target=37):
    recipes = load_recipes()
    out = []
    for project in discover_projects(portfolio):
        app = detect_app(project)
        out.append(AppResult(app, run_checks(app, target, recipes)))
    return out


def test_report_summary_and_readiness(portfolio):
    report = build_report(results_for(portfolio), 37, portfolio)
    assert report["target_sdk"] == 37
    assert report["summary"]["apps"] == 5
    by_name = {a["name"]: a for a in report["apps"]}
    assert by_name["xml-notes"]["readiness"] == "at-risk"
    assert by_name["compose-shop"]["readiness"] == "bump-only"
    assert by_name["capacitor-news"]["readiness"] == "needs-work"
    assert sum(report["summary"]["readiness"].values()) == 5


def test_report_paths_are_relative_to_the_portfolio(portfolio):
    report = build_report(results_for(portfolio), 37, portfolio)
    for a in report["apps"]:
        assert not a["path"].startswith("/")
        for f in a["findings"]:
            for loc in f["locations"]:
                assert not loc["file"].startswith("/")


def test_report_finding_fields(portfolio):
    report = build_report(results_for(portfolio), 37, portfolio)
    xml = next(a for a in report["apps"] if a["name"] == "xml-notes")
    pb = next(f for f in xml["findings"] if f["id"] == "PB-001")
    assert pb["severity"] == "high" and pb["introduced_in"] == 36 and pb["status"] == "upcoming"
    assert pb["docs"] and pb["locations"][0]["line"] == 16
    assert xml["target_sdk"]["value"] == 34


def test_ready_app_at_lower_target(portfolio):
    report = build_report(results_for(portfolio / "compose-shop", target=35), 35, portfolio / "compose-shop")
    assert report["apps"][0]["readiness"] == "ready"


def test_html_escapes_code_snippets(portfolio):
    report = build_report(results_for(portfolio), 37, portfolio)
    page = render_html(report)
    assert page.startswith("<!DOCTYPE html>")
    assert "Target SDK 37 readiness report" in page
    # The manifest snippet contains a tag; it must be escaped, never injected.
    assert "&lt;item name=" in page
    assert '<item name="android:windowOptOutEdgeToEdgeEnforcement">' not in page


def test_cli_writes_both_reports(portfolio, tmp_path, capsys):
    out = tmp_path / "reports"
    assert main(["scan", str(portfolio), "--out", str(out), "--quiet"]) == 0
    data = json.loads((out / "report.json").read_text())
    assert data["summary"]["apps"] == 5
    assert (out / "report.html").read_text().startswith("<!DOCTYPE html>")
    assert "Summary: 2 at risk" in capsys.readouterr().out
