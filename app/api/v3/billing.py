"""V3 payments, billing and Stripe webhook endpoints."""

from __future__ import annotations

import hashlib
import json
import uuid
from typing import Any

from fastapi import APIRouter, Depends, Header, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import client_ip, get_current_user
from app.database import get_db
from app.integrations.stripe_client import verify_stripe_signature
from app.models.enums import AuditAction
from app.models.user import User
from app.schemas.billing import (
    MailChargeRead,
    MailChargeRequest,
    PaymentMethodAttach,
    SavedPaymentMethodRead,
    SetupIntentRead,
)
from app.services import billing_service, case_service, mail_service
from app.services.audit_service import record_audit
from app.utils.errors import UnauthorizedError, UnprocessableError

router = APIRouter(tags=["v3-payments"])


@router.post(
    "/payments/setup-intent",
    response_model=SetupIntentRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_setup_intent(
    request: Request,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> SetupIntentRead:
    result = await billing_service.create_setup_intent(
        session,
        user,
        idempotency_key=idempotency_key or uuid.uuid4().hex,
        ip_address=client_ip(request),
    )
    await session.commit()
    return SetupIntentRead(
        setup_intent_id=result["setup_intent_id"],
        client_secret=result["client_secret"],
        stripe_customer_id=result["stripe_customer_id"],
    )


@router.post(
    "/payments/payment-methods",
    response_model=SavedPaymentMethodRead,
    status_code=status.HTTP_201_CREATED,
)
async def attach_payment_method(
    payload: PaymentMethodAttach,
    request: Request,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
):
    method = await billing_service.attach_payment_method(
        session,
        user,
        payment_method_id=payload.payment_method_id,
        set_default=payload.set_default,
        ip_address=client_ip(request),
    )
    await session.commit()
    return method


@router.get(
    "/payments/payment-methods",
    response_model=list[SavedPaymentMethodRead],
)
async def list_payment_methods(
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
):
    return await billing_service.list_payment_methods(session, user.id)


@router.post(
    "/payments/mail-charges",
    response_model=MailChargeRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_mail_charge(
    payload: MailChargeRequest,
    request: Request,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
):
    if not idempotency_key:
        raise UnprocessableError("Idempotency-Key header is required")
    case = await case_service.get_case_for_user(session, payload.case_id, user)
    charge = await billing_service.charge_mail_batch(
        session,
        user,
        case,
        idempotency_key=idempotency_key,
        mail_batch_id=payload.mail_batch_id,
        payment_method_id=payload.payment_method_id,
        amount_cents=payload.amount_cents,
        ip_address=client_ip(request),
    )
    await session.commit()
    return charge


@router.get("/cases/{case_id}/mail-charges", response_model=list[MailChargeRead])
async def list_mail_charges(
    case_id: uuid.UUID,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
):
    case = await case_service.get_case_for_user(session, case_id, user)
    return await billing_service.list_mail_charges(session, case.id)


@router.post("/webhooks/stripe")
async def stripe_webhook(
    request: Request,
    session: AsyncSession = Depends(get_db),
    stripe_signature: str | None = Header(default=None, alias="Stripe-Signature"),
):
    """Stripe is the source of truth: wait for these events before trusting a charge."""

    raw = await request.body()
    if not verify_stripe_signature(raw, stripe_signature):
        raise UnauthorizedError("Invalid Stripe webhook signature")
    try:
        payload: dict[str, Any] = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise UnprocessableError("Webhook body must be valid JSON") from exc
    event_id = str(payload.get("id") or "")
    if not event_id:
        raise UnprocessableError("Stripe event id is missing")

    event = await mail_service.record_webhook(
        session,
        provider="stripe",
        event_id=event_id,
        payload_hash=hashlib.sha256(raw).hexdigest(),
    )
    if event is None:
        await session.commit()
        return {"received": True, "duplicate": True}

    event_type = str(payload.get("type") or "")
    charge = await billing_service.apply_stripe_billing_event(session, payload)
    if event_type == "setup_intent.succeeded":
        data = payload.get("data") if isinstance(payload.get("data"), dict) else {}
        obj = data.get("object") if isinstance(data.get("object"), dict) else {}
        await record_audit(
            session,
            AuditAction.PAYMENT_METHOD_ATTACHED,
            metadata={
                "event_id": event_id,
                "event_type": event_type,
                "setup_intent_id": obj.get("id"),
                "customer_id": obj.get("customer"),
            },
        )
    if charge is None:
        await record_audit(
            session,
            AuditAction.WEBHOOK_STRIPE_RECEIVED,
            metadata={"event_id": event_id, "event_type": event_type, "matched": False},
        )
    await session.commit()
    return {
        "received": True,
        "event_type": event_type,
        "matched": charge is not None,
        "mail_charge_id": str(charge.id) if charge else None,
        "status": charge.status if charge else None,
    }
