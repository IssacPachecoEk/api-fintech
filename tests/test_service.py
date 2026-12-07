from datetime import UTC, datetime
from decimal import Decimal

import pytest

from app.application.ports import CacheLookup
from app.application.service import TransactionService
from app.domain.entities import (
    NewTransaction,
    ProviderResult,
    Transaction,
    TransactionFilters,
    TransactionPage,
    TransactionStatus,
    TransactionType,
)
from app.domain.exceptions import (
    BusinessRuleViolation,
    ProviderUnavailableError,
    TransactionExecutionUnavailable,
)


class FakeRepository:
    def __init__(self) -> None:
        self.created: list[Transaction] = []
        self.list_result: tuple[list[Transaction], int] = ([], 0)
        self.list_calls = 0

    async def create(self, transaction: Transaction) -> Transaction:
        self.created.append(transaction)
        return transaction

    async def list(self, _: TransactionFilters) -> tuple[list[Transaction], int]:
        self.list_calls += 1
        return self.list_result


class FakeProvider:
    def __init__(self, result: ProviderResult | None = None) -> None:
        self.result = result or ProviderResult(
            approved=True,
            provider_transaction_id="txn-789",
            balance_after=Decimal("12500.00"),
            executed_at=datetime(2025, 3, 15, 10, 30, tzinfo=UTC),
        )
        self.calls = 0

    async def execute(self, _: NewTransaction) -> ProviderResult:
        self.calls += 1
        return self.result


class UnavailableProvider(FakeProvider):
    async def execute(self, _: NewTransaction) -> ProviderResult:
        self.calls += 1
        raise ProviderUnavailableError("timeout")


class FakeCache:
    def __init__(self) -> None:
        self.page: TransactionPage | None = None
        self.writes: list[TransactionPage] = []
        self.invalidations = 0

    async def read(self, _: str) -> CacheLookup:
        return CacheLookup(page=self.page, generation=3)

    async def write(
        self,
        _: str,
        page: TransactionPage,
        generation: int | None,
    ) -> None:
        assert generation == 3
        self.writes.append(page)

    async def invalidate(self) -> None:
        self.invalidations += 1


def valid_command(**changes) -> NewTransaction:
    values = {
        "account_id": "acc-123456",
        "type": TransactionType.CREDIT,
        "amount": Decimal("1500.00"),
        "currency": "MXN",
        "description": "Transferencia recibida",
    }
    values.update(changes)
    return NewTransaction(**values)


@pytest.mark.asyncio
async def test_executes_and_persists_an_approved_transaction() -> None:
    repository = FakeRepository()
    provider = FakeProvider()
    cache = FakeCache()
    service = TransactionService(repository, provider, cache)

    result = await service.execute(valid_command())

    assert result.status is TransactionStatus.EXECUTED
    assert result.provider_transaction_id == "txn-789"
    assert result.balance_after == Decimal("12500.00")
    assert repository.created == [result]
    assert cache.invalidations == 1


@pytest.mark.asyncio
async def test_persists_a_structured_provider_rejection() -> None:
    repository = FakeRepository()
    provider = FakeProvider(
        ProviderResult(
            approved=False,
            code="INSUFFICIENT_FUNDS",
            message="Not enough balance",
        )
    )
    cache = FakeCache()
    service = TransactionService(repository, provider, cache)

    result = await service.execute(valid_command(type=TransactionType.DEBIT))

    assert result.status is TransactionStatus.REJECTED
    assert result.failure_code == "INSUFFICIENT_FUNDS"
    assert repository.created == [result]


@pytest.mark.asyncio
async def test_persists_failed_attempt_and_returns_service_unavailable() -> None:
    repository = FakeRepository()
    provider = UnavailableProvider()
    cache = FakeCache()
    service = TransactionService(repository, provider, cache)

    with pytest.raises(TransactionExecutionUnavailable) as error:
        await service.execute(valid_command())

    assert error.value.transaction_id == repository.created[0].id
    assert repository.created[0].status is TransactionStatus.FAILED
    assert cache.invalidations == 1


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("amount", "expected_code"),
    [
        (Decimal("1.00"), "AMOUNT_TOO_LOW"),
        (Decimal("12.988"), "INVALID_AMOUNT_SCALE"),
    ],
)
async def test_applies_rules_before_calling_provider(
    amount: Decimal,
    expected_code: str,
) -> None:
    repository = FakeRepository()
    provider = FakeProvider()
    cache = FakeCache()
    service = TransactionService(repository, provider, cache)

    with pytest.raises(BusinessRuleViolation) as error:
        await service.execute(valid_command(amount=amount))

    assert error.value.code == expected_code

    assert provider.calls == 0
    assert repository.created == []
    assert cache.invalidations == 0


@pytest.mark.asyncio
async def test_uses_cached_transaction_page() -> None:
    repository = FakeRepository()
    provider = FakeProvider()
    cache = FakeCache()
    cached = TransactionPage(items=[], total=0, page=1, limit=20)
    cache.page = cached
    service = TransactionService(repository, provider, cache)

    result = await service.list(TransactionFilters())

    assert result is cached
    assert repository.list_calls == 0
    assert cache.writes == []


@pytest.mark.asyncio
async def test_caches_repository_page_on_miss() -> None:
    repository = FakeRepository()
    provider = FakeProvider()
    cache = FakeCache()
    service = TransactionService(repository, provider, cache)

    result = await service.list(TransactionFilters(page=2, limit=10))

    assert result.page == 2
    assert result.limit == 10
    assert repository.list_calls == 1
    assert cache.writes == [result]
