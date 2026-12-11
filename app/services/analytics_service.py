"""Aggregated denial-pattern analytics.

The aggregation runs as a nightly batch into a small summary table so heavy
queries never run on the transactional request path. Normalization is
deterministic and cached in the summary; no LLM is needed at read time.
"""

from __future__ import annotations

import re
import uuid
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import delete, func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models.analytics import AnalyticsRefreshRun, DenialPattern
from app.models.case import Case
from app.models.enums import AuditAction, CaseStatus
from app.models.user import User
from app.services.audit_service import record_audit
from app.utils.logger import get_logger

logger = get_logger(__name__)

_SUFFIXES = {
    "inc",
    "incorporated",
    "llc",
    "l.l.c.",
    "ltd",
    "limited",
    "corp",
    "corporation",
    "co",
    "company",
    "holdings",
    "group",
}

_REASON_RULES: list[tuple[tuple[str, ...], str, str]] = [
    (("expired", "expiration", "past warranty"), "warranty_expired", "Warranty expired"),
    (("original box", "packaging", "package"), "improper_packaging", "Improper packaging"),
    (("physical damage", "dropped", "impact", "cracked"), "physical_damage", "Physical damage"),
    (("water damage", "liquid", "moisture"), "liquid_damage", "Liquid or water damage"),
    (("unauthorized repair", "third party", "third-party"), "unauthorized_repair", "Unauthorized repair"),
    (("normal wear", "wear and tear", "cosmetic"), "normal_wear", "Normal wear and tear"),
    (("missing part", "missing part", "not included", "missing accessory"), "missing_parts", "Missing parts"),
    (("serial number", "serial"), "serial_number", "Serial-number issue"),
    (("proof of purchase", "receipt"), "missing_proof_of_purchase", "Missing proof of purchase"),
    (("void", "voided"), "warranty_void", "Warranty voided"),
    (("not covered", "exclusion", "excluded"), "not_covered", "Not covered by policy"),
    (("misuse", "abuse", "neglect"), "misuse", "Misuse or neglect"),
    (("late", "deadline", "filing period"), "late_claim", "Late claim"),
]


def normalize_company(name: str) -> str:
    cleaned = re.sub(r"[^a-z0-9 ]+", " ", name.lower())
    words = [word for word in cleaned.split() if word not in _SUFFIXES]
    return " ".join(words).strip() or cleaned.strip()


def normalize_denial(reason: str) -> tuple[str, str]:
    lower = reason.lower()
    for needles, key, label in _REASON_RULES:
        if any(needle in lower for needle in needles):
            return key, label
    slug = re.sub(r"[^a-z0-9]+", "_", lower).strip("_")[:80]
    return (slug or "unknown", reason.strip()[:255] or "Unknown denial reason")


def _window(days: int) -> tuple[date, date]:
    end = datetime.now(UTC).date()
    return end - timedelta(days=days), end


async def refresh_patterns(
    session: AsyncSession, *, triggered_by: uuid.UUID | None = None
) -> AnalyticsRefreshRun:

    run = AnalyticsRefreshRun(
        status="RUNNING",
        started_at=datetime.now(UTC),
        rows_processed=0,
    )
    session.add(run)
    await session.flush()
    await record_audit(
        session,
        AuditAction.ANALYTICS_REFRESH_STARTED,
        user_id=triggered_by,
        metadata={"refresh_run_id": str(run.id), "window_days": settings.analytics_window_days},
    )
    await session.commit()

    window_start, window_end = _window(settings.analytics_window_days)
    try:
        rows = (
            await session.execute(
                select(
                    Case.company_name,
                    Case.item_category,
                    Case.denial_reason,
                    User.state_jurisdiction,
                    func.count(Case.id),
                    func.count(func.distinct(Case.user_id)),
                    func.coalesce(func.sum(func.coalesce(Case.claim_amount, Case.purchase_price)), 0),
                )
                .join(User, User.id == Case.user_id)
                .where(
                    Case.deleted_at.is_(None),
                    Case.company_name.is_not(None),
                    Case.denial_reason.is_not(None),
                    Case.status != CaseStatus.DRAFT.value,
                    Case.created_at >= datetime.combine(window_start, datetime.min.time(), tzinfo=UTC),
                )
                .group_by(
                    Case.company_name,
                    Case.item_category,
                    Case.denial_reason,
                    User.state_jurisdiction,
                )
            )
        ).all()

        buckets: dict[tuple[str, str, str, str], dict[str, Any]] = {}
        for company_name, category, reason, state, incidents, users, amount in rows:
            company_display = str(company_name or "").strip()
            company_key = normalize_company(company_display)
            denial_key, denial_label = normalize_denial(str(reason or ""))
            category_key = str(category or "uncategorized").strip().lower()[:100]
            state_key = str(state or "US").strip().upper()[:2]
            key = (company_key, category_key, denial_key, state_key)
            bucket = buckets.setdefault(
                key,
                {
                    "company_display": company_display,
                    "denial_label": denial_label,
                    "incident_count": 0,
                    "distinct_users": 0,
                    "total_amount": Decimal("0"),
                },
            )
            bucket["incident_count"] += int(incidents or 0)
            bucket["distinct_users"] += int(users or 0)
            bucket["total_amount"] += Decimal(str(amount or 0))

        await session.execute(
            delete(DenialPattern).where(DenialPattern.window_end == window_end)
        )

        flagged = 0
        for (company_key, category_key, denial_key, state_key), bucket in buckets.items():
            threshold = (
                bucket["distinct_users"] >= settings.analytics_min_distinct_users
                and bucket["incident_count"] >= settings.analytics_min_incidents
            )
            class_action = bucket["distinct_users"] >= settings.analytics_class_action_min_users
            if threshold:
                flagged += 1
            pattern = DenialPattern(
                company_key=company_key,
                company_display=bucket["company_display"][:255],
                item_category=category_key,
                denial_key=denial_key,
                denial_label=bucket["denial_label"][:255],
                state=state_key,
                window_start=window_start,
                window_end=window_end,
                incident_count=bucket["incident_count"],
                distinct_users=bucket["distinct_users"],
                total_amount_claimed=bucket["total_amount"],
                threshold_reached=threshold,
                class_action_candidate=class_action and threshold,
            )
            session.add(pattern)
            if class_action and threshold:
                await record_audit(
                    session,
                    AuditAction.CLASS_ACTION_CANDIDATE_FLAGGED,
                    metadata={
                        "company_key": company_key,
                        "item_category": category_key,
                        "denial_key": denial_key,
                        "state": state_key,
                        "distinct_users": bucket["distinct_users"],
                    },
                )

        run.status = "COMPLETED"
        run.finished_at = datetime.now(UTC)
        run.rows_processed = len(buckets)
        run.details = {"flagged_patterns": flagged, "window_start": str(window_start), "window_end": str(window_end)}
        await record_audit(
            session,
            AuditAction.ANALYTICS_REFRESH_COMPLETED,
            user_id=triggered_by,
            metadata={
                "refresh_run_id": str(run.id),
                "rows_processed": len(buckets),
                "flagged_patterns": flagged,
            },
        )
        await session.commit()
        logger.info("analytics_refresh_completed", rows=len(buckets), flagged=flagged)
        return run
    except Exception as exc:
        await session.rollback()
        run = await session.get(AnalyticsRefreshRun, run.id)
        if run is not None:
            run.status = "FAILED"
            run.finished_at = datetime.now(UTC)
            run.error = str(exc)[:2000]
        await record_audit(
            session,
            AuditAction.ANALYTICS_REFRESH_FAILED,
            user_id=triggered_by,
            metadata={"refresh_run_id": str(run.id) if run else None, "error": str(exc)[:500]},
        )
        await session.commit()
        logger.exception("analytics_refresh_failed")
        raise


async def bad_actors(
    session: AsyncSession,
    *,
    state: str | None = None,
    category: str | None = None,
    limit: int = 50,
) -> list[dict[str, Any]]:
    conditions = [DenialPattern.threshold_reached.is_(True)]
    if state:
        conditions.append(DenialPattern.state == state.upper())
    if category:
        conditions.append(DenialPattern.item_category == category.lower())
    rows = list(
        (
            await session.execute(
                select(DenialPattern)
                .where(*conditions)
                .order_by(
                    DenialPattern.distinct_users.desc(),
                    DenialPattern.incident_count.desc(),
                )
            )
        )
        .scalars()
        .all()
    )
    aggregated: dict[tuple[str, str, str], dict[str, Any]] = {}
    for row in rows:
        key = (row.company_key, row.state, row.item_category)
        bucket = aggregated.setdefault(
            key,
            {
                "company_key": row.company_key,
                "company_display": row.company_display,
                "state": row.state,
                "item_category": row.item_category,
                "incident_count": 0,
                "distinct_users": 0,
                "total_amount_claimed": Decimal("0"),
                "denial_reasons": [],
                "class_action_candidate": False,
            },
        )
        bucket["incident_count"] += row.incident_count
        bucket["distinct_users"] = max(bucket["distinct_users"], row.distinct_users)
        bucket["total_amount_claimed"] += row.total_amount_claimed
        bucket["denial_reasons"].append(row.denial_label)
        bucket["class_action_candidate"] = (
            bucket["class_action_candidate"] or row.class_action_candidate
        )
    result = sorted(
        aggregated.values(),
        key=lambda item: (item["distinct_users"], item["incident_count"]),
        reverse=True,
    )
    for item in result:
        item["denial_reasons"] = sorted(set(item["denial_reasons"]))
    return result[:limit]


async def patterns_for_company(
    session: AsyncSession, company: str, *, state: str | None = None
) -> list[DenialPattern]:
    company_key = normalize_company(company)
    conditions = [
        DenialPattern.company_key == company_key,
        DenialPattern.threshold_reached.is_(True),
    ]
    if state:
        conditions.append(DenialPattern.state == state.upper())
    return list(
        (
            await session.execute(
                select(DenialPattern)
                .where(*conditions)
                .order_by(DenialPattern.incident_count.desc())
            )
        )
        .scalars()
        .all()
    )


def _dialect_name(session: AsyncSession) -> str:
    try:
        return session.get_bind().dialect.name
    except Exception:  # pragma: no cover - defensive
        return "sqlite"


def analytics_backend(session: AsyncSession) -> str:
    """Which aggregation path this database uses."""

    return "materialized_view" if _dialect_name(session) == "postgresql" else "app_aggregation"


def _safe_view_name(name: str) -> str:
    if not re.fullmatch(r"[a-z_][a-z0-9_]*", name):
        raise ValueError(f"Unsafe materialized view name: {name}")
    return name


async def refresh_materialized_views(
    session: AsyncSession, *, triggered_by: uuid.UUID | None = None
) -> dict[str, Any]:
    """REFRESH MATERIALIZED VIEW CONCURRENTLY on PostgreSQL.

    SQLite (tests, local development) has no materialized views, so it falls
    back to the application-level summary table and reports that mode.
    """

    if _dialect_name(session) != "postgresql":
        run = await refresh_patterns(session, triggered_by=triggered_by)
        return {
            "mode": "app_aggregation",
            "views": [],
            "rows_processed": run.rows_processed,
            "refresh_run_id": str(run.id),
        }

    views = [
        _safe_view_name(settings.materialized_denial_patterns_view),
        _safe_view_name(settings.materialized_company_leaderboard_view),
    ]
    counts: dict[str, int] = {}
    for view in views:
        # CONCURRENTLY keeps readers unblocked but needs the unique indexes
        # created in migration 0003.
        await session.execute(text(f"REFRESH MATERIALIZED VIEW CONCURRENTLY {view}"))
        counts[view] = int(
            (await session.execute(text(f"SELECT COUNT(*) FROM {view}"))).scalar_one()
        )

    await record_audit(
        session,
        AuditAction.ANALYTICS_VIEWS_REFRESHED,
        user_id=triggered_by,
        metadata={"views": counts, "mode": "materialized_view"},
    )
    await session.commit()
    logger.info("materialized_views_refreshed", views=counts)
    return {
        "mode": "materialized_view",
        "views": views,
        "rows_processed": sum(counts.values()),
        "counts": counts,
    }


async def materialized_patterns(
    session: AsyncSession,
    *,
    company: str | None = None,
    state: str | None = None,
    min_incidents: int = 1,
    limit: int = 50,
) -> list[dict[str, Any]]:
    """Read denial patterns from the materialized view (millisecond lookups)."""

    if _dialect_name(session) != "postgresql":
        return await _patterns_from_table(
            session, company=company, state=state, min_incidents=min_incidents, limit=limit
        )

    view = _safe_view_name(settings.materialized_denial_patterns_view)
    conditions = ["incident_count >= :min_incidents"]
    params: dict[str, Any] = {"min_incidents": min_incidents, "limit": limit}
    if company:
        conditions.append("company_name ILIKE :company")
        params["company"] = f"%{company.strip()}%"
    if state:
        conditions.append("state = :state")
        params["state"] = state.upper()[:2]
    query = text(
        f"SELECT company_name, item_category, denial_reason_normalized, state, "
        f"incident_count, distinct_users, total_amount_claimed, last_updated "
        f"FROM {view} WHERE {' AND '.join(conditions)} "
        "ORDER BY incident_count DESC, distinct_users DESC LIMIT :limit"
    )
    rows = (await session.execute(query, params)).mappings().all()
    return [dict(row) for row in rows]


async def materialized_company_leaderboard(
    session: AsyncSession,
    *,
    state: str | None = None,
    min_incidents: int = 1,
    limit: int = 50,
) -> list[dict[str, Any]]:
    if _dialect_name(session) != "postgresql":
        return await _leaderboard_from_table(
            session, state=state, min_incidents=min_incidents, limit=limit
        )

    view = _safe_view_name(settings.materialized_company_leaderboard_view)
    conditions = ["incident_count >= :min_incidents"]
    params: dict[str, Any] = {"min_incidents": min_incidents, "limit": limit}
    if state:
        conditions.append("state = :state")
        params["state"] = state.upper()[:2]
    query = text(
        f"SELECT company_name, state, incident_count, distinct_users, "
        f"total_amount_claimed, last_updated FROM {view} "
        f"WHERE {' AND '.join(conditions)} "
        "ORDER BY incident_count DESC, distinct_users DESC LIMIT :limit"
    )
    rows = (await session.execute(query, params)).mappings().all()
    return [dict(row) for row in rows]


async def _patterns_from_table(
    session: AsyncSession,
    *,
    company: str | None,
    state: str | None,
    min_incidents: int,
    limit: int,
) -> list[dict[str, Any]]:
    conditions = [DenialPattern.incident_count >= min_incidents]
    if company:
        conditions.append(DenialPattern.company_display.ilike(f"%{company.strip()}%"))
    if state:
        conditions.append(DenialPattern.state == state.upper()[:2])
    rows = (
        (
            await session.execute(
                select(DenialPattern)
                .where(*conditions)
                .order_by(DenialPattern.incident_count.desc())
                .limit(limit)
            )
        )
        .scalars()
        .all()
    )
    return [
        {
            "company_name": row.company_display,
            "item_category": row.item_category,
            "denial_reason_normalized": row.denial_key,
            "state": row.state,
            "incident_count": row.incident_count,
            "distinct_users": row.distinct_users,
            "total_amount_claimed": row.total_amount_claimed,
            "last_updated": row.window_end,
        }
        for row in rows
    ]


async def _leaderboard_from_table(
    session: AsyncSession,
    *,
    state: str | None,
    min_incidents: int,
    limit: int,
) -> list[dict[str, Any]]:
    rows = await bad_actors(session, state=state, limit=limit)
    return [
        {
            "company_name": item["company_display"],
            "state": item["state"],
            "incident_count": item["incident_count"],
            "distinct_users": item["distinct_users"],
            "total_amount_claimed": item["total_amount_claimed"],
            "last_updated": None,
        }
        for item in rows
        if item["incident_count"] >= min_incidents
    ]


async def latest_refresh(session: AsyncSession) -> AnalyticsRefreshRun | None:
    return (
        await session.execute(
            select(AnalyticsRefreshRun)
            .order_by(AnalyticsRefreshRun.started_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
