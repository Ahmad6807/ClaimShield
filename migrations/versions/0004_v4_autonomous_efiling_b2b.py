"""V4 autonomous negotiation, e-filing, B2B multi-tenancy, class-action leads.

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-07

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0004"
down_revision: Union[str, None] = "0003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # --- Multi-tenancy: organizations -----------------------------------
    op.create_table(
        "organizations",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("api_key_hash", sa.String(length=255), nullable=False),
        sa.Column("billing_tier", sa.String(length=50), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("api_key_hash"),
    )
    op.create_index("ix_organizations_api_key_hash", "organizations", ["api_key_hash"])

    # --- Add organization_id to cases -----------------------------------
    op.add_column(
        "cases",
        sa.Column("organization_id", sa.Uuid(), nullable=True),
    )
    op.create_foreign_key(
        "fk_cases_organization_id",
        "cases",
        "organizations",
        ["organization_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index("ix_cases_organization_id", "cases", ["organization_id"])

    # --- Autonomous email negotiation ------------------------------------
    op.create_table(
        "email_threads",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("case_id", sa.Uuid(), nullable=False),
        sa.Column("claimshield_email", sa.String(length=255), nullable=False),
        sa.Column("current_state", sa.String(length=50), nullable=False),
        sa.Column("last_ai_action", sa.Text(), nullable=True),
        sa.Column("guardrails", sa.JSON(), nullable=True),
        sa.Column("settled_amount_cents", sa.Integer(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("claimshield_email"),
    )
    op.create_index("ix_email_threads_case_id", "email_threads", ["case_id"])
    op.create_index("ix_email_threads_current_state", "email_threads", ["current_state"])

    op.create_table(
        "email_messages",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("thread_id", sa.Uuid(), nullable=False),
        sa.Column("direction", sa.String(length=10), nullable=False),
        sa.Column("sender", sa.String(length=255), nullable=True),
        sa.Column("subject", sa.String(length=255), nullable=True),
        sa.Column("body_text", sa.Text(), nullable=True),
        sa.Column("ai_classification", sa.String(length=50), nullable=True),
        sa.Column("requires_user_approval", sa.Boolean(), nullable=False),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ai_draft", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["thread_id"], ["email_threads.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_email_messages_thread_id", "email_messages", ["thread_id"])

    # --- Court e-filing submissions --------------------------------------
    op.create_table(
        "efiling_submissions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("case_id", sa.Uuid(), nullable=False),
        sa.Column("document_id", sa.Uuid(), nullable=True),
        sa.Column("provider", sa.String(length=50), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("tracking_number", sa.String(length=255), nullable=True),
        sa.Column("payload_hash", sa.String(length=64), nullable=True),
        sa.Column("metadata_payload", sa.JSON(), nullable=True),
        sa.Column("pdfa_compliant", sa.Boolean(), nullable=False),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["document_id"], ["documents.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_efiling_submissions_case_id", "efiling_submissions", ["case_id"])
    op.create_index("ix_efiling_submissions_status", "efiling_submissions", ["status"])
    op.create_index("ix_efiling_submissions_tracking_number", "efiling_submissions", ["tracking_number"])

    # --- Class-action lead routing ---------------------------------------
    op.create_table(
        "class_action_leads",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("pattern_id", sa.Uuid(), nullable=True),
        sa.Column("law_firm_id", sa.Uuid(), nullable=True),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("total_estimated_users", sa.Integer(), nullable=False),
        sa.Column("estimated_damages_cents", sa.Integer(), nullable=False),
        sa.Column("anonymized_payload", sa.JSON(), nullable=True),
        sa.Column("referral_fee_pending_cents", sa.Integer(), nullable=False),
        sa.Column("law_firm_webhook_url", sa.String(length=500), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_class_action_leads_pattern_id", "class_action_leads", ["pattern_id"])
    op.create_index("ix_class_action_leads_status", "class_action_leads", ["status"])

    # --- Postgres Row-Level Security (B2B isolation) --------------------
    # RLS is Postgres-only; SQLite tests rely on application-level scoping.
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute("ALTER TABLE cases ENABLE ROW LEVEL SECURITY")
        op.execute(
            "CREATE POLICY cases_org_isolation ON cases "
            "USING (organization_id IS NULL OR organization_id = "
            "current_setting('app.current_org', true)::uuid)"
        )
        op.execute("ALTER TABLE documents ENABLE ROW LEVEL SECURITY")
        op.execute(
            "CREATE POLICY documents_case_org ON documents "
            "USING (EXISTS (SELECT 1 FROM cases c WHERE c.id = documents.case_id "
            "AND (c.organization_id IS NULL OR c.organization_id = "
            "current_setting('app.current_org', true)::uuid)))"
        )


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute("DROP POLICY IF EXISTS documents_case_org ON documents")
        op.execute("ALTER TABLE documents DISABLE ROW LEVEL SECURITY")
        op.execute("DROP POLICY IF EXISTS cases_org_isolation ON cases")
        op.execute("ALTER TABLE cases DISABLE ROW LEVEL SECURITY")

    op.drop_index("ix_class_action_leads_status", table_name="class_action_leads")
    op.drop_index("ix_class_action_leads_pattern_id", table_name="class_action_leads")
    op.drop_table("class_action_leads")

    op.drop_index("ix_efiling_submissions_tracking_number", table_name="efiling_submissions")
    op.drop_index("ix_efiling_submissions_status", table_name="efiling_submissions")
    op.drop_index("ix_efiling_submissions_case_id", table_name="efiling_submissions")
    op.drop_table("efiling_submissions")

    op.drop_index("ix_email_messages_thread_id", table_name="email_messages")
    op.drop_table("email_messages")

    op.drop_index("ix_email_threads_current_state", table_name="email_threads")
    op.drop_index("ix_email_threads_case_id", table_name="email_threads")
    op.drop_table("email_threads")

    op.drop_index("ix_cases_organization_id", table_name="cases")
    op.drop_constraint("fk_cases_organization_id", "cases", type_="foreignkey")
    op.drop_column("cases", "organization_id")

    op.drop_index("ix_organizations_api_key_hash", table_name="organizations")
    op.drop_table("organizations")
