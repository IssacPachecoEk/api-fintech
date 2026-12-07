from datetime import datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import CheckConstraint, DateTime, Enum, Index, Numeric, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.domain.entities import TransactionStatus, TransactionType
from app.infrastructure.database import Base


def enum_values(enum_class: type[TransactionType] | type[TransactionStatus]) -> list[str]:
    return [item.value for item in enum_class]


class TransactionRecord(Base):
    __tablename__ = "transactions"
    __table_args__ = (
        CheckConstraint("amount > 1.00", name="ck_transactions_minimum_amount"),
        CheckConstraint(
            "type <> 'DEBIT' OR amount <= 10000.00",
            name="ck_transactions_debit_limit",
        ),
        CheckConstraint("currency = 'MXN'", name="ck_transactions_currency"),
        Index("ix_transactions_created_at", "created_at"),
        Index("ix_transactions_account_created_at", "account_id", "created_at"),
        Index("ix_transactions_status_created_at", "status", "created_at"),
        Index("ix_transactions_type_created_at", "type", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    account_id: Mapped[str] = mapped_column(String(64), nullable=False)
    type: Mapped[TransactionType] = mapped_column(
        Enum(
            TransactionType,
            name="transaction_type",
            native_enum=False,
            create_constraint=True,
            values_callable=enum_values,
            length=6,
        ),
        nullable=False,
    )
    amount: Mapped[Decimal] = mapped_column(Numeric(), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    description: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[TransactionStatus] = mapped_column(
        Enum(
            TransactionStatus,
            name="transaction_status",
            native_enum=False,
            create_constraint=True,
            values_callable=enum_values,
            length=8,
        ),
        nullable=False,
    )
    provider_transaction_id: Mapped[str | None] = mapped_column(
        String(128), unique=True, nullable=True
    )
    balance_after: Mapped[Decimal | None] = mapped_column(Numeric(), nullable=True)
    provider_executed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    failure_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    failure_message: Mapped[str | None] = mapped_column(Text(), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
