"""V2 court forms, mail, responses and analytics

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-06

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0002"
down_revision: Union[str, None] = "0001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

JSONB = postgresql.JSONB(astext_type=sa.Text())


def upgrade() -> None:
    op.add_column("cases", sa.Column("zip_code", sa.String(length=20), nullable=True))
    op.add_column(
        "cases",
        sa.Column("legal_hold", sa.Boolean(), server_default=sa.false(), nullable=False),
    )

    op.create_table(
        "court_forms",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("state", sa.String(length=2), nullable=False),
        sa.Column("county", sa.String(length=100), nullable=True),
        sa.Column("court_name", sa.String(length=255), nullable=False),
        sa.Column("form_type", sa.String(length=50), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("source_url", sa.Text(), nullable=True),
        sa.Column("jurisdiction_notes", sa.Text(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "state", "county", "court_name", "form_type", name="uq_court_forms_jurisdiction_type"
        ),
    )
    op.create_index("ix_court_forms_state", "court_forms", ["state"])
    op.create_index("ix_court_forms_county", "court_forms", ["county"])
    op.create_index("ix_court_forms_form_type", "court_forms", ["form_type"])
    op.create_index("ix_court_forms_is_active", "court_forms", ["is_active"])

    op.create_table(
        "court_form_versions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("court_form_id", sa.Uuid(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("s3_url", sa.Text(), nullable=False),
        sa.Column("s3_key", sa.String(length=500), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column("page_count", sa.Integer(), nullable=True),
        sa.Column("field_mapping", JSONB, nullable=False),
        sa.Column("field_schema", JSONB, nullable=True),
        sa.Column("effective_date", sa.Date(), nullable=True),
        sa.Column("retired_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("review_status", sa.String(length=30), nullable=False),
        sa.Column("approved_by", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["court_form_id"], ["court_forms.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["approved_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("court_form_id", "version", name="uq_court_form_versions_number"),
    )
    op.create_index("ix_court_form_versions_court_form_id", "court_form_versions", ["court_form_id"])
    op.create_index("ix_court_form_versions_review_status", "court_form_versions", ["review_status"])

    op.create_table(
        "court_eligibility_rules",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("state", sa.String(length=2), nullable=False),
        sa.Column("county", sa.String(length=100), nullable=True),
        sa.Column("zip_prefixes", JSONB, nullable=False),
        sa.Column("court_name", sa.String(length=255), nullable=False),
        sa.Column("max_claim_amount", sa.Numeric(precision=10, scale=2), nullable=True),
        sa.Column("required_form_types", JSONB, nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_court_eligibility_rules_state", "court_eligibility_rules", ["state"])
    op.create_index("ix_court_eligibility_rules_is_active", "court_eligibility_rules", ["is_active"])

    op.create_table(
        "generated_court_forms",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("case_id", sa.Uuid(), nullable=False),
        sa.Column("template_version_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("s3_url", sa.Text(), nullable=True),
        sa.Column("s3_key", sa.String(length=500), nullable=True),
        sa.Column("sha256", sa.String(length=64), nullable=True),
        sa.Column("field_values", JSONB, nullable=True),
        sa.Column("warnings", JSONB, nullable=False),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("requested_by", sa.Uuid(), nullable=True),
        sa.Column("reviewed_by", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["template_version_id"], ["court_form_versions.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["requested_by"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["reviewed_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_generated_court_forms_case_id", "generated_court_forms", ["case_id"])
    op.create_index("ix_generated_court_forms_template_version_id", "generated_court_forms", ["template_version_id"])
    op.create_index("ix_generated_court_forms_status", "generated_court_forms", ["status"])
    op.create_index("ix_generated_court_forms_case_created", "generated_court_forms", ["case_id", "created_at"])

    op.create_table(
        "user_addresses",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.String(length=20), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("line1", sa.String(length=255), nullable=False),
        sa.Column("line2", sa.String(length=255), nullable=True),
        sa.Column("city", sa.String(length=120), nullable=False),
        sa.Column("state", sa.String(length=2), nullable=False),
        sa.Column("zip_code", sa.String(length=20), nullable=False),
        sa.Column("country", sa.String(length=2), nullable=False),
        sa.Column("verification_status", sa.String(length=20), nullable=False),
        sa.Column("provider_address_id", sa.String(length=100), nullable=True),
        sa.Column("verified_address", JSONB, nullable=True),
        sa.Column("is_default", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_user_addresses_user_id", "user_addresses", ["user_id"])
    op.create_index("ix_user_addresses_zip_code", "user_addresses", ["zip_code"])
    op.create_index("ix_user_addresses_verification_status", "user_addresses", ["verification_status"])

    op.create_table(
        "payment_methods",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("provider", sa.String(length=20), nullable=False),
        sa.Column("provider_payment_method_id", sa.String(length=255), nullable=False),
        sa.Column("provider_customer_id", sa.String(length=255), nullable=True),
        sa.Column("brand", sa.String(length=40), nullable=True),
        sa.Column("last4", sa.String(length=4), nullable=True),
        sa.Column("is_default", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "user_id", "provider_payment_method_id", name="uq_payment_methods_user_provider_token"
        ),
    )
    op.create_index("ix_payment_methods_user_id", "payment_methods", ["user_id"])

    op.create_table(
        "mail_quotes",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("case_id", sa.Uuid(), nullable=False),
        sa.Column("artifact_type", sa.String(length=30), nullable=False),
        sa.Column("artifact_id", sa.Uuid(), nullable=False),
        sa.Column("page_count", sa.Integer(), nullable=False),
        sa.Column("provider_cost_cents", sa.Integer(), nullable=False),
        sa.Column("service_fee_cents", sa.Integer(), nullable=False),
        sa.Column("total_cents", sa.Integer(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_mail_quotes_case_id", "mail_quotes", ["case_id"])

    op.create_table(
        "mail_batches",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("case_id", sa.Uuid(), nullable=False),
        sa.Column("quote_id", sa.Uuid(), nullable=False),
        sa.Column("artifact_type", sa.String(length=30), nullable=False),
        sa.Column("artifact_id", sa.Uuid(), nullable=False),
        sa.Column("idempotency_key", sa.String(length=120), nullable=False),
        sa.Column("payment_method_id", sa.Uuid(), nullable=True),
        sa.Column("payment_intent_id", sa.String(length=255), nullable=True),
        sa.Column("payment_status", sa.String(length=20), nullable=False),
        sa.Column("provider", sa.String(length=20), nullable=False),
        sa.Column("lob_id", sa.String(length=255), nullable=True),
        sa.Column("tracking_number", sa.String(length=100), nullable=True),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("certified", sa.Boolean(), nullable=False),
        sa.Column("cost_cents", sa.Integer(), nullable=False),
        sa.Column("recipient_address", JSONB, nullable=False),
        sa.Column("return_address", JSONB, nullable=False),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("delivered_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("returned_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["quote_id"], ["mail_quotes.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["payment_method_id"], ["payment_methods.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("idempotency_key", name="uq_mail_batches_idempotency_key"),
    )
    op.create_index("ix_mail_batches_case_id", "mail_batches", ["case_id"])
    op.create_index("ix_mail_batches_quote_id", "mail_batches", ["quote_id"])
    op.create_index("ix_mail_batches_payment_intent_id", "mail_batches", ["payment_intent_id"])
    op.create_index("ix_mail_batches_lob_id", "mail_batches", ["lob_id"])
    op.create_index("ix_mail_batches_status", "mail_batches", ["status"])

    op.create_table(
        "webhook_events",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("provider", sa.String(length=30), nullable=False),
        sa.Column("provider_event_id", sa.String(length=255), nullable=False),
        sa.Column("payload_hash", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("processed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("provider", "provider_event_id", name="uq_webhook_events_provider_event"),
    )
    op.create_index("ix_webhook_events_provider", "webhook_events", ["provider"])

    op.create_table(
        "company_responses",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("case_id", sa.Uuid(), nullable=False),
        sa.Column("document_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["document_id"], ["documents.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("document_id"),
    )
    op.create_index("ix_company_responses_case_id", "company_responses", ["case_id"])
    op.create_index("ix_company_responses_document_id", "company_responses", ["document_id"])
    op.create_index("ix_company_responses_status", "company_responses", ["status"])

    op.create_table(
        "response_analyses",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("company_response_id", sa.Uuid(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("classification", sa.String(length=40), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("recommended_strategy", sa.Text(), nullable=False),
        sa.Column("counter_letter_draft", sa.Text(), nullable=True),
        sa.Column("offer_amount", sa.Numeric(precision=10, scale=2), nullable=True),
        sa.Column("response_deadline", sa.Date(), nullable=True),
        sa.Column("stall_tactics", JSONB, nullable=False),
        sa.Column("citations", JSONB, nullable=False),
        sa.Column("model_used", sa.String(length=100), nullable=True),
        sa.Column("prompt_version", sa.String(length=50), nullable=True),
        sa.Column("tokens_used", sa.Integer(), nullable=True),
        sa.Column("review_status", sa.String(length=20), nullable=False),
        sa.Column("reviewed_by", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["company_response_id"], ["company_responses.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["reviewed_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "company_response_id", "version", name="uq_response_analyses_response_version"
        ),
    )
    op.create_index("ix_response_analyses_company_response_id", "response_analyses", ["company_response_id"])
    op.create_index("ix_response_analyses_review_status", "response_analyses", ["review_status"])

    op.create_table(
        "denial_reason_taxonomy",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("canonical_key", sa.String(length=120), nullable=False),
        sa.Column("display_label", sa.String(length=255), nullable=False),
        sa.Column("aliases", JSONB, nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("canonical_key"),
    )
    op.create_index("ix_denial_reason_taxonomy_canonical_key", "denial_reason_taxonomy", ["canonical_key"])

    op.create_table(
        "denial_patterns",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("company_key", sa.String(length=255), nullable=False),
        sa.Column("company_display", sa.String(length=255), nullable=False),
        sa.Column("item_category", sa.String(length=100), nullable=False),
        sa.Column("denial_key", sa.String(length=120), nullable=False),
        sa.Column("denial_label", sa.String(length=255), nullable=False),
        sa.Column("state", sa.String(length=2), nullable=False),
        sa.Column("window_start", sa.Date(), nullable=False),
        sa.Column("window_end", sa.Date(), nullable=False),
        sa.Column("incident_count", sa.Integer(), nullable=False),
        sa.Column("distinct_users", sa.Integer(), nullable=False),
        sa.Column("total_amount_claimed", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("threshold_reached", sa.Boolean(), nullable=False),
        sa.Column("class_action_candidate", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "company_key",
            "item_category",
            "denial_key",
            "state",
            "window_end",
            name="uq_denial_patterns_company_category_reason_state_window",
        ),
    )
    op.create_index("ix_denial_patterns_company_key", "denial_patterns", ["company_key"])
    op.create_index("ix_denial_patterns_item_category", "denial_patterns", ["item_category"])
    op.create_index("ix_denial_patterns_denial_key", "denial_patterns", ["denial_key"])
    op.create_index("ix_denial_patterns_state", "denial_patterns", ["state"])
    op.create_index("ix_denial_patterns_window_end", "denial_patterns", ["window_end"])
    op.create_index("ix_denial_patterns_threshold_reached", "denial_patterns", ["threshold_reached"])
    op.create_index("ix_denial_patterns_class_action_candidate", "denial_patterns", ["class_action_candidate"])

    op.create_table(
        "analytics_refresh_runs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("rows_processed", sa.Integer(), nullable=False),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("details", JSONB, nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_analytics_refresh_runs_status", "analytics_refresh_runs", ["status"])


def downgrade() -> None:
    op.drop_index("ix_analytics_refresh_runs_status", table_name="analytics_refresh_runs")
    op.drop_table("analytics_refresh_runs")

    for index in (
        "ix_denial_patterns_class_action_candidate",
        "ix_denial_patterns_threshold_reached",
        "ix_denial_patterns_window_end",
        "ix_denial_patterns_state",
        "ix_denial_patterns_denial_key",
        "ix_denial_patterns_item_category",
        "ix_denial_patterns_company_key",
    ):
        op.drop_index(index, table_name="denial_patterns")
    op.drop_table("denial_patterns")

    op.drop_index("ix_denial_reason_taxonomy_canonical_key", table_name="denial_reason_taxonomy")
    op.drop_table("denial_reason_taxonomy")

    op.drop_index("ix_response_analyses_review_status", table_name="response_analyses")
    op.drop_index("ix_response_analyses_company_response_id", table_name="response_analyses")
    op.drop_table("response_analyses")

    op.drop_index("ix_company_responses_status", table_name="company_responses")
    op.drop_index("ix_company_responses_document_id", table_name="company_responses")
    op.drop_index("ix_company_responses_case_id", table_name="company_responses")
    op.drop_table("company_responses")

    op.drop_index("ix_webhook_events_provider", table_name="webhook_events")
    op.drop_table("webhook_events")

    op.drop_index("ix_mail_batches_status", table_name="mail_batches")
    op.drop_index("ix_mail_batches_lob_id", table_name="mail_batches")
    op.drop_index("ix_mail_batches_payment_intent_id", table_name="mail_batches")
    op.drop_index("ix_mail_batches_quote_id", table_name="mail_batches")
    op.drop_index("ix_mail_batches_case_id", table_name="mail_batches")
    op.drop_table("mail_batches")

    op.drop_index("ix_mail_quotes_case_id", table_name="mail_quotes")
    op.drop_table("mail_quotes")

    op.drop_index("ix_payment_methods_user_id", table_name="payment_methods")
    op.drop_table("payment_methods")

    op.drop_index("ix_user_addresses_verification_status", table_name="user_addresses")
    op.drop_index("ix_user_addresses_zip_code", table_name="user_addresses")
    op.drop_index("ix_user_addresses_user_id", table_name="user_addresses")
    op.drop_table("user_addresses")

    op.drop_index("ix_generated_court_forms_case_created", table_name="generated_court_forms")
    op.drop_index("ix_generated_court_forms_status", table_name="generated_court_forms")
    op.drop_index("ix_generated_court_forms_template_version_id", table_name="generated_court_forms")
    op.drop_index("ix_generated_court_forms_case_id", table_name="generated_court_forms")
    op.drop_table("generated_court_forms")

    op.drop_index("ix_court_eligibility_rules_is_active", table_name="court_eligibility_rules")
    op.drop_index("ix_court_eligibility_rules_state", table_name="court_eligibility_rules")
    op.drop_table("court_eligibility_rules")

    op.drop_index("ix_court_form_versions_review_status", table_name="court_form_versions")
    op.drop_index("ix_court_form_versions_court_form_id", table_name="court_form_versions")
    op.drop_table("court_form_versions")

    op.drop_index("ix_court_forms_is_active", table_name="court_forms")
    op.drop_index("ix_court_forms_form_type", table_name="court_forms")
    op.drop_index("ix_court_forms_county", table_name="court_forms")
    op.drop_index("ix_court_forms_state", table_name="court_forms")
    op.drop_table("court_forms")

    op.drop_column("cases", "legal_hold")
    op.drop_column("cases", "zip_code")
