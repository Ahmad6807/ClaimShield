"""V3 Stripe billing: SetupIntents, saved cards and the mail-charge ledger."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.integrations.stripe_client import PaymentError, get_payment_provider
from app.models.billing import MailCharge, StripeCustomer
from app.models.case import Case
from app.models.enums import AuditAction, MailChargeStatus, PaymentStatus
from app.models.mail import MailBatch, PaymentMethod
from app.models.user import User
from app.services.audit_service import record_audit
from app.utils.errors import (
    ConflictError,
    NotFoundError,
    PaymentRequiredError,
    UnprocessableError,
)
from app.utils.logger import get_logger

logger = get_logger(__name__)


async def get_or_create_stripe_customer(
    session: AsyncSession, user: User
) -> StripeCustomer:
    row = await session.get(StripeCustomer, user.id)
    if row is not None:
        return row
    provider = get_payment_provider()
    try:
        customer = await provider.create_customer(
            email=user.email,
            name=user.full_name,
            idempotency_key=f"customer-{user.id}",
        )
    except PaymentError as exc:
        raise ConflictError(str(exc)) from exc
    customer_id = customer.get("id")
    if not customer_id:
        raise ConflictError("Payment provider did not return a customer id")
    row = StripeCustomer(user_id=user.id, stripe_customer_id=str(customer_id))
    session.add(row)
    await session.flush()
    return row


async def create_setup_intent(
    session: AsyncSession,
    user: User,
    *,
    idempotency_key: str,
    ip_address: str | None = None,
) -> dict[str, Any]:
    """Create a SetupIntent so the client can collect a card with 3DS.

    No money moves here. The card is stored on the Stripe customer and used
    later, off-session, for the exact physical-mail price.
    """

    if not idempotency_key.strip():
        raise UnprocessableError("Idempotency-Key header is required")
    customer = await get_or_create_stripe_customer(session, user)
    provider = get_payment_provider()
    try:
        intent = await provider.create_setup_intent(
            customer_id=customer.stripe_customer_id,
            idempotency_key=f"setup-intent-{user.id}-{idempotency_key}",
            metadata={"user_id": str(user.id)},
        )
    except PaymentError as exc:
        raise ConflictError(str(exc)) from exc

    await record_audit(
        session,
        AuditAction.PAYMENT_SETUP_INTENT_CREATED,
        user_id=user.id,
        ip_address=ip_address,
        metadata={
            "setup_intent_id": intent.get("id"),
            "stripe_customer_id": customer.stripe_customer_id,
            "usage": settings.stripe_setup_intent_usage,
        },
    )
    return {
        "setup_intent_id": str(intent.get("id") or ""),
        "client_secret": str(intent.get("client_secret") or ""),
        "stripe_customer_id": customer.stripe_customer_id,
        "status": intent.get("status"),
    }


async def attach_payment_method(
    session: AsyncSession,
    user: User,
    *,
    payment_method_id: str,
    set_default: bool = True,
    ip_address: str | None = None,
) -> PaymentMethod:
    """Attach a card created by Stripe Elements and save only its reference.

    Stripe performs any 3DS step before the client calls this method; the
    backend never sees raw card data.
    """

    if payment_method_id.startswith("pm_"):
        provider_payment_method_id = payment_method_id
    else:
        raise UnprocessableError("payment_method_id must be a Stripe token")

    customer = await get_or_create_stripe_customer(session, user)
    provider = get_payment_provider()
    try:
        details = await provider.retrieve_payment_method(provider_payment_method_id)
        if not details.get("customer"):
            await provider.attach_payment_method(
                payment_method_id=provider_payment_method_id,
                customer_id=customer.stripe_customer_id,
            )
        if set_default:
            await provider.set_default_payment_method(
                customer_id=customer.stripe_customer_id,
                payment_method_id=provider_payment_method_id,
            )
    except PaymentError as exc:
        raise ConflictError(str(exc)) from exc

    card = details.get("card") or {}
    existing = (
        await session.execute(
            select(PaymentMethod).where(
                PaymentMethod.user_id == user.id,
                PaymentMethod.provider == settings.payment_provider,
                PaymentMethod.provider_payment_method_id == provider_payment_method_id,
            )
        )
    ).scalar_one_or_none()

    if set_default:
        for saved in (
            await session.execute(
                select(PaymentMethod).where(
                    PaymentMethod.user_id == user.id,
                    PaymentMethod.provider == settings.payment_provider,
                )
            )
        ).scalars():
            saved.is_default = False

    if existing is not None:
        existing.brand = str(card.get("brand") or "")[:40] or existing.brand
        existing.last4 = str(card.get("last4") or "")[:4] or existing.last4
        existing.provider_customer_id = customer.stripe_customer_id
        existing.is_default = set_default or existing.is_default
        method = existing
    else:
        method = PaymentMethod(
            user_id=user.id,
            provider=settings.payment_provider,
            provider_payment_method_id=provider_payment_method_id,
            provider_customer_id=customer.stripe_customer_id,
            brand=str(card.get("brand") or "")[:40] or None,
            last4=str(card.get("last4") or "")[:4] or None,
            is_default=set_default,
        )
        session.add(method)

    await session.flush()
    await record_audit(
        session,
        AuditAction.PAYMENT_METHOD_ATTACHED,
        user_id=user.id,
        ip_address=ip_address,
        metadata={
            "payment_method_id": str(method.id),
            "brand": method.brand,
            "last4": method.last4,
            "is_default": method.is_default,
        },
    )
    return method


async def list_payment_methods(
    session: AsyncSession, user_id: uuid.UUID
) -> list[PaymentMethod]:
    return list(
        (
            await session.execute(
                select(PaymentMethod)
                .where(PaymentMethod.user_id == user_id)
                .order_by(PaymentMethod.is_default.desc(), PaymentMethod.created_at.asc())
            )
        )
        .scalars()
        .all()
    )


async def _resolve_payment_method(
    session: AsyncSession, user: User, payment_method_id: uuid.UUID | None
) -> PaymentMethod:
    if payment_method_id is not None:
        method = await session.get(PaymentMethod, payment_method_id)
        if method is None or method.user_id != user.id:
            raise NotFoundError("Payment method not found")
        return method
    method = (
        await session.execute(
            select(PaymentMethod)
            .where(
                PaymentMethod.user_id == user.id,
                PaymentMethod.provider == settings.payment_provider,
            )
            .order_by(PaymentMethod.is_default.desc(), PaymentMethod.created_at.asc())
            .limit(1)
        )
    ).scalar_one_or_none()
    if method is None:
        raise ConflictError("No saved payment method; add a card first")
    return method


async def charge_mail_batch(
    session: AsyncSession,
    user: User,
    case: Case,
    *,
    idempotency_key: str,
    mail_batch_id: uuid.UUID | None = None,
    payment_method_id: uuid.UUID | None = None,
    amount_cents: int | None = None,
    ip_address: str | None = None,
) -> MailCharge:
    """Charge the exact physical-mail price to a saved card.

    Stripe receives the same Idempotency-Key on every retry, so a timeout can
    never charge the user twice.
    """

    if not settings.mail_charge_enabled:
        raise ConflictError("Mail charging is disabled")
    if not idempotency_key.strip():
        raise UnprocessableError("Idempotency-Key header is required")

    existing = (
        await session.execute(
            select(MailCharge).where(MailCharge.idempotency_key == idempotency_key)
        )
    ).scalar_one_or_none()
    if existing is not None:
        if existing.case_id != case.id:
            raise ConflictError(
                "Idempotency-Key was reused for a different mail charge"
            )
        return existing

    batch: MailBatch | None = None
    if mail_batch_id is not None:
        batch = await session.get(MailBatch, mail_batch_id)
        if batch is None or batch.case_id != case.id:
            raise NotFoundError("Mail batch not found")
        if batch.payment_status == PaymentStatus.CAPTURED.value:
            raise ConflictError("This mail batch is already paid")

    total = amount_cents or (batch.cost_cents if batch else None)
    if not total or total <= 0:
        raise UnprocessableError("A positive charge amount is required")
    if batch is not None and amount_cents is not None and amount_cents > batch.cost_cents:
        raise UnprocessableError("Charge exceeds the quoted mail price")

    method = await _resolve_payment_method(session, user, payment_method_id)
    customer = await get_or_create_stripe_customer(session, user)

    charge = MailCharge(
        case_id=case.id,
        mail_batch_id=batch.id if batch else None,
        user_id=user.id,
        payment_method_id=method.id,
        amount_cents=total,
        currency=settings.stripe_currency,
        status=MailChargeStatus.PENDING.value,
        idempotency_key=idempotency_key,
    )
    session.add(charge)
    await session.flush()
    await record_audit(
        session,
        AuditAction.MAIL_CHARGE_CREATED,
        user_id=user.id,
        case_id=case.id,
        ip_address=ip_address,
        metadata={
            "mail_charge_id": str(charge.id),
            "amount_cents": total,
            "mail_batch_id": str(batch.id) if batch else None,
        },
    )

    provider = get_payment_provider()
    try:
        intent = await provider.create_off_session_charge(
            amount_cents=total,
            customer_id=customer.stripe_customer_id,
            payment_method_id=method.provider_payment_method_id,
            idempotency_key=f"mail-charge-{idempotency_key}",
            metadata={
                "case_id": str(case.id),
                "mail_charge_id": str(charge.id),
                "mail_batch_id": str(batch.id) if batch else "",
            },
        )
    except PaymentError as exc:
        charge.status = MailChargeStatus.FAILED.value
        charge.error = str(exc)[:2000]
        if batch is not None:
            batch.payment_status = PaymentStatus.FAILED.value
        await record_audit(
            session,
            AuditAction.MAIL_CHARGE_FAILED,
            user_id=user.id,
            case_id=case.id,
            ip_address=ip_address,
            metadata={"mail_charge_id": str(charge.id), "error": charge.error},
        )
        # Persist the failed ledger row so reconciliation sees every attempt.
        await session.commit()
        raise PaymentRequiredError(str(exc)) from exc

    charge.stripe_payment_intent_id = intent.get("id")
    charge.status = (
        MailChargeStatus.SUCCEEDED.value
        if intent.get("status") in {"succeeded", "requires_capture"}
        else MailChargeStatus.PENDING.value
    )
    charge.error = None
    if batch is not None:
        batch.payment_intent_id = intent.get("id")
        batch.payment_status = (
            PaymentStatus.CAPTURED.value
            if charge.status == MailChargeStatus.SUCCEEDED.value
            else PaymentStatus.AUTHORIZED.value
        )
    await session.flush()
    await record_audit(
        session,
        AuditAction.MAIL_CHARGE_SUCCEEDED,
        user_id=user.id,
        case_id=case.id,
        ip_address=ip_address,
        metadata={
            "mail_charge_id": str(charge.id),
            "stripe_payment_intent_id": charge.stripe_payment_intent_id,
            "amount_cents": charge.amount_cents,
            "status": charge.status,
        },
    )
    return charge


async def list_mail_charges(
    session: AsyncSession, case_id: uuid.UUID
) -> list[MailCharge]:
    return list(
        (
            await session.execute(
                select(MailCharge)
                .where(MailCharge.case_id == case_id)
                .order_by(MailCharge.created_at.desc())
            )
        )
        .scalars()
        .all()
    )


async def apply_stripe_billing_event(
    session: AsyncSession, payload: dict[str, Any]
) -> MailCharge | None:
    """Update the ledger from a Stripe webhook (source of truth).

    Returns the matched MailCharge, or None when the event is not about a
    physical-mail charge.
    """

    event_type = str(payload.get("type") or "")
    data = payload.get("data") if isinstance(payload.get("data"), dict) else {}
    obj = data.get("object") if isinstance(data.get("object"), dict) else {}
    intent_id = obj.get("id")
    if not intent_id or not event_type.startswith("payment_intent."):
        return None

    charge = (
        await session.execute(
            select(MailCharge).where(
                MailCharge.stripe_payment_intent_id == str(intent_id)
            )
        )
    ).scalar_one_or_none()
    if charge is None:
        metadata = obj.get("metadata") or {}
        charge_id = metadata.get("mail_charge_id")
        if charge_id:
            try:
                charge = await session.get(MailCharge, uuid.UUID(str(charge_id)))
            except ValueError:
                charge = None
    if charge is None:
        return None

    if event_type == "payment_intent.succeeded":
        charge.status = MailChargeStatus.SUCCEEDED.value
        charge.error = None
    elif event_type == "payment_intent.payment_failed":
        charge.status = MailChargeStatus.FAILED.value
        charge.error = str((obj.get("last_payment_error") or {}).get("message") or "")[:2000]
    elif event_type == "payment_intent.canceled":
        charge.status = MailChargeStatus.CANCELED.value
    elif event_type in {"charge.refunded", "refund.updated"}:
        charge.status = MailChargeStatus.REFUNDED.value
    await session.flush()
    await record_audit(
        session,
        AuditAction.WEBHOOK_STRIPE_RECEIVED,
        user_id=None,
        case_id=charge.case_id,
        metadata={
            "event_type": event_type,
            "mail_charge_id": str(charge.id),
            "status": charge.status,
        },
    )
    return charge
