import shutil
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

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


# ---------------------------------------------------------------- padding and bar icons

LAYOUT = "app/src/main/res/layout/activity_main.xml"
THEMES = "app/src/main/res/values/themes.xml"
THEMES_35 = "app/src/main/res/values-v35/themes.xml"
A = "{http://schemas.android.com/apk/res/android}"


def _screen(tmp_path, root_attrs='android:background="@android:color/white"', *, files=None,
            parent="android:Theme.Material.Light.NoActionBar"):
    """An app with one activity layout, fixed by E2E-010. Returns (root, result, left ids)."""
    root = tmp_path / "screen"
    all_files = {
        "settings.gradle.kts": 'include(":app")\n',
        "app/build.gradle.kts": 'plugins { id("com.android.application") }\n'
                                "android { compileSdk = 37\n defaultConfig { targetSdk = 37 } }\n",
        "app/src/main/AndroidManifest.xml": '<manifest xmlns:android="http://schemas.android.com/apk/res/android">\n'
                                            '    <application android:theme="@style/AppTheme" />\n</manifest>\n',
        "app/src/main/java/Main.java": "class Main { void a() { setContentView(R.layout.activity_main); } }\n",
        LAYOUT: '<?xml version="1.0" encoding="utf-8"?>\n'
                '<LinearLayout xmlns:android="http://schemas.android.com/apk/res/android"\n'
                '    android:layout_width="match_parent"\n    android:layout_height="match_parent"\n'
                f"    {root_attrs}>\n\n    <TextView android:text=\"x\" />\n\n</LinearLayout>\n",
        THEMES: f'<resources>\n    <style name="AppTheme" parent="{parent}">\n'
                '        <item name="android:statusBarColor">#1E3A8A</item>\n    </style>\n</resources>\n',
        **(files or {}),
    }
    for rel, text in all_files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    results, left, _ = fix_app(_app(root), 37)
    return root, next(r for r in results if r.id == "E2E-010"), {f.id for f in left}


@pytest.mark.parametrize("padding", ['android:padding="24dp"', 'android:paddingStart="8dp"', 'style="@style/Padded"'])
def test_root_with_padding_is_wrapped(tmp_path, padding):
    root, result, _ = _screen(tmp_path, f'android:background="@android:color/white"\n    {padding}')
    assert result.applied
    outer = ET.parse(root / LAYOUT).getroot()
    assert outer.tag == "FrameLayout" and outer.get(A + "fitsSystemWindows") == "true"
    assert outer.get(A + "background") == "@android:color/white"
    (inner,) = outer
    assert inner.tag == "LinearLayout" and inner.get(A + "fitsSystemWindows") is None
    assert inner.get(A + "background") is None and inner.get(A + "layout_width") == "match_parent"
    assert padding in (root / LAYOUT).read_text() and [c.tag for c in inner] == ["TextView"]
    assert (root / LAYOUT).read_text().count("xmlns:android") == 1


def test_self_closing_root_with_padding_is_wrapped(tmp_path):
    root, _, _ = _screen(tmp_path, files={LAYOUT:
        '<ListView xmlns:android="http://schemas.android.com/apk/res/android" android:padding="8dp" />\n'})
    assert [c.tag for c in ET.parse(root / LAYOUT).getroot()] == ["ListView"]


def test_root_without_padding_is_not_wrapped(tmp_path):
    root, _, _ = _screen(tmp_path)
    outer = ET.parse(root / LAYOUT).getroot()
    assert outer.tag == "LinearLayout" and outer.get(A + "fitsSystemWindows") == "true"


def test_light_screen_gets_dark_icons_on_api_35_only(tmp_path):
    root, result, left = _screen(tmp_path)
    assert "dark bar icons" in result.note and "E2E-010" not in left
    assert "windowLight" not in (root / THEMES).read_text()
    style = ET.parse(root / THEMES_35).getroot().find("style")
    items = {i.get("name"): i.text for i in style}
    assert style.get("parent") == "android:Theme.Material.Light.NoActionBar"
    assert items == {"android:statusBarColor": "#1E3A8A", "android:windowLightStatusBar": "true",
                     "android:windowLightNavigationBar": "true"}


def test_opt_out_is_not_copied_to_the_new_theme(tmp_path):
    root, result, _ = _screen(tmp_path, files={THEMES:
        '<resources>\n    <style name="AppTheme" parent="android:Theme.Material.Light.NoActionBar">\n'
        '        <item name="android:windowOptOutEdgeToEdgeEnforcement">true</item>\n    </style>\n</resources>\n'})
    assert "windowLightStatusBar" in (root / THEMES_35).read_text()
    assert "OptOut" not in (root / THEMES_35).read_text()


def test_dark_screen_keeps_white_icons(tmp_path):
    root, result, left = _screen(tmp_path, 'android:background="#1E3A8A"')
    assert not (root / THEMES_35).exists() and "icon" not in result.note and "E2E-010" not in left


@pytest.mark.parametrize("kwargs", [
    {"root_attrs": 'android:background="?attr/colorSurface"'},
    {"root_attrs": 'android:background="#80FFFFFF"'},
    {"parent": "Theme.Material3.DayNight.NoActionBar"},
    {"parent": "android:Theme.Material.Light"},  # its action bar sits behind the status bar
    {"files": {"app/src/main/res/values-night/colors.xml": "<resources />"}},
])
def test_unclear_background_is_left_for_review(tmp_path, kwargs):
    root, result, left = _screen(tmp_path, **kwargs)
    assert result.applied and "left for review" in result.note and "E2E-010" in left
    assert not (root / THEMES_35).exists()


def test_phone_cases_app_keeps_margins_and_shows_icons(tmp_path):
    root = tmp_path / "phone"
    shutil.copytree(REPO / "demo-apps" / "phone-cases", root)
    fix_app(_app(root), 37)
    res = root / "app/src/main/res"
    assert ET.parse(res / "layout/activity_text.xml").getroot().tag == "FrameLayout"
    assert ET.parse(res / "layout/activity_insets.xml").getroot().tag == "LinearLayout"
    assert "windowLightStatusBar" in (res / "values-v35/themes.xml").read_text()
    assert "windowLightStatusBar" not in (res / "values/themes.xml").read_text()
