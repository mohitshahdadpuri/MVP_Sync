"""The phone E2E case list and its demo app stay in step with the recipes."""

import json
import shutil
from pathlib import Path

from mvpsync.checks import load_recipes, run_checks
from mvpsync.detect import detect_app
from mvpsync.fix import fix_app
from mvpsync.portfolio import discover_projects

REPO = Path(__file__).resolve().parents[1]
APP = REPO / "demo-apps" / "phone-cases"
SPEC = json.loads((REPO / "scripts" / "e2e" / "cases.json").read_text(encoding="utf-8"))
CASES = {c["id"]: c for c in SPEC["cases"]}
STATUSES = {"automated", "manual-screen", "manual", "not-phone"}


def _app(root: Path):
    return detect_app(discover_projects(root)[0])


def _ids(root: Path, target: int = 37) -> set[str]:
    return {f.id for f in run_checks(_app(root), target, load_recipes())}


def test_every_recipe_has_exactly_one_case():
    ids = [c["id"] for c in SPEC["cases"]]
    assert len(ids) == len(set(ids))
    assert set(ids) == {r.id for r in load_recipes()}


def test_cases_are_well_formed():
    activities = (APP / "app/src/main/AndroidManifest.xml").read_text(encoding="utf-8")
    for case in SPEC["cases"]:
        assert case["status"] in STATUSES, case["id"]
        if case["status"] in ("manual", "not-phone"):
            assert case.get("why"), case["id"]
        if case["status"] == "automated" and case["id"] != "SDK-001":
            source = CASES[case.get("from", case["id"])]
            assert source.get("old") and source.get("new"), case["id"]
            assert set(case["expect"]) == set(SPEC["variants"]), case["id"]
            assert set(case["expect"].values()) <= {"old", "new", "any"}, case["id"]
        if case.get("activity"):
            name = case["activity"].lstrip(".")
            assert f'android:name=".{name}"' in activities, case["id"]
            assert (APP / f"app/src/main/java/com/example/phonecases/{name}.java").exists(), case["id"]


def test_demo_app_triggers_every_phone_case():
    found = _ids(APP)
    wanted = {i for i, c in CASES.items() if c["status"] in ("automated", "manual-screen")}
    assert wanted <= found, wanted - found


def test_bumped_build_only_raises_the_sdk(tmp_path):
    root = tmp_path / "bumped"
    shutil.copytree(APP, root)
    results, _, _ = fix_app(_app(root), 37, only={"SDK-001", "SDK-002"})
    assert {r.id for r in results if r.applied} == {"SDK-001", "SDK-002"}
    gradle = (root / "app/build.gradle.kts").read_text(encoding="utf-8")
    assert "compileSdk = 37" in gradle and "targetSdk = 37" in gradle
    assert "windowOptOutEdgeToEdgeEnforcement" in (root / "app/src/main/res/values-v35/themes.xml").read_text()


def test_fixed_build_clears_the_fixable_cases(tmp_path):
    root = tmp_path / "fixed"
    shutil.copytree(APP, root)
    fix_app(_app(root), 37)
    left = _ids(root)
    assert not left & {"SDK-001", "SDK-002", "E2E-010", "E2E-020", "E2E-011"}, left
    # The behaviour changes the script measures stay, since mvpsync only flags them.
    assert {"PB-001", "NET-001", "MQ-001", "CP2-001"} <= left
