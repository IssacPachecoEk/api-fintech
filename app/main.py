import logging
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from redis.asyncio import Redis
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.api.routes import router
from app.application.service import TransactionService
from app.config import Settings, get_settings
from app.domain.exceptions import BusinessRuleViolation, TransactionExecutionUnavailable
from app.infrastructure.cache import RedisTransactionCache
from app.infrastructure.database import create_engine, create_session_factory
from app.infrastructure.provider import HttpExternalProvider
from app.infrastructure.repository import SqlAlchemyTransactionRepository
from app.security import SecurityMiddleware, configure_openapi_security

logger = logging.getLogger(__name__)
CloseCallback = Callable[[], Awaitable[None]]


def create_app(
    settings: Settings | None = None,
    transaction_service: TransactionService | None = None,
) -> FastAPI:
    settings = settings or get_settings()
    close_callbacks: list[CloseCallback] = []

    if transaction_service is None:
        engine = create_engine(settings)
        session_factory = create_session_factory(engine)
        repository = SqlAlchemyTransactionRepository(session_factory)

        provider_http_client = httpx.AsyncClient(
            base_url=settings.provider_base_url.rstrip("/"),
            timeout=httpx.Timeout(settings.provider_timeout_seconds),
            limits=httpx.Limits(max_connections=100, max_keepalive_connections=20),
        )
        provider = HttpExternalProvider(provider_http_client)

        redis_client = Redis.from_url(
            settings.redis_url,
            decode_responses=True,
            socket_connect_timeout=1.0,
            socket_timeout=1.0,
        )
        cache = RedisTransactionCache(redis_client, ttl_seconds=settings.cache_ttl_seconds)
        transaction_service = TransactionService(repository, provider, cache)

        close_callbacks.extend(
            [
                provider_http_client.aclose,
                redis_client.aclose,
                engine.dispose,
            ]
        )

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        yield
        for close in close_callbacks:
            try:
                await close()
            except Exception:
                logger.exception("Failed to close an application resource")

    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description="API REST para ejecutar y consultar transacciones CREDIT y DEBIT en MXN.",
        lifespan=lifespan,
    )
    app.state.transaction_service = transaction_service
    app.state.settings = settings
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=list(settings.allowed_hosts))
    app.add_middleware(
        SecurityMiddleware,
        secret_token=settings.secret_token.get_secret_value(),
        max_request_body_bytes=settings.max_request_body_bytes,
    )
    app.include_router(router)

    @app.get("/health", tags=["operations"], include_in_schema=False)
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.exception_handler(RequestValidationError)
    async def request_validation_handler(
        _: Request,
        exc: RequestValidationError,
    ) -> JSONResponse:
        first_error = exc.errors()[0]
        field = ".".join(
            str(part) for part in first_error["loc"] if part not in {"body", "query"}
        )
        error_code = {
            "invalid_amount_scale": "INVALID_AMOUNT_SCALE",
        }.get(first_error["type"], "INVALID_REQUEST")
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            content={
                "detail": {
                    "code": error_code,
                    "field": field or None,
                    "message": first_error["msg"],
                }
            },
        )

    @app.exception_handler(BusinessRuleViolation)
    async def business_rule_handler(
        _: Request,
        exc: BusinessRuleViolation,
    ) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            content={
                "detail": {
                    "code": exc.code,
                    "field": exc.field,
                    "message": exc.message,
                }
            },
        )

    @app.exception_handler(TransactionExecutionUnavailable)
    async def provider_unavailable_handler(
        _: Request,
        exc: TransactionExecutionUnavailable,
    ) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={
                "detail": {
                    "code": exc.code,
                    "message": str(exc),
                    "transactionId": str(exc.transaction_id),
                }
            },
        )

    configure_openapi_security(app)
    return app


app = create_app()
