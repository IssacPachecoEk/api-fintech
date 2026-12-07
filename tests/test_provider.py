import json
from decimal import Decimal

import httpx
import pytest

from app.domain.entities import NewTransaction, TransactionType
from app.domain.exceptions import ProviderUnavailableError
from app.infrastructure.provider import HttpExternalProvider


def transaction() -> NewTransaction:
    return NewTransaction(
        account_id="acc-123456",
        type=TransactionType.CREDIT,
        amount=Decimal("1500.00"),
        currency="MXN",
        description="Transferencia recibida",
    )


@pytest.mark.asyncio
async def test_maps_provider_approval() -> None:
    async def handler(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content)
        assert payload == {"accountId": "acc-123456", "amount": 1500.0, "currency": "MXN"}
        return httpx.Response(
            200,
            json={
                "transactionId": "txn-789",
                "status": "APPROVED",
                "balance": 12500.00,
                "executedAt": "2025-03-15T10:30:00Z",
            },
        )

    async with httpx.AsyncClient(
        base_url="http://provider",
        transport=httpx.MockTransport(handler),
    ) as client:
        result = await HttpExternalProvider(client).execute(transaction())

    assert result.approved is True
    assert result.provider_transaction_id == "txn-789"
    assert result.balance_after == Decimal("12500.0")


@pytest.mark.asyncio
async def test_maps_provider_rejection_from_error_status() -> None:
    async def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(
            422,
            json={
                "status": "REJECTED",
                "code": "INSUFFICIENT_FUNDS",
                "message": "Not enough balance",
            },
        )

    async with httpx.AsyncClient(
        base_url="http://provider",
        transport=httpx.MockTransport(handler),
    ) as client:
        result = await HttpExternalProvider(client).execute(transaction())

    assert result.approved is False
    assert result.code == "INSUFFICIENT_FUNDS"


@pytest.mark.asyncio
async def test_turns_timeout_into_provider_unavailable() -> None:
    async def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timeout", request=request)

    async with httpx.AsyncClient(
        base_url="http://provider",
        transport=httpx.MockTransport(handler),
    ) as client:
        with pytest.raises(ProviderUnavailableError):
            await HttpExternalProvider(client).execute(transaction())


@pytest.mark.asyncio
async def test_rejects_malformed_provider_response() -> None:
    async def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"status": "APPROVED"})

    async with httpx.AsyncClient(
        base_url="http://provider",
        transport=httpx.MockTransport(handler),
    ) as client:
        with pytest.raises(ProviderUnavailableError):
            await HttpExternalProvider(client).execute(transaction())
