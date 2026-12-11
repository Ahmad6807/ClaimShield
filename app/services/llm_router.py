"""V3 LLM provider routing, retries and cross-provider fallback.

Live providers return 429, 500 and 503 responses. This router:

1. sends extraction and classification work to a fast, cheap model;
2. sends final legal drafting to a high-reasoning model;
3. retries transient failures with exponential backoff;
4. falls back to the other provider when the primary keeps failing.

The caller still owns prompt safety, citation checks and persistence.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol

from app.config import settings
from app.integrations.llm import LLMError, LLMResponse
from app.utils.logger import get_logger

logger = get_logger(__name__)


class LLMTask(StrEnum):
    EXTRACTION = "extraction"
    DRAFTING = "drafting"


class _ChatClient(Protocol):
    async def chat(
        self,
        system_prompt: str,
        user_prompt: str,
        *,
        temperature: float | None = None,
        max_tokens: int = 900,
        model: str | None = None,
    ) -> LLMResponse: ...


@dataclass(frozen=True)
class LLMRoute:
    provider: str
    model: str
    max_tokens: int


def _fallback_model(provider: str) -> str:
    if provider == "anthropic":
        return settings.anthropic_model
    return settings.llm_model


def routes_for(task: LLMTask) -> list[LLMRoute]:
    """Primary route first, then the other configured provider."""

    if task == LLMTask.EXTRACTION:
        primary = LLMRoute(
            settings.llm_extraction_provider,
            settings.llm_extraction_model,
            settings.llm_extraction_max_tokens,
        )
        fallback_provider = (
            "anthropic" if primary.provider == "openai" else "openai"
        )
        fallback = LLMRoute(
            fallback_provider,
            _fallback_model(fallback_provider),
            settings.llm_extraction_max_tokens,
        )
    else:
        primary = LLMRoute(
            settings.llm_drafting_provider,
            settings.llm_drafting_model,
            settings.llm_drafting_max_tokens,
        )
        fallback_provider = (
            "anthropic" if primary.provider == "openai" else "openai"
        )
        fallback = LLMRoute(
            fallback_provider,
            _fallback_model(fallback_provider),
            settings.llm_drafting_max_tokens,
        )

    route_list = [primary]
    if settings.llm_fallback_enabled and fallback.provider != primary.provider:
        route_list.append(fallback)
    return [route for route in route_list if route.provider != "stub"]


def _build_client(provider: str) -> _ChatClient:
    if provider == "openai":
        from app.integrations.openai_client import OpenAIClient

        return OpenAIClient()
    if provider == "anthropic":
        from app.integrations.anthropic_client import AnthropicClient

        return AnthropicClient()
    raise LLMError(f"Unsupported LLM provider: {provider}")


class LLMRouter:
    def __init__(self, clients: dict[str, _ChatClient] | None = None) -> None:
        self._clients = clients or {}

    def _client(self, provider: str) -> _ChatClient:
        if provider in self._clients:
            return self._clients[provider]
        client = _build_client(provider)
        self._clients[provider] = client
        return client

    async def complete(
        self,
        task: LLMTask,
        system_prompt: str,
        user_prompt: str,
        *,
        temperature: float | None = None,
    ) -> LLMResponse:
        routes = routes_for(task)
        if not routes:
            raise LLMError("No live LLM provider is configured")

        errors: list[str] = []
        for route in routes:
            for attempt in range(1, settings.llm_max_attempts + 1):
                try:
                    response = await self._client(route.provider).chat(
                        system_prompt,
                        user_prompt,
                        temperature=temperature,
                        max_tokens=route.max_tokens,
                        model=route.model,
                    )
                except LLMError as exc:
                    errors.append(f"{route.provider}:{exc}")
                    logger.warning(
                        "llm_attempt_failed",
                        task=task.value,
                        provider=route.provider,
                        model=route.model,
                        attempt=attempt,
                        error=str(exc),
                    )
                    if attempt < settings.llm_max_attempts:
                        await _backoff(attempt)
                    continue
                logger.info(
                    "llm_completed",
                    task=task.value,
                    provider=route.provider,
                    model=response.model,
                    tokens=response.tokens_used,
                )
                return response
            logger.error(
                "llm_provider_exhausted", task=task.value, provider=route.provider
            )

        raise LLMError("All LLM providers failed: " + "; ".join(errors[-3:]))


async def _backoff(attempt: int) -> None:
    delay = settings.llm_retry_base_delay_seconds * (2 ** (attempt - 1))
    if delay > 0:
        import asyncio

        await asyncio.sleep(delay)


def get_llm_router() -> LLMRouter:
    return LLMRouter()
