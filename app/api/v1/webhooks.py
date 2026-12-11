"""External integration webhooks."""

from __future__ import annotations

import hmac
import uuid
from typing import Any

from fastapi import APIRouter, Body, Depends, Header, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import client_ip
from app.config import settings
from app.database import get_db
from app.models.case import Case
from app.models.enums import AuditAction, CaseStatus
from app.services import case_service
from app.services.audit_service import record_audit
from app.utils.errors import UnauthorizedError
from app.utils.logger import get_logger

logger = get_logger(__name__)
router = APIRouter(prefix="/webhooks", tags=["webhooks"])


def _verify_shared_secret(secret: str | None) -> None:
    if not secret or not hmac.compare_digest(secret, settings.webhook_secret):
        raise UnauthorizedError("Invalid webhook secret")


def _find_custom_field(payload: Any, name: str) -> str | None:
    """Recursively locate a text custom field in a DocuSign Connect payload."""

    if isinstance(payload, dict):
        for key in ("textCustomFields", "listCustomFields"):
            fields = payload.get(key)
            if isinstance(fields, list):
                for field in fields:
                    if isinstance(field, dict) and field.get("name") == name:
                        value = field.get("value")
                        if value:
                            return str(value)
        for value in payload.values():
            found = _find_custom_field(value, name)
            if found:
                return found
    elif isinstance(payload, list):
        for item in payload:
            found = _find_custom_field(item, name)
            if found:
                return found
    return None


def _extract_case_id(payload: dict[str, Any]) -> uuid.UUID | None:
    raw = _find_custom_field(payload, "caseId") or payload.get("caseId") or payload.get("case_id")
    if not raw:
        data = payload.get("data")
        if isinstance(data, dict):
            raw = data.get("caseId") or data.get("case_id")
    if not raw:
        return None
    try:
        return uuid.UUID(str(raw))
    except ValueError:
        return None


def _extract_envelope(payload: dict[str, Any]) -> tuple[str | None, str | None]:
    data = payload.get("data") if isinstance(payload.get("data"), dict) else payload
    envelope_summary = data.get("envelopeSummary") if isinstance(data, dict) else None
    source = envelope_summary if isinstance(envelope_summary, dict) else data
    envelope_id = None
    status = None
    if isinstance(source, dict):
        envelope_id = source.get("envelopeId") or source.get("envelope_id")
        status = source.get("status")
    if not status:
        status = payload.get("event") or data.get("status") if isinstance(data, dict) else None
    return (
        str(envelope_id) if envelope_id else None,
        str(status).lower() if status else None,
    )


@router.post("/docusign")
async def docusign_webhook(
    request: Request,
    payload: dict[str, Any] = Body(...),
    x_webhook_secret: str | None = Header(default=None),
    session: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Handle a simplified DocuSign Connect completion event.

    Production deployments should also validate DocuSign's HMAC signature or
    mTLS, in addition to the shared secret.
    """

    _verify_shared_secret(x_webhook_secret)
    envelope_id, status = _extract_envelope(payload)
    case_id = _extract_case_id(payload)
    completed = status in {"completed", "envelope-completed", "signed"}

    case = await session.get(Case, case_id) if case_id else None
    if case is not None and case.deleted_at is not None:
        case = None

    await record_audit(
        session,
        AuditAction.WEBHOOK_DOCUSIGN_RECEIVED,
        user_id=case.user_id if case else None,
        case_id=case.id if case else None,
        ip_address=client_ip(request),
        metadata={
            "envelope_id": envelope_id,
            "status": status,
            "matched_case": case is not None,
        },
    )

    transitioned = False
    if case is not None and completed:
        current = CaseStatus(case.status)
        if current == CaseStatus.READY_FOR_REVIEW:
            await case_service.transition_case(
                session,
                case,
                CaseStatus.SIGNED,
                actor_id=None,
                ip_address=client_ip(request),
                note=f"DocuSign envelope {envelope_id or 'unknown'} completed",
                enforce_user_rules=False,
            )
            transitioned = True

    await session.commit()
    return {
        "received": True,
        "case_id": str(case.id) if case else None,
        "transitioned": transitioned,
    }


@router.post("/sendgrid")
async def sendgrid_webhook(
    request: Request,
    events: list[dict[str, Any]] = Body(...),
    x_webhook_secret: str | None = Header(default=None),
    session: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Record SendGrid delivery events.

    SendGrid's signed event webhook can replace the shared secret with ECDSA
    verification once the signing key is configured.
    """

    _verify_shared_secret(x_webhook_secret)
    event_types = sorted({str(event.get("event")) for event in events if event.get("event")})
    await record_audit(
        session,
        AuditAction.WEBHOOK_EMAIL_RECEIVED,
        ip_address=client_ip(request),
        metadata={"event_count": len(events), "event_types": event_types},
    )
    await session.commit()
    logger.info("sendgrid_events_received", count=len(events), event_types=event_types)
    return {"received": True, "events": len(events)}
