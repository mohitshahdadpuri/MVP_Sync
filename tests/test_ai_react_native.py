"""AI fixes on the React Native demo app (RN-010, RN-011), with the fake model."""

import json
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
DEMO = REPO / "demo-apps" / "notes-rn"
REPLIES = REPO / "scripts" / "ai-fake-replies" / "notes-rn"


def demo(tmp_path):
    root = tmp_path / "notes-rn"
    shutil.copytree(DEMO, root)
    return detect_app(discover_projects(root)[0], "notes-rn")


def test_demo_has_the_gaps(tmp_path):
    app = demo(tmp_path)
    assert app.app_type == "react-native"
    ids = {f.id for f in run_checks(app, 37, load_recipes())}
    assert {"SDK-001", "RN-010", "RN-011"} <= ids
    assert "E2E-010" not in ids


def test_fake_model_fixes_both(tmp_path):
    app = demo(tmp_path)
    client = FakeClient(REPLIES)
    report = ai_fix_app(app, 37, AiConfig(provider="fake", fake_replies=str(REPLIES)), client,
                        TokenBudget(200_000), Verifier(build=False), log=lambda s: None)
    assert [(a.id, a.status) for a in report.ai_fixes] == [("RN-010", "fixed"), ("RN-011", "fixed")]
    assert [r.id for r in report.rule_fixes if r.applied] == ["SDK-001"]
    pkg = json.loads((app.root / "package.json").read_text())
    assert pkg["dependencies"]["react-native-safe-area-context"] == "5.11.1"
    code = (app.root / "App.js").read_text()
    assert "<SafeAreaProvider>" in code and "insets.top" in code and "backgroundColor={BRAND}" not in code
    again = detect_app(discover_projects(app.root)[0], "notes-rn")
    assert not {f.id for f in run_checks(again, 37, load_recipes())} & {"RN-010", "RN-011", "SDK-001"}
    # The RN-010 prompt carried the recipe's React Native guide and the app's files.
    first = client.requests[0].prompt
    assert "For React Native apps" in first and "=== package.json ===" in first and "=== App.js ===" in first


def test_react_native_verify_commands(tmp_path):
    app = demo(tmp_path)
    cmds = Verifier().default_commands(app)
    # The demo app is plain JavaScript, so there is no type check.
    assert cmds[0][:2] == ["npm", "install"]
    assert cmds[1][:3] == ["gradle", "-p", str(app.android_root)]
    # A TypeScript app is type-checked before the Gradle build.
    (app.root / "tsconfig.json").write_text("{}")
    pkg = json.loads((app.root / "package.json").read_text())
    pkg["devDependencies"]["typescript"] = "^6.0.3"
    (app.root / "package.json").write_text(json.dumps(pkg))
    cmds = Verifier().default_commands(app)
    assert cmds[1] == ["npx", "--no-install", "tsc", "--noEmit"]
    assert cmds[2][:3] == ["gradle", "-p", str(app.android_root)]
