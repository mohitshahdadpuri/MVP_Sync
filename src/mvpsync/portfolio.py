"""Find the Android projects inside a portfolio folder.

A portfolio is any folder. It can be one Android project, or a folder that holds
many of them (an agency's checkout of all its client apps). We look for the
Gradle settings file that marks an Android build, including the `android/`
subfolder that React Native, Flutter, Capacitor and Expo-prebuild projects use.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

SETTINGS_FILES = ("settings.gradle", "settings.gradle.kts")

# Folders that never hold a project root worth scanning.
SKIP_DIRS = {
    ".git", ".gradle", ".idea", "build", "node_modules", ".dart_tool",
    "Pods", ".venv", "venv", "__pycache__", ".cxx", ".externalNativeBuild",
}

# Cross-platform layouts keep the Android build one level down.
WRAPPER_MARKERS = ("package.json", "pubspec.yaml", "capacitor.config.json",
                   "capacitor.config.ts", "capacitor.config.js", "config.xml")


GENERIC_NAMES = {"app", "apps", "android", "mobile", "client", "frontend", "flutter", "src"}


@dataclass(frozen=True)
class ProjectRoot:
    """One app found in the portfolio."""

    root: Path          # the app's top folder (repo root for RN / Flutter)
    android_root: Path  # the folder holding settings.gradle(.kts)

    @property
    def name(self) -> str:
        return self.root.name

    def display_name(self, portfolio: Path) -> str:
        """Folder name, or its path in the portfolio when the name says nothing (`app`)."""
        if self.root.name.lower() not in GENERIC_NAMES:
            return self.root.name
        try:
            rel = self.root.resolve().relative_to(portfolio.resolve())
        except ValueError:
            return self.root.name
        return rel.as_posix() if len(rel.parts) > 1 else self.root.name


def _has_settings(folder: Path) -> bool:
    return any((folder / f).is_file() for f in SETTINGS_FILES)


def _is_android_build(folder: Path) -> bool:
    """A settings file alone could be any Gradle build; require an Android manifest
    in one of its modules (app/src/main/AndroidManifest.xml or deeper)."""
    if not _has_settings(folder):
        return False
    for dirpath, dirnames, filenames in os.walk(folder):
        rel_depth = len(Path(dirpath).relative_to(folder).parts)
        dirnames[:] = [d for d in dirnames
                       if d not in SKIP_DIRS and not d.startswith(".") and rel_depth < 5]
        if "AndroidManifest.xml" in filenames and Path(dirpath).name == "main":
            return True
    return False


def _project_for(folder: Path) -> ProjectRoot | None:
    if _is_android_build(folder):
        # A wrapper project (RN, Flutter...) whose android/ folder we landed in.
        if folder.name == "android" and any((folder.parent / m).exists() for m in WRAPPER_MARKERS):
            return ProjectRoot(root=folder.parent, android_root=folder)
        return ProjectRoot(root=folder, android_root=folder)
    android = folder / "android"
    if android.is_dir() and _is_android_build(android):
        return ProjectRoot(root=folder, android_root=android)
    return None


def discover_projects(portfolio: Path, max_depth: int = 4) -> list[ProjectRoot]:
    """Return every Android project under `portfolio`, outermost first.

    Once a project is found we don't descend into it: nested settings files
    (included builds, sample apps inside a library) belong to that project.
    """
    portfolio = portfolio.resolve()
    found: list[ProjectRoot] = []
    seen: set[Path] = set()

    def walk(folder: Path, depth: int) -> None:
        project = _project_for(folder)
        if project is not None:
            if project.root not in seen:
                seen.add(project.root)
                found.append(project)
            return
        if depth >= max_depth:
            return
        try:
            children = sorted(p for p in folder.iterdir() if p.is_dir())
        except OSError:
            return
        for child in children:
            if child.name in SKIP_DIRS or child.name.startswith("."):
                continue
            if child.is_symlink():
                continue
            walk(child, depth + 1)

    if portfolio.is_dir():
        walk(portfolio, 0)
    return found


def iter_files(root: Path, suffixes: tuple[str, ...]) -> list[Path]:
    """All files under root with one of the suffixes, skipping build output."""
    out: list[Path] = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS and not d.startswith(".")]
        for name in filenames:
            if name.endswith(suffixes):
                out.append(Path(dirpath) / name)
    out.sort()
    return out
