"""Application configuration.

All runtime configuration is environment-driven so the same image can run in
development, test, and production. See `.env.example` for the full contract.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_SECRET_KEY = "dev-only-secret-change-me-before-deploying"
DEFAULT_WEBHOOK_SECRET = "dev-only-webhook-secret-change-me"

Environment = Literal["development", "test", "production"]
TaskMode = Literal["local", "celery"]
StorageBackend = Literal["local", "s3"]
OCRProvider = Literal["local", "textract"]
LLMProvider = Literal["stub", "openai", "anthropic"]
PaymentProvider = Literal["stub", "stripe"]
MailProvider = Literal["stub", "lob"]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # --- Application -----------------------------------------------------
    app_name: str = "ClaimShield AI"
    environment: Environment = "development"
    debug: bool = False
    api_v1_prefix: str = "/api/v1"
    api_v2_prefix: str = "/api/v2"
    api_v3_prefix: str = "/api/v3"
    api_v4_prefix: str = "/api/v4"
    cors_origins: str = "http://localhost:3000,http://localhost:5173"
    log_level: str = "INFO"
    sentry_dsn: str | None = None

    # --- Security --------------------------------------------------------
    secret_key: str = DEFAULT_SECRET_KEY
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = Field(default=30, ge=1)
    refresh_token_expire_days: int = Field(default=7, ge=1)
    webhook_secret: str = DEFAULT_WEBHOOK_SECRET

    # --- Database --------------------------------------------------------
    database_url: str = (
        "postgresql+psycopg://claimshield:claimshield@localhost:5432/claimshield"
    )
    database_echo: bool = False

    # --- Redis / task queue ---------------------------------------------
    # Redis powers Celery, token revocation and cache helpers. The API runs
    # without it when using TASK_MODE=local and REDIS_ENABLED=false.
    redis_url: str = "redis://localhost:6379/0"
    redis_enabled: bool = True
    task_mode: TaskMode = "local"
    celery_broker_url: str | None = None
    celery_result_backend: str | None = None

    # --- Storage ---------------------------------------------------------
    storage_backend: StorageBackend = "local"
    local_storage_dir: str = "uploads"
    aws_access_key_id: str | None = None
    aws_secret_access_key: str | None = None
    aws_region: str = "us-east-1"
    s3_bucket_name: str | None = None
    # Presigned URLs handed to Lob. One hour covers Lob's print queue.
    s3_presign_ttl_seconds: int = Field(default=3600, ge=60, le=604800)
    # Comma-separated origins allowed to GET objects (Lob uses plain GET/HEAD).
    s3_cors_allowed_origins: str = "https://api.lob.com,https://dashboard.lob.com"

    # --- Documents / OCR -------------------------------------------------
    ocr_provider: OCRProvider = "local"
    max_upload_size_mb: int = Field(default=15, ge=1, le=50)
    allowed_mime_types: tuple[str, ...] = (
        "application/pdf",
        "image/png",
        "image/jpeg",
        "image/tiff",
        "image/webp",
        "text/plain",
    )

    # --- AI --------------------------------------------------------------
    llm_provider: LLMProvider = "stub"
    llm_model: str = "gpt-4o-mini"
    llm_temperature: float = Field(default=0.1, ge=0.0, le=1.0)
    openai_api_key: str | None = None
    openai_base_url: str = "https://api.openai.com/v1"
    anthropic_api_key: str | None = None
    anthropic_base_url: str = "https://api.anthropic.com/v1"
    anthropic_model: str = "claude-3-5-sonnet-latest"
    embedding_model: str = "text-embedding-3-small"
    embedding_dimensions: int = 1536
    rag_top_k: int = Field(default=5, ge=1, le=20)

    # --- V3 LLM routing ------------------------------------------------
    # Cheap, fast model for extraction/classification work.
    llm_extraction_provider: LLMProvider = "openai"
    llm_extraction_model: str = "gpt-4o-mini"
    llm_extraction_max_tokens: int = Field(default=1200, ge=100, le=8000)
    # High-reasoning model for the final legal draft.
    llm_drafting_provider: LLMProvider = "anthropic"
    llm_drafting_model: str = "claude-3-5-sonnet-latest"
    llm_drafting_max_tokens: int = Field(default=1200, ge=100, le=8000)
    llm_max_attempts: int = Field(default=3, ge=1, le=8)
    llm_retry_base_delay_seconds: float = Field(default=0.5, ge=0.0, le=30.0)
    llm_fallback_enabled: bool = True

    # --- Email / e-signature --------------------------------------------
    sendgrid_api_key: str | None = None
    email_from: str = "notifications@claimshield.example"
    docusign_api_key: str | None = None
    docusign_base_url: str = "https://demo.docusign.net/restapi"
    docusign_account_id: str | None = None

    # --- V2 court-form engine --------------------------------------------
    court_form_max_pages: int = Field(default=40, ge=1, le=200)
    court_form_require_review: bool = True

    # --- V2 payments ------------------------------------------------------
    payment_provider: PaymentProvider = "stub"
    stripe_secret_key: str | None = None
    stripe_webhook_secret: str | None = None
    stripe_api_base: str = "https://api.stripe.com"
    stripe_currency: str = "usd"
    # SetupIntents collect a card for later off-session mail charges.
    stripe_setup_intent_usage: str = "off_session"
    stripe_setup_intent_payment_method_types: str = "card"
    mail_charge_enabled: bool = True

    # --- V2 physical mail ------------------------------------------------
    mail_provider: MailProvider = "stub"
    lob_api_key: str | None = None
    lob_webhook_secret: str | None = None
    lob_api_base: str = "https://api.lob.com/v1"
    mail_certified_cost_cents: int = Field(default=850, ge=0)
    mail_service_fee_cents: int = Field(default=200, ge=0)
    mail_quote_ttl_minutes: int = Field(default=30, ge=1)
    mail_daily_limit: int = Field(default=3, ge=1)
    mail_global_monthly_budget_cents: int = Field(default=50000, ge=0)

    # --- V2 inbound response analysis ------------------------------------
    response_analysis_confidence_threshold: float = Field(default=0.65, ge=0.0, le=1.0)

    # --- V4 autonomous negotiation ---------------------------------------
    ses_inbound_secret: str | None = None
    claimshield_email_domain: str = "claimshield.ai"
    negotiation_guardrail_max_concession_pct: float = Field(default=0.15, ge=0.0, le=1.0)
    negotiation_disclosure_footer: str = (
        "This communication is assisted by ClaimShield AI, an automated "
        "document and negotiation service."
    )

    # --- V4 e-filing -----------------------------------------------------
    efiling_provider: str = "stub"
    efiling_api_base: str = "https://api.efiling.example"
    efiling_api_key: str | None = None

    # --- V4 B2B ----------------------------------------------------------
    b2b_api_key_prefix: str = "csk_"

    # --- V3 database scaling ---------------------------------------------
    # PostgreSQL materialized views replace app-level aggregation at scale.
    analytics_use_materialized_views: bool = True
    materialized_denial_patterns_view: str = "mv_denial_patterns"
    materialized_company_leaderboard_view: str = "mv_company_leaderboard"

    # --- V2 analytics -----------------------------------------------------
    analytics_window_days: int = Field(default=90, ge=1)
    analytics_min_distinct_users: int = Field(default=50, ge=1)
    analytics_min_incidents: int = Field(default=50, ge=1)
    analytics_class_action_min_users: int = Field(default=50, ge=1)

    # --- Retention -------------------------------------------------------
    soft_delete_retention_days: int = Field(default=90, ge=1)
    audit_retention_days: int = Field(default=2555, ge=1)  # ~7 years
    raw_upload_retention_days: int = Field(default=90, ge=1)

    # --- Rate limiting ---------------------------------------------------
    rate_limit_enabled: bool = True
    rate_limit_per_minute: int = Field(default=60, ge=1)

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def is_production(self) -> bool:
        return self.environment == "production"

    @property
    def is_test(self) -> bool:
        return self.environment == "test"

    @property
    def celery_broker(self) -> str:
        return self.celery_broker_url or self.redis_url

    @property
    def celery_backend(self) -> str:
        return self.celery_result_backend or self.redis_url

    @model_validator(mode="after")
    def _validate_production_secrets(self) -> "Settings":
        if "*" in self.cors_origin_list:
            raise ValueError(
                "CORS_ORIGINS must not contain '*' when credentials are enabled"
            )
        if self.jwt_algorithm not in {"HS256", "RS256", "ES256"}:
            raise ValueError("JWT_ALGORITHM must be HS256, RS256, or ES256")
        if self.is_production:
            if self.secret_key == DEFAULT_SECRET_KEY or len(self.secret_key.encode()) < 32:
                raise ValueError("SECRET_KEY must be a unique value of at least 32 bytes")
            if (
                self.webhook_secret == DEFAULT_WEBHOOK_SECRET
                or len(self.webhook_secret.encode()) < 32
            ):
                raise ValueError(
                    "WEBHOOK_SECRET must be a unique value of at least 32 bytes in production"
                )
            if self.task_mode == "local":
                raise ValueError("TASK_MODE must be 'celery' in production")
        if self.task_mode == "celery" and not self.redis_enabled:
            raise ValueError("REDIS_ENABLED must be true when TASK_MODE=celery")
        if self.payment_provider == "stripe" and not self.stripe_secret_key:
            raise ValueError("STRIPE_SECRET_KEY is required when PAYMENT_PROVIDER=stripe")
        if self.mail_provider == "lob" and not self.lob_api_key:
            raise ValueError("LOB_API_KEY is required when MAIL_PROVIDER=lob")
        if self.is_production and self.mail_provider == "lob":
            if self.storage_backend != "s3":
                raise ValueError(
                    "STORAGE_BACKEND must be 's3' when MAIL_PROVIDER=lob; Lob needs "
                    "a presigned HTTPS PDF"
                )
        if self.is_production and not self.ses_inbound_secret:
            raise ValueError("SES_INBOUND_SECRET is required in production")
        if self.is_production:
            if self.payment_provider == "stripe" and not self.stripe_webhook_secret:
                raise ValueError(
                    "STRIPE_WEBHOOK_SECRET is required when PAYMENT_PROVIDER=stripe in production"
                )
            if self.mail_provider == "lob" and not self.lob_webhook_secret:
                raise ValueError(
                    "LOB_WEBHOOK_SECRET is required when MAIL_PROVIDER=lob in production"
                )
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
