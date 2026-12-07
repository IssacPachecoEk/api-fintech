"""Create transactions table.

Revision ID: 20261206_0001
Revises:
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20261206_0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "transactions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("account_id", sa.String(length=64), nullable=False),
        sa.Column("type", sa.String(length=6), nullable=False),
        sa.Column("amount", sa.Numeric(), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("description", sa.String(length=255), nullable=False),
        sa.Column("status", sa.String(length=8), nullable=False),
        sa.Column("provider_transaction_id", sa.String(length=128), nullable=True),
        sa.Column("balance_after", sa.Numeric(), nullable=True),
        sa.Column("provider_executed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("failure_code", sa.String(length=64), nullable=True),
        sa.Column("failure_message", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "type IN ('CREDIT', 'DEBIT')",
            name="ck_transactions_type",
        ),
        sa.CheckConstraint(
            "status IN ('EXECUTED', 'REJECTED', 'FAILED')",
            name="ck_transactions_status",
        ),
        sa.CheckConstraint("amount > 1.00", name="ck_transactions_minimum_amount"),
        sa.CheckConstraint(
            "type <> 'DEBIT' OR amount <= 10000.00",
            name="ck_transactions_debit_limit",
        ),
        sa.CheckConstraint("currency = 'MXN'", name="ck_transactions_currency"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "provider_transaction_id",
            name="uq_transactions_provider_transaction_id",
        ),
    )
    op.create_index("ix_transactions_created_at", "transactions", ["created_at"])
    op.create_index(
        "ix_transactions_account_created_at",
        "transactions",
        ["account_id", "created_at"],
    )
    op.create_index(
        "ix_transactions_status_created_at",
        "transactions",
        ["status", "created_at"],
    )
    op.create_index(
        "ix_transactions_type_created_at",
        "transactions",
        ["type", "created_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_transactions_type_created_at", table_name="transactions")
    op.drop_index("ix_transactions_status_created_at", table_name="transactions")
    op.drop_index("ix_transactions_account_created_at", table_name="transactions")
    op.drop_index("ix_transactions_created_at", table_name="transactions")
    op.drop_table("transactions")
