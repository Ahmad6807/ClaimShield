from __future__ import annotations

import hashlib
import hmac
import uuid

from fastapi import APIRouter, Depends, Header, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_db
from app.integrations.ses_client import parse_inbound_email, verify_ses_signature
from app.models.negotiation import EmailThread
from app.services.class_action_service import record_law_firm_response, send_opt_in
from app.services.negotiation_service import process_inbound
from app.utils.errors import UnauthorizedError, UnprocessableError

router = APIRouter(prefix="/webhooks", tags=["v4-webhooks"])


def verify_law_firm_signature(raw_body: bytes, signature: str | None) -> bool:
    """Check the HMAC-SHA256 signature from a law-firm partner webhook.

    In production the signature is mandatory. In development and tests an
    unsigned request is accepted so local setup stays simple.
    """
    secret = settings.webhook_secret
    if not signature:
        return not settings.is_production
    if not secret:
        return not settings.is_production
    expected = hmac.new(secret.encode(), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature)


@router.post("/ses-inbound")
async def ses_inbound(
    request: Request,
    session: AsyncSession = Depends(get_db),
    x_ses_signature: str | None = Header(default=None),
) -> dict:
    raw = await request.body()
    if not verify_ses_signature(raw, x_ses_signature, settings.ses_inbound_secret):
        raise UnauthorizedError("Invalid inbound email signature")

    try:
        payload = await request.json()
    except Exception:
        payload = {}

    if not isinstance(payload, dict):
        raise UnprocessableError("Webhook body must be a JSON object")

    # Allow either a direct payload or {"thread_id": ..., "email": {...}}
    thread_id_raw = payload.get("thread_id")
    email_payload = payload.get("email", payload)
    if not isinstance(email_payload, dict):
        raise UnprocessableError("email payload must be a JSON object")

    if thread_id_raw:
        try:
            thread_id = uuid.UUID(str(thread_id_raw))
        except ValueError as exc:
            raise UnprocessableError("thread_id must be a UUID") from exc
    else:
        # Resolve thread by recipient address.
        recipient = (parse_inbound_email(email_payload)).get("recipient")
        if not recipient:
            return {"status": "ignored", "reason": "no recipient"}
        thread = (
            await session.execute(
                select(EmailThread).where(EmailThread.claimshield_email == recipient)
            )
        ).scalar_one_or_none()
        if thread is None:
            return {"status": "ignored", "reason": "unknown recipient"}
        thread_id = thread.id

    msg = await process_inbound(session, thread_id=thread_id, inbound=email_payload)
    return {
        "status": "processed",
        "message_id": str(msg.id),
        "requires_user_approval": msg.requires_user_approval,
    }


@router.post("/law-firm-lead-response")
async def law_firm_lead_response(
    request: Request,
    session: AsyncSession = Depends(get_db),
    x_webhook_signature: str | None = Header(
        default=None, alias="X-Webhook-Signature"
    ),
) -> dict:
    raw = await request.body()
    if not verify_law_firm_signature(raw, x_webhook_signature):
        raise UnauthorizedError("Invalid webhook signature")
    try:
        payload = await request.json()
    except Exception as exc:
        raise UnprocessableError("Webhook body must be valid JSON") from exc
    if not isinstance(payload, dict):
        raise UnprocessableError("Webhook body must be a JSON object")

    try:
        lead_id = uuid.UUID(str(payload["lead_id"]))
    except (KeyError, ValueError) as exc:
        raise UnprocessableError("lead_id must be a UUID") from exc
    accepted = payload.get("accepted", False)
    if not isinstance(accepted, bool):
        raise UnprocessableError("accepted must be a boolean")

    lead = await record_law_firm_response(session, lead_id=lead_id, accepted=accepted)
    if accepted:
        await send_opt_in(session, lead_id=lead.id)
    return {"status": "ok", "lead_status": lead.status}
