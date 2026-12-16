"""Deterministic fixes for the findings that don't need judgment.

`mvpsync fix` only makes edits it can make safely from the text alone:

  SDK-001 / SDK-002  raise targetSdk / compileSdk where the value is written
  E2E-020            remove windowOptOutEdgeToEdgeEnforcement
  E2E-011            delete single-line setStatusBarColor/NavigationBarColor calls
  E2E-010            add fitsSystemWindows to the root view of each activity layout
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
            text = path.read_text(encoding="utf-8")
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
                indent = re.search(r"\n([ \t]+)android:", attrs)
                sep = "\n" + indent.group(1) if indent else " "
                new_tag = f"<{m.group(1)}{attrs.rstrip()}{sep}android:fitsSystemWindows=\"true\"{m.group(3)}>"
                ed.write(path, text[:m.start()] + new_tag + text[m.end():])
                files.append(ed.rel(path))
    if not files:
        return FixResult("E2E-010", False, "no activity layouts found to pad; handle insets in code")
    return FixResult("E2E-010", True, f"padded the root view of {len(files)} activity layout(s) with "
                     "fitsSystemWindows; check each screen on a device", files)


# ---------------------------------------------------------------- driver

ASPECT = [("minAspectRatio", None), ("maxAspectRatio", None)]
ORIENTATION_LOCKS = ["portrait", "reversePortrait", "sensorPortrait", "userPortrait",
                     "landscape", "reverseLandscape", "sensorLandscape", "userLandscape"]


def fix_app(app: App, target_sdk: int, only: set[str] | None = None,
            dry_run: bool = False) -> tuple[list[FixResult], list[Finding], Editor]:
    """Apply the safe fixes. Returns (results, findings left for review, editor)."""
    findings = run_checks(app, target_sdk, load_recipes())
    ed = Editor(app.root, dry_run)
    results: list[FixResult] = []
    left: list[Finding] = []
    primary = app.primary
    for f in findings:
        if f.id not in FIXABLE or (only and f.id not in only):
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
        if not r.applied or "left for review" in r.note:
            left.append(f)
    ed.save()
    return results, left, ed
