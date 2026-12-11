"""V2 address, payment-method, quote, certified-mail and webhook endpoints."""

from __future__ import annotations

import hashlib
import json
import uuid
from typing import Any

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    Header,
    Request,
    status,
)
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import client_ip, get_current_user
from app.database import get_db
from app.integrations.lob_client import verify_lob_signature
from app.integrations.stripe_client import verify_stripe_signature
from app.models.enums import AuditAction, MailStatus, PaymentStatus
from app.models.mail import MailBatch
from app.models.user import User
from app.schemas.mail import (
    AddressCreate,
    AddressRead,
    MailBatchRead,
    MailQuoteRead,
    MailQuoteRequest,
    MailRequest,
    MailTaskAccepted,
    PaymentMethodCreate,
    PaymentMethodRead,
)
from app.services import case_service, mail_service
from app.services.audit_service import record_audit
from app.tasks.dispatch import enqueue_mail_submission
from app.utils.errors import UnauthorizedError, UnprocessableError
from app.utils.logger import get_logger

logger = get_logger(__name__)
router = APIRouter(tags=["v2-mail"])


@router.post("/addresses", response_model=AddressRead, status_code=status.HTTP_201_CREATED)
async def create_address(
    payload: AddressCreate,
    request: Request,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
):
    address = await mail_service.create_address(
        session, user, payload, ip_address=client_ip(request)
    )
    await session.commit()
    return address


@router.get("/addresses", response_model=list[AddressRead])
async def list_addresses(
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
):
    return await mail_service.list_addresses(session, user.id)


@router.post(
    "/payment-methods",
    response_model=PaymentMethodRead,
    status_code=status.HTTP_201_CREATED,
)
async def add_payment_method(
    payload: PaymentMethodCreate,
    request: Request,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
):
    method = await mail_service.add_payment_method(
        session, user, payload, ip_address=client_ip(request)
    )
    await session.commit()
    return method


@router.get("/payment-methods", response_model=list[PaymentMethodRead])
async def list_payment_methods(
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
):
    return await mail_service.list_payment_methods(session, user.id)


@router.post(
    "/cases/{case_id}/mail/quote",
    response_model=MailQuoteRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_mail_quote(
    case_id: uuid.UUID,
    payload: MailQuoteRequest,
    request: Request,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
):
    case = await case_service.get_case_for_user(session, case_id, user)
    quote = await mail_service.create_quote(
        session,
        case,
        user,
        artifact_type=payload.artifact_type,
        artifact_id=payload.artifact_id,
        ip_address=client_ip(request),
    )
    await session.commit()
    return quote


@router.post(
    "/cases/{case_id}/mail",
    response_model=MailTaskAccepted,
    status_code=status.HTTP_202_ACCEPTED,
)
async def request_mail(
    case_id: uuid.UUID,
    payload: MailRequest,
    request: Request,
    background_tasks: BackgroundTasks,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
):
    if not idempotency_key:
        raise UnprocessableError("Idempotency-Key header is required")
    case = await case_service.get_case_for_user(session, case_id, user)
    batch = await mail_service.request_mail(
        session,
        case,
        user,
        quote_id=payload.quote_id,
        payment_method_id=payload.payment_method_id,
        recipient_address_id=payload.recipient_address_id,
        return_address_id=payload.return_address_id,
        certified=payload.certified,
        consent=payload.consent,
        idempotency_key=idempotency_key,
        ip_address=client_ip(request),
    )
    await session.commit()
    task_id = enqueue_mail_submission(batch.id, background_tasks)
    return MailTaskAccepted(task_id=task_id, batch_id=batch.id, status="PENDING")


@router.get("/cases/{case_id}/mail", response_model=list[MailBatchRead])
async def list_mail_batches(
    case_id: uuid.UUID,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
):
    case = await case_service.get_case_for_user(session, case_id, user)
    rows = list(
        (
            await session.execute(
                select(MailBatch)
                .where(MailBatch.case_id == case.id)
                .order_by(MailBatch.created_at.desc())
            )
        )
        .scalars()
        .all()
    )
    return rows


@router.get("/cases/{case_id}/mail/{batch_id}/tracking", response_model=MailBatchRead)
async def mail_tracking(
    case_id: uuid.UUID,
    batch_id: uuid.UUID,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
):
    return await mail_service.get_batch(session, case_id, batch_id, user)


async def _json_body(request: Request) -> tuple[bytes, dict[str, Any]]:
    raw = await request.body()
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise UnprocessableError("Webhook body must be valid JSON") from exc
    if not isinstance(payload, dict):
        raise UnprocessableError("Webhook body must be a JSON object")
    return raw, payload


@router.post("/webhooks/lob")
async def lob_webhook(
    request: Request,
    session: AsyncSession = Depends(get_db),
    lob_signature: str | None = Header(default=None, alias="Lob-Signature"),
):
    raw, payload = await _json_body(request)
    if not verify_lob_signature(raw, lob_signature):
        raise UnauthorizedError("Invalid Lob webhook signature")
    batch = await mail_service.apply_lob_event(session, payload)
    await session.commit()
    return {
        "received": True,
        "matched": batch is not None,
        "batch_id": str(batch.id) if batch else None,
        "status": batch.status if batch else None,
    }


@router.post("/webhooks/stripe")
async def stripe_webhook(
    request: Request,
    session: AsyncSession = Depends(get_db),
    stripe_signature: str | None = Header(default=None, alias="Stripe-Signature"),
):
    raw, payload = await _json_body(request)
    if not verify_stripe_signature(raw, stripe_signature):
        raise UnauthorizedError("Invalid Stripe webhook signature")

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
    data = payload.get("data") if isinstance(payload.get("data"), dict) else {}
    obj = data.get("object") if isinstance(data.get("object"), dict) else {}
    intent_id = obj.get("id")
    batch = None
    if intent_id:
        batch = (
            await session.execute(
                select(MailBatch).where(MailBatch.payment_intent_id == str(intent_id))
            )
        ).scalar_one_or_none()
    if batch is not None:
        if event_type == "payment_intent.succeeded":
            batch.payment_status = PaymentStatus.CAPTURED.value
        elif event_type == "payment_intent.payment_failed":
            batch.payment_status = PaymentStatus.FAILED.value
            batch.status = MailStatus.FAILED.value
        elif event_type == "payment_intent.canceled":
            batch.payment_status = PaymentStatus.CANCELED.value
        elif event_type in {"charge.refunded", "refund.updated"}:
            batch.payment_status = PaymentStatus.REFUNDED.value
        await record_audit(
            session,
            AuditAction.WEBHOOK_STRIPE_RECEIVED,
            user_id=None,
            case_id=batch.case_id,
            metadata={
                "event_id": event_id,
                "event_type": event_type,
                "batch_id": str(batch.id),
                "payment_status": batch.payment_status,
            },
        )
    else:
        await record_audit(
            session,
            AuditAction.WEBHOOK_STRIPE_RECEIVED,
            metadata={"event_id": event_id, "event_type": event_type, "matched": False},
        )
    await session.commit()
    return {"received": True, "matched": batch is not None, "event_type": event_type}
