from pathlib import Path

import pytest

from mvpsync.detect import detect_app
from mvpsync.portfolio import ProjectRoot, discover_projects


def detect(path: Path):
    (project,) = discover_projects(path)
    return detect_app(project)


@pytest.mark.parametrize("name,app_type,target,compile_,min_", [
    ("xml-notes", "xml-views", 34, 34, 24),
    ("compose-shop", "compose", 35, 35, 26),
    ("rn-delivery", "react-native", 34, 34, 21),
    ("capacitor-news", "capacitor", 34, 34, 22),
])
def test_fixture_apps(app, name, app_type, target, compile_, min_):
    a = detect(app(name))
    assert a.app_type == app_type
    assert a.target_sdk.value == target
    assert a.primary.compile_sdk.value == compile_
    assert a.primary.min_sdk.value == min_


def test_flutter_target_comes_from_the_sdk(app):
    a = detect(app("flutter-wallet"))
    assert a.app_type == "flutter"
    assert a.target_sdk.value is None
    assert "Flutter SDK" in a.target_sdk.note


def test_framework_versions(app):
    assert detect(app("rn-delivery")).framework_version == "React Native 0.73.6"
    assert detect(app("capacitor-news")).framework_version == "Capacitor ^6.1.0"


def test_value_source_points_at_the_file_and_line(app):
    a = detect(app("compose-shop"))
    assert a.target_sdk.source == "gradle/libs.versions.toml"
    a = detect(app("xml-notes"))
    assert a.target_sdk.source == "app/build.gradle:12"


# ---- tricky build setups written on the fly --------------------------------

def make_project(tmp_path: Path, module_gradle: str, extra: dict[str, str] | None = None,
                 kts: bool = False) -> Path:
    root = tmp_path / "proj"
    (root / "app" / "src" / "main").mkdir(parents=True)
    (root / ("settings.gradle.kts" if kts else "settings.gradle")).write_text("include ':app'\n")
    (root / "app" / ("build.gradle.kts" if kts else "build.gradle")).write_text(module_gradle)
    (root / "app" / "src" / "main" / "AndroidManifest.xml").write_text("<manifest/>")
    for rel, text in (extra or {}).items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
    return root


APP = "plugins { id 'com.android.application' }\n"


@pytest.mark.parametrize("line,expected", [
    ("targetSdkVersion 33", 33),
    ("targetSdkVersion(33)", 33),
    ("targetSdk = 33", 33),
    ('targetSdkVersion "33"', 33),
    ("targetSdk.set(33)", 33),
])
def test_literal_forms(tmp_path, line, expected):
    root = make_project(tmp_path, APP + f"android {{ defaultConfig {{ {line}\n }} }}")
    assert detect_app(ProjectRoot(root, root)).target_sdk.value == expected


def test_compile_sdk_android_prefix(tmp_path):
    root = make_project(tmp_path, APP + "android {\n compileSdkVersion 'android-34'\n}")
    assert detect_app(ProjectRoot(root, root)).primary.compile_sdk.value == 34


def test_commented_out_lines_are_ignored(tmp_path):
    root = make_project(tmp_path, APP + "android {\n// targetSdk = 99\n targetSdk = 35\n}")
    assert detect_app(ProjectRoot(root, root)).target_sdk.value == 35


def test_gradle_properties(tmp_path):
    root = make_project(
        tmp_path, APP + 'android {\n targetSdk = providers.gradleProperty("appTargetSdk").get().toInt()\n}',
        {"gradle.properties": "appTargetSdk=34\n"})
    t = detect_app(ProjectRoot(root, root)).target_sdk
    assert (t.value, t.source) == (34, "gradle.properties:1")


def test_buildsrc_constant(tmp_path):
    root = make_project(
        tmp_path, APP + "android {\n targetSdk = Versions.targetSdk\n}",
        {"buildSrc/src/main/kotlin/Versions.kt": "object Versions {\n    const val targetSdk = 34\n}\n"})
    assert detect_app(ProjectRoot(root, root)).target_sdk.value == 34


def test_convention_plugin_sets_target(tmp_path):
    root = make_project(
        tmp_path, "plugins { id 'myco.android.application' }\n",
        {"build-logic/convention/src/main/kotlin/AppConvention.kt":
         "class AppConvention { fun apply() {\n defaultConfig.targetSdk = 35\n } }\n"})
    t = detect_app(ProjectRoot(root, root)).target_sdk
    assert t.value == 35
    assert "convention plugin" in t.note


def test_missing_target_falls_back_to_min_sdk(tmp_path):
    root = make_project(tmp_path, APP + "android {\n minSdk 23\n}")
    t = detect_app(ProjectRoot(root, root)).target_sdk
    assert t.value == 23
    assert "minSdk" in t.note


def test_elvis_fallback(tmp_path):
    root = make_project(
        tmp_path, 'plugins { id("com.android.application") }\nandroid {\n targetSdk = (findProperty("tsdk") as String?)?.toInt() ?: 34\n}',
        kts=True)
    assert detect_app(ProjectRoot(root, root)).target_sdk.value == 34


def test_unresolvable_expression_is_reported(tmp_path):
    root = make_project(tmp_path, APP + "android {\n targetSdk = computeTarget()\n}")
    t = detect_app(ProjectRoot(root, root)).target_sdk
    assert t.value is None
    assert t.raw == "computeTarget()"


def test_library_modules_counted_but_not_primary(tmp_path):
    root = make_project(tmp_path, APP + "android { targetSdk 34\n }",
                        {"core/build.gradle": "plugins { id 'com.android.library' }\n",
                         "core/src/main/AndroidManifest.xml": "<manifest/>"})
    a = detect_app(ProjectRoot(root, root))
    assert len(a.modules) == 2 and len(a.app_modules) == 1
    assert a.primary.name == ":app"


def test_compose_plus_views(tmp_path):
    root = make_project(tmp_path, APP + "android { buildFeatures { compose true } }",
                        {"app/src/main/res/layout/a.xml": "<FrameLayout/>"})
    assert detect_app(ProjectRoot(root, root)).app_type == "compose+views"


def test_expo_app(tmp_path):
    root = tmp_path / "expo-app"
    android = root / "android"
    (android / "app" / "src" / "main").mkdir(parents=True)
    (android / "settings.gradle").write_text("include ':app'")
    (android / "app" / "build.gradle").write_text("apply plugin: 'com.android.application'")
    (android / "app" / "src" / "main" / "AndroidManifest.xml").write_text("<manifest/>")
    (root / "package.json").write_text('{"dependencies": {"expo": "~52.0.0", "react-native": "0.76.5"}}')
    a = detect(root)
    assert a.app_type == "expo"
    assert "Expo ~52.0.0" in a.framework_version
