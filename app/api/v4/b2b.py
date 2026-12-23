from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Header
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, require_admin
from app.database import get_db
from app.models.organization import Organization
from app.models.user import User
from app.schemas.b2b import (
    B2BCaseCreate,
    OrganizationCreate,
    OrganizationRead,
    OrganizationWithKey,
)
from app.schemas.case import CaseCreate, CaseSummary
from app.services.b2b_service import (
    create_b2b_case,
    create_organization,
    get_org_by_api_key,
    get_org_case,
    list_org_cases,
)
from app.utils.errors import UnauthorizedError

router = APIRouter(prefix="/b2b", tags=["v4-b2b"])


async def get_current_organization(
    x_organization_id: str | None = Header(default=None, alias="X-Organization-ID"),
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
    session: AsyncSession = Depends(get_db),
) -> Organization:
    if not x_api_key:
        raise UnauthorizedError("API key required")
    org = await get_org_by_api_key(session, x_api_key)
    if org is None:
        raise UnauthorizedError("Invalid API key")
    if x_organization_id is not None:
        try:
            requested_id = uuid.UUID(x_organization_id)
        except ValueError as exc:
            raise UnauthorizedError("Invalid organization id") from exc
        if requested_id != org.id:
            raise UnauthorizedError("Organization mismatch")
    return org


@router.get("/cases", response_model=list[CaseSummary])
async def list_cases_b2b(
    org: Organization = Depends(get_current_organization),
    session: AsyncSession = Depends(get_db),
) -> list[CaseSummary]:
    cases = await list_org_cases(session, org)
    return [CaseSummary.model_validate(case) for case in cases]


@router.get("/cases/{case_id}", response_model=CaseSummary)
async def get_case_b2b(
    case_id: uuid.UUID,
    org: Organization = Depends(get_current_organization),
    session: AsyncSession = Depends(get_db),
) -> CaseSummary:
    case = await get_org_case(session, org, case_id)
    return CaseSummary.model_validate(case)


@router.post("/organizations", response_model=OrganizationWithKey, status_code=201)
async def create_org(
    payload: OrganizationCreate,
    user: User = Depends(require_admin),
    session: AsyncSession = Depends(get_db),
) -> OrganizationWithKey:
    org, raw_key = await create_organization(
        session, name=payload.name, billing_tier=payload.billing_tier, actor_user_id=user.id
    )
    return OrganizationWithKey(organization=OrganizationRead.model_validate(org), api_key=raw_key)


@router.post("/cases", response_model=CaseSummary, status_code=201)
async def create_case_b2b(
    payload: B2BCaseCreate,
    org: Organization = Depends(get_current_organization),
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> CaseSummary:
    case_payload = CaseCreate(
        item_description=payload.item_description,
        company_name=payload.company_name,
        item_category=payload.item_category,
        item_model=payload.item_model,
        zip_code=payload.zip_code,
        company_contact_email=payload.company_contact_email,
        denial_reason=payload.denial_reason,
        claim_amount=payload.claim_amount,
    )
    case = await create_b2b_case(session, org=org, payload=case_payload, user=user)
    return CaseSummary.model_validate(case)
