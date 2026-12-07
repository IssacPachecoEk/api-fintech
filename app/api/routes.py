from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from app.api.dependencies import get_transaction_service
from app.api.schemas import (
    ErrorResponse,
    TransactionCreateRequest,
    TransactionPageResponse,
    TransactionResponse,
)
from app.application.service import TransactionService
from app.domain.entities import TransactionFilters, TransactionStatus, TransactionType

router = APIRouter(tags=["transactions"])


@router.post(
    "/transactions",
    response_model=TransactionResponse,
    response_model_by_alias=True,
    response_model_exclude_none=True,
    status_code=status.HTTP_201_CREATED,
    responses={
        422: {"model": ErrorResponse, "description": "Request o regla de negocio inválida"},
        503: {"model": ErrorResponse, "description": "Proveedor externo no disponible"},
    },
    summary="Ejecutar una transacción",
)
async def execute_transaction(
    request: TransactionCreateRequest,
    service: Annotated[TransactionService, Depends(get_transaction_service)],
) -> TransactionResponse:
    transaction = await service.execute(request.to_domain())
    return TransactionResponse.from_domain(transaction)


@router.get(
    "/transactions",
    response_model=TransactionPageResponse,
    response_model_by_alias=True,
    response_model_exclude_none=True,
    summary="Consultar transacciones",
)
async def list_transactions(
    service: Annotated[TransactionService, Depends(get_transaction_service)],
    account_id: Annotated[
        str | None,
        Query(alias="accountId", min_length=1, max_length=64),
    ] = None,
    transaction_status: Annotated[
        TransactionStatus | None,
        Query(alias="status"),
    ] = None,
    transaction_type: Annotated[
        TransactionType | None,
        Query(alias="type"),
    ] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
) -> TransactionPageResponse:
    filters = TransactionFilters(
        account_id=account_id,
        status=transaction_status,
        type=transaction_type,
        page=page,
        limit=limit,
    )
    result = await service.list(filters)
    return TransactionPageResponse.from_domain(result)
