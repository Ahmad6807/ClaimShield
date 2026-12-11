from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select

from app.config import settings
from app.database import AsyncSessionLocal
from app.models import AuditLog, Case, Document, User
from app.services.storage_service import get_storage
from app.tasks.cleanup_tasks import purge_expired_data
from app.utils.errors import NotFoundError
from app.utils.security import hash_password


async def test_purge_expired_cases_documents_and_audits(monkeypatch):
    monkeypatch.setattr(settings, "soft_delete_retention_days", 30)
    monkeypatch.setattr(settings, "audit_retention_days", 30)

    old = datetime.now(UTC) - timedelta(days=45)
    key_case = f"cases/{uuid.uuid4()}/expired.txt"
    key_orphan = f"cases/{uuid.uuid4()}/orphan.txt"
    storage = get_storage()
    await storage.save(key_case, b"case file", "text/plain")
    await storage.save(key_orphan, b"orphan file", "text/plain")

    async with AsyncSessionLocal() as session:
        user = User(
            email=f"cleanup-{uuid.uuid4()}@example.com",
            password_hash=hash_password("password123"),
            role="USER",
            token_version=0,
        )
        session.add(user)
        await session.flush()

        case = Case(
            user_id=user.id,
            status="CLOSED",
            item_description="Expired case",
            company_name="Acme",
            deleted_at=old,
        )
        session.add(case)
        await session.flush()

        session.add(
            Document(
                case_id=case.id,
                document_type="RECEIPT",
                s3_url=f"local://{key_case}",
                s3_key=key_case,
                file_name="expired.txt",
                mime_type="text/plain",
                is_processed=True,
            )
        )

        live_case = Case(
            user_id=user.id,
            status="DRAFT",
            item_description="Live case",
            company_name="Acme",
        )
        session.add(live_case)
        await session.flush()

        orphan = Document(
            case_id=live_case.id,
            document_type="RECEIPT",
            s3_url=f"local://{key_orphan}",
            s3_key=key_orphan,
            file_name="orphan.txt",
            mime_type="text/plain",
            is_processed=True,
            deleted_at=old,
        )
        session.add(orphan)

        old_audit = AuditLog(
            user_id=user.id,
            action="USER_LOGIN",
            created_at=old,
            updated_at=old,
        )
        session.add(old_audit)
        await session.commit()

        case_id = case.id
        orphan_id = orphan.id
        live_case_id = live_case.id
        old_audit_id = old_audit.id

        counts = await purge_expired_data(session)

    assert counts["cases_removed"] == 1
    assert counts["documents_removed"] == 2
    assert counts["audit_logs_removed"] >= 1

    with pytest.raises(NotFoundError):
        await storage.load(key_case)
    with pytest.raises(NotFoundError):
        await storage.load(key_orphan)

    async with AsyncSessionLocal() as session:
        assert await session.get(Case, case_id) is None
        assert await session.get(Case, live_case_id) is not None
        assert await session.get(Document, orphan_id) is None
        assert await session.get(AuditLog, old_audit_id) is None

        purge_logs = (
            (
                await session.execute(
                    select(AuditLog).where(
                        AuditLog.action == "DATA_RETENTION_PURGE"
                    )
                )
            )
            .scalars()
            .all()
        )
        assert purge_logs


async def test_legal_hold_blocks_retention_purge(monkeypatch):
    monkeypatch.setattr(settings, "soft_delete_retention_days", 30)
    old = datetime.now(UTC) - timedelta(days=45)

    async with AsyncSessionLocal() as session:
        user = User(
            email=f"hold-{uuid.uuid4()}@example.com",
            password_hash=hash_password("password123"),
            role="USER",
            token_version=0,
        )
        session.add(user)
        await session.flush()
        case = Case(
            user_id=user.id,
            status="CLOSED",
            item_description="Held case",
            company_name="Acme",
            deleted_at=old,
            legal_hold=True,
        )
        session.add(case)
        await session.commit()
        case_id = case.id

        counts = await purge_expired_data(session)

    assert counts["cases_removed"] == 0
    assert counts["cases_held"] == 1
    async with AsyncSessionLocal() as session:
        assert await session.get(Case, case_id) is not None
