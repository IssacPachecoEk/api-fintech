from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from uuid import UUID


class TransactionType(StrEnum):
    CREDIT = "CREDIT"
    DEBIT = "DEBIT"


class TransactionStatus(StrEnum):
    EXECUTED = "EXECUTED"
    REJECTED = "REJECTED"
    FAILED = "FAILED"


@dataclass(frozen=True, slots=True)
class NewTransaction:
    account_id: str
    type: TransactionType
    amount: Decimal
    currency: str
    description: str


@dataclass(frozen=True, slots=True)
class ProviderResult:
    approved: bool
    provider_transaction_id: str | None = None
    balance_after: Decimal | None = None
    executed_at: datetime | None = None
    code: str | None = None
    message: str | None = None


@dataclass(frozen=True, slots=True)
class Transaction:
    id: UUID
    account_id: str
    type: TransactionType
    amount: Decimal
    currency: str
    description: str
    status: TransactionStatus
    provider_transaction_id: str | None
    balance_after: Decimal | None
    provider_executed_at: datetime | None
    failure_code: str | None
    failure_message: str | None
    created_at: datetime


@dataclass(frozen=True, slots=True)
class TransactionFilters:
    account_id: str | None = None
    status: TransactionStatus | None = None
    type: TransactionType | None = None
    page: int = 1
    limit: int = 20

    def cache_key(self) -> str:
        return "|".join(
            (
                f"account_id={self.account_id or ''}",
                f"status={self.status.value if self.status else ''}",
                f"type={self.type.value if self.type else ''}",
                f"page={self.page}",
                f"limit={self.limit}",
            )
        )


@dataclass(frozen=True, slots=True)
class TransactionPage:
    items: list[Transaction]
    total: int
    page: int
    limit: int

    @property
    def pages(self) -> int:
        return (self.total + self.limit - 1) // self.limit if self.total else 0
