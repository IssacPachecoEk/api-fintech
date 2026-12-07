from typing import cast

from fastapi import Request

from app.application.service import TransactionService


def get_transaction_service(request: Request) -> TransactionService:
    return cast(TransactionService, request.app.state.transaction_service)
