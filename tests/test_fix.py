import shutil
from pathlib import Path

from mvpsync.checks import load_recipes, run_checks
from mvpsync.cli import main
from mvpsync.detect import detect_app
from mvpsync.fix import _remove_attr, fix_app
from mvpsync.portfolio import discover_projects

REPO = Path(__file__).resolve().parents[1]
DEMO = REPO / "demo-apps" / "notes-xml"


def _app(root: Path):
    return detect_app(discover_projects(root)[0])


def _ids(root: Path, target: int = 37) -> set[str]:
    return {f.id for f in run_checks(_app(root), target, load_recipes())}


def test_demo_app_has_the_expected_gaps():
    assert _ids(DEMO) == {"SDK-001", "SDK-002", "E2E-010", "E2E-011", "E2E-012", "E2E-020", "LS-001", "LS-002"}


def test_fix_demo_app(tmp_path):
    root = tmp_path / "notes"
    shutil.copytree(DEMO, root)
    results, left, _ = fix_app(_app(root), 37)
    assert all(r.applied for r in results), results
    assert [f.id for f in left] == ["E2E-012"]
    assert _ids(root) == {"E2E-012"}
    gradle = (root / "app/build.gradle.kts").read_text()
    assert "compileSdk = 37" in gradle and "targetSdk = 37" in gradle
    manifest = (root / "app/src/main/AndroidManifest.xml").read_text()
    assert 'android:exported="true">' in manifest and "screenOrientation" not in manifest
    assert "setStatusBarColor" not in (root / "app/src/main/java/com/example/notes/MainActivity.java").read_text()
    assert 'android:fitsSystemWindows="true">' in (root / "app/src/main/res/layout/activity_main.xml").read_text()


def test_only_and_dry_run(tmp_path):
    root = tmp_path / "notes"
    shutil.copytree(DEMO, root)
    fix_app(_app(root), 37, dry_run=True)
    assert _ids(root) == _ids(DEMO)
    fix_app(_app(root), 37, only={"SDK-001", "SDK-002"})
    assert "SDK-001" not in _ids(root) and "E2E-020" in _ids(root)


def test_catalog_sdk_bump(tmp_path):
    root = tmp_path / "cat"
    files = {
        "settings.gradle.kts": 'include(":app")\n',
        "gradle/libs.versions.toml": '[versions]\ncompileSdk = "35"\ntargetSdk = "35"\nminSdk = "35"\n',
        "app/build.gradle.kts": "plugins { id(\"com.android.application\") }\nandroid {\n"
                                " compileSdk = libs.versions.compileSdk.get().toInt()\n"
                                " defaultConfig { targetSdk = libs.versions.targetSdk.get().toInt() } }\n",
        "app/src/main/AndroidManifest.xml": "<manifest/>",
    }
    for rel, text in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text)
    fix_app(_app(root), 37, only={"SDK-001", "SDK-002"})
    assert (root / "gradle/libs.versions.toml").read_text() == \
        '[versions]\ncompileSdk = "37"\ntargetSdk = "37"\nminSdk = "35"\n'


def test_unresolved_sdk_is_left_alone(tmp_path):
    root = tmp_path / "flutter"
    files = {
        "pubspec.yaml": "name: x\n",
        "android/settings.gradle": "include ':app'\n",
        "android/app/build.gradle": "plugins { id 'com.android.application' }\n"
                                    "android { defaultConfig { targetSdk flutter.targetSdkVersion } }\n",
        "android/app/src/main/AndroidManifest.xml": "<manifest/>",
    }
    for rel, text in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text)
    results, _, ed = fix_app(_app(root), 37, only={"SDK-001"})
    assert not results[0].applied and not ed.changed()


def test_multiline_bar_call_is_kept(tmp_path):
    from test_checks import native_app
    root = native_app(tmp_path, target=37, files={"app/src/main/java/Bars.kt":
        "fun a() {\n    window.statusBarColor = Color.RED\n    window.setNavigationBarColor(\n        Color.RED)\n}\n"})
    results, left, _ = fix_app(_app(root), 37, only={"E2E-011"})
    text = (root / "app/src/main/java/Bars.kt").read_text()
    assert "statusBarColor" not in text and "setNavigationBarColor(" in text
    assert "left for review" in results[0].note and [f.id for f in left] == ["E2E-011"]


def test_remove_attr_forms():
    text = '<activity\n    android:name=".A"\n    android:screenOrientation="portrait"\n    android:x="1" />'
    out, n = _remove_attr(text, "screenOrientation")
    assert n == 1 and out == '<activity\n    android:name=".A"\n    android:x="1" />'
    out, n = _remove_attr('<activity android:name=".A" android:screenOrientation="landscape"/>', "screenOrientation")
    assert out == '<activity android:name=".A"/>'
    out, n = _remove_attr('<activity android:screenOrientation="fullSensor"/>', "screenOrientation", ["portrait"])
    assert n == 0


def test_cli_fix_writes_summary(tmp_path, capsys):
    root = tmp_path / "notes"
    shutil.copytree(DEMO, root)
    assert main(["fix", str(root), "--summary", str(tmp_path / "s.md")]) == 0
    out = capsys.readouterr().out
    assert "Fixed     LS-002" in out and "Left for review" in out
    assert "| LS-001 | fixed" in (tmp_path / "s.md").read_text()
