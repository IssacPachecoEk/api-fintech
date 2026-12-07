from dataclasses import dataclass
from typing import Protocol

from app.domain.entities import (
    NewTransaction,
    ProviderResult,
    Transaction,
    TransactionFilters,
    TransactionPage,
)


class TransactionRepository(Protocol):
    async def create(self, transaction: Transaction) -> Transaction: ...

    async def list(self, filters: TransactionFilters) -> tuple[list[Transaction], int]: ...


class ExternalProvider(Protocol):
    async def execute(self, transaction: NewTransaction) -> ProviderResult: ...


@dataclass(frozen=True, slots=True)
class CacheLookup:
    page: TransactionPage | None
    generation: int | None


class TransactionCache(Protocol):
    async def read(self, key: str) -> CacheLookup: ...

    async def write(self, key: str, page: TransactionPage, generation: int | None) -> None: ...

    async def invalidate(self) -> None: ...
