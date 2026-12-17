"""Token estimates and the per-run cap.

Before each call the prompt's size is estimated (about 4 characters a token,
rounded up), and the call is refused if the run would pass its cap. After the
call the real counts from the provider replace the estimate. One reply can take
the total past the cap by at most `max_output_tokens`; after that nothing more
is sent.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field


def estimate_tokens(text: str) -> int:
    return math.ceil(len(text) / 4) if text else 0


class BudgetExceeded(RuntimeError):
    pass


@dataclass
class TokenBudget:
    limit: int
    input_tokens: int = 0
    output_tokens: int = 0
    calls: int = 0
    per_app: dict[str, int] = field(default_factory=dict)

    @property
    def used(self) -> int:
        return self.input_tokens + self.output_tokens

    @property
    def remaining(self) -> int:
        return max(0, self.limit - self.used)

    def check(self, estimated_input: int) -> None:
        """Raise if sending a prompt of this size would pass the cap."""
        if self.used + estimated_input > self.limit:
            raise BudgetExceeded(
                f"token cap reached: {self.used:,} used of {self.limit:,}, "
                f"and the next prompt is about {estimated_input:,}")

    def record(self, app: str, input_tokens: int, output_tokens: int) -> None:
        self.calls += 1
        self.input_tokens += input_tokens
        self.output_tokens += output_tokens
        self.per_app[app] = self.per_app.get(app, 0) + input_tokens + output_tokens
