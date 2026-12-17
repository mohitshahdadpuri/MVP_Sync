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
