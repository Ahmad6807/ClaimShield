"""B2B multi-tenant service (V4)."""

from __future__ import annotations

import hashlib
import secrets
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models.case import Case
from app.models.enums import AuditAction
from app.models.organization import Organization
from app.schemas.case import CaseCreate
from app.services.audit_service import log_audit
from app.services.case_service import create_case as _create_case
from app.utils.errors import NotFoundError, UnprocessableError


def hash_api_key(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


def generate_api_key() -> str:
    return settings.b2b_api_key_prefix + secrets.token_urlsafe(32)


async def create_organization(
    session: AsyncSession,
    *,
    name: str,
    billing_tier: str = "free",
    actor_user_id: uuid.UUID | None = None,
) -> tuple[Organization, str]:
    raw_key = generate_api_key()
    org = Organization(
        name=name,
        api_key_hash=hash_api_key(raw_key),
        billing_tier=billing_tier,
    )
    session.add(org)
    await session.flush()
    if actor_user_id is not None:
        await log_audit(
            session,
            user_id=actor_user_id,
            action=AuditAction.ORGANIZATION_CREATED,
            resource_type="organization",
            resource_id=org.id,
            details={"name": name, "tier": billing_tier},
        )
    await session.commit()
    await session.refresh(org)
    return org, raw_key


async def get_org_by_api_key(session: AsyncSession, api_key: str) -> Organization | None:
    hashed = hash_api_key(api_key)
    return (
        await session.execute(
            select(Organization).where(Organization.api_key_hash == hashed)
        )
    ).scalar_one_or_none()


async def list_org_cases(
    session: AsyncSession, org: Organization, *, limit: int = 100
) -> list[Case]:
    rows = await session.execute(
        select(Case)
        .where(Case.organization_id == org.id, Case.deleted_at.is_(None))
        .order_by(Case.created_at.desc())
        .limit(limit)
    )
    return list(rows.scalars().all())


async def get_org_case(
    session: AsyncSession, org: Organization, case_id: uuid.UUID
) -> Case:
    case = await session.get(Case, case_id)
    if (
        case is None
        or case.deleted_at is not None
        or case.organization_id != org.id
    ):
        raise NotFoundError("Case not found")
    return case


async def create_b2b_case(
    session: AsyncSession,
    *,
    org: Organization,
    payload: CaseCreate,
    user,
) -> Case:
    if user is None:
        raise UnprocessableError("user is required for B2B case creation")
    case = await _create_case(session, user=user, payload=payload)
    case.organization_id = org.id
    await session.flush()
    await log_audit(
        session,
        user_id=user.id,
        action=AuditAction.B2B_CASE_CREATED,
        resource_type="case",
        resource_id=case.id,
        details={"organization_id": str(org.id)},
    )
    await session.commit()
    await session.refresh(case)
    return case
