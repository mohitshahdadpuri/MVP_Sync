"""Settings for AI fixes: provider, model, key variable and the token cap.

Read, lowest priority first, from built-in defaults, the `[ai]` table of a
`mvpsync.toml` file, `MVPSYNC_AI_*` environment variables, then command-line
flags. The API key itself is never a setting: only the *name* of the
environment variable that holds it is, so a config file can be committed.
"""

from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass, fields, replace
from pathlib import Path

PROVIDERS = ("anthropic", "fake")
EFFORTS = ("low", "medium", "high", "xhigh", "max")
CONFIG_FILE = "mvpsync.toml"


class ConfigError(ValueError):
    pass


@dataclass(frozen=True)
class AiConfig:
    provider: str = "anthropic"
    model: str = "claude-opus-5-5"
    # Name of the environment variable (or Actions secret) that holds the key.
    api_key_env: str = "ANTHROPIC_API_KEY"
    # Cap on tokens (input + output) for one `mvpsync fix --ai` run, across all apps.
    max_tokens: int = 200_000
    # Longest reply allowed for one call.
    max_output_tokens: int = 16_000
    effort: str = "high"
    # How many times a failed edit goes back to the model with the error.
    retries: int = 1
    # Re-run a declined request on another model (Anthropic's server-side fallbacks).
    fallbacks: bool = True
    # Folder of canned replies for the fake provider (tests and CI without a key).
    fake_replies: str | None = None
    # Files bigger than this many characters are not sent to the model.
    max_file_chars: int = 30_000
    # Total characters of file context per prompt.
    max_context_chars: int = 80_000

    def validate(self) -> "AiConfig":
        if self.provider not in PROVIDERS:
            raise ConfigError(f"provider must be one of {', '.join(PROVIDERS)}, not {self.provider!r}")
        if self.effort not in EFFORTS:
            raise ConfigError(f"effort must be one of {', '.join(EFFORTS)}, not {self.effort!r}")
        for name in ("max_tokens", "max_output_tokens", "max_file_chars", "max_context_chars"):
            if getattr(self, name) <= 0:
                raise ConfigError(f"{name} must be above 0")
        if self.retries < 0:
            raise ConfigError("retries can't be negative")
        if self.provider == "fake" and not self.fake_replies:
            raise ConfigError("the fake provider needs fake_replies (a folder of canned replies)")
        return self


_INTS = {f.name for f in fields(AiConfig) if f.type in ("int", int)}
_BOOLS = {"fallbacks"}


def _coerce(name: str, value):
    if name in _INTS:
        try:
            return int(value)
        except (TypeError, ValueError):
            raise ConfigError(f"{name} must be a whole number, not {value!r}") from None
    if name in _BOOLS:
        if isinstance(value, bool):
            return value
        return str(value).strip().lower() in ("1", "true", "yes", "on")
    return value


def load_config(path: Path | None = None, env: dict[str, str] | None = None,
                **overrides) -> AiConfig:
    """Build the config. `path` defaults to ./mvpsync.toml when it exists."""
    env = os.environ if env is None else env
    known = {f.name for f in fields(AiConfig)}
    values: dict = {}
    if path is None and Path(CONFIG_FILE).is_file():
        path = Path(CONFIG_FILE)
    if path is not None:
        try:
            data = tomllib.loads(Path(path).read_text(encoding="utf-8"))
        except (OSError, tomllib.TOMLDecodeError) as e:
            raise ConfigError(f"{path}: {e}") from e
        table = data.get("ai", {})
        unknown = set(table) - known
        if "api_key" in table:
            raise ConfigError(f"{path}: don't put the API key in a file; set api_key_env to the "
                              "name of an environment variable instead")
        if unknown:
            raise ConfigError(f"{path}: unknown [ai] setting(s): {', '.join(sorted(unknown))}")
        values.update(table)
    for name in known:
        var = f"MVPSYNC_AI_{name.upper()}"
        if env.get(var):
            values[name] = env[var]
    values.update({k: v for k, v in overrides.items() if v is not None})
    values = {k: _coerce(k, v) for k, v in values.items()}
    return replace(AiConfig(), **values).validate()
