"""Call Claude to draft the Executive Board summary."""

import json
from typing import Any

import anthropic

from prompts import SUMMARY_PROMPT, SYSTEM_PROMPT

MODEL = "claude-sonnet-5-5"
MAX_TOKENS = 600


class DraftError(RuntimeError):
    """A complete, reviewable draft was not available."""


def write_summary(findings: str, root_cause: str, client: Any = None, *, historical_advisory: bool = False) -> str:
    """Ask Claude for a complete text draft, without calling a model on errors."""
    try:
        if client is None:
            client = anthropic.Anthropic(timeout=60.0, max_retries=0)
        evidence = json.dumps(
            {"findings": findings, "manager_root_cause": root_cause or None},
            ensure_ascii=False,
        )
        system = SYSTEM_PROMPT
        if historical_advisory:
            system += (" These inputs are AI-drafted historical audit-planning advisories. State that scope, keep "
                       "documented dates and uncertainties, and do not infer a current audit conclusion, control "
                       "condition or management action. Return a draft for audit manager review.")
        message = client.messages.create(
            model=MODEL,
            max_tokens=MAX_TOKENS,
            system=system,
            messages=[{"role": "user", "content": SUMMARY_PROMPT.format(evidence=evidence)}],
        )
    except (anthropic.AnthropicError, TypeError, ValueError) as exc:
        raise DraftError("Claude could not return a draft. Check your local configuration and provider access.") from exc

    if getattr(message, "stop_reason", None) != "end_turn":
        raise DraftError("Claude did not finish the draft.")
    content = getattr(message, "content", None)
    if not isinstance(content, list) or not content:
        raise DraftError("Claude returned no text draft.")
    if any(
        getattr(block, "type", None) != "text" or not isinstance(getattr(block, "text", None), str)
        for block in content
    ):
        raise DraftError("Claude returned an unsupported response instead of a text draft.")
    summary = "".join(block.text for block in content).strip()
    if not summary:
        raise DraftError("Claude returned no text draft.")
    return summary
