from __future__ import annotations

from app import main
from app.config import settings


async def test_rate_limit_middleware_blocks_after_limit(client, monkeypatch):
    monkeypatch.setattr(settings, "environment", "development")
    monkeypatch.setattr(settings, "rate_limit_per_minute", 2)
    main._rate_limit_buckets.clear()

    headers = {"X-API-Key": "bad-key"}
    first = await client.get("/api/v4/b2b/cases", headers=headers)
    second = await client.get("/api/v4/b2b/cases", headers=headers)
    third = await client.get("/api/v4/b2b/cases", headers=headers)

    assert first.status_code == 401, first.text
    assert second.status_code == 401, second.text
    assert third.status_code == 429, third.text
    assert third.headers.get("Retry-After") == "60"
    assert third.json()["error"]["code"] == "too_many_requests"
    main._rate_limit_buckets.clear()


async def test_rate_limit_skipped_in_tests(client, monkeypatch):
    monkeypatch.setattr(settings, "rate_limit_per_minute", 1)
    main._rate_limit_buckets.clear()

    for _ in range(3):
        response = await client.get("/api/v4/b2b/cases")
        assert response.status_code == 401, response.text
    assert len(main._rate_limit_buckets) == 0
