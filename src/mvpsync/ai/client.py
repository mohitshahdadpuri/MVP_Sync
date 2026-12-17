"""One call to a model, behind a small interface so the provider can change.

`AnthropicClient` calls Claude through the official `anthropic` SDK (install
with `pip install "mvpsync[ai]"`). The key is read from the environment
variable the config names, and only there.

`FakeClient` answers from canned JSON files, so tests and CI can run the whole
pipeline without a key and without spending anything. For a finding `E2E-010`
it reads `E2E-010.json`, or `E2E-010.2.json` for the second attempt when that
file exists.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from mvpsync.ai.budget import estimate_tokens
from mvpsync.ai.config import AiConfig

# What every reply must look like: a list of search/replace edits.
EDIT_SCHEMA = {
    "type": "object",
    "properties": {
        "summary": {"type": "string"},
        "edits": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "file": {"type": "string"},
                    "search": {"type": "string"},
                    "replace": {"type": "string"},
                },
                "required": ["file", "search", "replace"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["summary", "edits"],
    "additionalProperties": False,
}


class ModelError(RuntimeError):
    pass


@dataclass
class ModelReply:
    text: str
    input_tokens: int
    output_tokens: int
    model: str = ""


@dataclass
class Request:
    """What the fixer asks for: one finding of one app, at one attempt."""
    app: str
    finding_id: str
    attempt: int
    system: str
    prompt: str


class ModelClient:
    name = "base"

    def complete(self, request: Request) -> ModelReply:  # pragma: no cover - interface
        raise NotImplementedError


class FakeClient(ModelClient):
    """Replies from canned files, or from a function (handy in tests)."""

    name = "fake"

    def __init__(self, replies: Path | str | None = None,
                 responder: Callable[[Request], str | dict] | None = None):
        self.dir = Path(replies) if replies else None
        self.responder = responder
        self.requests: list[Request] = []

    def _canned(self, request: Request) -> str:
        if self.dir is None:
            raise ModelError("the fake client has no replies folder")
        for name in (f"{request.finding_id}.{request.attempt}.json", f"{request.finding_id}.json"):
            path = self.dir / name
            if path.is_file():
                return path.read_text(encoding="utf-8")
        raise ModelError(f"no canned reply for {request.finding_id} in {self.dir}")

    def complete(self, request: Request) -> ModelReply:
        self.requests.append(request)
        out = self.responder(request) if self.responder else self._canned(request)
        text = out if isinstance(out, str) else json.dumps(out)
        return ModelReply(text, estimate_tokens(request.system + request.prompt),
                          estimate_tokens(text), "fake")


class AnthropicClient(ModelClient):
    name = "anthropic"
    FALLBACK_BETA = "server-side-fallback-2026-07-01"

    def __init__(self, config: AiConfig, env: dict[str, str] | None = None):
        env = os.environ if env is None else env
        key = env.get(config.api_key_env, "")
        if not key:
            raise ModelError(
                f"no API key: set the {config.api_key_env} environment variable "
                "(in GitHub Actions, add it as a repository secret)")
        try:
            import anthropic
        except ImportError:
            raise ModelError('the anthropic package is missing: pip install "mvpsync[ai]"') from None
        self.config = config
        self.client = anthropic.Anthropic(api_key=key)

    def complete(self, request: Request) -> ModelReply:
        import anthropic
        c = self.config
        kwargs = dict(
            model=c.model,
            max_tokens=c.max_output_tokens,
            system=request.system,
            messages=[{"role": "user", "content": request.prompt}],
            output_config={"effort": c.effort,
                           "format": {"type": "json_schema", "schema": EDIT_SCHEMA}},
        )
        try:
            if c.fallbacks:
                # If the model declines, the API re-runs the request on a fallback model.
                resp = self.client.beta.messages.create(
                    betas=[self.FALLBACK_BETA], fallbacks="default", **kwargs)
            else:
                resp = self.client.messages.create(**kwargs)
        except anthropic.APIStatusError as e:
            raise ModelError(f"the API returned {e.status_code}: {e.message}") from None
        except anthropic.APIConnectionError:
            raise ModelError("couldn't reach the API") from None
        if resp.stop_reason == "refusal":
            raise ModelError("the model declined to make this edit")
        if resp.stop_reason == "max_tokens":
            raise ModelError("the reply was cut off at max_output_tokens")
        text = next((b.text for b in resp.content if b.type == "text"), "")
        return ModelReply(text, resp.usage.input_tokens, resp.usage.output_tokens, resp.model)


class PrintOnlyClient(ModelClient):
    """Prints each prompt instead of sending it (`--print-prompts`)."""

    name = "print-only"

    def __init__(self, out: Callable[[str], None] = print):
        self.out = out

    def complete(self, request: Request) -> ModelReply:
        tokens = estimate_tokens(request.system + request.prompt)
        self.out(f"===== {request.app}: {request.finding_id} "
                 f"(attempt {request.attempt}, about {tokens:,} input tokens) =====")
        self.out("--- system ---\n" + request.system)
        self.out("--- prompt ---\n" + request.prompt)
        raise ModelError("printed only, not sent")


def make_client(config: AiConfig, env: dict[str, str] | None = None) -> ModelClient:
    if config.provider == "fake":
        return FakeClient(config.fake_replies)
    return AnthropicClient(config, env)
