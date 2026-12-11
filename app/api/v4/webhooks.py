from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Header, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_db
from app.integrations.ses_client import parse_inbound_email, verify_ses_signature
from app.models.negotiation import EmailThread
from app.services.negotiation_service import process_inbound

router = APIRouter(prefix="/webhooks", tags=["v4-webhooks"])


@router.post("/ses-inbound")
async def ses_inbound(
    request: Request,
    session: AsyncSession = Depends(get_db),
    x_ses_signature: str | None = Header(default=None),
) -> dict:
    raw = await request.body()
    if not verify_ses_signature(raw, x_ses_signature, settings.ses_inbound_secret):
        return {"status": "rejected", "reason": "bad signature"}

    try:
        payload = await request.json()
    except Exception:
        payload = {}

    # Allow either a direct payload or {"thread_id": ..., "email": {...}}
    thread_id_raw = payload.get("thread_id")
    email_payload = payload.get("email", payload)

    if thread_id_raw:
        thread_id = uuid.UUID(str(thread_id_raw))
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
    return {"status": "processed", "message_id": str(msg.id), "requires_user_approval": msg.requires_user_approval}


@router.post("/law-firm-lead-response")
async def law_firm_lead_response(
    payload: dict,
    session: AsyncSession = Depends(get_db),
) -> dict:
    from app.services.class_action_service import record_law_firm_response, send_opt_in

    lead_id = uuid.UUID(str(payload["lead_id"]))
    accepted = bool(payload.get("accepted", False))
    lead = await record_law_firm_response(session, lead_id=lead_id, accepted=accepted)
    if accepted:
        await send_opt_in(session, lead_id=lead.id)
    return {"status": "ok", "lead_status": lead.status}
