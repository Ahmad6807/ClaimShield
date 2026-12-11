"""V3 production hardening: Stripe billing, materialized views, HNSW

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-07

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0003"
down_revision: Union[str, None] = "0002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

DENIAL_PATTERNS_VIEW = "mv_denial_patterns"
COMPANY_LEADERBOARD_VIEW = "mv_company_leaderboard"


def upgrade() -> None:
    # --- Stripe customer mapping -----------------------------------------
    op.create_table(
        "stripe_customers",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("stripe_customer_id", sa.String(length=255), nullable=False),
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
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("user_id"),
        sa.UniqueConstraint("stripe_customer_id"),
    )
    op.create_index(
        "ix_stripe_customers_stripe_customer_id",
        "stripe_customers",
        ["stripe_customer_id"],
    )

    # --- Physical-mail charge ledger --------------------------------------
    op.create_table(
        "mail_charges",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("case_id", sa.Uuid(), nullable=False),
        sa.Column("mail_batch_id", sa.Uuid(), nullable=True),
        sa.Column("user_id", sa.Uuid(), nullable=True),
        sa.Column("payment_method_id", sa.Uuid(), nullable=True),
        sa.Column("stripe_payment_intent_id", sa.String(length=255), nullable=True),
        sa.Column("amount_cents", sa.Integer(), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("idempotency_key", sa.String(length=120), nullable=False),
        sa.Column("error", sa.Text(), nullable=True),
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
        sa.ForeignKeyConstraint(["mail_batch_id"], ["mail_batches.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(
            ["payment_method_id"], ["payment_methods.id"], ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("idempotency_key", name="uq_mail_charges_idempotency_key"),
    )
    op.create_index("ix_mail_charges_case_id", "mail_charges", ["case_id"])
    op.create_index("ix_mail_charges_mail_batch_id", "mail_charges", ["mail_batch_id"])
    op.create_index("ix_mail_charges_user_id", "mail_charges", ["user_id"])
    op.create_index(
        "ix_mail_charges_stripe_payment_intent_id",
        "mail_charges",
        ["stripe_payment_intent_id"],
    )
    op.create_index("ix_mail_charges_status", "mail_charges", ["status"])

    # --- Analytics materialized views -------------------------------------
    # Refresh CONCURRENTLY needs a unique index on every view.
    op.execute(
        f"""
        CREATE MATERIALIZED VIEW {DENIAL_PATTERNS_VIEW} AS
        SELECT
            company_name,
            COALESCE(NULLIF(lower(btrim(item_category)), ''), 'uncategorized') AS item_category,
            lower(btrim(denial_reason)) AS denial_reason_normalized,
            upper(btrim(COALESCE(
                (SELECT u.state_jurisdiction FROM users u WHERE u.id = cases.user_id),
                'US'
            ))) AS state,
            COUNT(*) AS incident_count,
            COUNT(DISTINCT user_id) AS distinct_users,
            COALESCE(SUM(COALESCE(claim_amount, purchase_price)), 0) AS total_amount_claimed,
            MAX(created_at) AS last_updated
        FROM cases
        WHERE deleted_at IS NULL
          AND company_name IS NOT NULL
          AND denial_reason IS NOT NULL
          AND status <> 'DRAFT'
        GROUP BY company_name, item_category, denial_reason_normalized, state
        WITH DATA
        """
    )
    op.execute(
        f"CREATE UNIQUE INDEX uq_{DENIAL_PATTERNS_VIEW}_key ON {DENIAL_PATTERNS_VIEW} "
        "(company_name, item_category, denial_reason_normalized, state)"
    )
    op.execute(
        f"CREATE INDEX idx_mv_patterns_company ON {DENIAL_PATTERNS_VIEW} (company_name)"
    )

    op.execute(
        f"""
        CREATE MATERIALIZED VIEW {COMPANY_LEADERBOARD_VIEW} AS
        SELECT
            company_name,
            upper(btrim(COALESCE(
                (SELECT u.state_jurisdiction FROM users u WHERE u.id = cases.user_id),
                'US'
            ))) AS state,
            COUNT(*) AS incident_count,
            COUNT(DISTINCT user_id) AS distinct_users,
            COALESCE(SUM(COALESCE(claim_amount, purchase_price)), 0) AS total_amount_claimed,
            MAX(created_at) AS last_updated
        FROM cases
        WHERE deleted_at IS NULL
          AND company_name IS NOT NULL
          AND status <> 'DRAFT'
        GROUP BY company_name, state
        WITH DATA
        """
    )
    op.execute(
        f"CREATE UNIQUE INDEX uq_{COMPANY_LEADERBOARD_VIEW}_key ON {COMPANY_LEADERBOARD_VIEW} "
        "(company_name, state)"
    )
    op.execute(
        f"CREATE INDEX idx_mv_leaderboard_incidents ON {COMPANY_LEADERBOARD_VIEW} "
        "(incident_count DESC)"
    )

    # --- pgvector HNSW index ---------------------------------------------
    op.execute("DROP INDEX IF EXISTS ix_legal_knowledge_embedding")
    op.execute(
        "CREATE INDEX ix_legal_knowledge_embedding_hnsw ON legal_knowledge "
        "USING hnsw (embedding vector_cosine_ops) WITH (m = 16, ef_construction = 64)"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_legal_knowledge_embedding_hnsw")
    op.execute(
        "CREATE INDEX ix_legal_knowledge_embedding ON legal_knowledge "
        "USING ivfflat (embedding vector_cosine_ops) WITH (lists = 100)"
    )

    op.execute(f"DROP MATERIALIZED VIEW IF EXISTS {COMPANY_LEADERBOARD_VIEW}")
    op.execute(f"DROP MATERIALIZED VIEW IF EXISTS {DENIAL_PATTERNS_VIEW}")

    for index in (
        "ix_mail_charges_status",
        "ix_mail_charges_stripe_payment_intent_id",
        "ix_mail_charges_user_id",
        "ix_mail_charges_mail_batch_id",
        "ix_mail_charges_case_id",
    ):
        op.drop_index(index, table_name="mail_charges")
    op.drop_table("mail_charges")

    op.drop_index("ix_stripe_customers_stripe_customer_id", table_name="stripe_customers")
    op.drop_table("stripe_customers")
