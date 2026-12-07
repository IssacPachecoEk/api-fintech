import hashlib
import json
import logging
from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from redis.asyncio import Redis
from redis.exceptions import RedisError

from app.application.ports import CacheLookup
from app.domain.entities import (
    Transaction,
    TransactionPage,
    TransactionStatus,
    TransactionType,
)

logger = logging.getLogger(__name__)


class RedisTransactionCache:
    VERSION_KEY = "transactions:version"
    KEY_PREFIX = "transactions:list"

    def __init__(self, redis: Redis, ttl_seconds: int = 7200) -> None:
        self._redis = redis
        self._ttl_seconds = ttl_seconds

    async def read(self, key: str) -> CacheLookup:
        try:
            generation = await self._generation()
            redis_key = self._redis_key(key, generation)
            raw = await self._redis.get(redis_key)
        except (RedisError, ValueError) as exc:
            logger.warning("Redis read failed; bypassing cache: %s", type(exc).__name__)
            return CacheLookup(page=None, generation=None)

        if raw is None:
            return CacheLookup(page=None, generation=generation)

        try:
            return CacheLookup(page=self._decode_page(raw), generation=generation)
        except (KeyError, TypeError, ValueError, json.JSONDecodeError):
            logger.warning("Descartando entrada de caché de transacciones mal formada")
            try:
                await self._redis.delete(redis_key)
            except RedisError:
                pass
            return CacheLookup(page=None, generation=generation)

    async def write(
        self,
        key: str,
        page: TransactionPage,
        generation: int | None,
    ) -> None:
        if generation is None:
            return
        try:
            await self._redis.set(
                self._redis_key(key, generation),
                self._encode_page(page),
                ex=self._ttl_seconds,
            )
        except RedisError as exc:
            logger.warning("Error al escribir en Redis; se continúa sin caché: %s", type(exc).__name__)

    async def invalidate(self) -> None:
        try:
            await self._redis.incr(self.VERSION_KEY)
        except RedisError as exc:
            logger.warning("Redis invalidation failed: %s", type(exc).__name__)

    async def _generation(self) -> int:
        value = await self._redis.get(self.VERSION_KEY)
        return int(value) if value is not None else 0

    @classmethod
    def _redis_key(cls, key: str, generation: int) -> str:
        digest = hashlib.sha256(key.encode("utf-8")).hexdigest()
        return f"{cls.KEY_PREFIX}:v{generation}:{digest}"

    @staticmethod
    def _encode_page(page: TransactionPage) -> str:
        payload = {
            "items": [RedisTransactionCache._transaction_to_dict(item) for item in page.items],
            "total": page.total,
            "page": page.page,
            "limit": page.limit,
        }
        return json.dumps(payload, ensure_ascii=False, separators=(",", ":"))

    @staticmethod
    def _decode_page(raw: str | bytes) -> TransactionPage:
        payload = json.loads(raw)
        return TransactionPage(
            items=[RedisTransactionCache._transaction_from_dict(item) for item in payload["items"]],
            total=int(payload["total"]),
            page=int(payload["page"]),
            limit=int(payload["limit"]),
        )

    @staticmethod
    def _transaction_to_dict(transaction: Transaction) -> dict[str, Any]:
        return {
            "id": str(transaction.id),
            "account_id": transaction.account_id,
            "type": transaction.type.value,
            "amount": str(transaction.amount),
            "currency": transaction.currency,
            "description": transaction.description,
            "status": transaction.status.value,
            "provider_transaction_id": transaction.provider_transaction_id,
            "balance_after": (
                str(transaction.balance_after) if transaction.balance_after is not None else None
            ),
            "provider_executed_at": (
                transaction.provider_executed_at.isoformat()
                if transaction.provider_executed_at is not None
                else None
            ),
            "failure_code": transaction.failure_code,
            "failure_message": transaction.failure_message,
            "created_at": transaction.created_at.isoformat(),
        }

    @staticmethod
    def _transaction_from_dict(payload: dict[str, Any]) -> Transaction:
        return Transaction(
            id=UUID(payload["id"]),
            account_id=payload["account_id"],
            type=TransactionType(payload["type"]),
            amount=Decimal(payload["amount"]),
            currency=payload["currency"],
            description=payload["description"],
            status=TransactionStatus(payload["status"]),
            provider_transaction_id=payload["provider_transaction_id"],
            balance_after=(
                Decimal(payload["balance_after"])
                if payload["balance_after"] is not None
                else None
            ),
            provider_executed_at=(
                datetime.fromisoformat(payload["provider_executed_at"])
                if payload["provider_executed_at"] is not None
                else None
            ),
            failure_code=payload["failure_code"],
            failure_message=payload["failure_message"],
            created_at=datetime.fromisoformat(payload["created_at"]),
        )
