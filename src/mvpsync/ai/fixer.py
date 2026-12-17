"""`mvpsync fix --ai`: the findings the rule fixer leaves, handed to a model.

This first step only builds and prints the prompts (`--print-prompts`), with a
token estimate for each and for the run, so you can see exactly what would be
sent and what it would cost before anything is sent.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from mvpsync.ai.budget import TokenBudget, estimate_tokens
from mvpsync.ai.client import Request
from mvpsync.ai.config import AiConfig
from mvpsync.ai.prompt import SYSTEM, applies, build_prompt, gather_context
from mvpsync.checks import Finding
from mvpsync.detect import App


@dataclass
class PromptPreview:
    app: str
    finding_id: str
    files: list[str]
    skipped: list[tuple[str, str]]
    input_tokens: int
    request: Request


def preview(app: App, left: list[Finding], config: AiConfig, target_sdk: int,
            overlay: dict[Path, str] | None = None) -> list[PromptPreview]:
    """Prompts for the findings the AI may try. `overlay`: rule fixes planned but not written."""
    out = []
    for f in left:
        if not applies(f, app):
            continue
        ctx = gather_context(app, f, config, overlay)
        prompt = build_prompt(app, f, ctx, target_sdk)
        req = Request(app.name, f.id, 1, SYSTEM, prompt)
        out.append(PromptPreview(app.name, f.id, [p for p, _ in ctx.files], ctx.skipped,
                                 estimate_tokens(SYSTEM + prompt), req))
    return out


def print_prompts(previews: list[PromptPreview], config: AiConfig,
                  out: Callable[[str], None] = print) -> TokenBudget:
    budget = TokenBudget(config.max_tokens)
    for p in previews:
        out(f"===== {p.app}: {p.finding_id} (about {p.input_tokens:,} input tokens, "
            f"up to {config.max_output_tokens:,} output) =====")
        out("--- system ---")
        out(p.request.system)
        out("--- prompt ---")
        out(p.request.prompt)
        budget.input_tokens += p.input_tokens
    return budget


# ---- the fix loop ------------------------------------------------------------
#
# For each app: the rule fixes first (holding back the ones the AI owns), then a
# baseline check that the app builds, then for each finding the AI may try:
#
#   prompt -> token cap check -> model -> edits checked and written
#          -> re-scan (finding gone, nothing new and high) -> build, lint, tests
#
# A fix that fails is undone and goes back once with its error. If it still
# fails it's marked for a human, and the rule fix (where there is one) is
# applied instead, so the app is never left worse than `mvpsync fix` alone.
#
# Lint runs on its own after the build. The errors it finds in the baseline check
# are remembered, and a fix fails lint only if it adds an error. Otherwise an app
# whose lint already flags the very gap the AI is fixing (onBackPressed under
# API 36, say) could never get a fix through.

import re
import shlex
import subprocess
import time
from dataclasses import field

from mvpsync.ai.budget import BudgetExceeded
from mvpsync.ai.client import ModelClient, ModelError
from mvpsync.ai.edits import EditError, apply_edits, parse_reply
from mvpsync.checks import load_recipes, run_checks
from mvpsync.fix import FIXABLE, FixResult, fix_app

NATIVE = ("xml-views", "compose", "compose+views", "webview", "unknown")


@dataclass
class Attempt:
    number: int
    outcome: str            # fixed, edit-error, scan-failed, build-failed, no-edits, model-error, token-cap
    detail: str = ""
    input_tokens: int = 0
    output_tokens: int = 0


@dataclass
class AiFixResult:
    id: str
    title: str
    status: str             # fixed, needs-human
    summary: str = ""
    files: list[str] = field(default_factory=list)
    diff: str = ""
    attempts: list[Attempt] = field(default_factory=list)
    fallback: FixResult | None = None

    def to_dict(self) -> dict:
        return {
            "id": self.id, "title": self.title, "status": self.status, "summary": self.summary,
            "files": self.files, "diff": self.diff,
            "attempts": [vars(a) for a in self.attempts],
            "fallback": vars(self.fallback) if self.fallback else None,
        }


@dataclass
class AppFixReport:
    app: str
    app_type: str
    target_sdk: int
    rule_fixes: list[FixResult]
    ai_fixes: list[AiFixResult]
    left: list[str]
    verified_by: str
    note: str = ""

    def to_dict(self) -> dict:
        return {"app": self.app, "app_type": self.app_type, "target_sdk": self.target_sdk,
                "rule_fixes": [vars(r) for r in self.rule_fixes],
                "ai_fixes": [a.to_dict() for a in self.ai_fixes],
                "left": self.left, "verified_by": self.verified_by, "note": self.note}


LINT_ERROR = re.compile(r"^(?P<file>[^\n]+?)(?::\d+)?: (?:Error|Fatal): .*\[(?P<id>[A-Za-z0-9_]+)\]\s*$")


class Verifier:
    """Builds, lints and tests an app. `commands` replaces the defaults for its type."""

    def __init__(self, commands: list[str] | None = None, build: bool = True, timeout: int = 1800,
                 log: Callable[[str], None] = print):
        self.commands = commands
        self.build = build
        self.timeout = timeout
        self.log = log
        self.lint_baseline: set[tuple[str, str]] | None = None

    @property
    def label(self) -> str:
        if not self.build:
            return "re-scan only (build skipped)"
        return "custom commands and re-scan" if self.commands else "build, lint, unit tests and re-scan"

    def _gradle(self, app: App) -> list[str]:
        android = app.android_root
        gradlew = android / "gradlew"
        return [str(gradlew)] if gradlew.is_file() else ["gradle", "-p", str(android)]

    def default_commands(self, app: App) -> list[list[str]]:
        tasks = ["assembleDebug"]
        if any((m.path / "src" / "test").is_dir() for m in app.modules):
            tasks.append("testDebugUnitTest")
        run_gradle = self._gradle(app) + ["--no-daemon", "--console=plain", *tasks]
        if app.app_type in ("react-native", "expo"):
            # Always install: an AI fix may add a dependency to package.json.
            cmds = [["npm", "install", "--no-audit", "--no-fund"]]
            pkg = (app.root / "package.json")
            if (app.root / "tsconfig.json").is_file() and pkg.is_file() and '"typescript"' in pkg.read_text():
                cmds.append(["npx", "--no-install", "tsc", "--noEmit"])
            return cmds + [run_gradle]
        if app.app_type == "flutter":
            # Analyze catches a broken edit in seconds; existing lint infos and warnings
            # in a real app shouldn't fail the baseline, so only errors count here.
            cmds = [["flutter", "pub", "get"],
                    ["flutter", "analyze", "--no-fatal-infos", "--no-fatal-warnings"]]
            if (app.root / "test").is_dir():
                cmds.append(["flutter", "test"])
            return cmds + [["flutter", "build", "apk", "--debug"]]
        return [run_gradle]

    def lint_command(self, app: App) -> list[str] | None:
        """Android lint, run after the build; None where the type has no Gradle lint step."""
        if self.commands or app.app_type == "flutter":
            return None
        return self._gradle(app) + ["--no-daemon", "--console=plain", "lintDebug"]

    def _exec(self, cmd: list[str], cwd: Path):
        self.log(f"    $ {' '.join(cmd)}")
        start = time.monotonic()
        try:
            p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=self.timeout)
        except FileNotFoundError:
            return None, f"{cmd[0]}: command not found"
        except subprocess.TimeoutExpired:
            return None, f"{' '.join(cmd)} took longer than {self.timeout}s"
        self.log(f"      exit {p.returncode} after {time.monotonic() - start:.0f}s")
        return p, ""

    def run(self, app: App, record_lint: bool = False) -> tuple[bool, str]:
        """Build, test and lint. With `record_lint`, remember lint's errors as the baseline."""
        if not self.build:
            return True, ""
        cmds: list = [shlex.split(c) for c in self.commands] if self.commands else self.default_commands(app)
        cwd = app.android_root if (not self.commands and app.app_type in NATIVE) else app.root
        for cmd in cmds:
            p, why = self._exec(cmd, cwd)
            if p is None:
                return False, why
            if p.returncode != 0:
                tail = (p.stdout + p.stderr)[-6000:]
                return False, f"{' '.join(cmd)} failed (exit {p.returncode}):\n{tail}"
        lint = self.lint_command(app)
        if lint is None:
            return True, ""
        return self._lint(app, lint, record_lint)

    def _lint(self, app: App, cmd: list[str], record: bool) -> tuple[bool, str]:
        for report in lint_reports(app):
            report.unlink()
        p, why = self._exec(cmd, app.android_root)
        if p is None:
            return False, why
        errors = lint_errors(app)
        if p.returncode != 0 and not errors:
            tail = (p.stdout + p.stderr)[-6000:]
            return False, f"{' '.join(cmd)} failed (exit {p.returncode}) without a lint report:\n{tail}"
        if record or self.lint_baseline is None:
            self.lint_baseline = errors
            if errors:
                self.log(f"      lint already reports {len(errors)} error(s); only new ones will fail a fix")
            return True, ""
        new = sorted(errors - self.lint_baseline)
        if new:
            listed = ", ".join(f"{issue} in {file}" for file, issue in new[:5])
            tail = (p.stdout + p.stderr)[-6000:]
            return False, f"lint found {len(new)} new error(s): {listed}\n{tail}"
        return True, ""


def lint_reports(app: App) -> list[Path]:
    found: list[Path] = []
    for m in app.modules:
        build = m.path / "build"
        if build.is_dir():
            found += [p for p in build.rglob("lint-results*.txt") if p.is_file()]
    return found


def lint_errors(app: App) -> set[tuple[str, str]]:
    """(file relative to the app, issue id) for every lint error in the text reports."""
    errors: set[tuple[str, str]] = set()
    root = str(app.root.resolve())
    for report in lint_reports(app):
        for line in report.read_text(encoding="utf-8", errors="replace").splitlines():
            m = LINT_ERROR.match(line.strip())
            if not m:
                continue
            file = m["file"]
            if file.startswith(root):
                file = file[len(root):].lstrip("/\\")
            errors.add((file, m["id"]))
    return errors


def _rescan(app: App, finding_id: str, baseline: set[str], target_sdk: int) -> str | None:
    """None if the finding is gone and no new high-severity finding appeared, else why not."""
    after = run_checks(app, target_sdk, load_recipes())
    ids = {f.id for f in after}
    if finding_id in ids:
        return f"the scanner still reports {finding_id} after the edit"
    new = sorted(f.id for f in after if f.id not in baseline and f.recipe.severity == "high")
    if new:
        return f"the edit brought in new high-severity findings: {', '.join(new)}"
    return None


def ai_fix_app(app: App, target_sdk: int, config: AiConfig, client: ModelClient, budget: TokenBudget,
               verifier: Verifier, only: set[str] | None = None,
               log: Callable[[str], None] = print) -> AppFixReport:
    findings = run_checks(app, target_sdk, load_recipes())
    from mvpsync.ai.prompt import ai_owned
    held = ai_owned(app, findings)
    rule_results, left, _ = fix_app(app, target_sdk, only=only, skip=held)
    candidates = [f for f in left if applies(f, app) and (not only or f.id in only)]
    report = AppFixReport(app.name, app.app_type, target_sdk, rule_results, [],
                          [f.id for f in left if f not in candidates], verifier.label)
    if not candidates:
        return report

    ok, why = verifier.run(app, record_lint=True)
    if not ok:
        # Not the AI's doing: don't spend tokens on an app that doesn't build yet.
        report.note = "The app didn't build before any AI edit, so no AI fix was tried. " + why.splitlines()[0]
        log("  The app didn't build before any AI edit:")
        for line in why.splitlines()[-40:]:
            log(f"    | {line}")
        for f in candidates:
            report.ai_fixes.append(_give_up(app, f, target_sdk, "the app didn't build before the AI edits",
                                            [], log))
        return report

    if verifier.lint_baseline:
        issues = ", ".join(sorted({issue for _, issue in verifier.lint_baseline}))
        report.note = (f"Lint already reported {len(verifier.lint_baseline)} error(s) before the AI edits "
                       f"({issues}); an AI fix failed lint only if it added one.")
    for f in candidates:
        log(f"  AI fix {f.id}: {f.recipe.title}")
        report.ai_fixes.append(_fix_one(app, f, target_sdk, config, client, budget, verifier, log))
    report.left += [r.id for r in report.ai_fixes if r.status != "fixed"]
    return report


def _give_up(app: App, finding: Finding, target_sdk: int, reason: str, attempts: list[Attempt],
             log: Callable[[str], None]) -> AiFixResult:
    r = AiFixResult(finding.id, finding.recipe.title, "needs-human", reason, attempts=attempts)
    if finding.id in FIXABLE:
        results, _, _ = fix_app(app, target_sdk, only={finding.id})
        r.fallback = next((x for x in results if x.id == finding.id), None)
        if r.fallback and r.fallback.applied:
            log(f"    rule fix applied instead: {r.fallback.note}")
    return r


def _fix_one(app, finding, target_sdk, config, client, budget, verifier, log) -> AiFixResult:
    baseline = {f.id for f in run_checks(app, target_sdk, load_recipes())}
    may_create = bool(ai_settings_of(finding, app).get("may_create"))
    attempts: list[Attempt] = []
    previous = None
    for n in range(1, config.retries + 2):
        ctx = gather_context(app, finding, config)
        prompt = build_prompt(app, finding, ctx, target_sdk, previous)
        try:
            budget.check(estimate_tokens(SYSTEM + prompt))
        except BudgetExceeded as e:
            attempts.append(Attempt(n, "token-cap", str(e)))
            log(f"    stopped: {e}")
            return _give_up(app, finding, target_sdk, f"Not tried: {e}.", attempts, log)
        try:
            reply = client.complete(Request(app.name, finding.id, n, SYSTEM, prompt))
        except ModelError as e:
            attempts.append(Attempt(n, "model-error", str(e)))
            log(f"    model error: {e}")
            return _give_up(app, finding, target_sdk, f"The model call failed: {e}.", attempts, log)
        budget.record(app.name, reply.input_tokens, reply.output_tokens)
        a = Attempt(n, "", input_tokens=reply.input_tokens, output_tokens=reply.output_tokens)
        attempts.append(a)
        try:
            parsed = parse_reply(reply.text)
        except EditError as e:
            a.outcome, a.detail = "edit-error", str(e)
            previous = f"Your reply couldn't be used: {e}"
            log(f"    attempt {n}: {e}")
            continue
        if not parsed.edits:
            a.outcome, a.detail = "no-edits", parsed.summary
            log(f"    attempt {n}: the model made no edits: {parsed.summary}")
            return _give_up(app, finding, target_sdk, f"The model made no edits: {parsed.summary}",
                            attempts, log)
        try:
            cs = apply_edits(app.root, parsed.edits, may_create)
        except EditError as e:
            a.outcome, a.detail = "edit-error", str(e)
            previous = f"Your edits couldn't be applied: {e}"
            log(f"    attempt {n}: {e}")
            continue
        why = _rescan(app, finding.id, baseline, target_sdk)
        if why:
            a.outcome = "scan-failed"
        else:
            ok, why = verifier.run(app)
            a.outcome = "fixed" if ok else "build-failed"
        if a.outcome == "fixed":
            log(f"    attempt {n}: fixed ({', '.join(cs.files)})")
            return AiFixResult(finding.id, finding.recipe.title, "fixed", parsed.summary, cs.files,
                               cs.diff(), attempts)
        a.detail = why.splitlines()[0] if why else ""
        log(f"    attempt {n}: {a.outcome}, undone: {a.detail}")
        cs.revert()
        previous = why
    return _give_up(app, finding, target_sdk,
                    f"No working fix after {len(attempts)} attempt(s); the last failed with: "
                    f"{attempts[-1].detail}", attempts, log)


def ai_settings_of(finding: Finding, app: App) -> dict:
    from mvpsync.ai.prompt import ai_settings
    return ai_settings(finding, app)


# ---- summaries ---------------------------------------------------------------

def run_summary(reports: list[AppFixReport], config: AiConfig, budget: TokenBudget) -> dict:
    return {
        "version": 1,
        "provider": config.provider,
        "model": config.model if config.provider != "fake" else "fake",
        "tokens": {"input": budget.input_tokens, "output": budget.output_tokens,
                   "cap": budget.limit, "calls": budget.calls},
        "apps": [r.to_dict() for r in reports],
    }


def summary_markdown(reports: list[AppFixReport], config: AiConfig, budget: TokenBudget) -> str:
    who = "a fake model (canned replies)" if config.provider == "fake" else f"`{config.model}`"
    md = [f"AI fixes by {who}. Tokens: {budget.input_tokens:,} in, {budget.output_tokens:,} out "
          f"in {budget.calls} call(s), cap {budget.limit:,}.", ""]
    for r in reports:
        md += [f"### {r.app}", "", f"Upgrade to target SDK {r.target_sdk}. Checked by: {r.verified_by}.", ""]
        if r.note:
            md += [r.note, ""]
        md += ["| Check | By | Result | Files |", "|---|---|---|---|"]
        for x in r.rule_fixes:
            files = ", ".join(f"`{f}`" for f in x.files)
            md.append(f"| {x.id} | rule | {'fixed' if x.applied else 'not fixed'}: {x.note} | {files} |")
        for x in r.ai_fixes:
            tries = len(x.attempts)
            if x.status == "fixed":
                result = f"fixed on attempt {tries}: {x.summary}"
            else:
                result = f"needs a human: {x.summary}"
                if x.fallback and x.fallback.applied:
                    result += f" Rule fix applied instead: {x.fallback.note}"
            files = ", ".join(f"`{f}`" for f in x.files or (x.fallback.files if x.fallback else []))
            md.append(f"| {x.id} | AI | {result} | {files} |")
        if r.left:
            md += ["", "Left for review: " + ", ".join(sorted(set(r.left)))]
        for x in r.ai_fixes:
            if x.diff:
                md += ["", f"<details><summary>{x.id} AI diff</summary>", "", "```diff", x.diff.rstrip(),
                       "```", "", "</details>"]
        md.append("")
    return "\n".join(md) + "\n"
