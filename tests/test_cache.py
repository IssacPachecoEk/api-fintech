from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID

import pytest

from app.domain.entities import (
    Transaction,
    TransactionPage,
    TransactionStatus,
    TransactionType,
)
from app.infrastructure.cache import RedisTransactionCache


class FakeRedis:
    def __init__(self) -> None:
        self.values: dict[str, str] = {}
        self.expirations: dict[str, int] = {}

    async def get(self, key: str) -> str | None:
        return self.values.get(key)

    async def set(self, key: str, value: str, *, ex: int) -> None:
        self.values[key] = value
        self.expirations[key] = ex

    async def incr(self, key: str) -> int:
        value = int(self.values.get(key, "0")) + 1
        self.values[key] = str(value)
        return value

    async def delete(self, key: str) -> None:
        self.values.pop(key, None)


def page() -> TransactionPage:
    item = Transaction(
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
    return TransactionPage(items=[item], total=1, page=1, limit=20)


@pytest.mark.asyncio
async def test_writes_entries_with_exactly_two_hours_ttl() -> None:
    redis = FakeRedis()
    cache = RedisTransactionCache(redis, ttl_seconds=7200)

    await cache.write("query", page(), generation=0)

    assert list(redis.expirations.values()) == [7200]


@pytest.mark.asyncio
async def test_round_trips_a_cached_page_without_losing_decimal_precision() -> None:
    redis = FakeRedis()
    cache = RedisTransactionCache(redis, ttl_seconds=7200)
    expected = page()
    await cache.write("query", expected, generation=0)

    result = await cache.read("query")

    assert result.page == expected
    assert result.generation == 0


@pytest.mark.asyncio
async def test_invalidation_changes_generation_in_constant_time() -> None:
    redis = FakeRedis()
    cache = RedisTransactionCache(redis, ttl_seconds=7200)
    await cache.write("query", page(), generation=0)

    await cache.invalidate()
    result = await cache.read("query")

    assert result.generation == 1
    assert result.page is None
