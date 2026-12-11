"""AWS SES inbound email helpers (stub-friendly)."""

from __future__ import annotations

import hashlib
import hmac
from typing import Any


def verify_ses_signature(raw_body: bytes, signature: str | None, secret: str | None) -> bool:
    if not secret:
        return True
    if not signature:
        return False
    expected = hmac.new(secret.encode(), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature)


def parse_inbound_email(payload: dict[str, Any]) -> dict[str, Any]:
    """Normalize an SES/SendGrid inbound payload into a common shape."""
    return {
        "message_id": payload.get("messageId") or payload.get("Message-Id"),
        "sender": payload.get("from") or payload.get("sender") or payload.get("From"),
        "subject": payload.get("subject") or payload.get("Subject"),
        "body_text": payload.get("text") or payload.get("body_text") or payload.get("Body"),
        "recipient": payload.get("to") or payload.get("recipient") or payload.get("To"),
    }
