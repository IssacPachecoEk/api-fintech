from datetime import datetime
from decimal import Decimal
from typing import Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_serializer, field_validator
from pydantic_core import PydanticCustomError

from app.domain.entities import (
    NewTransaction,
    Transaction,
    TransactionPage,
    TransactionStatus,
    TransactionType,
)
from app.domain.rules import AMOUNT_SCALE_ERROR_MESSAGE, has_more_than_two_decimal_places


class ApiModel(BaseModel):
    model_config = ConfigDict(
        populate_by_name=True,
        serialize_by_alias=True,
        str_strip_whitespace=True,
        extra="forbid",
    )


class TransactionCreateRequest(ApiModel):
    account_id: str = Field(alias="accountId", min_length=1, max_length=64)
    type: TransactionType
    amount: Decimal = Field(
        description="Monto financiero con un máximo de dos decimales.",
        json_schema_extra={"multipleOf": 0.01},
    )
    currency: str = Field(min_length=3, max_length=3)
    description: str = Field(min_length=1, max_length=255)

    @field_validator("amount")
    @classmethod
    def amount_must_be_finite(cls, amount: Decimal) -> Decimal:
        if not amount.is_finite():
            raise ValueError("El monto debe ser un número finito.")
        if has_more_than_two_decimal_places(amount):
            raise PydanticCustomError("invalid_amount_scale", AMOUNT_SCALE_ERROR_MESSAGE)
        return amount

    def to_domain(self) -> NewTransaction:
        return NewTransaction(
            account_id=self.account_id,
            type=self.type,
            amount=self.amount,
            currency=self.currency,
            description=self.description,
        )


class TransactionResponse(ApiModel):
    id: UUID
    account_id: str = Field(alias="accountId")
    type: TransactionType
    amount: Decimal
    currency: str
    description: str
    status: TransactionStatus
    provider_transaction_id: str | None = Field(alias="providerTransactionId", default=None)
    balance_after: Decimal | None = Field(alias="balanceAfter", default=None)
    failure_code: str | None = Field(alias="failureCode", default=None)
    failure_message: str | None = Field(alias="failureMessage", default=None)
    created_at: datetime = Field(alias="createdAt")

    @field_serializer("amount", "balance_after", when_used="json")
    def serialize_money(self, value: Decimal | None) -> float | None:
        return float(value) if value is not None else None

    @field_serializer("created_at", when_used="json")
    def serialize_created_at(self, value: datetime) -> str:
        return value.isoformat().replace("+00:00", "Z")

    @classmethod
    def from_domain(cls, transaction: Transaction) -> Self:
        return cls(
            id=transaction.id,
            account_id=transaction.account_id,
            type=transaction.type,
            amount=transaction.amount,
            currency=transaction.currency,
            description=transaction.description,
            status=transaction.status,
            provider_transaction_id=transaction.provider_transaction_id,
            balance_after=transaction.balance_after,
            failure_code=transaction.failure_code,
            failure_message=transaction.failure_message,
            created_at=transaction.created_at,
        )


class TransactionPageResponse(ApiModel):
    items: list[TransactionResponse]
    total: int
    page: int
    limit: int
    pages: int

    @classmethod
    def from_domain(cls, transaction_page: TransactionPage) -> Self:
        return cls(
            items=[TransactionResponse.from_domain(item) for item in transaction_page.items],
            total=transaction_page.total,
            page=transaction_page.page,
            limit=transaction_page.limit,
            pages=transaction_page.pages,
        )


class ErrorDetail(ApiModel):
    code: str
    message: str
    field: str | None = None
    transaction_id: UUID | None = Field(alias="transactionId", default=None)


class ErrorResponse(ApiModel):
    detail: ErrorDetail
