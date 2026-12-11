from __future__ import annotations

import os
import shutil
from pathlib import Path

import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete

TEST_ROOT = Path(__file__).parent / "_tmp"
TEST_ROOT.mkdir(parents=True, exist_ok=True)
# Start each run with a clean schema and storage directory; the suite creates
# tables with SQLAlchemy metadata rather than running Alembic.
(TEST_ROOT / "test.db").unlink(missing_ok=True)
shutil.rmtree(TEST_ROOT / "uploads", ignore_errors=True)
(TEST_ROOT / "uploads").mkdir(parents=True, exist_ok=True)

os.environ.update(
    {
        "ENVIRONMENT": "test",
        "DEBUG": "false",
        "DATABASE_URL": "sqlite+aiosqlite:///./tests/_tmp/test.db",
        "REDIS_ENABLED": "false",
        "TASK_MODE": "local",
        "STORAGE_BACKEND": "local",
        "LOCAL_STORAGE_DIR": str(TEST_ROOT / "uploads"),
        "OCR_PROVIDER": "local",
        "LLM_PROVIDER": "stub",
        "SECRET_KEY": "test-secret-key-that-is-at-least-32-bytes-long",
        "WEBHOOK_SECRET": "test-webhook-secret-that-is-long-enough",
        "MAX_UPLOAD_SIZE_MB": "2",
        "LOG_LEVEL": "WARNING",
    }
)

from app.database import Base, AsyncSessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models import (  # noqa: E402
    AnalyticsRefreshRun,
    AuditLog,
    Case,
    ClassActionLead,
    CompanyResponse,
    CourtEligibilityRule,
    CourtFormTemplate,
    CourtFormVersion,
    DenialPattern,
    DenialReasonTaxonomy,
    Document,
    EFilingSubmission,
    EmailMessage,
    EmailThread,
    GeneratedCourtForm,
    GeneratedLetter,
    LegalKnowledge,
    MailBatch,
    Organization,
    MailCharge,
    MailQuote,
    PaymentMethod,
    ResponseAnalysis,
    StripeCustomer,
    User,
    UserAddress,
    WebhookEvent,
)

from tests.utils import login_user  # noqa: E402


@pytest_asyncio.fixture(autouse=True)
async def clean_database():
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    async with AsyncSessionLocal() as session:
        # FK-safe order; audit rows reference users and cases.
        for model in (
            AuditLog,
            ClassActionLead,
            EFilingSubmission,
            EmailMessage,
            EmailThread,
            ResponseAnalysis,
            CompanyResponse,
            GeneratedCourtForm,
            CourtFormVersion,
            CourtFormTemplate,
            CourtEligibilityRule,
            MailCharge,
            MailBatch,
            MailQuote,
            PaymentMethod,
            UserAddress,
            Document,
            GeneratedLetter,
            DenialPattern,
            AnalyticsRefreshRun,
            DenialReasonTaxonomy,
            WebhookEvent,
            StripeCustomer,
            Case,
            LegalKnowledge,
            Organization,
            User,
        ):
            await session.execute(delete(model))
        await session.commit()
    yield


@pytest_asyncio.fixture
async def client():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as async_client:
        yield async_client


@pytest_asyncio.fixture
async def auth_headers(client):
    return await login_user(client, "alice@example.com", full_name="Alice Example")


@pytest_asyncio.fixture
async def second_auth_headers(client):
    return await login_user(client, "bob@example.com", full_name="Bob Example")
