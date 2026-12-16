"""Regression tests for the false alarms and misses found in the accuracy run
on public apps (see docs/accuracy/README.md). Each test names the app that
showed the problem."""
from pathlib import Path

from mvpsync.checks import load_recipes, run_checks
from mvpsync.detect import detect_app
from mvpsync.portfolio import discover_projects

from test_checks import native_app


def _ids(root: Path, target: int = 37) -> set[str]:
    app = detect_app(discover_projects(root)[0])
    return {f.id for f in run_checks(app, target, load_recipes())}


def _write(root: Path, files: dict[str, str]) -> None:
    for rel, text in files.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)


def test_test_source_sets_are_not_scanned(tmp_path):
    # AntennaPod: NsdManager only in a unit test; Amaze: orientation in androidTest.
    root = native_app(tmp_path, files={
        "app/src/test/java/UrlCheckerTest.kt": "val n = getSystemService(NsdManager::class.java)",
        "app/src/androidTest/java/TabTest.kt": "fun f() { requestedOrientation = 1 }",
        "app/src/testDebug/java/X.kt": "val p = MediaPlayer()",
    })
    ids = _ids(root)
    assert not {"NET-001", "LS-001", "AUD-001"} & ids


def test_test_helper_modules_are_not_scanned(tmp_path):
    # AmazeFileManager: reflection on `modifiers` lives in the testShared module.
    root = native_app(tmp_path, files={
        "testShared/build.gradle": "plugins { id 'com.android.library' }\nandroid { compileSdk 34 }\n",
        "testShared/src/main/AndroidManifest.xml": "<manifest/>",
        "testShared/src/main/java/TestUtils.kt": 'val f = Field::class.java.getDeclaredField("modifiers")',
    })
    (root / "settings.gradle").write_text("include ':app', ':testShared'\n")
    assert "REF-001" not in _ids(root)


def test_imports_and_comments_do_not_match(tmp_path):
    # AmazeFileManager: NET-001 on `import android.net.nsd.NsdManager` and KDoc.
    root = native_app(tmp_path, files={"app/src/main/java/Doc.kt":
        "import android.net.nsd.NsdManager\n/**\n * Uses NsdManager to find shares.\n */\n// NsdManager later\nclass Doc\n"})
    assert "NET-001" not in _ids(root)


def test_catalog_plugin_alias_marks_app_module(tmp_path):
    # Fossify Calculator / Gallery: alias(libs.plugins.android).
    root = tmp_path / "fossify"
    _write(root, {
        "settings.gradle.kts": 'include(":app")\n',
        "gradle/libs.versions.toml": '[versions]\ntargetSDK = "36"\n[plugins]\nandroid = { id = "com.android.application", version = "8.13.0" }\n',
        "app/build.gradle.kts": "plugins { alias(libs.plugins.android) }\n"
                                "android { compileSdk = 36\n defaultConfig { targetSdk = 36 } }\n",
        "app/src/main/AndroidManifest.xml": "<manifest/>",
    })
    app = detect_app(discover_projects(root)[0])
    assert [m.name for m in app.app_modules] == [":app"]
    assert app.target_sdk.value == 36


def test_application_id_marks_app_module(tmp_path):
    root = tmp_path / "custom"
    _write(root, {
        "settings.gradle": "include ':app'\n",
        "app/build.gradle": "plugins { id 'my.company.app' }\n"
                            "android { defaultConfig { applicationId 'x.y'\n targetSdk 35 } }\n",
        "app/src/main/AndroidManifest.xml": "<manifest/>",
    })
    app = detect_app(discover_projects(root)[0])
    assert app.app_modules and app.target_sdk.value == 35


def test_apply_from_script_is_followed(tmp_path):
    # AntennaPod: SDK levels live in ../common.gradle.
    root = tmp_path / "antenna"
    _write(root, {
        "settings.gradle": "include ':app'\n",
        "common.gradle": "android {\n compileSdk 36\n defaultConfig {\n  targetSdk 36\n  minSdk 21\n }\n}\n",
        "app/build.gradle": "plugins { id 'com.android.application' }\napply from: \"../common.gradle\"\n",
        "app/src/main/AndroidManifest.xml": "<manifest/>",
    })
    app = detect_app(discover_projects(root)[0])
    assert app.target_sdk.value == 36
    assert app.target_sdk.source.startswith("common.gradle")


def test_agp_block_dsl_with_release(tmp_path):
    # NewPipe: targetSdk { version = release(NEWPIPE_VERSION_SDK_TARGET) } with a buildSrc constant.
    root = tmp_path / "newpipe"
    _write(root, {
        "settings.gradle.kts": 'include(":app")\n',
        "buildSrc/src/main/kotlin/ProjectConfig.kt": "const val NEWPIPE_VERSION_SDK_TARGET = 35\n",
        "app/build.gradle.kts": "plugins { id(\"com.android.application\") }\n"
                                "android {\n compileSdk {\n  version = release(36) {\n   minorApiLevel = 1\n  }\n }\n"
                                " defaultConfig {\n  targetSdk {\n   version = release(NEWPIPE_VERSION_SDK_TARGET)\n  }\n }\n}\n",
        "app/src/main/AndroidManifest.xml": "<manifest/>",
    })
    app = detect_app(discover_projects(root)[0])
    assert app.target_sdk.value == 35
    assert app.primary.compile_sdk.value == 36


def test_generic_folder_names_use_portfolio_path(tmp_path):
    # localsend: the Flutter app lives in localsend/app.
    root = tmp_path / "portfolio" / "localsend" / "app"
    _write(root, {
        "pubspec.yaml": "name: localsend_app\n",
        "android/settings.gradle": "include ':app'\n",
        "android/app/build.gradle": "plugins { id 'com.android.application' }\nandroid { defaultConfig { targetSdk 36 } }\n",
        "android/app/src/main/AndroidManifest.xml": "<manifest/>",
    })
    project = discover_projects(tmp_path / "portfolio")[0]
    assert project.display_name(tmp_path / "portfolio") == "localsend/app"


def test_fgs_data_sync_with_on_timeout_is_handled(tmp_path):
    manifest = '<service android:foregroundServiceType="dataSync" />'
    assert "FGS-001" in _ids(native_app(tmp_path / "a", manifest_extra=manifest))
    handled = native_app(tmp_path / "b", manifest_extra=manifest, files={
        "app/src/main/java/Sync.kt": "class Sync : Service() { override fun onTimeout(startId: Int, type: Int) { stopSelf() } }"})
    assert "FGS-001" not in _ids(handled)


def test_builds_without_app_module_are_skipped(tmp_path, capsys):
    # localsend: a Flutter plugin's android/ folder (rust_builder) ships no app.
    import json
    from mvpsync.cli import main
    port = tmp_path / "portfolio"
    native_app(port)
    _write(port / "rust_builder", {
        "pubspec.yaml": "name: rust_builder\n",
        "android/settings.gradle": "rootProject.name = 'rust_builder'\n",
        "android/build.gradle": "apply plugin: 'com.android.library'\n",
        "android/src/main/AndroidManifest.xml": "<manifest/>",
    })
    assert main(["scan", str(port), "--out", str(tmp_path / "out")]) == 0
    out = capsys.readouterr().out
    assert "Skipped 1 build(s) with no app module: rust_builder" in out
    report = json.loads((tmp_path / "out" / "report.json").read_text())
    assert [a["name"] for a in report["apps"]] == ["app-under-test"]
    assert report["skipped"][0]["name"] == "rust_builder"
