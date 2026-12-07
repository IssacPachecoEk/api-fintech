import os
from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID

import httpx
import pytest

from app.domain.entities import (
    NewTransaction,
    Transaction,
    TransactionFilters,
    TransactionPage,
    TransactionStatus,
    TransactionType,
)
from app.main import create_app


class StubService:
    def __init__(self) -> None:
        self.command: NewTransaction | None = None
        self.filters: TransactionFilters | None = None
        self.transaction = Transaction(
            id=UUID("12345678-1234-5678-1234-567812345678"),
            account_id="acc-123456",
            type=TransactionType.CREDIT,
            amount=Decimal("1500.00"),
            currency="MXN",
            description="Transferencia recibida",
            status=TransactionStatus.EXECUTED,
            provider_transaction_id="txn-789",
            balance_after=Decimal("12500.00"),
            provider_executed_at=datetime(2025, 3, 15, 10, 30, tzinfo=UTC),
            failure_code=None,
            failure_message=None,
            created_at=datetime(2025, 3, 15, 10, 30, tzinfo=UTC),
        )

    async def execute(self, command: NewTransaction) -> Transaction:
        self.command = command
        return self.transaction

    async def list(self, filters: TransactionFilters) -> TransactionPage:
        self.filters = filters
        return TransactionPage(
            items=[self.transaction],
            total=1,
            page=filters.page,
            limit=filters.limit,
        )


def client_for(service: StubService) -> httpx.AsyncClient:
    app = create_app(transaction_service=service)
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://testserver",
        headers={"Authorization": f"Bearer {os.environ['SECRET_TOKEN']}"},
    )


@pytest.mark.asyncio
async def test_post_transaction_uses_contract_aliases_and_returns_created() -> None:
    service = StubService()
    async with client_for(service) as client:
        response = await client.post(
            "/transactions",
            json={
                "accountId": "acc-123456",
                "type": "CREDIT",
                "amount": 1500.00,
                "currency": "MXN",
                "description": "Transferencia recibida",
            },
        )

    assert response.status_code == 201
    assert service.command is not None
    assert service.command.amount == Decimal("1500.0")
    assert response.json() == {
        "id": "12345678-1234-5678-1234-567812345678",
        "accountId": "acc-123456",
        "type": "CREDIT",
        "amount": 1500.0,
        "currency": "MXN",
        "description": "Transferencia recibida",
        "status": "EXECUTED",
        "providerTransactionId": "txn-789",
        "balanceAfter": 12500.0,
        "createdAt": "2025-03-15T10:30:00Z",
    }


@pytest.mark.asyncio
async def test_get_transaction_passes_filters_and_pagination() -> None:
    service = StubService()
    async with client_for(service) as client:
        response = await client.get(
            "/transactions",
            params={
                "accountId": "acc-123456",
                "status": "EXECUTED",
                "type": "CREDIT",
                "page": 2,
                "limit": 10,
            },
        )

    assert response.status_code == 200
    assert service.filters == TransactionFilters(
        account_id="acc-123456",
        status=TransactionStatus.EXECUTED,
        type=TransactionType.CREDIT,
        page=2,
        limit=10,
    )
    assert response.json()["page"] == 2
    assert response.json()["limit"] == 10


@pytest.mark.asyncio
async def test_rejects_unsupported_transaction_type_at_http_boundary() -> None:
    service = StubService()
    async with client_for(service) as client:
        response = await client.post(
            "/transactions",
            json={
                "accountId": "acc-123456",
                "type": "TRANSFER",
                "amount": 1500.00,
                "currency": "MXN",
                "description": "Transferencia",
            },
        )

    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "INVALID_REQUEST"
    assert service.command is None


@pytest.mark.asyncio
@pytest.mark.parametrize("amount", [12.988, "12.988"])
async def test_rejects_more_than_two_decimals_at_http_boundary(amount: float | str) -> None:
    service = StubService()
    async with client_for(service) as client:
        response = await client.post(
            "/transactions",
            json={
                "accountId": "acc-decimal-validation",
                "type": "CREDIT",
                "amount": amount,
                "currency": "MXN",
                "description": "Validación de decimales",
            },
        )

    assert response.status_code == 422
    assert response.json()["detail"] == {
        "code": "INVALID_AMOUNT_SCALE",
        "field": "amount",
        "message": "El monto debe tener como máximo dos decimales.",
    }
    assert service.command is None
