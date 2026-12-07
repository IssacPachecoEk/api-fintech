from datetime import UTC, datetime
from uuid import uuid4

from app.application.ports import ExternalProvider, TransactionCache, TransactionRepository
from app.domain.entities import (
    NewTransaction,
    Transaction,
    TransactionFilters,
    TransactionPage,
    TransactionStatus,
)
from app.domain.exceptions import ProviderUnavailableError, TransactionExecutionUnavailable
from app.domain.rules import validate_transaction


class TransactionService:
    def __init__(
        self,
        repository: TransactionRepository,
        provider: ExternalProvider,
        cache: TransactionCache,
    ) -> None:
        self._repository = repository
        self._provider = provider
        self._cache = cache

    async def execute(self, command: NewTransaction) -> Transaction:
        validate_transaction(command)
        transaction_id = uuid4()
        created_at = datetime.now(UTC)

        try:
            provider_result = await self._provider.execute(command)
        except ProviderUnavailableError:
            failed = Transaction(
                id=transaction_id,
                account_id=command.account_id,
                type=command.type,
                amount=command.amount,
                currency=command.currency,
                description=command.description,
                status=TransactionStatus.FAILED,
                provider_transaction_id=None,
                balance_after=None,
                provider_executed_at=None,
                failure_code="PROVIDER_UNAVAILABLE",
                failure_message="No se obtuvo una decisión confiable del proveedor externo.",
                created_at=created_at,
            )
            persisted = await self._repository.create(failed)
            await self._cache.invalidate()
            raise TransactionExecutionUnavailable(persisted.id) from None

        status = (
            TransactionStatus.EXECUTED
            if provider_result.approved
            else TransactionStatus.REJECTED
        )
        transaction = Transaction(
            id=transaction_id,
            account_id=command.account_id,
            type=command.type,
            amount=command.amount,
            currency=command.currency,
            description=command.description,
            status=status,
            provider_transaction_id=provider_result.provider_transaction_id,
            balance_after=provider_result.balance_after,
            provider_executed_at=provider_result.executed_at,
            failure_code=provider_result.code,
            failure_message=provider_result.message,
            created_at=created_at,
        )
        persisted = await self._repository.create(transaction)
        await self._cache.invalidate()
        return persisted

    async def list(self, filters: TransactionFilters) -> TransactionPage:
        key = filters.cache_key()
        lookup = await self._cache.read(key)
        if lookup.page is not None:
            return lookup.page

        items, total = await self._repository.list(filters)
        page = TransactionPage(
            items=items,
            total=total,
            page=filters.page,
            limit=filters.limit,
        )
        await self._cache.write(key, page, lookup.generation)
        return page
