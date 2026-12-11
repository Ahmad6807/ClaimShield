"""Optional Anthropic Messages API adapter."""

from __future__ import annotations

import httpx

from app.config import settings
from app.integrations.llm import LLMError, LLMResponse
from app.utils.logger import get_logger

logger = get_logger(__name__)


class AnthropicClient:
    def __init__(self) -> None:
        if not settings.anthropic_api_key:
            raise LLMError("ANTHROPIC_API_KEY is not configured")
        self._headers = {
            "x-api-key": settings.anthropic_api_key,
            "anthropic-version": "2023-06-01",
            "Content-Type": "application/json",
        }
        self._base = settings.anthropic_base_url.rstrip("/")

    async def chat(
        self,
        system_prompt: str,
        user_prompt: str,
        *,
        temperature: float | None = None,
        max_tokens: int = 900,
        model: str | None = None,
    ) -> LLMResponse:
        model_name = model or settings.anthropic_model
        payload = {
            "model": model_name,
            "max_tokens": max_tokens,
            "temperature": settings.llm_temperature if temperature is None else temperature,
            "system": system_prompt,
            "messages": [{"role": "user", "content": user_prompt}],
        }
        try:
            async with httpx.AsyncClient(timeout=90.0) as client:
                response = await client.post(
                    f"{self._base}/messages", headers=self._headers, json=payload
                )
        except httpx.HTTPError as exc:
            raise LLMError("Anthropic request failed") from exc

        if response.status_code >= 400:
            logger.error(
                "anthropic_error",
                status_code=response.status_code,
                body=response.text[:500],
            )
            raise LLMError("Anthropic returned an error")

        data = response.json()
        blocks = data.get("content") or []
        text = "\n".join(
            block.get("text", "")
            for block in blocks
            if block.get("type") == "text"
        ).strip()
        if not text:
            raise LLMError("Anthropic returned no text")
        usage = data.get("usage") or {}
        tokens = None
        if usage:
            tokens = int(usage.get("input_tokens", 0)) + int(usage.get("output_tokens", 0))
        return LLMResponse(
            text=text, model=data.get("model") or model_name, tokens_used=tokens
        )
