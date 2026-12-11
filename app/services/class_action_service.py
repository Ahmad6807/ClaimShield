"""Class-action lead routing engine (V4)."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.class_action import ClassActionLead
from app.models.enums import AuditAction, LeadStatus
from app.services.audit_service import log_audit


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
    return lead


async def record_law_firm_response(
    session: AsyncSession,
    *,
    lead_id: uuid.UUID,
    accepted: bool,
    actor_user_id: uuid.UUID | None = None,
) -> ClassActionLead:
    lead = await session.get(ClassActionLead, lead_id)
    if lead is None:
        raise ValueError("Lead not found")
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
        raise ValueError("Lead not found")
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
        raise ValueError("Lead not found")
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
