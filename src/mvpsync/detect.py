"""Work out what each app in a portfolio is: its modules, SDK levels and app type."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from mvpsync.gradle import Resolver, SdkValue, read_module_sdks, strip_comments
from mvpsync.portfolio import SKIP_DIRS, ProjectRoot, iter_files

APP_PLUGIN = re.compile(r"""com\.android\.application|android[.\-]application|androidApplication""")
LIB_PLUGIN = re.compile(r"""com\.android\.library|android[.\-]library|androidLibrary""")
COMPOSE = re.compile(r"""compose\s*(?:=\s*)?true|kotlin[.\-]plugin[.\-]compose|kotlin\.compose|androidx\.compose|compose[.\-]bom""")

# Human-readable app type labels used in reports.
TYPE_LABELS = {
    "xml-views": "XML views",
    "compose": "Jetpack Compose",
    "compose+views": "Compose + XML views",
    "react-native": "React Native",
    "expo": "React Native (Expo)",
    "flutter": "Flutter",
    "capacitor": "Capacitor (WebView)",
    "cordova": "Cordova (WebView)",
    "webview": "WebView wrapper",
    "unknown": "Unknown",
}


def is_test_source_set(name: str) -> bool:
    """`test`, `androidTest`, `testDebug`, `sharedTest`... hold tests, not shipped code."""
    low = name.lower()
    return low.startswith(("test", "androidtest", "sharedtest", "testshared", "screenshottest")) \
        or low.endswith("test") or low.endswith("tests")


def is_test_module(name: str) -> bool:
    """Helper modules that only tests use (`testShared`, `test-utils`, `benchmark`)."""
    low = name.lower().replace("-", "").replace("_", "")
    return low.startswith(("test", "androidtest", "benchmark", "baselineprofile")) \
        or low.endswith(("test", "tests", "testing", "testutils", "testfixtures"))


@dataclass
class Module:
    name: str
    path: Path
    gradle_file: Path
    is_application: bool
    manifests: list[Path]
    target_sdk: SdkValue
    compile_sdk: SdkValue
    min_sdk: SdkValue
    uses_compose: bool = False
    has_layouts: bool = False

    @property
    def main_manifest(self) -> Path | None:
        main = self.path / "src" / "main" / "AndroidManifest.xml"
        return main if main.is_file() else (self.manifests[0] if self.manifests else None)


@dataclass
class App:
    name: str
    root: Path
    android_root: Path
    app_type: str
    modules: list[Module]
    framework_version: str | None = None
    tags: set[str] = field(default_factory=set)

    @property
    def type_label(self) -> str:
        return TYPE_LABELS.get(self.app_type, self.app_type)

    @property
    def app_modules(self) -> list[Module]:
        return [m for m in self.modules if m.is_application]

    @property
    def primary(self) -> Module | None:
        apps = self.app_modules
        if not apps:
            return self.modules[0] if self.modules else None
        for m in apps:  # prefer the conventional `app` module
            if m.name in ("app", ":app"):
                return m
        return apps[0]

    @property
    def target_sdk(self) -> SdkValue:
        return self.primary.target_sdk if self.primary else SdkValue(None, note="no app module found")

    def rel(self, path: Path) -> str:
        try:
            return str(path.relative_to(self.root))
        except ValueError:
            return str(path)

    def source_files(self, suffixes: tuple[str, ...]) -> list[Path]:
        """Kotlin/Java/resource files of the Android modules."""
        files: list[Path] = []
        for m in self.modules:
            src = m.path / "src"
            if is_test_module(m.path.name) or not src.is_dir():
                continue
            for source_set in sorted(p for p in src.iterdir() if p.is_dir()):
                if is_test_source_set(source_set.name):
                    continue
                files += iter_files(source_set, suffixes)
        return files

    def wrapper_files(self, suffixes: tuple[str, ...]) -> list[Path]:
        """JS/TS/Dart sources of a cross-platform app, outside android/ and ios/."""
        if self.root == self.android_root:
            return []
        out: list[Path] = []
        for child in sorted(self.root.iterdir()):
            if child.name in SKIP_DIRS or child.name.startswith(".") or child.name in (
                    "android", "ios", "macos", "windows", "linux", "web", "www", "dist", "platforms"):
                continue
            if child.is_file() and child.name.endswith(suffixes):
                out.append(child)
            elif child.is_dir():
                out += iter_files(child, suffixes)
        return out


def _module_files(android_root: Path) -> list[Path]:
    """Every module build file under the Android root (not the root file itself)."""
    found = []
    for path in iter_files(android_root, ("build.gradle", "build.gradle.kts")):
        if path.parent == android_root:
            continue
        rel_parts = path.relative_to(android_root).parts
        if rel_parts[0] in ("buildSrc", "build-logic", "gradle"):
            continue
        found.append(path)
    return found


def _catalog_plugins(android_root: Path) -> dict[str, str]:
    """Map version-catalog plugin aliases (`libs.plugins.android`) to plugin ids."""
    import tomllib
    out: dict[str, str] = {}
    for path in (android_root / "gradle").glob("*.versions.toml"):
        try:
            data = tomllib.loads(path.read_text(encoding="utf-8", errors="replace"))
        except tomllib.TOMLDecodeError:
            continue
        for alias, spec in (data.get("plugins") or {}).items():
            pid = spec.get("id") if isinstance(spec, dict) else str(spec).split(":")[0]
            if pid:
                out[re.sub(r"[-_]", ".", alias)] = pid
    return out


def _plugin_text(text: str, plugins: dict[str, str]) -> str:
    """Append the real plugin ids behind `alias(libs.plugins.x)` so regexes can see them."""
    ids = []
    for m in re.finditer(r"alias\(\s*libs\.plugins\.([\w.]+)\s*\)", text):
        pid = plugins.get(m.group(1))
        if pid:
            ids.append(pid)
    return text + "\n" + "\n".join(ids)


def _read_module(gradle_file: Path, android_root: Path, resolver: Resolver,
                 plugins: dict[str, str]) -> Module | None:
    text = strip_comments(gradle_file.read_text(encoding="utf-8", errors="replace"))
    text = _plugin_text(text, plugins)
    is_app = bool(APP_PLUGIN.search(text)) or bool(re.search(r"\bapplicationId\b", text))
    if not is_app and not LIB_PLUGIN.search(text):
        return None
    path = gradle_file.parent
    manifests = sorted(path.glob("src/*/AndroidManifest.xml"))
    sdks = read_module_sdks(gradle_file, resolver)
    name = ":" + ":".join(path.relative_to(android_root).parts)
    return Module(
        name=name, path=path, gradle_file=gradle_file, is_application=is_app,
        manifests=manifests, target_sdk=sdks["target"], compile_sdk=sdks["compile"],
        min_sdk=sdks["min"], uses_compose=bool(COMPOSE.search(text)),
        has_layouts=any((path / "src" / "main" / "res").glob("layout*/*.xml")),
    )


def _package_json(root: Path) -> dict:
    path = root / "package.json"
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8", errors="replace"))
    except json.JSONDecodeError:
        return {}
    deps = {}
    for key in ("dependencies", "devDependencies"):
        deps.update(data.get(key) or {})
    return deps


def _app_type(project: ProjectRoot, modules: list[Module]) -> tuple[str, str | None, set[str]]:
    root = project.root
    tags: set[str] = set()
    deps = _package_json(root)
    if (root / "pubspec.yaml").is_file():
        m = re.search(r"(?m)^\s*sdk:\s*[\"']?([^\"'\n]+)", (root / "pubspec.yaml").read_text(errors="replace"))
        return "flutter", (f"Dart SDK {m.group(1).strip()}" if m else None), tags
    if "@capacitor/android" in deps or any(root.glob("capacitor.config.*")):
        ver = deps.get("@capacitor/android") or deps.get("@capacitor/core")
        return "capacitor", (f"Capacitor {ver}" if ver else None), tags
    if "cordova-android" in deps or (root / "config.xml").is_file() and "cordova" in (root / "config.xml").read_text(errors="replace").lower():
        ver = deps.get("cordova-android")
        return "cordova", (f"cordova-android {ver}" if ver else None), tags
    if "react-native" in deps:
        ver = f"React Native {deps['react-native']}"
        if "expo" in deps:
            return "expo", ver + f", Expo {deps['expo']}", tags
        return "react-native", ver, tags

    compose = any(m.uses_compose for m in modules)
    views = any(m.has_layouts for m in modules)
    for path in (iter_files(root, (".java", ".kt"))[:4000]):
        if "android.webkit.WebView" in path.read_text(encoding="utf-8", errors="replace"):
            tags.add("webview")
            break
    if compose and views:
        return "compose+views", None, tags
    if compose:
        return "compose", None, tags
    if views:
        return "xml-views", None, tags
    if "webview" in tags:
        return "webview", None, tags
    return "unknown", None, tags


def detect_app(project: ProjectRoot, name: str | None = None) -> App:
    resolver = Resolver(project.android_root, project.root)
    plugins = _catalog_plugins(project.android_root)
    modules = [m for m in (_read_module(f, project.android_root, resolver, plugins)
                           for f in _module_files(project.android_root)) if m]
    app_type, version, tags = _app_type(project, modules)
    return App(name=name or project.name, root=project.root, android_root=project.android_root,
               app_type=app_type, modules=modules, framework_version=version, tags=tags)
