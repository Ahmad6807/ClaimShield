"""Autonomous email negotiation agent (V4).

A small in-house state machine mirrors the LangGraph workflow described in
the PRD: Classifier -> Strategy -> Drafting -> Guardrail. Each node is a
pure-ish function so it can be tested independently.
"""

from __future__ import annotations

import html
import re
import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.integrations.ses_client import parse_inbound_email
from app.models.case import Case
from app.models.enums import AuditAction, EmailClassification, NegotiationState
from app.models.negotiation import EmailMessage, EmailThread
from app.services.audit_service import log_audit
from app.utils.errors import ForbiddenError, NotFoundError, UnprocessableError
from app.utils.logger import get_logger

logger = get_logger(__name__)

DISCLOSURE = settings.negotiation_disclosure_footer


def provision_email(case_id: uuid.UUID) -> str:
    short = str(case_id).split("-")[0]
    return f"case-{short}@{settings.claimshield_email_domain}"


def _classify(body: str) -> str:
    text = (body or "").lower()
    if any(w in text for w in ("accept", "approved", "we will refund", "full refund")):
        return EmailClassification.ACCEPTANCE.value
    if any(w in text for w in ("offer", "settle for", "we can provide", "partial")):
        return EmailClassification.LOWBALL.value
    if any(w in text for w in ("deny", "denied", "not covered", "warranty expired")):
        return EmailClassification.FULL_DENIAL.value
    if any(w in text for w in ("need more", "provide", "documentation", "information")):
        return EmailClassification.MIXED.value
    return EmailClassification.STALL.value


def _strategy(classification: str, claim_amount: Any) -> str:
    if classification == EmailClassification.ACCEPTANCE.value:
        return "Accept the offer and close the case."
    if classification == EmailClassification.LOWBALL.value:
        return "Counter with at least 80% of the claim amount; cite warranty terms."
    if classification == EmailClassification.FULL_DENIAL.value:
        return "Push back with denial-pattern evidence and demand escalation."
    if classification == EmailClassification.STALL.value:
        return "Set a firm deadline and threaten small-claims filing."
    return "Request the missing information and keep the thread open."


def _draft(classification: str, strategy: str, case: Case) -> str:
    claim = case.claim_amount
    amount_str = f"${claim}" if claim is not None else "the full claim amount"
    base = (
        f"Thank you for your response. Based on our review, we request resolution "
        f"of {amount_str} for {case.item_description or 'the item'}. {strategy} "
        f"Please confirm within 10 business days."
    )
    return base + f"\n\n{DISCLOSURE}"


def _needs_approval(draft: str, classification: str) -> bool:
    text = draft.lower()
    if "settle" in text or "agree" in text:
        return True
    if re.search(r"\$\d", draft):
        return True
    if classification in (EmailClassification.LOWBALL.value, EmailClassification.ACCEPTANCE.value):
        return True
    return False


async def _deliver_outbound(
    case_id: uuid.UUID,
    to_email: str | None,
    subject: str | None,
    body: str,
) -> bool:
    """Send an approved or automatic negotiation email when configured.

    Without SENDGRID_API_KEY (local/stub mode), or without a company contact
    email on the case, the message stays in the thread only. A send failure is
    logged and never raises, because the thread state is already committed.
    """
    if not to_email:
        logger.info("negotiation_email_skipped_no_recipient", case_id=str(case_id))
        return False
    if not settings.sendgrid_api_key:
        logger.info("negotiation_email_stub", case_id=str(case_id))
        return False

    from app.integrations.sendgrid_email import SendGridClient

    try:
        await SendGridClient().send_email(
            to_email=to_email,
            subject=subject or "Your warranty claim",
            html=f"<p>{html.escape(body)}</p>",
            text=body,
        )
        logger.info("negotiation_email_sent", case_id=str(case_id))
        return True
    except Exception as exc:
        logger.warning(
            "negotiation_email_failed", case_id=str(case_id), error=str(exc)
        )
        return False


async def start_negotiation(
    session: AsyncSession,
    *,
    case_id: uuid.UUID,
    user_id: uuid.UUID,
    guardrails: dict[str, Any] | None = None,
) -> EmailThread:
    case = await session.get(Case, case_id)
    if case is None or case.deleted_at is not None:
        raise NotFoundError("Case not found")
    if case.user_id != user_id:
        raise ForbiddenError("Not your case")

    existing = (
        await session.execute(
            select(EmailThread).where(EmailThread.case_id == case_id)
        )
    ).scalar_one_or_none()
    if existing is not None:
        return existing

    thread = EmailThread(
        case_id=case_id,
        claimshield_email=provision_email(case_id),
        current_state=NegotiationState.AWAITING_REPLY.value,
        guardrails=guardrails or {"min_accept_pct": 0.8},
    )
    session.add(thread)
    await session.flush()
    await log_audit(
        session,
        user_id=user_id,
        action=AuditAction.NEGOTIATION_STARTED,
        resource_type="case",
        resource_id=case_id,
        details={"thread_id": str(thread.id), "email": thread.claimshield_email},
    )
    await session.commit()
    await session.refresh(thread)
    return thread


async def process_inbound(
    session: AsyncSession,
    *,
    thread_id: uuid.UUID,
    inbound: dict[str, Any],
) -> EmailMessage:
    thread = await session.get(EmailThread, thread_id)
    if thread is None:
        raise NotFoundError("Thread not found")
    case = await session.get(Case, thread.case_id)
    if case is None:
        raise NotFoundError("Case not found")
    case_id = case.id
    to_email = case.company_contact_email

    parsed = parse_inbound_email(inbound)
    inbound_msg = EmailMessage(
        thread_id=thread.id,
        direction="INBOUND",
        sender=parsed.get("sender"),
        subject=parsed.get("subject"),
        body_text=parsed.get("body_text"),
    )
    session.add(inbound_msg)
    await session.flush()

    classification = _classify(parsed.get("body_text") or "")
    inbound_msg.ai_classification = classification

    strategy = _strategy(classification, case.claim_amount)
    draft = _draft(classification, strategy, case)
    needs_approval = _needs_approval(draft, classification)

    thread.last_ai_action = f"classified={classification}; strategy={strategy}"
    if needs_approval:
        thread.current_state = NegotiationState.USER_APPROVAL_NEEDED.value
    elif classification == EmailClassification.ACCEPTANCE.value:
        thread.current_state = NegotiationState.SETTLED.value
        thread.settled_amount_cents = int(case.claim_amount * 100) if case.claim_amount else None
    else:
        thread.current_state = NegotiationState.NEGOTIATING.value

    outbound = EmailMessage(
        thread_id=thread.id,
        direction="OUTBOUND",
        sender=thread.claimshield_email,
        subject=f"Re: {parsed.get('subject') or ''}",
        body_text=draft,
        ai_draft=draft,
        ai_classification=classification,
        requires_user_approval=needs_approval,
    )
    session.add(outbound)
    await session.flush()

    await log_audit(
        session,
        user_id=case.user_id,
        action=AuditAction.NEGOTIATION_MESSAGE_CLASSIFIED,
        resource_type="email_thread",
        resource_id=thread.id,
        details={"classification": classification, "needs_approval": needs_approval},
    )
    if needs_approval:
        await log_audit(
            session,
            user_id=case.user_id,
            action=AuditAction.NEGOTIATION_USER_APPROVAL_REQUESTED,
            resource_type="email_thread",
            resource_id=thread.id,
            details={"message_id": str(outbound.id)},
        )
    await session.commit()
    await session.refresh(outbound)
    if not needs_approval:
        await _deliver_outbound(case_id, to_email, outbound.subject, draft)
    return outbound


async def approve_reply(
    session: AsyncSession,
    *,
    thread_id: uuid.UUID,
    message_id: uuid.UUID,
    user_id: uuid.UUID,
) -> EmailMessage:
    thread = await session.get(EmailThread, thread_id)
    if thread is None:
        raise NotFoundError("Thread not found")
    case = await session.get(Case, thread.case_id)
    if case is None or case.user_id != user_id:
        raise ForbiddenError("Not your case")

    msg = await session.get(EmailMessage, message_id)
    if msg is None or msg.thread_id != thread.id:
        raise NotFoundError("Message not found")
    if msg.direction != "OUTBOUND":
        raise UnprocessableError("Only outbound drafts can be approved")
    if not msg.requires_user_approval:
        return msg

    case_id = case.id
    to_email = case.company_contact_email
    msg.requires_user_approval = False
    msg.approved_at = datetime.now(UTC)
    thread.current_state = NegotiationState.NEGOTIATING.value
    thread.last_ai_action = f"approved={message_id}"

    await log_audit(
        session,
        user_id=user_id,
        action=AuditAction.NEGOTIATION_REPLY_DRAFTED,
        resource_type="email_thread",
        resource_id=thread.id,
        details={"message_id": str(message_id)},
    )
    await session.commit()
    await session.refresh(msg)
    await _deliver_outbound(
        case_id, to_email, msg.subject, msg.body_text or msg.ai_draft or ""
    )
    return msg


async def get_thread_for_case(session: AsyncSession, case_id: uuid.UUID) -> EmailThread | None:
    return (
        await session.execute(select(EmailThread).where(EmailThread.case_id == case_id))
    ).scalar_one_or_none()


async def list_messages(session: AsyncSession, thread_id: uuid.UUID) -> list[EmailMessage]:
    rows = (
        await session.execute(
            select(EmailMessage)
            .where(EmailMessage.thread_id == thread_id)
            .order_by(EmailMessage.created_at.asc())
        )
    ).scalars().all()
    return list(rows)
