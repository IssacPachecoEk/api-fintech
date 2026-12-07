import os

import httpx
import pytest

from tests.security.helpers import authorization_header, security_test_client


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "/health"),
        ("GET", "/transactions"),
        ("HEAD", "/transactions"),
        ("OPTIONS", "/transactions"),
        ("POST", "/transactions"),
        ("GET", "/does-not-exist"),
        ("GET", "/docs"),
        ("GET", "/redoc"),
        ("GET", "/openapi.json"),
    ],
)
async def test_every_endpoint_requires_a_token(method: str, path: str) -> None:
    async with security_test_client() as client:
        response = await client.request(method, path)

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"
    if method == "HEAD":
        assert response.content == b""
    else:
        assert response.json()["detail"]["code"] == "UNAUTHORIZED"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "authorization",
    [
        "Bearer wrong-token-that-is-long-enough-but-not-correct",
        "Basic Zm9vOmJhcg==",
        "bearer",
        "Bearer ",
        "Bearer token with spaces",
        "Token 0123456789abcdef0123456789abcdef",
    ],
)
async def test_rejects_malformed_or_invalid_authorization(authorization: str) -> None:
    async with security_test_client() as client:
        response = await client.get("/health", headers={"Authorization": authorization})

    assert response.status_code == 401
    assert os.environ["SECRET_TOKEN"] not in response.text


@pytest.mark.asyncio
async def test_rejects_duplicate_authorization_headers() -> None:
    valid_header = f"Bearer {os.environ['SECRET_TOKEN']}"
    request = httpx.Request(
        "GET",
        "http://testserver/health",
        headers=[
            ("Authorization", valid_header),
            ("Authorization", valid_header),
        ],
    )

    async with security_test_client() as client:
        response = await client.send(request)

    assert response.status_code == 401


@pytest.mark.asyncio
async def test_does_not_accept_token_in_query_or_cookie() -> None:
    token = os.environ["SECRET_TOKEN"]
    async with security_test_client() as client:
        client.cookies.set("SECRET_TOKEN", token)
        query_response = await client.get("/health", params={"token": token})
        cookie_response = await client.get("/health")

    assert query_response.status_code == 401
    assert cookie_response.status_code == 401
    assert token not in query_response.text
    assert token not in cookie_response.text


@pytest.mark.asyncio
async def test_accepts_the_exact_bearer_token() -> None:
    async with security_test_client() as client:
        response = await client.get("/health", headers=authorization_header())

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


@pytest.mark.asyncio
async def test_documentation_and_openapi_are_authenticated() -> None:
    async with security_test_client() as client:
        docs_response = await client.get("/docs", headers=authorization_header())
        redoc_response = await client.get("/redoc", headers=authorization_header())
        schema_response = await client.get("/openapi.json", headers=authorization_header())

    assert docs_response.status_code == 200
    assert redoc_response.status_code == 200
    assert schema_response.status_code == 200
    schema = schema_response.json()
    assert schema["components"]["securitySchemes"]["BearerAuth"] == {
        "type": "http",
        "scheme": "bearer",
        "description": "Valor exacto configurado en SECRET_TOKEN.",
    }
    assert schema["security"] == [{"BearerAuth": []}]
    assert os.environ["SECRET_TOKEN"] not in schema_response.text
