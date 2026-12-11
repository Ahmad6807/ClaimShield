from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_admin
from app.database import get_db
from app.models.user import User
from app.schemas.class_action import (
    ClassActionLeadRead,
    FlagLeadRequest,
)
from app.services.class_action_service import (
    flag_lead,
    send_opt_in,
    transfer_leads,
)

router = APIRouter(prefix="/class-actions", tags=["v4-class-actions"])


@router.post("/leads", response_model=ClassActionLeadRead, status_code=201)
async def flag(
    payload: FlagLeadRequest,
    user: User = Depends(require_admin),
    session: AsyncSession = Depends(get_db),
) -> ClassActionLeadRead:
    lead = await flag_lead(
        session,
        pattern_id=payload.pattern_id,
        total_estimated_users=payload.total_estimated_users,
        estimated_damages_cents=payload.estimated_damages_cents,
        anonymized_payload=payload.anonymized_payload,
        law_firm_webhook_url=payload.law_firm_webhook_url,
        actor_user_id=user.id,
    )
    return ClassActionLeadRead.model_validate(lead)


@router.post("/leads/{lead_id}/transfer", response_model=ClassActionLeadRead)
async def transfer(
    lead_id: uuid.UUID,
    referral_fee_pending_cents: int = 0,
    user: User = Depends(require_admin),
    session: AsyncSession = Depends(get_db),
) -> ClassActionLeadRead:
    lead = await transfer_leads(
        session, lead_id=lead_id, referral_fee_pending_cents=referral_fee_pending_cents, actor_user_id=user.id
    )
    return ClassActionLeadRead.model_validate(lead)


@router.post("/leads/{lead_id}/opt-in", response_model=ClassActionLeadRead)
async def opt_in(
    lead_id: uuid.UUID,
    user: User = Depends(require_admin),
    session: AsyncSession = Depends(get_db),
) -> ClassActionLeadRead:
    lead = await send_opt_in(session, lead_id=lead_id, actor_user_id=user.id)
    return ClassActionLeadRead.model_validate(lead)
