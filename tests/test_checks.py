from pathlib import Path

import pytest

from mvpsync.checks import Recipe, RecipeError, load_recipes, run_checks
from mvpsync.detect import detect_app
from mvpsync.portfolio import ProjectRoot, discover_projects

RECIPES = load_recipes()
BY_ID = {r.id: r for r in RECIPES}


def scan(path: Path, target: int = 37):
    (project,) = discover_projects(path)
    app = detect_app(project)
    return {f.id: f for f in run_checks(app, target, RECIPES)}


# ---- the recipe files themselves -------------------------------------------

def test_recipes_load_and_cover_api_35_36_37():
    levels = {r.introduced_in for r in RECIPES}
    assert {35, 36, 37} <= levels
    assert len(RECIPES) >= 30


@pytest.mark.parametrize("recipe", RECIPES, ids=lambda r: r.id)
def test_every_recipe_is_complete(recipe):
    assert recipe.docs, "each recipe links to Google's documentation"
    assert recipe.docs[0].startswith("https://")
    assert recipe.summary.endswith(".") and recipe.fix.endswith(".")
    assert recipe.path.name.startswith(recipe.id)


def test_bad_recipe_is_rejected(tmp_path):
    bad = tmp_path / "X-001.toml"
    bad.write_text('id="X-001"\ntitle="t"\nintroduced_in=36\nseverity="urgent"\n'
                   'autofix="no"\nsummary="s."\nfix="f."\n[[match]]\nkind="code"\npattern="x"\n')
    with pytest.raises(RecipeError, match="severity"):
        Recipe.from_toml(bad)


def test_unknown_match_kind_is_rejected(tmp_path):
    bad = tmp_path / "X-002.toml"
    bad.write_text('id="X-002"\ntitle="t"\nintroduced_in=36\nseverity="low"\n'
                   'autofix="no"\nsummary="s."\nfix="f."\n[[match]]\nkind="telepathy"\n')
    with pytest.raises(RecipeError, match="telepathy"):
        Recipe.from_toml(bad)


# ---- fixture apps -----------------------------------------------------------

def test_xml_notes_findings(app):
    found = scan(app("xml-notes"))
    assert {"SDK-001", "SDK-002", "E2E-010", "E2E-011", "E2E-012", "E2E-020",
            "PB-001", "LS-001", "LS-002", "LS-003"} == set(found)
    assert found["SDK-001"].detail == "currently 34, needs 37"
    assert found["SDK-001"].locations[0].snippet == "targetSdkVersion 34"
    loc = found["PB-001"].locations[0]
    assert (loc.file, loc.line) == ("app/src/main/java/com/example/notes/MainActivity.java", 16)


def test_compose_app_with_edge_to_edge_has_only_sdk_gaps(app):
    assert set(scan(app("compose-shop"))) == {"SDK-001", "SDK-002"}


def test_react_native_findings(app):
    assert {"RN-010", "RN-011", "LS-001"} <= set(scan(app("rn-delivery")))


def test_flutter_findings(app):
    found = scan(app("flutter-wallet"))
    assert {"FL-010", "FL-011", "LS-001"} <= set(found)
    assert found["SDK-001"].status == "unknown"


def test_capacitor_findings(app):
    assert "CAP-010" in scan(app("capacitor-news"))


def test_lower_target_skips_later_recipes(app):
    found = scan(app("xml-notes"), target=35)
    assert "E2E-010" in found
    assert not {"PB-001", "LS-001", "E2E-020"} & set(found)


def test_status_upcoming_vs_live(app):
    found = scan(app("xml-notes"), target=37)
    assert found["PB-001"].status == "upcoming"


# ---- one synthetic app per recipe --------------------------------------------

def native_app(tmp_path: Path, target: int = 34, files: dict[str, str] | None = None,
               manifest_app_attrs: str = "", activity_attrs: str = "", manifest_extra: str = "") -> Path:
    root = tmp_path / "app-under-test"
    (root / "app" / "src" / "main" / "java").mkdir(parents=True)
    (root / "settings.gradle").write_text("include ':app'\n")
    (root / "app" / "build.gradle").write_text(
        "plugins { id 'com.android.application' }\n"
        f"android {{\n compileSdk {target}\n defaultConfig {{\n  targetSdk {target}\n  minSdk 24\n }}\n}}\n")
    (root / "app" / "src" / "main" / "AndroidManifest.xml").write_text(
        '<manifest xmlns:android="http://schemas.android.com/apk/res/android">\n'
        f"  {manifest_extra}\n"
        f"  <application {manifest_app_attrs}>\n"
        f'    <activity android:name=".Main" {activity_attrs} />\n'
        "  </application>\n</manifest>\n")
    base = {"app/src/main/java/Main.kt": "class Main { fun x() { enableEdgeToEdge() } }\n"}
    base.update(files or {})
    for rel, text in base.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
    return root


KT = "app/src/main/java/Feature.kt"

CASES = [
    ("E2E-011", dict(files={KT: "fun f() { window.statusBarColor = 0 }"})),
    ("E2E-013", dict(files={KT: "val m = LAYOUT_IN_DISPLAY_CUTOUT_MODE_SHORT_EDGES"})),
    ("FGS-001", dict(manifest_extra='<service android:foregroundServiceType="dataSync" />')),
    ("FGS-002", dict(manifest_extra='<receiver><intent-filter><action android:name="android.intent.action.BOOT_COMPLETED"/></intent-filter></receiver>'
                                    '<service android:foregroundServiceType="camera|location" />')),
    ("PB-002", dict(files={KT: "if (code == KeyEvent.KEYCODE_BACK) {}"})),
    ("PB-003", dict(manifest_app_attrs='android:enableOnBackInvokedCallback="false"')),
    ("LS-001", dict(files={KT: "fun f() { requestedOrientation = 1 }"})),
    ("TXT-001", dict(files={KT: "tv.setElegantTextHeight(true)"})),
    ("HLT-001", dict(manifest_extra='<uses-permission android:name="android.permission.BODY_SENSORS" />')),
    ("LS-010", dict(manifest_extra='<property android:name="android.window.PROPERTY_COMPAT_ALLOW_RESTRICTED_RESIZABILITY" android:value="true" />')),
    ("NET-001", dict(files={KT: "val nsd = getSystemService(NsdManager::class.java)"})),
    ("SMS-001", dict(files={KT: "val a = Telephony.Sms.Intents.SMS_RECEIVED_ACTION"})),
    ("AUD-001", dict(files={KT: "val p = MediaPlayer()"})),
    ("BAL-001", dict(files={KT: "o.setPendingIntentBackgroundActivityStartMode(ActivityOptions.MODE_BACKGROUND_ACTIVITY_START_ALLOWED)"})),
    ("REF-001", dict(files={KT: 'val m = Field::class.java.getDeclaredField("modifiers")'})),
    ("REF-001", dict(files={"app/src/main/cpp/hack.cpp": "env->SetStaticIntField(cls, id, 1);"})),
    ("MQ-001", dict(files={KT: 'val f = MessageQueue::class.java.getDeclaredField("mMessages")'})),
    ("DCL-001", dict(files={KT: "System.load(file.absolutePath)"})),
    ("CP2-001", dict(files={KT: "val c = RawContacts.ACCOUNT_TYPE_AND_DATA_SET"})),
    ("CC-001", dict(files={KT: "mgr.setContentCaptureEnabled(false)"})),
    ("WID-001", dict(files={KT: "views.setImageViewBitmap(R.id.i, bmp)\nmanager.updateAppWidget(id, views)"})),
    ("BT-001", dict(files={KT: "device.createRfcommSocketToServiceRecord(uuid)"})),
    ("NSC-001", dict(files={"app/src/main/res/xml/network_security_config.xml": "<network-security-config><domain-config><pin-set/></domain-config></network-security-config>"})),
]


@pytest.mark.parametrize("recipe_id,kwargs", CASES, ids=[c[0] for c in CASES])
def test_recipe_fires(tmp_path, recipe_id, kwargs):
    assert recipe_id in scan(native_app(tmp_path, **kwargs))


def test_clean_native_app_has_only_sdk_gaps(tmp_path):
    assert set(scan(native_app(tmp_path))) == {"SDK-001", "SDK-002"}


def test_app_already_on_target_is_clean(tmp_path):
    assert scan(native_app(tmp_path, target=37)) == {}


def test_live_status_when_target_already_past_the_change(tmp_path):
    found = scan(native_app(tmp_path, target=36, activity_attrs='android:screenOrientation="portrait"'))
    assert found["LS-001"].status == "live"


def test_games_are_exempt_from_large_screen_rules(tmp_path):
    root = native_app(tmp_path, manifest_app_attrs='android:appCategory="game" android:resizeableActivity="false"',
                      activity_attrs='android:screenOrientation="landscape"')
    assert not {"LS-001", "LS-002"} & set(scan(root))


def test_unrestricted_orientations_are_fine(tmp_path):
    root = native_app(tmp_path, activity_attrs='android:screenOrientation="fullUser"')
    assert "LS-001" not in scan(root)


def test_local_network_permission_already_declared(tmp_path):
    root = native_app(tmp_path, files={KT: "val nsd: NsdManager? = null"},
                      manifest_extra='<uses-permission android:name="android.permission.ACCESS_LOCAL_NETWORK" />')
    assert "NET-001" not in scan(root)


def test_sms_retriever_users_are_fine(tmp_path):
    root = native_app(tmp_path, files={KT: "val x = Telephony.Sms.Intents.SMS_RECEIVED_ACTION\nSmsRetriever.getClient(ctx)"})
    assert "SMS-001" not in scan(root)


def test_background_audio_with_media_service(tmp_path):
    root = native_app(tmp_path, files={KT: "val p = ExoPlayer.Builder(ctx).build()"},
                      manifest_extra='<service android:foregroundServiceType="mediaPlayback" />')
    assert "AUD-001" not in scan(root)


def test_widget_without_bitmaps_is_fine(tmp_path):
    root = native_app(tmp_path, files={KT: "manager.updateAppWidget(id, views)"})
    assert "WID-001" not in scan(root)
