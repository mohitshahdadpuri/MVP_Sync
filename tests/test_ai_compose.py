"""AI fixes on the Compose demo app (E2E-010, PB-001), with the fake model."""

import shutil
from pathlib import Path

import pytest

from mvpsync.ai.budget import TokenBudget
from mvpsync.ai.client import FakeClient
from mvpsync.ai.config import AiConfig
from mvpsync.ai.fixer import Verifier, ai_fix_app
from mvpsync.ai.prompt import ai_owned, ai_settings, applies
from mvpsync.checks import Recipe, RecipeError, load_recipes, run_checks
from mvpsync.detect import detect_app
from mvpsync.portfolio import discover_projects

REPO = Path(__file__).resolve().parents[1]
DEMO = REPO / "demo-apps" / "notes-compose"
REPLIES = REPO / "scripts" / "ai-fake-replies" / "notes-compose"
ACTIVITY = Path("app/src/main/java/com/example/notescompose/MainActivity.kt")


def demo(tmp_path):
    root = tmp_path / "notes-compose"
    shutil.copytree(DEMO, root)
    return detect_app(discover_projects(root)[0], "notes-compose")


def test_demo_has_the_gaps(tmp_path):
    app = demo(tmp_path)
    assert app.app_type == "compose"
    ids = {f.id for f in run_checks(app, 37, load_recipes())}
    assert {"SDK-001", "E2E-010", "PB-001"} <= ids


def test_by_type_settings_pick_the_compose_guide(tmp_path):
    app = demo(tmp_path)
    findings = {f.id: f for f in run_checks(app, 37, load_recipes())}
    e2e = findings["E2E-010"]
    assert applies(e2e, app)
    assert "enableEdgeToEdge()" in ai_settings(e2e, app)["guide"]
    assert "EdgeToEdge.enable(this)" in ai_settings(e2e)["guide"]  # the XML views guide
    assert ai_owned(app, list(findings.values())) == {"E2E-010"}


def test_by_type_is_validated(tmp_path):
    head = ('id = "X"\ntitle = "t"\nintroduced_in = 35\nseverity = "low"\nautofix = "no"\n'
            'summary = "s"\nfix = "f"\nmatch = []\n[ai]\napp_types = ["xml-views"]\n')
    good = tmp_path / "good.toml"
    good.write_text(head + '[ai.by_type.compose]\nguide = "g"\ncontext = ["*.kt"]\n')
    assert Recipe.from_toml(good).ai["by_type"]["compose"]["guide"] == "g"
    bad = tmp_path / "bad.toml"
    bad.write_text(head + '[ai.by_type.compose]\napp_types = ["compose"]\n')
    with pytest.raises(RecipeError, match="unknown key"):
        Recipe.from_toml(bad)


def test_fake_model_fixes_both(tmp_path):
    app = demo(tmp_path)
    client = FakeClient(REPLIES)
    report = ai_fix_app(app, 37, AiConfig(provider="fake", fake_replies=str(REPLIES)), client,
                        TokenBudget(200_000), Verifier(build=False), log=lambda s: None)
    assert sorted((a.id, a.status) for a in report.ai_fixes) == [("E2E-010", "fixed"), ("PB-001", "fixed")]
    assert [r.id for r in report.rule_fixes if r.applied] == ["SDK-001"]
    code = (app.root / ACTIVITY).read_text()
    assert "enableEdgeToEdge()" in code and "WindowInsets.safeDrawing" in code
    assert "BackHandler(enabled = openNote != null)" in code and "override fun onBackPressed" not in code
    again = detect_app(discover_projects(app.root)[0], "notes-compose")
    assert not {f.id for f in run_checks(again, 37, load_recipes())} & {"E2E-010", "PB-001", "SDK-001"}
    prompts = {r.finding_id: r.prompt for r in client.requests}
    assert "For Jetpack Compose apps" in prompts["E2E-010"] and "enableEdgeToEdge()" in prompts["E2E-010"]
    assert f"=== {ACTIVITY} ===" in prompts["PB-001"] and "BackHandler" in prompts["PB-001"]
