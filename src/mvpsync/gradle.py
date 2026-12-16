"""Read SDK levels out of Gradle build files without running Gradle.

Real projects set `targetSdk` in many ways: a literal, a version-catalog entry,
a root `ext` block, `gradle.properties`, a `buildSrc` constant, a convention
plugin in `build-logic`, or the Flutter SDK. We follow the common ones and say
where each value came from, or why we could not tell.
"""

from __future__ import annotations

import re
import tomllib
from dataclasses import dataclass
from pathlib import Path

from mvpsync.portfolio import iter_files

KEYS = {
    "target": ("targetSdk", "targetSdkVersion"),
    "compile": ("compileSdk", "compileSdkVersion"),
    "min": ("minSdk", "minSdkVersion"),
}


@dataclass
class SdkValue:
    value: int | None
    raw: str | None = None      # the expression as written
    source: str | None = None   # "path:line" where the value was found
    note: str | None = None     # how it was resolved, or why it wasn't

    def __bool__(self) -> bool:  # pragma: no cover - convenience
        return self.value is not None


def strip_comments(text: str) -> str:
    text = re.sub(r"/\*.*?\*/", lambda m: "\n" * m.group(0).count("\n"), text, flags=re.S)
    return re.sub(r"(?m)(^|[^:\"'])//.*$", r"\1", text)


def _balance(expr: str) -> str:
    """Drop trailing `)`, `}` and `;` that close a call or block opened before the value."""
    expr = expr.strip().rstrip(";").strip()
    while expr and expr[-1] in ")}" and expr.count(expr[-1]) > expr.count("(" if expr[-1] == ")" else "{"):
        expr = expr[:-1].rstrip().rstrip(";").strip()
    return expr


def _assignments(text: str, names: tuple[str, ...]) -> list[tuple[int, str, str]]:
    """Find `name = expr`, `name expr`, `name(expr)` and `name.set(expr)`."""
    out = []
    pattern = re.compile(
        r"(?m)(?:^|[{;])[ \t]*(?:[\w.]+\.)?(" + "|".join(map(re.escape, names)) + r")\b"
        r"(?:\.set)?[ \t]*(\(|=|[ \t])[ \t]*([^\n]+)$"
    )
    for m in pattern.finditer(text):
        line = text.count("\n", 0, m.start(1)) + 1
        expr = m.group(3)
        if expr.strip().startswith("{"):
            # AGP 9 block form: targetSdk { version = release(36) }
            block = text[m.start(3): m.start(3) + 400]
            inner = re.search(r"version\s*=\s*(?:release|preview)\(\s*([^){]+?)\s*\)|version\s*=\s*([^\n{}]+)", block)
            if inner:
                out.append((line, m.group(1), (inner.group(1) or inner.group(2)).strip()))
            continue
        if m.group(2) == "(":
            expr = "(" + expr
            expr = _balance(expr)
            if expr.startswith("(") and expr.endswith(")") and expr.count("(") == 1:
                expr = expr[1:-1]
        else:
            expr = _balance(expr)
        if expr:
            out.append((line, m.group(1), expr.strip()))
    return out


def _literal(expr: str) -> int | None:
    m = re.fullmatch(r"""["']?(?:android-)?(\d{1,3})["']?(?:\.toInt\(\))?""", expr.strip())
    return int(m.group(1)) if m else None


def _norm(key: str) -> str:
    return re.sub(r"[-_.]", "", key).lower()


class Resolver:
    """Looks up names used in SDK expressions across one Android build."""

    def __init__(self, android_root: Path, project_root: Path):
        self.android_root = android_root
        self.project_root = project_root
        self.catalog = self._load_catalog()
        self.props = self._load_props()
        self.exts = self._load_exts()

    # -- sources of named values ------------------------------------------
    def _rel(self, path: Path, line: int | None = None) -> str:
        try:
            rel = path.relative_to(self.project_root)
        except ValueError:
            rel = path
        return f"{rel}:{line}" if line else str(rel)

    def _load_catalog(self) -> dict[str, tuple[str, str]]:
        out: dict[str, tuple[str, str]] = {}
        for path in (self.android_root / "gradle").glob("*.versions.toml"):
            try:
                data = tomllib.loads(path.read_text(encoding="utf-8", errors="replace"))
            except tomllib.TOMLDecodeError:
                continue
            for key, val in (data.get("versions") or {}).items():
                if isinstance(val, (str, int)):
                    out[_norm(key)] = (str(val), self._rel(path))
        return out

    def _load_props(self) -> dict[str, tuple[str, str]]:
        out: dict[str, tuple[str, str]] = {}
        path = self.android_root / "gradle.properties"
        if path.is_file():
            for i, line in enumerate(path.read_text(errors="replace").splitlines(), 1):
                m = re.match(r"\s*([\w.\-]+)\s*[=:]\s*(\S+)", line)
                if m and not line.lstrip().startswith("#"):
                    out[_norm(m.group(1))] = (m.group(2), self._rel(path, i))
        return out

    def _load_exts(self) -> dict[str, tuple[str, str]]:
        """`ext { targetSdkVersion = 34 }`, `extra["x"] = 34`, buildSrc constants."""
        out: dict[str, tuple[str, str]] = {}
        files = [p for p in self.android_root.glob("*.gradle*") if p.is_file()]
        for extra in ("buildSrc", "build-logic", "gradle"):
            base = self.android_root / extra
            if base.is_dir():
                files += iter_files(base, (".kt", ".kts", ".gradle", ".groovy"))
        pats = [
            re.compile(r"""(?m)^\s*(?:(?:const\s+)?va[lr]\s+|def\s+|ext\.|set\(\s*["'])?(\w+)["']?\s*(?:=|,|:)\s*["']?(\d{2})["']?\s*\)?\s*$"""),
            re.compile(r"""extra\[\s*["'](\w+)["']\s*\]\s*=\s*["']?(\d{2})"""),
            re.compile(r"""va[lr]\s+(\w+)\s+by\s+extra\(\s*["']?(\d{2})"""),
        ]
        for path in files:
            text = strip_comments(path.read_text(encoding="utf-8", errors="replace"))
            for pat in pats:
                for m in pat.finditer(text):
                    name = _norm(m.group(1))
                    if name not in out:
                        line = text.count("\n", 0, m.start()) + 1
                        out[name] = (m.group(2), self._rel(path, line))
        return out

    # -- resolving one expression ------------------------------------------
    def resolve(self, expr: str, source: str) -> SdkValue:
        lit = _literal(expr)
        if lit is not None:
            return SdkValue(lit, expr, source)
        if "flutter." in expr:
            return SdkValue(None, expr, source,
                            "set by the Flutter SDK version (flutter.targetSdkVersion and similar)")
        m = re.search(r"libs\.versions\.([\w.]+?)\.get\(\)", expr)
        if m:
            hit = self.catalog.get(_norm(m.group(1)))
            if hit and _literal(hit[0]) is not None:
                return SdkValue(_literal(hit[0]), expr, hit[1], "from the version catalog")
        names = [t for t in re.findall(r"[A-Za-z_]\w*", expr)
                 if t not in {"rootProject", "project", "ext", "extra", "libs", "versions",
                              "get", "toInt", "toInteger", "Integer", "parseInt", "as",
                              "String", "property", "findProperty", "providers",
                              "gradleProperty", "toString", "it"}]
        for name in reversed(names):
            for table, how in ((self.exts, "from an ext or buildSrc value"),
                               (self.props, "from gradle.properties"),
                               (self.catalog, "from the version catalog")):
                hit = table.get(_norm(name))
                if hit and _literal(hit[0]) is not None:
                    return SdkValue(_literal(hit[0]), expr, hit[1], how)
        fallback = re.search(r"(?:\?:|\?\s*:)\s*(\d{2})\b", expr)
        if fallback:
            return SdkValue(int(fallback.group(1)), expr, source, "fallback value in the expression")
        return SdkValue(None, expr, source, "could not resolve this expression")

    def convention_value(self, kind: str) -> SdkValue | None:
        """Convention plugins (build-logic, buildSrc) often set targetSdk for every module."""
        for base_name in ("build-logic", "buildSrc"):
            base = self.android_root / base_name
            if not base.is_dir():
                continue
            for path in iter_files(base, (".kt", ".kts", ".gradle", ".groovy")):
                text = strip_comments(path.read_text(encoding="utf-8", errors="replace"))
                for line, _, expr in _assignments(text, KEYS[kind]):
                    val = self.resolve(expr, self._rel(path, line))
                    if val.value is not None:
                        val.note = "set in a convention plugin" + (f" ({val.note})" if val.note else "")
                        return val
        return None


APPLY_FROM = re.compile(r"""apply\s*\(?\s*from\s*(?::|=)\s*(?:rootProject\.file\(|file\()?\s*["']([^"']+)["']""")


def applied_scripts(gradle_file: Path, android_root: Path) -> list[Path]:
    """Scripts pulled in with `apply from: "../common.gradle"` and similar."""
    text = strip_comments(gradle_file.read_text(encoding="utf-8", errors="replace"))
    out = []
    for m in APPLY_FROM.finditer(text):
        ref = m.group(1)
        if ref.startswith("http"):
            continue
        ref = ref.replace("$rootDir/", "").replace("${rootDir}/", "").replace("$rootProject.projectDir/", "")
        for base in (gradle_file.parent, android_root):
            cand = (base / ref).resolve()
            if cand.is_file():
                out.append(cand)
                break
    return out


def read_module_sdks(gradle_file: Path, resolver: Resolver) -> dict[str, SdkValue]:
    """Return target/compile/min SDK values for one module's build file."""
    files = [gradle_file] + applied_scripts(gradle_file, resolver.android_root)
    texts = [(f, strip_comments(f.read_text(encoding="utf-8", errors="replace"))) for f in files]
    result: dict[str, SdkValue] = {}
    for kind, names in KEYS.items():
        found = None
        for path, text in texts:
            hits = _assignments(text, names)
            if hits:
                found = (path, hits[0])
                break
        if found:
            path, (line, _, expr) = found
            result[kind] = resolver.resolve(expr, resolver._rel(path, line))
            if path != gradle_file and result[kind].note is None:
                result[kind].note = f"set in {path.name}, applied by the module"
        else:
            conv = resolver.convention_value(kind)
            result[kind] = conv or SdkValue(None, None, None, "not set in the build files")
    tgt = result["target"]
    if tgt.value is None and tgt.raw is None and result["min"].value is not None \
            and tgt.note == "not set in the build files":
        result["target"] = SdkValue(result["min"].value, None, result["min"].source,
                                    "not set, so Android uses minSdk as the target")
    return result
