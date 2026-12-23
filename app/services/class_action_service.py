"""Class-action lead routing engine (V4)."""

from __future__ import annotations

import hashlib
import hmac
import json
import uuid
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models.class_action import ClassActionLead
from app.models.enums import AuditAction, LeadStatus
from app.services.audit_service import log_audit
from app.utils.errors import NotFoundError
from app.utils.logger import get_logger

logger = get_logger(__name__)


async def _notify_law_firm(url: str, lead: ClassActionLead) -> bool:
    """POST the anonymized lead to the law-firm partner webhook (best effort)."""
    payload = {
        "lead_id": str(lead.id),
        "status": lead.status,
        "total_estimated_users": lead.total_estimated_users,
        "estimated_damages_cents": lead.estimated_damages_cents,
        "anonymized_payload": lead.anonymized_payload or {},
    }
    raw = json.dumps(payload, sort_keys=True, default=str).encode()
    headers = {"Content-Type": "application/json"}
    if settings.webhook_secret:
        headers["X-Webhook-Signature"] = hmac.new(
            settings.webhook_secret.encode(), raw, hashlib.sha256
        ).hexdigest()
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.post(url, content=raw, headers=headers)
    except httpx.HTTPError as exc:
        logger.warning("law_firm_webhook_failed", lead_id=str(lead.id), error=str(exc))
        return False
    if response.status_code >= 400:
        logger.warning(
            "law_firm_webhook_rejected",
            lead_id=str(lead.id),
            status_code=response.status_code,
        )
        return False
    return True


async def flag_lead(
    session: AsyncSession,
    *,
    pattern_id: uuid.UUID | None,
    total_estimated_users: int,
    estimated_damages_cents: int = 0,
    anonymized_payload: dict[str, Any] | None = None,
    law_firm_webhook_url: str | None = None,
    actor_user_id: uuid.UUID | None = None,
) -> ClassActionLead:
    lead = ClassActionLead(
        pattern_id=pattern_id,
        status=LeadStatus.PITCHED.value,
        total_estimated_users=total_estimated_users,
        estimated_damages_cents=estimated_damages_cents,
        anonymized_payload=anonymized_payload,
        law_firm_webhook_url=law_firm_webhook_url,
    )
    session.add(lead)
    await session.flush()
    await log_audit(
        session,
        user_id=actor_user_id,
        action=AuditAction.CLASS_ACTION_CANDIDATE_FLAGGED,
        resource_type="class_action_lead",
        resource_id=lead.id,
        details={"users": total_estimated_users},
    )
    await session.commit()
    await session.refresh(lead)
    if law_firm_webhook_url:
        notified = await _notify_law_firm(law_firm_webhook_url, lead)
        logger.info(
            "law_firm_webhook_notify", lead_id=str(lead.id), notified=notified
        )
    return lead


async def list_leads(
    session: AsyncSession,
    *,
    status: str | None = None,
    limit: int = 100,
) -> list[ClassActionLead]:
    query = (
        select(ClassActionLead)
        .order_by(ClassActionLead.created_at.desc())
        .limit(limit)
    )
    if status:
        query = query.where(ClassActionLead.status == status)
    return list((await session.execute(query)).scalars().all())


async def record_law_firm_response(
    session: AsyncSession,
    *,
    lead_id: uuid.UUID,
    accepted: bool,
    actor_user_id: uuid.UUID | None = None,
) -> ClassActionLead:
    lead = await session.get(ClassActionLead, lead_id)
    if lead is None:
        raise NotFoundError("Lead not found")
    if accepted:
        lead.status = LeadStatus.ACCEPTED.value
        await log_audit(
            session,
            user_id=actor_user_id,
            action=AuditAction.CLASS_ACTION_LEAD_ACCEPTED,
            resource_type="class_action_lead",
            resource_id=lead.id,
            details={"accepted": True},
        )
    else:
        lead.status = LeadStatus.REJECTED.value
    await session.commit()
    await session.refresh(lead)
    return lead


async def send_opt_in(
    session: AsyncSession,
    *,
    lead_id: uuid.UUID,
    actor_user_id: uuid.UUID | None = None,
) -> ClassActionLead:
    lead = await session.get(ClassActionLead, lead_id)
    if lead is None:
        raise NotFoundError("Lead not found")
    lead.status = LeadStatus.OPT_IN_SENT.value
    await log_audit(
        session,
        user_id=actor_user_id,
        action=AuditAction.CLASS_ACTION_OPT_IN_SENT,
        resource_type="class_action_lead",
        resource_id=lead.id,
        details={"users": lead.total_estimated_users},
    )
    await session.commit()
    await session.refresh(lead)
    return lead


async def transfer_leads(
    session: AsyncSession,
    *,
    lead_id: uuid.UUID,
    referral_fee_pending_cents: int = 0,
    actor_user_id: uuid.UUID | None = None,
) -> ClassActionLead:
    lead = await session.get(ClassActionLead, lead_id)
    if lead is None:
        raise NotFoundError("Lead not found")
    lead.status = LeadStatus.TRANSFERRED.value
    lead.referral_fee_pending_cents = referral_fee_pending_cents
    await log_audit(
        session,
        user_id=actor_user_id,
        action=AuditAction.CLASS_ACTION_LEAD_TRANSFERRED,
        resource_type="class_action_lead",
        resource_id=lead.id,
        details={"fee_cents": referral_fee_pending_cents},
    )
    await session.commit()
    await session.refresh(lead)
    return lead
