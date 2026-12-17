"""The model's reply as search/replace edits, checked before anything is written.

Every edit must name a file inside the app, outside protected places (git, CI,
the Gradle wrapper, signing keys), and its `search` text must match that file
exactly once. If any edit fails these checks, nothing is written. A `ChangeSet`
keeps the original text of every file it touched, so a failed fix can be undone.
"""

from __future__ import annotations

import difflib
import json
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath


class EditError(ValueError):
    pass


PROTECTED_DIRS = {".git", ".github", ".gradle", "build", "node_modules", ".dart_tool"}
PROTECTED_FILES = {"gradlew", "gradlew.bat", "local.properties", "mvpsync.toml",
                   "gradle-wrapper.properties", "gradle-wrapper.jar"}
PROTECTED_SUFFIXES = (".jks", ".keystore", ".p12", ".pem", ".key")


@dataclass
class Edit:
    file: str
    search: str
    replace: str


@dataclass
class Reply:
    summary: str
    edits: list[Edit]


def parse_reply(text: str) -> Reply:
    text = text.strip()
    if text.startswith("```"):  # tolerate a fenced reply
        text = text.split("\n", 1)[1] if "\n" in text else ""
        text = text.rsplit("```", 1)[0]
    try:
        data = json.loads(text)
    except json.JSONDecodeError as e:
        raise EditError(f"the reply isn't valid JSON ({e.msg} at line {e.lineno})") from None
    if not isinstance(data, dict) or not isinstance(data.get("edits"), list):
        raise EditError('the reply needs an "edits" list')
    edits = []
    for i, e in enumerate(data["edits"], 1):
        if not isinstance(e, dict) or not all(isinstance(e.get(k), str) for k in ("file", "search", "replace")):
            raise EditError(f'edit {i} needs "file", "search" and "replace" as text')
        edits.append(Edit(e["file"], e["search"], e["replace"]))
    return Reply(str(data.get("summary", "")).strip(), edits)


def safe_path(root: Path, rel: str) -> Path:
    """The real path for `rel`, or EditError if it escapes the app or is protected."""
    if not rel or rel.startswith(("/", "\\")) or (len(rel) > 1 and rel[1] == ":"):
        raise EditError(f"{rel!r} isn't a path inside the app")
    parts = PurePosixPath(rel.replace("\\", "/")).parts
    if ".." in parts:
        raise EditError(f"{rel!r} leaves the app folder")
    if any(p in PROTECTED_DIRS for p in parts[:-1]) or ("gradle" in parts[:-1] and "wrapper" in parts[:-1]):
        raise EditError(f"{rel} is in a folder the AI may not change")
    name = parts[-1]
    if name in PROTECTED_FILES or name.endswith(PROTECTED_SUFFIXES):
        raise EditError(f"{rel} is a file the AI may not change")
    root = root.resolve()
    path = (root / Path(*parts)).resolve()
    if root not in path.parents:
        raise EditError(f"{rel!r} leaves the app folder")
    return path


@dataclass
class ChangeSet:
    root: Path
    originals: dict[Path, str | None] = field(default_factory=dict)  # None: file was created
    texts: dict[Path, str] = field(default_factory=dict)

    @property
    def files(self) -> list[str]:
        return sorted(str(p.relative_to(self.root.resolve())) for p in self.texts)

    def write(self) -> None:
        for path, text in self.texts.items():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")

    def revert(self) -> None:
        for path, text in self.originals.items():
            if text is None:
                path.unlink(missing_ok=True)
            else:
                path.write_text(text, encoding="utf-8")

    def diff(self) -> str:
        out = []
        base = self.root.resolve()
        for path in sorted(self.texts):
            rel = str(path.relative_to(base))
            old = self.originals.get(path) or ""
            out += difflib.unified_diff(old.splitlines(keepends=True),
                                        self.texts[path].splitlines(keepends=True),
                                        f"a/{rel}", f"b/{rel}")
        return "".join(out)

    @property
    def lines_changed(self) -> int:
        return sum(1 for line in self.diff().splitlines()
                   if line[:1] in "+-" and not line.startswith(("+++", "---")))


def plan_edits(root: Path, edits: list[Edit], may_create: bool = False) -> ChangeSet:
    """Check every edit and work out the new file texts, without writing."""
    cs = ChangeSet(root)
    if not edits:
        raise EditError("the reply has no edits")
    for i, e in enumerate(edits, 1):
        path = safe_path(root, e.file)
        if path not in cs.texts:
            if path.is_file():
                try:
                    cs.originals[path] = path.read_text(encoding="utf-8")
                except UnicodeDecodeError:
                    raise EditError(f"{e.file} isn't a text file") from None
                cs.texts[path] = cs.originals[path]
            elif e.search == "" and may_create:
                cs.originals[path] = None
                cs.texts[path] = ""
            else:
                raise EditError(f"edit {i}: {e.file} doesn't exist"
                                + ("" if may_create else " (and new files aren't allowed)"))
        text = cs.texts[path]
        if e.search == "":
            if cs.originals[path] is not None or text:
                raise EditError(f"edit {i}: an empty search only creates a new file")
            cs.texts[path] = e.replace
            continue
        count = text.count(e.search)
        if count != 1:
            where = "isn't in" if count == 0 else f"matches {count} places in"
            raise EditError(f"edit {i}: the search text {where} {e.file}")
        cs.texts[path] = text.replace(e.search, e.replace, 1)
    # Drop files whose text ended up unchanged.
    for path in [p for p, t in cs.texts.items() if t == (cs.originals[p] or "") and cs.originals[p] is not None]:
        del cs.texts[path]
        del cs.originals[path]
    if not cs.texts:
        raise EditError("the edits change nothing")
    return cs


def apply_edits(root: Path, edits: list[Edit], may_create: bool = False) -> ChangeSet:
    cs = plan_edits(root, edits, may_create)
    cs.write()
    return cs
