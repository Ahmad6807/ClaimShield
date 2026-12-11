from __future__ import annotations

import httpx
import pytest
import respx

from app.config import settings
from app.integrations.llm import LLMError
from app.services.llm_router import LLMRouter, LLMTask, routes_for


def _live_settings(monkeypatch) -> None:
    monkeypatch.setattr(settings, "openai_api_key", "sk-test")
    monkeypatch.setattr(settings, "openai_base_url", "https://api.openai.com/v1")
    monkeypatch.setattr(settings, "anthropic_api_key", "anthropic-test")
    monkeypatch.setattr(settings, "anthropic_base_url", "https://api.anthropic.com/v1")
    monkeypatch.setattr(settings, "llm_max_attempts", 2)
    monkeypatch.setattr(settings, "llm_retry_base_delay_seconds", 0.0)
    monkeypatch.setattr(settings, "llm_fallback_enabled", True)


def test_drafting_route_is_high_reasoning(monkeypatch):
    monkeypatch.setattr(settings, "llm_drafting_provider", "anthropic")
    monkeypatch.setattr(settings, "llm_drafting_model", "claude-3-5-sonnet-latest")
    monkeypatch.setattr(settings, "llm_extraction_provider", "openai")
    monkeypatch.setattr(settings, "llm_extraction_model", "gpt-4o-mini")
    drafting = routes_for(LLMTask.DRAFTING)
    extraction = routes_for(LLMTask.EXTRACTION)
    assert drafting[0].provider == "anthropic"
    assert extraction[0].provider == "openai"
    assert extraction[0].model == "gpt-4o-mini"
    assert {route.provider for route in drafting} == {"anthropic", "openai"}


@respx.mock
async def test_openai_outage_falls_back_to_anthropic(monkeypatch):
    _live_settings(monkeypatch)
    monkeypatch.setattr(settings, "llm_drafting_provider", "openai")
    openai_route = respx.post("https://api.openai.com/v1/chat/completions").mock(
        return_value=httpx.Response(503, json={"error": {"message": "overloaded"}})
    )
    anthropic_route = respx.post("https://api.anthropic.com/v1/messages").mock(
        return_value=httpx.Response(
            200,
            json={
                "model": "claude-3-5-sonnet-latest",
                "content": [{"type": "text", "text": "Draft letter"}],
                "usage": {"input_tokens": 10, "output_tokens": 5},
            },
        )
    )

    response = await LLMRouter().complete(LLMTask.DRAFTING, "system", "prompt")
    assert response.text == "Draft letter"
    assert response.model == "claude-3-5-sonnet-latest"
    assert openai_route.call_count == 2  # original attempt + one retry
    assert anthropic_route.call_count == 1


@respx.mock
async def test_all_providers_failing_raises(monkeypatch):
    _live_settings(monkeypatch)
    monkeypatch.setattr(settings, "llm_drafting_provider", "openai")
    respx.post("https://api.openai.com/v1/chat/completions").mock(
        return_value=httpx.Response(429, json={"error": {"message": "rate limited"}})
    )
    respx.post("https://api.anthropic.com/v1/messages").mock(
        return_value=httpx.Response(500, json={"error": {"message": "boom"}})
    )
    with pytest.raises(LLMError):
        await LLMRouter().complete(LLMTask.EXTRACTION, "system", "prompt")
