from __future__ import annotations

import httpx
import pytest
import respx

from app.config import settings
from app.integrations.anthropic_client import AnthropicClient
from app.integrations.docusign_api import DocuSignClient
from app.integrations.llm import LLMError
from app.integrations.openai_client import OpenAIClient
from app.integrations.sendgrid_email import SendGridClient
from app.utils.errors import ServiceUnavailableError


def test_clients_require_configuration(monkeypatch):
    monkeypatch.setattr(settings, "openai_api_key", None)
    monkeypatch.setattr(settings, "anthropic_api_key", None)
    monkeypatch.setattr(settings, "sendgrid_api_key", None)
    monkeypatch.setattr(settings, "docusign_api_key", None)
    monkeypatch.setattr(settings, "docusign_account_id", None)

    with pytest.raises(LLMError):
        OpenAIClient()
    with pytest.raises(LLMError):
        AnthropicClient()
    with pytest.raises(ServiceUnavailableError):
        SendGridClient()
    with pytest.raises(ServiceUnavailableError):
        DocuSignClient()


@respx.mock
async def test_openai_chat_and_embedding(monkeypatch):
    monkeypatch.setattr(settings, "openai_api_key", "sk-test-key")
    chat_route = respx.post("https://api.openai.com/v1/chat/completions").mock(
        return_value=httpx.Response(
            200,
            json={
                "model": "gpt-4o-mini",
                "choices": [{"message": {"content": "A demand letter."}}],
                "usage": {"total_tokens": 42},
            },
        )
    )
    embed_route = respx.post("https://api.openai.com/v1/embeddings").mock(
        return_value=httpx.Response(
            200, json={"data": [{"embedding": [0.1, 0.2, 0.3]}]}
        )
    )

    client = OpenAIClient()
    chat = await client.chat("system", "user")
    assert chat.text == "A demand letter."
    assert chat.tokens_used == 42
    assert await client.embed("warranty law") == [0.1, 0.2, 0.3]
    assert chat_route.called
    assert embed_route.called


@respx.mock
async def test_openai_errors_are_wrapped(monkeypatch):
    monkeypatch.setattr(settings, "openai_api_key", "sk-test-key")
    respx.post("https://api.openai.com/v1/chat/completions").mock(
        return_value=httpx.Response(500, json={"error": "boom"})
    )
    respx.post("https://api.openai.com/v1/embeddings").mock(
        return_value=httpx.Response(400, json={"error": "bad"})
    )

    client = OpenAIClient()
    with pytest.raises(LLMError):
        await client.chat("system", "user")
    with pytest.raises(LLMError):
        await client.embed("text")


@respx.mock
async def test_anthropic_chat(monkeypatch):
    monkeypatch.setattr(settings, "anthropic_api_key", "ak-test")
    respx.post("https://api.anthropic.com/v1/messages").mock(
        return_value=httpx.Response(
            200,
            json={
                "model": "claude-test",
                "content": [{"type": "text", "text": "Claude letter"}],
                "usage": {"input_tokens": 10, "output_tokens": 20},
            },
        )
    )

    result = await AnthropicClient().chat("system", "user")
    assert result.text == "Claude letter"
    assert result.tokens_used == 30


@respx.mock
async def test_sendgrid_send(monkeypatch):
    monkeypatch.setattr(settings, "sendgrid_api_key", "sg-test")
    route = respx.post("https://api.sendgrid.com/v3/mail/send").mock(
        return_value=httpx.Response(202)
    )
    sent = await SendGridClient().send_email(
        to_email="consumer@example.com",
        subject="Demand letter",
        html="<p>Hello</p>",
        text="Hello",
    )
    assert sent is True
    assert route.called


@respx.mock
async def test_docusign_envelope(monkeypatch):
    monkeypatch.setattr(settings, "docusign_api_key", "ds-test")
    monkeypatch.setattr(settings, "docusign_account_id", "account-1")
    respx.post(
        "https://demo.docusign.net/restapi/v2.1/accounts/account-1/envelopes"
    ).mock(
        return_value=httpx.Response(
            201,
            json={"envelopeId": "env-1", "status": "sent", "uri": "/envelopes/env-1"},
        )
    )

    result = await DocuSignClient().create_envelope(
        document_bytes=b"%PDF-1.4",
        document_name="letter.pdf",
        signer_email="consumer@example.com",
        signer_name="Consumer",
        case_id="case-1",
    )
    assert result["envelope_id"] == "env-1"
    assert result["status"] == "sent"
