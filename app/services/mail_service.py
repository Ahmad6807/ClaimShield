"""Address verification, payment authorization and physical-mail fulfillment."""

from __future__ import annotations

import hashlib
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.integrations.lob_client import MailProviderError, get_mail_provider
from app.integrations.stripe_client import PaymentError, get_payment_provider
from app.models.case import Case
from app.models.court_form import GeneratedCourtForm
from app.models.enums import (
    AddressVerificationStatus,
    AuditAction,
    CourtFormGenerationStatus,
    MailStatus,
    PaymentStatus,
)
from app.models.generated_letter import GeneratedLetter
from app.models.mail import MailBatch, MailQuote, PaymentMethod, UserAddress, WebhookEvent
from app.models.user import User
from app.services import case_service
from app.services.audit_service import record_audit
from app.services.pdf_form_service import count_pages
from app.services.storage_service import get_storage
from app.utils.errors import (
    ConflictError,
    NotFoundError,
    PaymentRequiredError,
    TooManyRequestsError,
    UnprocessableError,
)
from app.utils.logger import get_logger

logger = get_logger(__name__)

DEMAND_LETTER = "DEMAND_LETTER"
COURT_FORM = "COURT_FORM"


def _address_payload(address: UserAddress) -> dict[str, Any]:
    if address.verified_address:
        return dict(address.verified_address)
    return {
        "name": address.name,
        "line1": address.line1,
        "line2": address.line2 or "",
        "city": address.city,
        "state": address.state,
        "zip_code": address.zip_code,
        "country": address.country,
    }


async def create_address(
    session: AsyncSession,
    user: User,
    payload: Any,
    *,
    ip_address: str | None = None,
) -> UserAddress:
    provider = get_mail_provider()
    raw = payload.model_dump()
    try:
        verified = await provider.verify_address(raw)
    except MailProviderError as exc:
        raise UnprocessableError(str(exc)) from exc

    kind = payload.kind.value
    if payload.is_default:
        for existing in (
            await session.execute(
                select(UserAddress).where(
                    UserAddress.user_id == user.id,
                    UserAddress.kind == kind,
                    UserAddress.is_default.is_(True),
                )
            )
        ).scalars():
            existing.is_default = False

    normalized = verified.get("normalized") or raw
    address = UserAddress(
        user_id=user.id,
        kind=kind,
        name=normalized.get("name") or payload.name,
        line1=normalized.get("line1") or payload.line1,
        line2=normalized.get("line2") or payload.line2,
        city=normalized.get("city") or payload.city,
        state=normalized.get("state") or payload.state,
        zip_code=normalized.get("zip_code") or payload.zip_code,
        country=normalized.get("country") or payload.country,
        verification_status=AddressVerificationStatus.VERIFIED.value,
        provider_address_id=verified.get("provider_address_id"),
        verified_address=normalized,
        is_default=payload.is_default,
    )
    session.add(address)
    await session.flush()
    await record_audit(
        session,
        AuditAction.ADDRESS_VERIFIED,
        user_id=user.id,
        ip_address=ip_address,
        metadata={
            "address_id": str(address.id),
            "deliverability": verified.get("deliverability"),
        },
    )
    return address


async def list_addresses(session: AsyncSession, user_id: uuid.UUID) -> list[UserAddress]:
    return list(
        (
            await session.execute(
                select(UserAddress)
                .where(UserAddress.user_id == user_id)
                .order_by(UserAddress.is_default.desc(), UserAddress.created_at.asc())
            )
        )
        .scalars()
        .all()
    )


async def add_payment_method(
    session: AsyncSession,
    user: User,
    payload: Any,
    *,
    ip_address: str | None = None,
) -> PaymentMethod:
    existing = (
        await session.execute(
            select(PaymentMethod).where(
                PaymentMethod.user_id == user.id,
                PaymentMethod.provider == settings.payment_provider,
                PaymentMethod.provider_payment_method_id
                == payload.provider_payment_method_id,
            )
        )
    ).scalar_one_or_none()
    if existing is not None:
        return existing

    if payload.is_default:
        for saved in (
            await session.execute(
                select(PaymentMethod).where(
                    PaymentMethod.user_id == user.id,
                    PaymentMethod.provider == settings.payment_provider,
                )
            )
        ).scalars():
            saved.is_default = False

    method = PaymentMethod(
        user_id=user.id,
        provider=settings.payment_provider,
        provider_payment_method_id=payload.provider_payment_method_id,
        provider_customer_id=payload.provider_customer_id,
        brand=payload.brand,
        last4=payload.last4,
        is_default=payload.is_default,
    )
    session.add(method)
    await session.flush()
    await record_audit(
        session,
        AuditAction.PAYMENT_METHOD_ADDED,
        user_id=user.id,
        ip_address=ip_address,
        metadata={"payment_method_id": str(method.id), "brand": method.brand},
    )
    return method


async def list_payment_methods(session: AsyncSession, user_id: uuid.UUID) -> list[PaymentMethod]:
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


async def _artifact_pdf(
    session: AsyncSession, case: Case, artifact_type: str, artifact_id: uuid.UUID
) -> tuple[str, bytes]:
    if artifact_type == DEMAND_LETTER:
        letter = await session.get(GeneratedLetter, artifact_id)
        if (
            letter is None
            or letter.case_id != case.id
            or not letter.pdf_s3_key
        ):
            raise NotFoundError("Demand-letter PDF not found")
        data = await get_storage().load(letter.pdf_s3_key)
        return letter.pdf_s3_key, data
    if artifact_type == COURT_FORM:
        form = await session.get(GeneratedCourtForm, artifact_id)
        if form is None or form.case_id != case.id or not form.s3_key:
            raise NotFoundError("Court-form PDF not found")
        if form.status not in {
            CourtFormGenerationStatus.READY.value,
            CourtFormGenerationStatus.NEEDS_REVIEW.value,
        }:
            raise ConflictError("The court form is not ready to mail")
        data = await get_storage().load(form.s3_key)
        return form.s3_key, data
    raise UnprocessableError("Unsupported mail artifact type")


async def create_quote(
    session: AsyncSession,
    case: Case,
    user: User,
    *,
    artifact_type: str,
    artifact_id: uuid.UUID,
    ip_address: str | None = None,
) -> MailQuote:
    if artifact_type not in {DEMAND_LETTER, COURT_FORM}:
        raise UnprocessableError("artifact_type must be DEMAND_LETTER or COURT_FORM")
    _key, data = await _artifact_pdf(session, case, artifact_type, artifact_id)
    pages = count_pages(data)
    provider_cost = settings.mail_certified_cost_cents + max(0, pages - 1) * 20
    quote = MailQuote(
        case_id=case.id,
        artifact_type=artifact_type,
        artifact_id=artifact_id,
        page_count=pages,
        provider_cost_cents=provider_cost,
        service_fee_cents=settings.mail_service_fee_cents,
        total_cents=provider_cost + settings.mail_service_fee_cents,
        expires_at=datetime.now(UTC) + timedelta(minutes=settings.mail_quote_ttl_minutes),
    )
    session.add(quote)
    await session.flush()
    await record_audit(
        session,
        AuditAction.MAIL_QUOTE_CREATED,
        user_id=user.id,
        case_id=case.id,
        ip_address=ip_address,
        metadata={
            "quote_id": str(quote.id),
            "artifact_type": artifact_type,
            "page_count": pages,
            "total_cents": quote.total_cents,
        },
    )
    return quote


async def _assert_mail_limits(
    session: AsyncSession, user: User, *, amount_cents: int
) -> None:
    day_start = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
    daily = (
        await session.execute(
            select(func.count())
            .select_from(MailBatch)
            .join(Case, Case.id == MailBatch.case_id)
            .where(
                Case.user_id == user.id,
                MailBatch.created_at >= day_start,
                MailBatch.status != MailStatus.CANCELED.value,
            )
        )
    ).scalar_one()
    if int(daily) >= settings.mail_daily_limit:
        raise TooManyRequestsError("Daily certified-mail limit reached")

    month_start = day_start.replace(day=1)
    monthly_cents = (
        await session.execute(
            select(func.coalesce(func.sum(MailBatch.cost_cents), 0)).where(
                MailBatch.created_at >= month_start,
                MailBatch.status != MailStatus.CANCELED.value,
            )
        )
    ).scalar_one()
    if int(monthly_cents) + amount_cents > settings.mail_global_monthly_budget_cents:
        raise TooManyRequestsError("Monthly mail budget is exhausted; contact support")


async def request_mail(
    session: AsyncSession,
    case: Case,
    user: User,
    *,
    quote_id: uuid.UUID,
    payment_method_id: uuid.UUID,
    recipient_address_id: uuid.UUID,
    return_address_id: uuid.UUID,
    certified: bool,
    consent: bool,
    idempotency_key: str,
    ip_address: str | None = None,
) -> MailBatch:
    if not consent:
        raise UnprocessableError("Physical-mail consent is required")
    if not certified:
        raise UnprocessableError("Only certified mail is currently supported")
    if not idempotency_key.strip():
        raise UnprocessableError("Idempotency-Key header is required")

    existing = (
        await session.execute(
            select(MailBatch).where(MailBatch.idempotency_key == idempotency_key)
        )
    ).scalar_one_or_none()
    if existing is not None:
        if existing.case_id != case.id or existing.quote_id != quote_id:
            raise ConflictError("Idempotency-Key was reused for a different mail request")
        return existing

    quote = await session.get(MailQuote, quote_id)
    if quote is None or quote.case_id != case.id:
        raise NotFoundError("Mail quote not found")
    expires_at = quote.expires_at
    if expires_at.tzinfo is None:
        # SQLite returns naive datetimes even for timezone-aware columns.
        expires_at = expires_at.replace(tzinfo=UTC)
    if expires_at <= datetime.now(UTC):
        raise ConflictError("The mail quote has expired; create a new quote")

    recipient = await session.get(UserAddress, recipient_address_id)
    return_address = await session.get(UserAddress, return_address_id)
    if (
        recipient is None
        or recipient.user_id != user.id
        or return_address is None
        or return_address.user_id != user.id
    ):
        raise NotFoundError("Address not found")
    if any(
        address.verification_status != AddressVerificationStatus.VERIFIED.value
        for address in (recipient, return_address)
    ):
        raise ConflictError("Both addresses must be verified before mailing")

    method = await session.get(PaymentMethod, payment_method_id)
    if method is None or method.user_id != user.id:
        raise NotFoundError("Payment method not found")
    if method.provider != settings.payment_provider:
        raise ConflictError("Payment method was saved with a different provider")

    await _assert_mail_limits(session, user, amount_cents=quote.total_cents)

    payment = get_payment_provider()
    try:
        intent = await payment.create_payment_intent(
            amount_cents=quote.total_cents,
            payment_method_id=method.provider_payment_method_id,
            customer_id=method.provider_customer_id,
            idempotency_key=idempotency_key,
            metadata={"case_id": str(case.id), "quote_id": str(quote.id)},
        )
    except PaymentError as exc:
        await record_audit(
            session,
            AuditAction.PAYMENT_FAILED,
            user_id=user.id,
            case_id=case.id,
            ip_address=ip_address,
            metadata={"quote_id": str(quote.id), "error": str(exc)[:300]},
        )
        await session.commit()
        raise PaymentRequiredError(str(exc)) from exc

    batch = MailBatch(
        case_id=case.id,
        quote_id=quote.id,
        artifact_type=quote.artifact_type,
        artifact_id=quote.artifact_id,
        idempotency_key=idempotency_key,
        payment_method_id=method.id,
        payment_intent_id=intent.get("id"),
        payment_status=PaymentStatus.AUTHORIZED.value,
        provider=settings.mail_provider,
        status=MailStatus.PAYMENT_AUTHORIZED.value,
        certified=certified,
        cost_cents=quote.total_cents,
        recipient_address=_address_payload(recipient),
        return_address=_address_payload(return_address),
    )
    session.add(batch)
    await session.flush()
    await record_audit(
        session,
        AuditAction.PAYMENT_AUTHORIZED,
        user_id=user.id,
        case_id=case.id,
        ip_address=ip_address,
        metadata={
            "batch_id": str(batch.id),
            "quote_id": str(quote.id),
            "amount_cents": quote.total_cents,
        },
    )
    await record_audit(
        session,
        AuditAction.MAIL_REQUESTED,
        user_id=user.id,
        case_id=case.id,
        ip_address=ip_address,
        metadata={"batch_id": str(batch.id), "artifact_type": quote.artifact_type},
    )
    return batch


async def submit_batch(session: AsyncSession, batch_id: uuid.UUID) -> MailBatch:
    batch = await session.get(MailBatch, batch_id)
    if batch is None:
        raise NotFoundError("Mail batch not found")
    if batch.status != MailStatus.PAYMENT_AUTHORIZED.value:
        return batch

    case = await session.get(Case, batch.case_id)
    if case is None:
        raise NotFoundError("Case not found")
    payment = get_payment_provider()
    provider = get_mail_provider()

    try:
        key, data = await _artifact_pdf(
            session, case, batch.artifact_type, batch.artifact_id
        )
        file_url = await get_storage().presigned_url(
            key, expires_in=settings.s3_presign_ttl_seconds
        )
        if settings.mail_provider == "lob" and not file_url:
            raise MailProviderError(
                "Live mail requires S3 storage so the PDF can be fetched securely"
            )
        result = await provider.create_letter(
            to=batch.recipient_address,
            from_address=batch.return_address,
            file_url=file_url or f"local://{key}",
            certified=batch.certified,
            metadata={"case_id": str(case.id), "batch_id": str(batch.id)},
            idempotency_key=batch.idempotency_key,
        )
    except (MailProviderError, Exception) as exc:
        # Do not capture an authorization when the mail was never accepted.
        try:
            if batch.payment_intent_id:
                await payment.cancel(batch.payment_intent_id)
            batch.payment_status = PaymentStatus.CANCELED.value
        except PaymentError:
            logger.exception("payment_cancel_after_mail_failure_failed", batch_id=str(batch.id))
        batch.status = MailStatus.FAILED.value
        batch.error = str(exc)[:2000]
        await record_audit(
            session,
            AuditAction.MAIL_SUBMISSION_FAILED,
            user_id=case.user_id,
            case_id=case.id,
            metadata={"batch_id": str(batch.id), "error": batch.error},
        )
        await session.commit()
        logger.exception("mail_submission_failed", batch_id=str(batch.id))
        raise

    batch.lob_id = result.get("id")
    batch.tracking_number = result.get("tracking_number")
    batch.status = MailStatus.SUBMITTED.value
    batch.submitted_at = datetime.now(UTC)
    batch.error = None

    try:
        # A V3 mail charge may already have captured the exact price; never
        # capture the same batch twice.
        if batch.payment_intent_id and batch.payment_status != PaymentStatus.CAPTURED.value:
            await payment.capture(batch.payment_intent_id)
        batch.payment_status = PaymentStatus.CAPTURED.value
    except PaymentError as exc:
        # The letter is already submitted. Keep the batch visible and flag it
        # for reconciliation rather than retrying and mailing twice.
        batch.payment_status = PaymentStatus.AUTHORIZED.value
        batch.error = f"Payment capture requires reconciliation: {exc}"[:2000]
        logger.exception("mail_capture_failed", batch_id=str(batch.id))

    await record_audit(
        session,
        AuditAction.MAIL_SUBMITTED,
        user_id=case.user_id,
        case_id=case.id,
        metadata={
            "batch_id": str(batch.id),
            "lob_id": batch.lob_id,
            "tracking_number": batch.tracking_number,
            "payment_status": batch.payment_status,
        },
    )
    await session.commit()
    return batch


async def get_batch(
    session: AsyncSession, case_id: uuid.UUID, batch_id: uuid.UUID, user: User
) -> MailBatch:
    case = await case_service.get_case_for_user(session, case_id, user)
    batch = await session.get(MailBatch, batch_id)
    if batch is None or batch.case_id != case.id:
        raise NotFoundError("Mail batch not found")
    return batch


async def record_webhook(
    session: AsyncSession,
    *,
    provider: str,
    event_id: str,
    payload_hash: str,
) -> WebhookEvent | None:
    existing = (
        await session.execute(
            select(WebhookEvent).where(
                WebhookEvent.provider == provider,
                WebhookEvent.provider_event_id == event_id,
            )
        )
    ).scalar_one_or_none()
    if existing is not None:
        return None
    event = WebhookEvent(
        provider=provider,
        provider_event_id=event_id,
        payload_hash=payload_hash,
        status="PROCESSED",
        processed_at=datetime.now(UTC),
    )
    session.add(event)
    return event


async def apply_lob_event(
    session: AsyncSession, payload: dict[str, Any]
) -> MailBatch | None:
    event_id = str(payload.get("event_id") or payload.get("id") or "")
    if not event_id:
        raise UnprocessableError("Lob event id is missing")
    raw = str(payload).encode()
    event = await record_webhook(
        session,
        provider="lob",
        event_id=event_id,
        payload_hash=hashlib.sha256(raw).hexdigest(),
    )
    if event is None:
        return None

    body = payload.get("body") if isinstance(payload.get("body"), dict) else payload
    lob_id = body.get("id") or payload.get("letter_id")
    batch = None
    if lob_id:
        batch = (
            await session.execute(select(MailBatch).where(MailBatch.lob_id == str(lob_id)))
        ).scalar_one_or_none()
    if batch is None:
        metadata = body.get("metadata") or {}
        batch_id = metadata.get("batch_id")
        if batch_id:
            try:
                batch = await session.get(MailBatch, uuid.UUID(str(batch_id)))
            except ValueError:
                batch = None
    if batch is None:
        return None

    event_type = str(payload.get("event_type") or body.get("status") or "").lower()
    status_map = {
        "letter.created": MailStatus.SUBMITTED,
        "letter.mailed": MailStatus.IN_TRANSIT,
        "letter.in_transit": MailStatus.IN_TRANSIT,
        "letter.in_local_area": MailStatus.IN_TRANSIT,
        "letter.delivered": MailStatus.DELIVERED,
        "letter.returned_to_sender": MailStatus.RETURNED,
        "letter.rejected": MailStatus.FAILED,
        "letter.failed": MailStatus.FAILED,
    }
    new_status = status_map.get(event_type)
    if new_status is not None:
        batch.status = new_status.value
        if new_status == MailStatus.DELIVERED:
            batch.delivered_at = datetime.now(UTC)
        if new_status == MailStatus.RETURNED:
            batch.returned_at = datetime.now(UTC)
    tracking = body.get("tracking_number")
    if tracking:
        batch.tracking_number = str(tracking)
    await record_audit(
        session,
        AuditAction.MAIL_STATUS_UPDATED,
        user_id=None,
        case_id=batch.case_id,
        metadata={
            "batch_id": str(batch.id),
            "event_id": event_id,
            "event_type": event_type,
            "status": batch.status,
        },
    )
    return batch
