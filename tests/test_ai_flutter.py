"""AI fixes on the Flutter demo app (FL-010, FL-011), with the fake model."""

import shutil
from pathlib import Path

from mvpsync.ai.budget import TokenBudget
from mvpsync.ai.client import FakeClient
from mvpsync.ai.config import AiConfig
from mvpsync.ai.fixer import Verifier, ai_fix_app
from mvpsync.checks import load_recipes, run_checks
from mvpsync.detect import detect_app
from mvpsync.portfolio import discover_projects

REPO = Path(__file__).resolve().parents[1]
DEMO = REPO / "demo-apps" / "notes-flutter"
REPLIES = REPO / "scripts" / "ai-fake-replies" / "notes-flutter"


def demo(tmp_path):
    root = tmp_path / "notes-flutter"
    shutil.copytree(DEMO, root)
    return detect_app(discover_projects(root)[0], "notes-flutter")


def test_demo_has_the_gaps(tmp_path):
    app = demo(tmp_path)
    assert app.app_type == "flutter"
    ids = {f.id for f in run_checks(app, 37, load_recipes())}
    assert {"SDK-001", "FL-010", "FL-011"} <= ids
    assert "E2E-010" not in ids


def test_fake_model_fixes_both(tmp_path):
    app = demo(tmp_path)
    client = FakeClient(REPLIES)
    report = ai_fix_app(app, 37, AiConfig(provider="fake", fake_replies=str(REPLIES)), client,
                        TokenBudget(200_000), Verifier(build=False), log=lambda s: None)
    assert [(a.id, a.status) for a in report.ai_fixes] == [("FL-010", "fixed"), ("FL-011", "fixed")]
    assert [r.id for r in report.rule_fixes if r.applied] == ["SDK-001"]
    code = (app.root / "lib" / "main.dart").read_text()
    assert "SafeArea(" in code and "MediaQuery.paddingOf(context).bottom" in code
    assert "statusBarColor" not in code and "statusBarIconBrightness: Brightness.light" in code
    again = detect_app(discover_projects(app.root)[0], "notes-flutter")
    assert not {f.id for f in run_checks(again, 37, load_recipes())} & {"FL-010", "FL-011", "SDK-001"}
    # FL-010 has no line to point at, so its prompt relies on the recipe's context files.
    first = client.requests[0].prompt
    assert "For Flutter apps" in first and "=== lib/main.dart ===" in first and "=== pubspec.yaml ===" in first


def test_flutter_verify_commands(tmp_path):
    app = demo(tmp_path)
    assert Verifier().default_commands(app) == [
        ["flutter", "pub", "get"],
        ["flutter", "analyze", "--no-fatal-infos", "--no-fatal-warnings"],
        ["flutter", "test"],
        ["flutter", "build", "apk", "--debug"],
    ]
    shutil.rmtree(app.root / "test")
    assert ["flutter", "test"] not in Verifier().default_commands(app)
