"""The AI fix loop on the XML views demo app, with a fake model.

These tests prove the pipeline: prompts, edits, re-scan, verify commands, retry,
revert and the rule-fix fallback. They don't say anything about how good a real
model's fixes are; that's what the labelled CI run and the accuracy run are for.
"""

import json
import shutil
import sys
from pathlib import Path

import pytest

from mvpsync.ai.budget import TokenBudget
from mvpsync.ai.client import FakeClient
from mvpsync.ai.config import AiConfig
from mvpsync.ai.fixer import Verifier, ai_fix_app, run_summary, summary_markdown
from mvpsync.cli import main
from mvpsync.detect import detect_app
from mvpsync.portfolio import discover_projects

REPO = Path(__file__).resolve().parents[1]
DEMO = REPO / "demo-apps" / "notes-xml"
REPLIES = REPO / "scripts" / "ai-fake-replies" / "notes-xml"
GOOD = json.loads((REPLIES / "E2E-010.json").read_text())
ACTIVITY = "app/src/main/java/com/example/notes/MainActivity.java"
LAYOUT = "app/src/main/res/layout/activity_main.xml"
CONFIG = AiConfig(provider="fake", fake_replies=str(REPLIES))


def demo(tmp_path):
    root = tmp_path / "notes-xml"
    shutil.copytree(DEMO, root)
    return detect_app(discover_projects(root)[0], "notes-xml")


def run(app, replies, verifier=None, cap=200_000, config=CONFIG):
    queue = list(replies)
    client = FakeClient(responder=lambda req: queue.pop(0))
    budget = TokenBudget(cap)
    report = ai_fix_app(app, 37, config, client, budget, verifier or Verifier(build=False),
                        log=lambda s: None)
    return report, client, budget


def py(code: str) -> str:
    """A verify command that runs a line of Python in the app folder."""
    return f'"{sys.executable}" -c "{code}"'


def test_good_fix_is_kept(tmp_path):
    app = demo(tmp_path)
    report, client, budget = run(app, [GOOD])
    [ai] = report.ai_fixes
    assert ai.status == "fixed" and len(ai.attempts) == 1
    assert ai.files == [ACTIVITY, LAYOUT]
    assert "padForSystemBars" in (app.root / ACTIVITY).read_text()
    # The rule fix for E2E-010 was held back, so no fitsSystemWindows wrapper.
    assert "fitsSystemWindows" not in (app.root / LAYOUT).read_text()
    assert "E2E-010" not in [r.id for r in report.rule_fixes]
    assert {"SDK-001", "SDK-002"} <= {r.id for r in report.rule_fixes if r.applied}
    # The model saw the files after the rule fixes (target already raised).
    assert "targetSdk = 37" in client.requests[0].prompt
    assert budget.calls == 1 and budget.used > 0
    assert "+        padForSystemBars" in ai.diff

    data = run_summary([report], CONFIG, budget)
    assert data["apps"][0]["ai_fixes"][0]["status"] == "fixed"
    assert data["model"] == "fake"
    md = summary_markdown([report], CONFIG, budget)
    assert "fixed on attempt 1" in md and "a fake model" in md and "re-scan only" in md


def test_bad_edit_goes_back_once_with_the_error(tmp_path):
    app = demo(tmp_path)
    bad = {"summary": "x", "edits": [{"file": ACTIVITY, "search": "not in the file", "replace": "y"}]}
    report, client, _ = run(app, [bad, GOOD])
    [ai] = report.ai_fixes
    assert ai.status == "fixed"
    assert [a.outcome for a in ai.attempts] == ["edit-error", "fixed"]
    assert "couldn't be applied" in client.requests[1].prompt
    assert client.requests[1].attempt == 2


def test_failing_build_is_undone_and_the_rule_fix_used(tmp_path):
    app = demo(tmp_path)
    # Passes before the AI edit, fails once padForSystemBars is in the activity.
    check = py(f"import sys,pathlib; sys.exit('padForSystemBars' in pathlib.Path('{ACTIVITY}').read_text())")
    report, client, _ = run(app, [GOOD, GOOD], Verifier([check], log=lambda s: None))
    [ai] = report.ai_fixes
    assert ai.status == "needs-human"
    assert [a.outcome for a in ai.attempts] == ["build-failed", "build-failed"]
    assert "failed (exit 1)" in client.requests[1].prompt
    assert "padForSystemBars" not in (app.root / ACTIVITY).read_text()
    assert ai.fallback and ai.fallback.applied
    assert "fitsSystemWindows" in (app.root / LAYOUT).read_text()
    assert "E2E-010" in report.left


def test_edit_that_leaves_the_finding_fails_the_scan(tmp_path):
    app = demo(tmp_path)
    cosmetic = {"summary": "x", "edits": [{"file": LAYOUT, "search": 'android:textSize="22sp"',
                                           "replace": 'android:textSize="24sp"'}]}
    report, _, _ = run(app, [cosmetic, cosmetic])
    [ai] = report.ai_fixes
    assert [a.outcome for a in ai.attempts] == ["scan-failed", "scan-failed"]
    assert 'android:textSize="22sp"' in (app.root / LAYOUT).read_text() or ai.fallback.applied
    assert "still reports E2E-010" in ai.attempts[0].detail


def test_no_edits_means_a_human(tmp_path):
    app = demo(tmp_path)
    report, client, _ = run(app, [{"summary": "The root view is built in code I can't see.", "edits": []}])
    [ai] = report.ai_fixes
    assert ai.status == "needs-human" and "can't see" in ai.summary
    assert len(client.requests) == 1


def test_app_that_doesnt_build_gets_no_model_call(tmp_path):
    app = demo(tmp_path)
    report, client, _ = run(app, [GOOD], Verifier([py("import sys; sys.exit(3)")], log=lambda s: None))
    assert client.requests == []
    assert "didn't build before any AI edit" in report.note
    assert report.ai_fixes[0].status == "needs-human"


def test_token_cap_stops_before_the_call(tmp_path):
    app = demo(tmp_path)
    report, client, budget = run(app, [GOOD], cap=50)
    assert client.requests == [] and budget.calls == 0
    [ai] = report.ai_fixes
    assert ai.attempts[0].outcome == "token-cap" and "token cap reached" in ai.summary
    assert ai.fallback.applied


def test_default_verify_commands(tmp_path):
    app = demo(tmp_path)
    [cmd] = Verifier().default_commands(app)
    assert cmd[:3] == ["gradle", "-p", str(app.android_root)]
    assert cmd[-1] == "assembleDebug" and "lintDebug" not in cmd
    assert Verifier().lint_command(app)[-1] == "lintDebug"
    assert Verifier([py("pass")]).lint_command(app) is None
    (app.android_root / "gradlew").write_text("#!/bin/sh\n")
    assert Verifier().default_commands(app)[0][0] == str(app.android_root / "gradlew")


def fake_gradlew(app, lint_lines_file):
    """A gradlew that builds nothing and writes the lint report from a file the test controls."""
    report = app.modules[0].path / "build" / "intermediates" / "lint" / "lint-results-debug.txt"
    script = app.android_root / "gradlew"
    script.write_text(f"""#!/bin/sh
case "$*" in
  *lintDebug*)
    mkdir -p "{report.parent}"
    sed "s#ROOT#{app.root.resolve()}#" "{lint_lines_file}" > "{report}"
    if grep -q ': Error: ' "{report}"; then exit 1; fi ;;
esac
exit 0
""")
    script.chmod(0o755)


def test_lint_errors_already_there_dont_block_a_fix(tmp_path):
    app = demo(tmp_path)
    lines = tmp_path / "lint.txt"
    lines.write_text("ROOT/app/src/main/java/Main.kt:60: Error: onBackPressed is no longer called "
                     "[GestureBackNavigation]\nROOT/app/x.xml:3: Warning: meh [Something]\n")
    fake_gradlew(app, lines)
    report, _, _ = run(app, [GOOD], Verifier(log=lambda s: None))
    [ai] = report.ai_fixes
    assert ai.status == "fixed"
    assert "Lint already reported 1 error(s)" in report.note and "GestureBackNavigation" in report.note


def test_a_new_lint_error_fails_the_fix(tmp_path):
    app = demo(tmp_path)
    lines = tmp_path / "lint.txt"
    lines.write_text("")
    fake_gradlew(app, lines)
    verifier = Verifier(log=lambda s: None)
    assert verifier.run(app, record_lint=True) == (True, "")
    lines.write_text("ROOT/app/src/main/res/layout/activity_main.xml:7: Error: bad inset [NewIssue]\n")
    ok, why = verifier.run(app)
    assert not ok and "1 new error(s): NewIssue in app/src/main/res/layout/activity_main.xml" in why


def test_lint_that_fails_without_a_report_fails(tmp_path):
    app = demo(tmp_path)
    script = app.android_root / "gradlew"
    script.write_text('#!/bin/sh\ncase "$*" in *lintDebug*) echo boom; exit 1 ;; esac\nexit 0\n')
    script.chmod(0o755)
    ok, why = Verifier(log=lambda s: None).run(app, record_lint=True)
    assert not ok and "without a lint report" in why and "boom" in why


def test_cli_ai_fix_with_fake_model(tmp_path, capsys):
    app = demo(tmp_path)
    out_md, out_json = tmp_path / "s.md", tmp_path / "s.json"
    code = main(["fix", str(app.root), "--ai", "--provider", "fake", "--fake-replies", str(REPLIES),
                 "--verify-cmd", py("pass"), "--summary", str(out_md), "--json", str(out_json)])
    assert code == 0
    assert "AI fixed    E2E-010" in capsys.readouterr().out
    assert json.loads(out_json.read_text())["apps"][0]["ai_fixes"][0]["status"] == "fixed"
    assert "custom commands" in out_md.read_text()


def test_cli_ai_needs_a_key_and_no_dry_run(tmp_path, capsys, monkeypatch):
    app = demo(tmp_path)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.chdir(tmp_path)
    assert main(["fix", str(app.root), "--ai"]) == 2
    assert "set the ANTHROPIC_API_KEY environment variable" in capsys.readouterr().err
    assert main(["fix", str(app.root), "--ai", "--dry-run", "--provider", "fake",
                 "--fake-replies", str(REPLIES)]) == 2
