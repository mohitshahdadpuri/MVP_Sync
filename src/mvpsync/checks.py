"""Run recipe checks against a detected app.

A recipe is a small TOML file describing one behaviour change: from which target
level it applies, how bad it is, whether we can fix it automatically, and the
patterns that reveal it in an app. The engine here only knows a handful of match
kinds, so new checks are data, not code.

Match kinds:
  target_below     the app's target SDK is lower than the required one
  compile_below    the app's compile SDK is lower than the required one
  manifest_attr    an attribute on <application>/<activity>/... start tags
  manifest         a regex over the main AndroidManifest.xml files
  code             a regex over the modules' Kotlin and Java sources
  native           a regex over C/C++ sources
  resource         a regex over res/values*/*.xml
  layout           a regex over res/layout*/*.xml
  xml              a regex over res/xml*/*.xml (network security config and friends)
  wrapper          a regex over JS/TS/Dart/web sources outside android/
  package          a regex over package.json / pubspec.yaml
  absent           fires once per app when none of `patterns` appear in `in`
"""

from __future__ import annotations

import re
import tomllib
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from mvpsync.detect import App

RECIPES_DIR = Path(__file__).parent / "recipes"
SEVERITIES = ("high", "medium", "low")
AUTOFIX = ("yes", "partial", "no")
CONFIDENCE = ("certain", "review")
KINDS = {"target_below", "compile_below", "manifest_attr", "manifest", "code", "native",
         "resource", "layout", "xml", "wrapper", "package", "absent"}
CODE_SUFFIXES = {".kt", ".java", ".c", ".cc", ".cpp", ".h", ".hpp", ".js", ".jsx", ".ts", ".tsx", ".dart"}
COMMENT_OR_IMPORT = re.compile(r"^(?:import\s|package\s|//|/\*|\*|#include)")
WRAPPER_SUFFIXES = (".js", ".jsx", ".ts", ".tsx", ".dart", ".css", ".scss", ".html", ".vue")


AI_KEYS = {"app_types", "replaces_rule", "may_create", "context", "guide", "by_type"}


class RecipeError(ValueError):
    pass


@dataclass
class Recipe:
    id: str
    title: str
    introduced_in: int
    severity: str
    autofix: str
    summary: str
    fix: str
    matches: list[dict]
    confidence: str = "certain"
    app_types: list[str] = field(default_factory=list)
    unless: list[dict] = field(default_factory=list)
    combine: str = "any"
    docs: list[str] = field(default_factory=list)
    # Optional [ai] table: lets `mvpsync fix --ai` try this finding (see mvpsync.ai.prompt).
    ai: dict = field(default_factory=dict)
    path: Path | None = None

    @classmethod
    def from_toml(cls, path: Path) -> "Recipe":
        try:
            data = tomllib.loads(path.read_text(encoding="utf-8"))
        except tomllib.TOMLDecodeError as e:
            raise RecipeError(f"{path.name}: {e}") from e
        required = ("id", "title", "introduced_in", "severity", "autofix", "summary", "fix", "match")
        missing = [k for k in required if k not in data]
        if missing:
            raise RecipeError(f"{path.name}: missing {', '.join(missing)}")
        r = cls(id=data["id"], title=data["title"], introduced_in=int(data["introduced_in"]),
                severity=data["severity"], autofix=data["autofix"], summary=data["summary"],
                fix=data["fix"], matches=data["match"], confidence=data.get("confidence", "certain"),
                app_types=data.get("app_types", []), unless=data.get("unless", []),
                combine=data.get("combine", "any"), docs=data.get("docs", []),
                ai=data.get("ai", {}), path=path)
        r.validate()
        return r

    def validate(self) -> None:
        name = self.path.name if self.path else self.id
        if self.severity not in SEVERITIES:
            raise RecipeError(f"{name}: severity must be one of {SEVERITIES}")
        if self.autofix not in AUTOFIX:
            raise RecipeError(f"{name}: autofix must be one of {AUTOFIX}")
        if self.confidence not in CONFIDENCE:
            raise RecipeError(f"{name}: confidence must be one of {CONFIDENCE}")
        if self.combine not in ("any", "all"):
            raise RecipeError(f"{name}: combine must be 'any' or 'all'")
        if self.ai:
            unknown = set(self.ai) - AI_KEYS
            if unknown:
                raise RecipeError(f"{name}: unknown [ai] key(s): {', '.join(sorted(unknown))}")
            for key in ("app_types", "context"):
                if not isinstance(self.ai.get(key, []), list):
                    raise RecipeError(f"{name}: [ai] {key} must be a list")
            by_type = self.ai.get("by_type", {})
            if not isinstance(by_type, dict):
                raise RecipeError(f"{name}: [ai] by_type must be a table of app types")
            for app_type, table in by_type.items():
                bad = set(table) - (AI_KEYS - {"app_types", "by_type"}) if isinstance(table, dict) else {"?"}
                if bad:
                    raise RecipeError(f"{name}: [ai.by_type.{app_type}] has unknown key(s): "
                                      f"{', '.join(sorted(bad))}")
                if not isinstance(table.get("context", []), list):
                    raise RecipeError(f"{name}: [ai.by_type.{app_type}] context must be a list")
        for m in self.matches + self.unless:
            if m.get("kind") not in KINDS:
                raise RecipeError(f"{name}: unknown match kind {m.get('kind')!r}")
            for key in ("pattern",):
                if key in m:
                    try:
                        re.compile(m[key])
                    except re.error as e:
                        raise RecipeError(f"{name}: bad regex {m[key]!r}: {e}") from e


@dataclass
class Location:
    file: str
    line: int | None
    snippet: str


@dataclass
class Finding:
    recipe: Recipe
    status: str              # "live" (already affects users), "upcoming" or "unknown"
    locations: list[Location]
    detail: str | None = None

    @property
    def id(self) -> str:
        return self.recipe.id


def load_recipes(directory: Path | None = None) -> list[Recipe]:
    directory = directory or RECIPES_DIR
    recipes = [Recipe.from_toml(p) for p in sorted(directory.glob("*.toml"))]
    ids = [r.id for r in recipes]
    dupes = {i for i in ids if ids.count(i) > 1}
    if dupes:
        raise RecipeError(f"duplicate recipe ids: {', '.join(sorted(dupes))}")
    return recipes


# ---- reading app files once per app ----------------------------------------

class AppFiles:
    def __init__(self, app: App):
        self.app = app

    @lru_cache(maxsize=None)
    def read(self, path: Path) -> str:
        try:
            return path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return ""

    @lru_cache(maxsize=None)
    def group(self, kind: str) -> tuple[Path, ...]:
        app = self.app
        if kind == "code":
            return tuple(app.source_files((".kt", ".java")))
        if kind == "native":
            return tuple(app.source_files((".c", ".cc", ".cpp", ".h", ".hpp")))
        if kind == "resource":
            return tuple(p for p in app.source_files((".xml",)) if p.parent.name.startswith("values"))
        if kind == "layout":
            return tuple(p for p in app.source_files((".xml",)) if p.parent.name.startswith("layout"))
        if kind == "xml":
            return tuple(p for p in app.source_files((".xml",)) if p.parent.name.startswith("xml"))
        if kind == "manifest":
            return tuple(m.main_manifest for m in app.modules if m.main_manifest)
        if kind == "wrapper":
            return tuple(app.wrapper_files(WRAPPER_SUFFIXES))
        if kind == "package":
            return tuple(p for p in (app.root / "package.json", app.root / "pubspec.yaml") if p.is_file())
        raise KeyError(kind)


def _snippet(text: str, start: int) -> tuple[int, str]:
    line_no = text.count("\n", 0, start) + 1
    line_start = text.rfind("\n", 0, start) + 1
    line_end = text.find("\n", start)
    line = text[line_start: line_end if line_end != -1 else len(text)].strip()
    return line_no, (line[:157] + "...") if len(line) > 160 else line


def _regex_hits(files: AppFiles, kind: str, pattern: str, suffixes: list[str] | None = None,
                limit: int = 50) -> list[Location]:
    rx = re.compile(pattern, re.M)
    out: list[Location] = []
    for path in files.group(kind):
        if suffixes and not path.name.endswith(tuple(suffixes)):
            continue
        text = files.read(path)
        is_code = path.suffix in CODE_SUFFIXES
        for m in rx.finditer(text):
            line, snip = _snippet(text, m.start())
            if is_code and COMMENT_OR_IMPORT.match(snip):
                continue
            out.append(Location(files.app.rel(path), line, snip))
            if len(out) >= limit:
                return out
    return out


TAG = re.compile(r"<(application|activity|activity-alias|service|receiver|provider|uses-permission)\b[^>]*>", re.S)


def _manifest_attr_hits(files: AppFiles, match: dict) -> list[Location]:
    elements = match.get("element", ["application", "activity"])
    if isinstance(elements, str):
        elements = [elements]
    attr = match["attr"]
    values = match.get("values")
    attr_rx = re.compile(r"android:" + re.escape(attr) + r"""\s*=\s*["']([^"']*)["']""")
    out: list[Location] = []
    for path in files.group("manifest"):
        text = files.read(path)
        for tag in TAG.finditer(text):
            if tag.group(1) not in elements:
                continue
            a = attr_rx.search(tag.group(0))
            if not a:
                continue
            if values is not None:
                parts = {v.strip() for v in a.group(1).split("|")}
                if not parts & set(values):
                    continue
            start = tag.start() + a.start()
            line, snip = _snippet(text, start)
            out.append(Location(files.app.rel(path), line, snip))
    return out


def _match(files: AppFiles, match: dict, required: int) -> tuple[bool, list[Location], str | None]:
    kind = match["kind"]
    app = files.app
    if kind in ("target_below", "compile_below"):
        mod = app.primary
        if mod is None:
            return False, [], None
        val = mod.target_sdk if kind == "target_below" else mod.compile_sdk
        loc = []
        if val.source:
            file, line = val.source.rsplit(":", 1)[0] if _line(val.source) else val.source, _line(val.source)
            snippet = val.raw or ""
            if line:
                text = files.read(app.root / file)
                lines = text.splitlines()
                if 0 < line <= len(lines):
                    snippet = lines[line - 1].strip()
            loc = [Location(file, line, snippet)]
        if val.value is None:
            return True, loc, val.note or "could not read the value"
        if val.value < required:
            return True, loc, f"currently {val.value}, needs {required}"
        return False, [], None
    if kind == "manifest_attr":
        hits = _manifest_attr_hits(files, match)
        return bool(hits), hits, None
    if kind == "absent":
        for group in match["in"]:
            for p in match["patterns"]:
                if _regex_hits(files, group, p, limit=1):
                    return False, [], None
        return True, [], None
    hits = _regex_hits(files, kind, match["pattern"], match.get("suffixes"))
    return bool(hits), hits, None


def _line(source: str | None) -> int | None:
    if source and ":" in source:
        tail = source.rsplit(":", 1)[1]
        return int(tail) if tail.isdigit() else None
    return None


def run_recipe(app: App, recipe: Recipe, required: int, files: AppFiles | None = None) -> Finding | None:
    if recipe.introduced_in > required:
        return None
    if recipe.app_types and app.app_type not in recipe.app_types:
        return None
    files = files or AppFiles(app)
    results = [_match(files, m, required) for m in recipe.matches]
    hit = all(r[0] for r in results) if recipe.combine == "all" else any(r[0] for r in results)
    if not hit:
        return None
    for u in recipe.unless:
        if _match(files, u, required)[0]:
            return None
    locations = [loc for ok, locs, _ in results if ok for loc in locs]
    detail = next((d for ok, _, d in results if ok and d), None)
    target = app.target_sdk.value
    if recipe.id.startswith("SDK-") or target is None:
        status = "unknown" if target is None else "upcoming"
    else:
        status = "live" if target >= recipe.introduced_in else "upcoming"
    return Finding(recipe, status, locations, detail)


def run_checks(app: App, required: int, recipes: list[Recipe] | None = None) -> list[Finding]:
    recipes = recipes if recipes is not None else load_recipes()
    files = AppFiles(app)
    findings = [f for r in recipes if (f := run_recipe(app, r, required, files))]
    order = {s: i for i, s in enumerate(SEVERITIES)}
    findings.sort(key=lambda f: (order[f.recipe.severity], f.recipe.introduced_in, f.id))
    return findings
