import json
import logging
from datetime import datetime
from decimal import Decimal
from typing import Literal

import httpx
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.domain.entities import NewTransaction, ProviderResult
from app.domain.exceptions import ProviderUnavailableError

logger = logging.getLogger(__name__)


class ProviderSuccessResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="ignore")

    transaction_id: str = Field(alias="transactionId", min_length=1, max_length=128)
    status: Literal["APPROVED"]
    balance: Decimal = Field(allow_inf_nan=False)
    executed_at: datetime = Field(alias="executedAt")


class ProviderFailureResponse(BaseModel):
    model_config = ConfigDict(extra="ignore")

    status: Literal["REJECTED"]
    code: str = Field(min_length=1, max_length=64)
    message: str = Field(min_length=1, max_length=500)


class HttpExternalProvider:
    def __init__(self, client: httpx.AsyncClient) -> None:
        self._client = client

    async def execute(self, transaction: NewTransaction) -> ProviderResult:
        payload = (
            f'{{"accountId":{json.dumps(transaction.account_id)},'
            f'"amount":{format(transaction.amount, "f")},'
            f'"currency":{json.dumps(transaction.currency)}}}'
        )
        try:
            response = await self._client.post(
                "/provider/v1/execute",
                content=payload,
                headers={"content-type": "application/json"},
            )
        except httpx.RequestError as exc:
            logger.warning("Fallo en el transporte por parte de un proveedor externo: %s", type(exc).__name__)
            raise ProviderUnavailableError("Fallo en el transporte del proveedor") from exc

        try:
            body = response.json()
        except ValueError as exc:
            logger.warning("El proveedor externo devolvió una respuesta que no está en formato JSON.: %s", response.status_code)
            raise ProviderUnavailableError("El proveedor devolvió un JSON no válido") from exc

        if response.status_code == 200:
            try:
                success = ProviderSuccessResponse.model_validate(body)
            except ValidationError as exc:
                logger.warning("La respuesta de éxito de un proveedor externo infringió su contrato.")
                raise ProviderUnavailableError("Respuesta de éxito no válida del proveedor") from exc
            return ProviderResult(
                approved=True,
                provider_transaction_id=success.transaction_id,
                balance_after=success.balance,
                executed_at=success.executed_at,
            )

        try:
            failure = ProviderFailureResponse.model_validate(body)
        except ValidationError as exc:
            logger.warning(
                "La respuesta de error del proveedor externo infringió su contrato: %s",
                response.status_code,
            )
            raise ProviderUnavailableError("Respuesta de error no válida del proveedor") from exc

        return ProviderResult(
            approved=False,
            code=failure.code,
            message=failure.message,
        )
