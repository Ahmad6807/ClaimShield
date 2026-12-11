"""Audit trail writes.

Audit records are part of the legal-defensibility story: every meaningful
action goes through this module. Callers own the transaction boundary.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from enum import Enum
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.audit_log import AuditLog
from app.models.enums import AuditAction


def _jsonable(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(k): _jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(v) for v in value]
    if isinstance(value, (uuid.UUID, Decimal, date, datetime)):
        return str(value)
    if isinstance(value, Enum):
        return value.value
    return value


async def record_audit(
    session: AsyncSession,
    action: AuditAction | str,
    *,
    user_id: uuid.UUID | None = None,
    case_id: uuid.UUID | None = None,
    ip_address: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> AuditLog:
    log = AuditLog(
        user_id=user_id,
        case_id=case_id,
        action=str(action),
        details=_jsonable(metadata) if metadata else None,
        ip_address=ip_address,
    )
    session.add(log)
    return log


async def log_audit(
    session: AsyncSession,
    *,
    user_id: uuid.UUID | None = None,
    action: AuditAction | str,
    resource_type: str | None = None,
    resource_id: uuid.UUID | None = None,
    details: dict[str, Any] | None = None,
    ip_address: str | None = None,
    case_id: uuid.UUID | None = None,
) -> AuditLog:
    metadata = dict(details or {})
    if resource_type is not None:
        metadata.setdefault("resource_type", resource_type)
    if resource_id is not None:
        metadata.setdefault("resource_id", str(resource_id))
    if case_id is None and resource_type == "case" and resource_id is not None:
        case_id = resource_id
    return await record_audit(
        session,
        action=action,
        user_id=user_id,
        case_id=case_id,
        ip_address=ip_address,
        metadata=metadata if metadata else None,
    )
