from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.domain.entities import Transaction, TransactionFilters
from app.infrastructure.models import TransactionRecord


class SqlAlchemyTransactionRepository:
    def __init__(self, session_factory: async_sessionmaker) -> None:
        self._session_factory = session_factory

    async def create(self, transaction: Transaction) -> Transaction:
        record = TransactionRecord(
            id=transaction.id,
            account_id=transaction.account_id,
            type=transaction.type,
            amount=transaction.amount,
            currency=transaction.currency,
            description=transaction.description,
            status=transaction.status,
            provider_transaction_id=transaction.provider_transaction_id,
            balance_after=transaction.balance_after,
            provider_executed_at=transaction.provider_executed_at,
            failure_code=transaction.failure_code,
            failure_message=transaction.failure_message,
            created_at=transaction.created_at,
        )
        async with self._session_factory() as session:
            session.add(record)
            try:
                await session.commit()
            except Exception:
                await session.rollback()
                raise
        return self._to_domain(record)

    async def list(self, filters: TransactionFilters) -> tuple[list[Transaction], int]:
        conditions = []
        if filters.account_id is not None:
            conditions.append(TransactionRecord.account_id == filters.account_id)
        if filters.status is not None:
            conditions.append(TransactionRecord.status == filters.status)
        if filters.type is not None:
            conditions.append(TransactionRecord.type == filters.type)

        count_statement = select(func.count()).select_from(TransactionRecord).where(*conditions)
        page_statement = (
            select(TransactionRecord)
            .where(*conditions)
            .order_by(TransactionRecord.created_at.desc(), TransactionRecord.id.desc())
            .offset((filters.page - 1) * filters.limit)
            .limit(filters.limit)
        )

        async with self._session_factory() as session:
            total = int((await session.scalar(count_statement)) or 0)
            records = (await session.scalars(page_statement)).all()

        return [self._to_domain(record) for record in records], total

    @staticmethod
    def _to_domain(record: TransactionRecord) -> Transaction:
        return Transaction(
            id=record.id,
            account_id=record.account_id,
            type=record.type,
            amount=record.amount,
            currency=record.currency,
            description=record.description,
            status=record.status,
            provider_transaction_id=record.provider_transaction_id,
            balance_after=record.balance_after,
            provider_executed_at=record.provider_executed_at,
            failure_code=record.failure_code,
            failure_message=record.failure_message,
            created_at=record.created_at,
        )
