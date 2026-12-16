"""Export the recipes as an agent skill (SKILL.md plus a checks reference).

The skill folder follows the Agent Skills layout: a SKILL.md with a name and
description in its front matter, and supporting files it points to. The
checks reference is generated from the recipe files, so the skill and the
scanner never disagree.
"""

from __future__ import annotations

from pathlib import Path

from mvpsync import DEFAULT_REQUIRED_TARGET_SDK, __version__
from mvpsync.checks import Recipe, load_recipes

SKILL_NAME = "android-target-sdk-upgrade"
SKILL_MD = Path(__file__).parent / "skill_data" / "SKILL.md"

KIND_TEXT = {
    "target_below": "the app's target SDK is below the required level",
    "compile_below": "the app's compile SDK is below the required level",
    "manifest": "AndroidManifest.xml matches",
    "code": "Kotlin or Java source matches",
    "native": "C or C++ source matches",
    "resource": "a res/values file matches",
    "layout": "a res/layout file matches",
    "xml": "a res/xml file matches",
    "wrapper": "JS, TS, Dart or web source outside android/ matches",
    "package": "package.json or pubspec.yaml matches",
}

TYPE_TEXT = {
    "xml-views": "XML views", "compose": "Compose", "compose+views": "Compose + views",
    "react-native": "React Native", "expo": "Expo", "flutter": "Flutter",
    "capacitor": "Capacitor", "cordova": "Cordova", "webview": "WebView", "unknown": "unknown",
}


def _code(text: str) -> str:
    """Inline code that survives backticks inside the pattern."""
    fence = "``" if "`" in text else "`"
    pad = " " if fence == "``" else ""
    return f"{fence}{pad}{text}{pad}{fence}"


def describe_match(m: dict) -> str:
    kind = m["kind"]
    if kind == "manifest_attr":
        elements = "/".join(f"<{e}>" for e in m.get("element", []))
        values = m.get("values")
        what = f"any of {', '.join(_code(v) for v in values)}" if values else "any value"
        return f"manifest {_code(elements)} has {_code('android:' + m['attr'])} set to {what}"
    if kind == "absent":
        where = ", ".join(m.get("in", []))
        pats = " or ".join(_code(p) for p in m.get("patterns", []))
        return f"none of {pats} appears in {where} files"
    if kind in ("target_below", "compile_below"):
        return KIND_TEXT[kind]
    return f"{KIND_TEXT.get(kind, kind)} {_code(m['pattern'])}"


def render_recipe(r: Recipe) -> str:
    level = f"API {r.introduced_in}" if r.introduced_in else "any target"
    lines = [f"### {r.id}: {r.title}", "",
             f"- **Starts at:** {level}. **Severity:** {r.severity}. **Autofix:** {r.autofix}."
             f"{' **Needs review:** yes.' if r.confidence == 'review' else ''}"]
    if r.app_types:
        lines.append(f"- **App types:** {', '.join(TYPE_TEXT.get(t, t) for t in r.app_types)}.")
    if len(r.matches) == 1:
        joiner = ""
    else:
        joiner = " all of these" if r.combine == "all" else " any of these"
    lines.append(f"- **Found when{joiner}:**")
    lines += [f"  - {describe_match(m)}" for m in r.matches]
    if r.unless:
        lines.append("- **Not a problem when:**")
        lines += [f"  - {describe_match(m)}" for m in r.unless]
    lines += ["", r.summary, "", f"**Fix:** {r.fix}"]
    if r.docs:
        lines += ["", "Docs: " + ", ".join(r.docs)]
    return "\n".join(lines)


def render_checks(recipes: list[Recipe] | None = None) -> str:
    recipes = sorted(recipes or load_recipes(), key=lambda r: (r.introduced_in, r.id))
    groups: dict[int, list[Recipe]] = {}
    for r in recipes:
        groups.setdefault(r.introduced_in, []).append(r)
    out = [
        "# Checks reference",
        "",
        f"Generated from the mvpsync {__version__} recipes; don't edit by hand. "
        f"Regenerate with `mvpsync skill --out <folder>`.",
        "",
        "A check applies when the app's target SDK is at or above the level where the change "
        f"starts, or will be once it's raised to the required level (default {DEFAULT_REQUIRED_TARGET_SDK}). "
        "Code patterns are regular expressions. Skip test source sets, test helper modules, "
        "import lines and comments when searching.",
    ]
    for level, items in groups.items():
        out += ["", f"## {'API ' + str(level) if level else 'SDK levels'}", ""]
        out += ["\n\n".join(render_recipe(r) for r in items)]
    return "\n".join(out) + "\n"


def export_skill(out_dir: Path) -> list[Path]:
    """Write SKILL.md and references/checks.md into out_dir. Returns the files written."""
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "references").mkdir(exist_ok=True)
    skill = out_dir / "SKILL.md"
    checks = out_dir / "references" / "checks.md"
    skill.write_text(SKILL_MD.read_text(encoding="utf-8"), encoding="utf-8")
    checks.write_text(render_checks(), encoding="utf-8")
    return [skill, checks]
