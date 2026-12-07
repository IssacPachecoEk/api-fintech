import os

import httpx

from app.config import Settings
from app.domain.entities import NewTransaction, Transaction, TransactionFilters, TransactionPage
from app.main import create_app


class SecurityStubService:
    def __init__(self) -> None:
        self.command: NewTransaction | None = None
        self.filters: TransactionFilters | None = None

    async def execute(self, command: NewTransaction) -> Transaction:
        self.command = command
        raise AssertionError("The security test did not expect a valid transaction execution")

    async def list(self, filters: TransactionFilters) -> TransactionPage:
        self.filters = filters
        return TransactionPage(items=[], total=0, page=filters.page, limit=filters.limit)


def authorization_header(token: str | None = None) -> dict[str, str]:
    secret = token if token is not None else os.environ["SECRET_TOKEN"]
    return {"Authorization": f"Bearer {secret}"}


def security_test_app(
    service: SecurityStubService | None = None,
    *,
    max_request_body_bytes: int = 16384,
):
    settings = Settings(
        secret_token=os.environ["SECRET_TOKEN"],
        max_request_body_bytes=max_request_body_bytes,
    )
    return create_app(settings=settings, transaction_service=service or SecurityStubService())


def security_test_client(
    service: SecurityStubService | None = None,
    *,
    max_request_body_bytes: int = 16384,
    base_url: str = "http://testserver",
) -> httpx.AsyncClient:
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(
            app=security_test_app(
                service,
                max_request_body_bytes=max_request_body_bytes,
            )
        ),
        base_url=base_url,
    )
