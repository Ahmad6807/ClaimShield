"""FastAPI application entry point."""

from __future__ import annotations

import time
import uuid
from collections import defaultdict, deque
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app import __version__
from app.api.health import router as health_router
from app.api.v1.router import api_router
from app.api.v2.router import api_router as api_v2_router
from app.api.v3.router import api_router as api_v3_router
from app.api.v4.router import api_router as api_v4_router
from app.config import settings
from app.database import dispose_engine
from app.redis_client import close_redis, redis_rate_limit_hit
from app.services.storage_service import get_storage
from app.utils.errors import register_exception_handlers
from app.utils.logger import configure_logging, get_logger

configure_logging()
logger = get_logger(__name__)


def _init_sentry() -> None:
    if not settings.sentry_dsn:
        return
    try:
        import sentry_sdk

        sentry_sdk.init(
            dsn=settings.sentry_dsn,
            environment=settings.environment,
            traces_sample_rate=0.1,
        )
        logger.info("sentry_initialized")
    except ImportError:  # pragma: no cover - optional dependency
        logger.warning("sentry_dsn_configured_but_package_missing")


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    # Validate storage configuration early (creates the local upload dir).
    get_storage()
    _init_sentry()
    logger.info(
        "application_started",
        environment=settings.environment,
        task_mode=settings.task_mode,
        storage_backend=settings.storage_backend,
        ocr_provider=settings.ocr_provider,
        llm_provider=settings.llm_provider,
        payment_provider=settings.payment_provider,
        mail_provider=settings.mail_provider,
        s3_presign_ttl_seconds=settings.s3_presign_ttl_seconds,
        analytics_use_materialized_views=settings.analytics_use_materialized_views,
    )
    yield
    await close_redis()
    await dispose_engine()
    logger.info("application_stopped")


app = FastAPI(
    title=settings.app_name,
    version=__version__,
    description=(
        "Consumer warranty claim backend: authenticated cases, document OCR "
        "with PII redaction, audit logging, and RAG-assisted demand letters."
    ),
    lifespan=lifespan,
    docs_url="/docs" if not settings.is_production else None,
    redoc_url="/redoc" if not settings.is_production else None,
    openapi_url="/openapi.json" if not settings.is_production else None,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-Request-ID", "Idempotency-Key"],
    expose_headers=["X-Request-ID"],
)


@app.middleware("http")
async def request_context(request: Request, call_next):
    request_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex
    structlog.contextvars.bind_contextvars(
        request_id=request_id,
        method=request.method,
        path=request.url.path,
    )
    started = time.perf_counter()
    try:
        response = await call_next(request)
    finally:
        structlog.contextvars.clear_contextvars()
    duration_ms = round((time.perf_counter() - started) * 1000, 2)
    response.headers["X-Request-ID"] = request_id
    logger.info(
        "request_completed",
        status_code=response.status_code,
        duration_ms=duration_ms,
        request_id=request_id,
    )
    return response


_rate_limit_buckets: dict[str, deque[float]] = defaultdict(deque)
_MAX_RATE_LIMIT_BUCKETS = 10_000
# Paths that spend shared resources or are common abuse targets.
_RATE_LIMIT_SEGMENTS = (
    "generate",
    "negotiation",
    "efile",
    "/auth/login",
    "/auth/register",
    "/documents",
    "/responses",
    "/b2b",
    "/class-actions",
)


def _local_rate_limit_hit(key: str, limit: int, window_seconds: int) -> bool:
    """In-process fixed-window limiter used when Redis is disabled."""
    now = time.time()
    if len(_rate_limit_buckets) > _MAX_RATE_LIMIT_BUCKETS:
        stale = [
            name
            for name, bucket in _rate_limit_buckets.items()
            if not bucket or now - bucket[-1] > window_seconds
        ]
        for name in stale:
            _rate_limit_buckets.pop(name, None)
    bucket = _rate_limit_buckets[key]
    while bucket and now - bucket[0] > window_seconds:
        bucket.popleft()
    if len(bucket) >= limit:
        return False
    bucket.append(now)
    return True


@app.middleware("http")
async def rate_limit_middleware(request: Request, call_next):
    if not settings.rate_limit_enabled or settings.is_test:
        return await call_next(request)
    path = request.url.path
    if not any(segment in path for segment in _RATE_LIMIT_SEGMENTS):
        return await call_next(request)
    client_host = request.client.host if request.client else "unknown"
    key = f"{client_host}:{request.method}:{path}"
    window = 60
    allowed = await redis_rate_limit_hit(
        key, settings.rate_limit_per_minute, window
    )
    if allowed is None:
        allowed = _local_rate_limit_hit(
            key, settings.rate_limit_per_minute, window
        )
    if not allowed:
        return JSONResponse(
            status_code=429,
            headers={"Retry-After": str(window)},
            content={
                "error": {
                    "code": "too_many_requests",
                    "message": "Rate limit exceeded. Try again later.",
                    "details": {},
                }
            },
        )
    return await call_next(request)


@app.middleware("http")
async def security_headers_middleware(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault(
        "Permissions-Policy", "camera=(), microphone=(), geolocation=()"
    )
    response.headers.setdefault("X-XSS-Protection", "0")
    if settings.is_production:
        response.headers.setdefault(
            "Strict-Transport-Security", "max-age=31536000; includeSubDomains"
        )
    if "/auth/" in request.url.path or request.url.path.startswith("/api"):
        response.headers.setdefault("Cache-Control", "no-store")
    return response


@app.middleware("http")
async def csrf_origin_middleware(request: Request, call_next):
    if request.method in {"POST", "PUT", "PATCH", "DELETE"}:
        origin = request.headers.get("origin")
        if origin and origin not in settings.cors_origin_list:
            return JSONResponse(
                status_code=403,
                content={
                    "error": {
                        "code": "forbidden",
                        "message": "Origin not allowed.",
                        "details": {},
                    }
                },
            )
    return await call_next(request)


register_exception_handlers(app)
app.include_router(health_router)
app.include_router(api_router, prefix=settings.api_v1_prefix)
app.include_router(api_v2_router, prefix=settings.api_v2_prefix)
app.include_router(api_v3_router, prefix=settings.api_v3_prefix)
app.include_router(api_v4_router, prefix=settings.api_v4_prefix)
