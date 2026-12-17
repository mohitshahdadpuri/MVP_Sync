"""Deterministic fixes for the findings that don't need judgment.

`mvpsync fix` only makes edits it can make safely from the text alone:

  SDK-001 / SDK-002  raise targetSdk / compileSdk where the value is written
  E2E-020            remove windowOptOutEdgeToEdgeEnforcement
  E2E-011            delete single-line setStatusBarColor/NavigationBarColor calls
  E2E-010            add fitsSystemWindows to the root view of each activity layout
                     (in a wrapper if the root has padding, which it would replace),
                     and dark bar icons for API 35+ when the screens are light
  LS-001/002/003     remove orientation locks, resizeableActivity="false" and
                     aspect-ratio limits from the manifest

Everything else is listed as left for review. The fixes for E2E-010 and
E2E-011 are partial by nature: they make the screens safe, and the report
says to check them on a device.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from mvpsync.checks import Finding, load_recipes, run_checks
from mvpsync.detect import App

FIXABLE = ("SDK-001", "SDK-002", "E2E-020", "E2E-011", "E2E-010", "LS-001", "LS-002", "LS-003")


@dataclass
class FixResult:
    id: str
    applied: bool
    note: str
    files: list[str] = field(default_factory=list)


class Editor:
    """Collects file edits so a dry run can report them without writing."""

    def __init__(self, root: Path, dry_run: bool):
        self.root = root
        self.dry_run = dry_run
        self.texts: dict[Path, str] = {}
        self.originals: dict[Path, str] = {}

    def read(self, path: Path) -> str:
        if path not in self.texts:
            # A path that doesn't exist yet is a file a fix is about to create.
            text = path.read_text(encoding="utf-8") if path.exists() else ""
            self.texts[path] = self.originals[path] = text
        return self.texts[path]

    def write(self, path: Path, text: str) -> None:
        self.read(path)
        self.texts[path] = text

    def rel(self, path: Path) -> str:
        try:
            return path.relative_to(self.root).as_posix()
        except ValueError:
            return str(path)

    def changed(self) -> list[Path]:
        return [p for p, t in self.texts.items() if t != self.originals[p]]

    def save(self) -> None:
        if self.dry_run:
            return
        for path in self.changed():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(self.texts[path], encoding="utf-8")


# ---------------------------------------------------------------- SDK levels

def _bump_sdk(ed: Editor, app: App, value, new: int, words: tuple[str, ...]) -> FixResult | str:
    """Rewrite the number where an SDK level is written. Returns an error note on failure."""
    if value is None or value.value is None or not value.source:
        return "the current value couldn't be read, so it was left alone"
    old = value.value
    file, _, line = value.source.rpartition(":")
    if not line.isdigit():
        file, line = value.source, ""
    path = app.root / file
    if not path.is_file():
        return f"{file} not found"
    lines = ed.read(path).splitlines(keepends=True)
    number = re.compile(rf"(?<![\w.]){old}(?![\w.])")
    if line:
        candidates = [int(line) - 1]
    else:
        # Version catalog or properties file: find the key that holds this value.
        key = re.compile(rf"^\s*[\w.-]*(?:{'|'.join(words)})[\w.-]*\s*[=:]\s*\"?{old}\"?\s*(?:#.*)?$", re.I)
        candidates = [i for i, ln in enumerate(lines) if key.match(ln)]
        if len(candidates) != 1:
            return f"couldn't tell which line of {file} sets it"
    i = candidates[0]
    if i >= len(lines) or not number.search(lines[i]):
        return f"{file}:{i + 1} doesn't contain {old} as written, so it was left alone"
    lines[i] = number.sub(str(new), lines[i], count=1)
    ed.write(path, "".join(lines))
    return FixResult("", True, f"{old} -> {new} in {file}:{i + 1}", [ed.rel(path)])


# ---------------------------------------------------------------- manifest

def _remove_attr(text: str, attr: str, values: list[str] | None = None) -> tuple[str, int]:
    """Remove `android:attr="..."` from start tags (whole line if it stands alone)."""
    val = "|".join(re.escape(v) for v in values) if values else r"[^\"]*"
    own_line = re.compile(rf'(?m)^[ \t]*android:{attr}\s*=\s*"(?:{val})"[ \t]*\r?\n')
    inline = re.compile(rf'[ \t]+android:{attr}\s*=\s*"(?:{val})"')
    before_close = re.compile(rf'[ \t]*\r?\n[ \t]*android:{attr}\s*=\s*"(?:{val})"(?=[ \t]*/?>)')
    text, n0 = before_close.subn("", text)
    text, n1 = own_line.subn("", text)
    text, n2 = inline.subn("", text)
    return text, n0 + n1 + n2


def _fix_manifest(ed: Editor, finding: Finding, attrs: list[tuple[str, list[str] | None]]) -> FixResult:
    files = []
    count = 0
    for loc in finding.locations:
        path = finding_path(ed, loc.file)
        if path is None or path.suffix != ".xml" or path.name != "AndroidManifest.xml":
            continue
        text = ed.read(path)
        for attr, values in attrs:
            text, n = _remove_attr(text, attr, values)
            count += n
        if text != ed.read(path):
            ed.write(path, text)
            files.append(ed.rel(path))
    leftover = [loc for loc in finding.locations if not loc.file.endswith("AndroidManifest.xml")]
    note = f"removed {count} attribute(s)"
    if leftover:
        note += f"; {len(leftover)} code location(s) left for review"
    return FixResult(finding.id, bool(count), note, sorted(set(files)))


def finding_path(ed: Editor, rel: str) -> Path | None:
    path = ed.root / rel
    return path if path.is_file() else None


# ---------------------------------------------------------------- edge-to-edge

def _fix_opt_out(ed: Editor, finding: Finding) -> FixResult:
    files = []
    line_rx = re.compile(r'(?m)^[ \t]*<item\s+name="android:windowOptOutEdgeToEdgeEnforcement"[^>]*>[^<]*</item>[ \t]*\r?\n')
    for loc in finding.locations:
        path = finding_path(ed, loc.file)
        if path is None:
            continue
        text, n = line_rx.subn("", ed.read(path))
        if n:
            ed.write(path, text)
            files.append(ed.rel(path))
    return FixResult(finding.id, bool(files), "removed the opt-out" if files else "opt-out not in a form we can edit",
                     sorted(set(files)))


BAR_CALL = re.compile(
    r"^[ \t]*(?:[\w.()]*\.)?(?:getWindow\(\)|window)"
    r"(?:\.(?:setStatusBarColor|setNavigationBarColor|setNavigationBarDividerColor)\((?P<args>.*)\);?"
    r"|\.(?:statusBarColor|navigationBarColor|navigationBarDividerColor)\s*=\s*(?P<value>[^;{}]*);?)"
    r"[ \t]*(?://.*)?\r?\n", re.M)


def _balanced(s: str | None) -> bool:
    if s is None:
        return True
    depth = 0
    for ch in s:
        depth += ch == "("
        depth -= ch == ")"
        if depth < 0:
            return False
    return depth == 0


def _fix_bar_calls(ed: Editor, finding: Finding) -> FixResult:
    files, removed, kept = [], 0, 0
    for path in sorted({p for p in (finding_path(ed, loc.file) for loc in finding.locations) if p}):
        text = ed.read(path)
        out = []
        for line in text.splitlines(keepends=True):
            m = BAR_CALL.match(line if line.endswith("\n") else line + "\n")
            if m and _balanced(m.group("args")) and _balanced(m.group("value")):
                removed += 1
                continue
            out.append(line)
        new = "".join(out)
        if new != text:
            ed.write(path, new)
            files.append(ed.rel(path))
    kept = max(0, len(finding.locations) - removed)
    note = f"removed {removed} call(s)"
    if kept:
        note += f"; {kept} left for review (not a single-line statement)"
    return FixResult(finding.id, bool(removed), note, files)


CONTENT_VIEW = re.compile(r"setContentView\(\s*R\.layout\.(\w+)\s*\)")
ROOT_TAG = re.compile(r"<(?!\?|!)([\w.]+)(\s[^>]*?)?(/?)>", re.S)


# fitsSystemWindows replaces the view's own padding with the insets. A style can
# set padding too, and wrapping is always safe, so a styled root is wrapped as well.
OWN_PADDING = re.compile(r"\bandroid:padding\w*\s*=|(?<![\w:])style\s*=")
XMLNS = re.compile(r'\s+xmlns:\w+\s*=\s*"[^"]*"')
BACKGROUND = re.compile(r'\s+android:background\s*=\s*"([^"]*)"')


def _wrap_root(text: str, m: re.Match) -> str:
    """Put the root view in a FrameLayout that takes the insets, so it keeps its padding.

    The namespaces move to the new root. So does the background, which has to
    keep reaching behind the bars.
    """
    attrs = m.group(2) or ""
    moved = [a.strip() for a in XMLNS.findall(attrs)]
    background = BACKGROUND.search(attrs)
    attrs = BACKGROUND.sub("", XMLNS.sub("", attrs))
    moved += ['android:layout_width="match_parent"', 'android:layout_height="match_parent"']
    if background:
        moved.append(background.group(0).strip())
    moved.append('android:fitsSystemWindows="true"')
    root = f"<{m.group(1)}{attrs}{m.group(3)}>"
    body = (root + text[m.end():]).rstrip()
    return text[:m.start()] + "<FrameLayout " + "\n    ".join(moved) + f">\n\n{body}\n\n</FrameLayout>\n"


def _fix_insets(ed: Editor, app: App) -> FixResult:
    layouts = set()
    for path in app.source_files((".java", ".kt")):
        layouts.update(CONTENT_VIEW.findall(path.read_text(encoding="utf-8", errors="replace")))
    files = []
    for module in app.modules:
        for name in sorted(layouts):
            for path in sorted(module.path.glob(f"src/main/res/layout*/{name}.xml")):
                text = ed.read(path)
                m = ROOT_TAG.search(text)
                if not m or "fitsSystemWindows" in (m.group(2) or ""):
                    continue
                attrs = m.group(2) or ""
                files.append(ed.rel(path))
                if OWN_PADDING.search(attrs):
                    ed.write(path, _wrap_root(text, m))
                    continue
                indent = re.search(r"\n([ \t]+)android:", attrs)
                sep = "\n" + indent.group(1) if indent else " "
                new_tag = f"<{m.group(1)}{attrs.rstrip()}{sep}android:fitsSystemWindows=\"true\"{m.group(3)}>"
                ed.write(path, text[:m.start()] + new_tag + text[m.end():])
    if not files:
        return FixResult("E2E-010", False, "no activity layouts found to pad; handle insets in code")
    return FixResult("E2E-010", True, f"padded the root view of {len(files)} activity layout(s) with "
                     "fitsSystemWindows; check each screen on a device", files)


# ---------------------------------------------------------------- bar icons

ANDROID_COLORS = {"white": "#FFFFFF", "black": "#000000",
                  "background_light": "#FFFFFF", "background_dark": "#000000"}
LIGHT_BAR_ITEMS = ("android:windowLightStatusBar", "android:windowLightNavigationBar")
# These draw their own background behind the status bar.
OWN_BAR_BACKGROUND = ("CoordinatorLayout", "DrawerLayout")


class _Resources:
    """The colours and styles of an app's main source sets, as the editor sees them."""

    def __init__(self, ed: Editor, app: App):
        self.ed = ed
        self.files = [p for m in app.modules for p in sorted(m.path.glob("src/main/res/values*/*.xml"))]

    def is_light(self, value: str) -> bool | None:
        """Whether dark icons read better than white ones on this colour. None if unknown."""
        for _ in range(5):
            if value.startswith("@android:color/"):
                value = ANDROID_COLORS.get(value.rpartition("/")[2], "")
            elif value.startswith("@color/"):
                rx = re.compile(rf'<color\s+name="{re.escape(value[7:])}"\s*>\s*([^<\s]+)\s*</color>')
                found = {c for p in self.files for c in rx.findall(self.ed.read(p))}
                value = found.pop() if len(found) == 1 else ""
            else:
                break
        digits = value[1:] if re.fullmatch(r"#[0-9a-fA-F]{3,8}", value) else ""
        if len(digits) in (3, 4):
            digits = "".join(c * 2 for c in digits)
        if len(digits) == 8 and digits[:2].lower() == "ff":
            digits = digits[2:]
        if len(digits) != 6:
            return None
        rgb = [int(digits[i:i + 2], 16) / 255 for i in (0, 2, 4)]
        r, g, b = (c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb)
        # Above this luminance, black has more contrast than white.
        return 0.2126 * r + 0.7152 * g + 0.0722 * b > 0.179

    def styles(self, name: str) -> dict[Path, re.Match]:
        rx = re.compile(rf'<style\s+name="{re.escape(name)}"(?P<attrs>[^>]*?)(?:/>|>(?P<body>.*?)</style>)', re.S)
        return {p: m for p in self.files if (m := rx.search(self.ed.read(p)))}

    def has_light_window(self, theme: str) -> bool | None:
        """Whether a theme's own window is light, with no action bar to draw behind the bars."""
        light = action_bar = background = None
        for _ in range(10):
            if ".Light" in theme and light is None:
                light = True
            if "NoActionBar" in theme:
                action_bar = False
            found = list(self.styles(theme).values())
            if not found:
                break
            for m in found:
                item = re.search(r'name="android:windowBackground"\s*>\s*([^<\s]+)', m.group("body") or "")
                if item and background is None:
                    background = item.group(1)
            parents = {p.group(1) for m in found if (p := re.search(r'parent="([^"]*)"', m.group("attrs")))}
            if len(parents) > 1:
                return None
            theme = parents.pop() if parents else theme.rpartition(".")[0]
            theme = theme.removeprefix("@style/")
            if not theme:
                break
        if action_bar is not False:
            return None
        return self.is_light(background) if background else light


def _version(folder: str) -> int | None:
    """API level of a `values` or `values-vNN` folder, None for any other qualifier."""
    m = re.fullmatch(r"values(?:-v(\d+))?", folder)
    return int(m.group(1) or 0) if m else None


def _fix_bar_icons(ed: Editor, app: App, layouts: list[str]) -> tuple[list[str], str]:
    """Match the bar icons to the screens that now show behind the bars.

    Bar colours do nothing on an edge-to-edge screen, so white icons picked for a
    dark bar vanish on a light one. Only API 35+ is changed: older phones
    still draw the coloured bar. Returns (files, note); no note when nothing is needed.
    """
    res = _Resources(ed, app)
    themes = sorted({t for m in app.modules if m.main_manifest
                     for t in re.findall(r'android:theme\s*=\s*"([^"]*)"', ed.read(m.main_manifest))})
    windows = {t: res.has_light_window(t.removeprefix("@style/")) for t in themes}
    screens = set()
    for rel in layouts:
        m = ROOT_TAG.search(ed.read(ed.root / rel))
        background = BACKGROUND.search(m.group(2) or "")
        if m.group(1).endswith(OWN_BAR_BACKGROUND):
            screens.add(None)
        elif background:
            screens.add(res.is_light(background.group(1)))
        else:
            screens |= set(windows.values()) or {None}
    if screens == {False}:
        return [], ""  # white icons, the platform default, are right
    review = "; bar icon colour left for review, check the icons show on every screen"
    night = any("night" in p.parent.name for p in res.files)
    if screens != {True} or night or not themes or set(windows.values()) != {True}:
        return [], review

    edits: dict[Path, str] = {}
    for theme in (t.removeprefix("@style/") for t in themes):
        found = res.styles(theme)
        levels = {p: _version(p.parent.name) for p in found}
        if not found or None in levels.values() or len({p.parent.parent for p in found}) > 1:
            return [], review
        if any(item in m.group(0) for m in found.values() for item in LIGHT_BAR_ITEMS) \
                or any("windowOptOutEdgeToEdgeEnforcement" in m.group(0) for m in found.values()):
            return [], review
        new_items = [f'<item name="{item}">true</item>' for item in LIGHT_BAR_ITEMS]
        targets = [p for p, level in levels.items() if level >= 35]
        base = max(found, key=lambda p: levels[p])
        for path in targets or [base]:
            m = found[path]
            body = (m.group("body") or "").rstrip()
            indent = re.search(r"\n([ \t]+)<item", body)
            sep = "\n" + (indent.group(1) if indent else "        ")
            style = f'<style name="{theme}"{m.group("attrs").rstrip()}>{body}{sep}{sep.join(new_items)}\n    </style>'
            if targets:
                text = edits.get(path, ed.read(path))
                edits[path] = text.replace(m.group(0), style)
                continue
            path = path.parent.parent / "values-v35" / path.name
            text = edits.get(path) or ed.read(path) or \
                '<?xml version="1.0" encoding="utf-8"?>\n<resources>\n</resources>\n'
            head, end, tail = text.rpartition("</resources>")
            edits[path] = f"{head.rstrip()}\n    {style}\n{end}{tail}"
    for path, text in edits.items():
        ed.write(path, text)
    return [ed.rel(p) for p in edits], "; set dark bar icons for API 35 and up"


# ---------------------------------------------------------------- driver

ASPECT = [("minAspectRatio", None), ("maxAspectRatio", None)]
ORIENTATION_LOCKS = ["portrait", "reversePortrait", "sensorPortrait", "userPortrait",
                     "landscape", "reverseLandscape", "sensorLandscape", "userLandscape"]


def fix_app(app: App, target_sdk: int, only: set[str] | None = None,
            dry_run: bool = False, skip: set[str] | None = None,
            ) -> tuple[list[FixResult], list[Finding], Editor]:
    """Apply the safe fixes. Returns (results, findings left for review, editor).

    `skip` holds back the rule fix for these ids (the AI fixer tries them first).
    """
    findings = run_checks(app, target_sdk, load_recipes())
    ed = Editor(app.root, dry_run)
    results: list[FixResult] = []
    left: list[Finding] = []
    primary = app.primary
    for f in findings:
        if f.id not in FIXABLE or (only and f.id not in only) or (skip and f.id in skip):
            left.append(f)
            continue
        if f.id == "SDK-001":
            r = _bump_sdk(ed, app, app.target_sdk, target_sdk, ("target",))
        elif f.id == "SDK-002":
            r = _bump_sdk(ed, app, primary.compile_sdk if primary else None, target_sdk, ("compile",))
        elif f.id == "E2E-020":
            r = _fix_opt_out(ed, f)
        elif f.id == "E2E-011":
            r = _fix_bar_calls(ed, f)
        elif f.id == "E2E-010":
            r = _fix_insets(ed, app)
        elif f.id == "LS-001":
            r = _fix_manifest(ed, f, [("screenOrientation", ORIENTATION_LOCKS)])
        elif f.id == "LS-002":
            r = _fix_manifest(ed, f, [("resizeableActivity", ["false"])])
        else:  # LS-003
            r = _fix_manifest(ed, f, ASPECT)
        if isinstance(r, str):
            r = FixResult(f.id, False, r)
        r.id = f.id
        results.append(r)
    # Last, so it sees the themes after the opt-out is gone.
    for r in results:
        if r.id == "E2E-010" and r.applied:
            files, note = _fix_bar_icons(ed, app, r.files)
            r.files += files
            r.note += note
    review = {r.id for r in results if not r.applied or "left for review" in r.note}
    left = [f for f in findings if f in left or f.id in review]
    ed.save()
    return results, left, ed
