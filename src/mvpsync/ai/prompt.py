"""What the model sees for one finding: the recipe, the app, and only the files that matter.

A recipe opts in to AI fixes with an `[ai]` table:

    [ai]
    app_types = ["xml-views"]        # app types the AI may fix (default: the recipe's own)
    replaces_rule = true             # hold back the rule-based fix while the AI tries
    may_create = false               # may the model add new files?
    context = ["**/src/main/AndroidManifest.xml", "**/*Activity.java"]
    guide = "How to fix it well for this kind of app."

    [ai.by_type.compose]             # settings for one app type, over the ones above;
    guide = "How to fix it in Compose."  # also lets the AI try that app type

The prompt holds the files a finding points at, then the recipe's `context`
globs, skipping build output and anything over the size limits in the config.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from mvpsync.ai.config import AiConfig
from mvpsync.checks import Finding
from mvpsync.detect import App
from mvpsync.portfolio import SKIP_DIRS

SYSTEM = """\
You fix one finding at a time in an Android app that is being upgraded to a newer target SDK.

Rules:
- Reply with JSON only: {"summary": "...", "edits": [{"file": "...", "search": "...", "replace": "..."}]}.
- "file" is a path relative to the app folder, exactly as shown in the prompt.
- "search" is text copied exactly from that file, long enough to match exactly once.
  "replace" is the new text for it. Edits to one file apply in order.
- Make the smallest change that fixes the finding. Keep the app's behaviour, code style and
  existing padding or margins. Don't reformat or touch unrelated code.
- Don't change Gradle, plugin or SDK versions, the Gradle wrapper, signing or CI files.
- Only edit files shown in the prompt. Create a file (empty "search") only if the prompt says
  you may.
- "summary" is one or two plain sentences for a pull request: what you changed and why.
- If the finding can't be fixed safely from these files, return no edits and say why in "summary".
"""


@dataclass
class Context:
    files: list[tuple[str, str]] = field(default_factory=list)   # (path relative to app root, text)
    skipped: list[tuple[str, str]] = field(default_factory=list)  # (path, reason)

    @property
    def chars(self) -> int:
        return sum(len(t) for _, t in self.files)


def ai_settings(finding: Finding, app: App | None = None) -> dict:
    """The recipe's [ai] settings, with its [ai.by_type.<app type>] table on top for `app`."""
    ai = getattr(finding.recipe, "ai", None) or {}
    settings = {k: v for k, v in ai.items() if k != "by_type"}
    if app is not None:
        settings.update((ai.get("by_type") or {}).get(app.app_type) or {})
    return settings


def applies(finding: Finding, app: App) -> bool:
    """Is this finding one the AI may try on this kind of app?"""
    ai = getattr(finding.recipe, "ai", None) or {}
    if not ai:
        return False
    types = set(ai.get("app_types") or []) | set(ai.get("by_type") or {})
    if not types:
        types = set(finding.recipe.app_types)
    return not types or app.app_type in types


def ai_owned(app: App, findings: list[Finding]) -> set[str]:
    """Recipe ids whose rule-based fix should wait for the AI on this app."""
    return {f.id for f in findings if applies(f, app) and ai_settings(f, app).get("replaces_rule")}


def _skipped_dir(rel: Path) -> bool:
    return any(part in SKIP_DIRS or (part.startswith(".") and part not in (".",)) for part in rel.parts[:-1])


def gather_context(app: App, finding: Finding, config: AiConfig,
                   overlay: dict[Path, str] | None = None) -> Context:
    """Files for the prompt. `overlay` holds texts not yet written (a dry run's rule fixes)."""
    root = app.root
    pending = {p.resolve(): t for p, t in (overlay or {}).items()}
    wanted: list[Path] = []
    for loc in finding.locations:
        p = root / loc.file
        if p.is_file():
            wanted.append(p)
    for pattern in ai_settings(finding, app).get("context", []):
        for p in sorted(root.glob(pattern)):
            if p.is_file() and not _skipped_dir(p.relative_to(root)):
                wanted.append(p)
    ctx = Context()
    seen: set[Path] = set()
    for p in wanted:
        p = p.resolve()
        if p in seen:
            continue
        seen.add(p)
        rel = str(p.relative_to(root.resolve()))
        try:
            text = pending[p] if p in pending else p.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            ctx.skipped.append((rel, "not readable as text"))
            continue
        if len(text) > config.max_file_chars:
            ctx.skipped.append((rel, f"larger than {config.max_file_chars:,} characters"))
            continue
        if ctx.chars + len(text) > config.max_context_chars:
            ctx.skipped.append((rel, "over the prompt's size limit"))
            continue
        ctx.files.append((rel, text))
    return ctx


def _fence(path: str) -> str:
    ext = Path(path).suffix.lstrip(".")
    return {"kt": "kotlin", "kts": "kotlin", "gradle": "groovy", "tsx": "tsx", "ts": "ts",
            "js": "js", "jsx": "jsx", "dart": "dart", "xml": "xml", "java": "java",
            "json": "json", "toml": "toml", "properties": "properties"}.get(ext, "")


def build_prompt(app: App, finding: Finding, ctx: Context, target_sdk: int,
                 previous: str | None = None) -> str:
    r = finding.recipe
    ai = ai_settings(finding, app)
    lines = [
        f"App: {app.name} ({app.type_label}), upgrading to target SDK {target_sdk}.",
        "",
        f"Finding {r.id}: {r.title} (applies from API {r.introduced_in}).",
        r.summary,
        "",
        f"General advice: {r.fix}",
    ]
    if ai.get("guide"):
        lines += ["", f"For {app.type_label} apps (follow this over the general advice): {ai['guide']}"]
    if finding.detail:
        lines += ["", f"Scanner detail: {finding.detail}"]
    if finding.locations:
        lines += ["", "Where the scanner found it:"]
        lines += [f"- {loc.file}" + (f" line {loc.line}" if loc.line else "")
                  for loc in finding.locations]
    lines += ["", "You may create new files." if ai.get("may_create")
              else "Don't create new files; only edit the files below."]
    lines += ["", "Files:"]
    for rel, text in ctx.files:
        lines += ["", f"=== {rel} ===", f"```{_fence(rel)}", text.rstrip("\n"), "```"]
    if ctx.skipped:
        lines += ["", "Not included: " + "; ".join(f"{p} ({why})" for p, why in ctx.skipped)]
    if previous:
        lines += ["", "Your previous attempt was undone because it failed. Fix this and try again:",
                  "```", previous.strip()[-4000:], "```"]
    return "\n".join(lines) + "\n"
