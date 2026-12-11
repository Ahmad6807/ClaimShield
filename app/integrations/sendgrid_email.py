"""SendGrid transactional email adapter.

The API currently records email events from SendGrid's webhook. Outbound
sending is intentionally kept behind this adapter so Phase 2 can wire it to a
case without changing the integration surface.
"""

from __future__ import annotations

import httpx

from app.config import settings
from app.utils.errors import ServiceUnavailableError
from app.utils.logger import get_logger

logger = get_logger(__name__)


class SendGridClient:
    def __init__(self) -> None:
        if not settings.sendgrid_api_key:
            raise ServiceUnavailableError("SENDGRID_API_KEY is not configured")

    async def send_email(
        self,
        *,
        to_email: str,
        subject: str,
        html: str,
        text: str | None = None,
    ) -> bool:
        payload = {
            "personalizations": [{"to": [{"email": to_email}]}],
            "from": {"email": settings.email_from},
            "subject": subject,
            "content": [{"type": "text/html", "value": html}],
        }
        if text:
            payload["content"].insert(0, {"type": "text/plain", "value": text})

        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                response = await client.post(
                    "https://api.sendgrid.com/v3/mail/send",
                    headers={
                        "Authorization": f"Bearer {settings.sendgrid_api_key}",
                        "Content-Type": "application/json",
                    },
                    json=payload,
                )
        except httpx.HTTPError as exc:
            logger.error("sendgrid_request_failed", error=str(exc))
            raise ServiceUnavailableError("Email delivery is temporarily unavailable") from exc

        if response.status_code >= 400:
            logger.error(
                "sendgrid_error",
                status_code=response.status_code,
                body=response.text[:300],
            )
            raise ServiceUnavailableError("Email delivery failed")
        return True
