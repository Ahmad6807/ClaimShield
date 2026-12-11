"""Minimal async OpenAI client (chat completions + embeddings)."""

from __future__ import annotations

import httpx

from app.config import settings
from app.integrations.llm import LLMError, LLMResponse
from app.utils.logger import get_logger

logger = get_logger(__name__)


class OpenAIClient:
    def __init__(self) -> None:
        if not settings.openai_api_key:
            raise LLMError("OPENAI_API_KEY is not configured")
        self._headers = {
            "Authorization": f"Bearer {settings.openai_api_key}",
            "Content-Type": "application/json",
        }
        self._base = settings.openai_base_url.rstrip("/")

    async def chat(
        self,
        system_prompt: str,
        user_prompt: str,
        *,
        temperature: float | None = None,
        max_tokens: int = 900,
        model: str | None = None,
    ) -> LLMResponse:
        model_name = model or settings.llm_model
        payload = {
            "model": model_name,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": settings.llm_temperature if temperature is None else temperature,
            "max_tokens": max_tokens,
        }
        try:
            async with httpx.AsyncClient(timeout=90.0) as client:
                response = await client.post(
                    f"{self._base}/chat/completions",
                    headers=self._headers,
                    json=payload,
                )
        except httpx.HTTPError as exc:
            raise LLMError("OpenAI request failed") from exc

        if response.status_code >= 400:
            logger.error(
                "openai_error",
                status_code=response.status_code,
                body=response.text[:500],
            )
            raise LLMError("OpenAI returned an error")

        data = response.json()
        choices = data.get("choices") or []
        if not choices:
            raise LLMError("OpenAI returned no choices")
        text = (choices[0].get("message") or {}).get("content") or ""
        usage = data.get("usage") or {}
        return LLMResponse(
            text=text.strip(),
            model=data.get("model") or model_name,
            tokens_used=usage.get("total_tokens"),
        )

    async def embed(self, text: str) -> list[float]:
        payload = {"model": settings.embedding_model, "input": text}
        try:
            async with httpx.AsyncClient(timeout=45.0) as client:
                response = await client.post(
                    f"{self._base}/embeddings", headers=self._headers, json=payload
                )
        except httpx.HTTPError as exc:
            raise LLMError("OpenAI embedding request failed") from exc

        if response.status_code >= 400:
            logger.error(
                "openai_embedding_error",
                status_code=response.status_code,
                body=response.text[:500],
            )
            raise LLMError("OpenAI embedding request returned an error")
        data = response.json().get("data") or []
        if not data or not data[0].get("embedding"):
            raise LLMError("OpenAI returned no embedding")
        return data[0]["embedding"]
