"""Shared LLM provider types."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class LLMResponse:
    text: str
    model: str
    tokens_used: int | None = None


class LLMError(Exception):
    """Provider call failed or is not configured."""
