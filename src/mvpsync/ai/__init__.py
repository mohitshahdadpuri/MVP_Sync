"""AI-written fixes: the findings the rule-based fixer leaves for review.

The pieces, each small and replaceable:

  config   which provider and model, where the key comes from, the token cap
  client   one call to a model; a real Anthropic client and a fake one for tests
  budget   token estimates and the per-run cap
  prompt   what the model sees: the recipe and only the matched files
  edits    the model's reply as search/replace edits, applied and reverted safely

Nothing here reads a key from a file or prints one.
"""

from mvpsync.ai.budget import BudgetExceeded, TokenBudget, estimate_tokens
from mvpsync.ai.client import FakeClient, ModelClient, ModelError, ModelReply, make_client
from mvpsync.ai.config import AiConfig, load_config

__all__ = [
    "AiConfig", "BudgetExceeded", "FakeClient", "ModelClient", "ModelError", "ModelReply",
    "TokenBudget", "estimate_tokens", "load_config", "make_client",
]
