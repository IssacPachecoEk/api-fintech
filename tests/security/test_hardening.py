import os

import httpx
import pytest
from pydantic import ValidationError

from app.config import Settings
from tests.security.helpers import (
    SecurityStubService,
    authorization_header,
    security_test_client,
)


@pytest.mark.asyncio
async def test_adds_security_headers_to_success_and_error_responses() -> None:
    async with security_test_client() as client:
        success = await client.get("/health", headers=authorization_header())
        unauthorized = await client.get("/health")

    for response in (success, unauthorized):
        assert response.headers["cache-control"] == "no-store"
        assert response.headers["content-security-policy"].startswith("default-src 'none'")
        assert response.headers["permissions-policy"] == "camera=(), geolocation=(), microphone=()"
        assert response.headers["referrer-policy"] == "no-referrer"
        assert response.headers["x-content-type-options"] == "nosniff"
        assert response.headers["x-frame-options"] == "DENY"


@pytest.mark.asyncio
async def test_adds_hsts_only_when_transport_is_https() -> None:
    async with security_test_client(base_url="http://testserver") as http_client:
        http_response = await http_client.get("/health", headers=authorization_header())
    async with security_test_client(base_url="https://testserver") as https_client:
        https_response = await https_client.get("/health", headers=authorization_header())

    assert "strict-transport-security" not in http_response.headers
    assert https_response.headers["strict-transport-security"] == (
        "max-age=31536000; includeSubDomains"
    )


@pytest.mark.asyncio
async def test_rejects_untrusted_host_even_with_valid_token() -> None:
    async with security_test_client() as client:
        response = await client.get(
            "/health",
            headers={**authorization_header(), "Host": "attacker.example"},
        )

    assert response.status_code == 400
    assert response.headers["x-frame-options"] == "DENY"


@pytest.mark.asyncio
async def test_rejects_oversized_request_before_application_code() -> None:
    service = SecurityStubService()
    async with security_test_client(service, max_request_body_bytes=1024) as client:
        response = await client.post(
            "/transactions",
            headers={**authorization_header(), "Content-Type": "application/json"},
            content=b"x" * 1025,
        )

    assert response.status_code == 413
    assert response.json()["detail"]["code"] == "PAYLOAD_TOO_LARGE"
    assert service.command is None


@pytest.mark.asyncio
async def test_rejects_ambiguous_content_length() -> None:
    request = httpx.Request(
        "POST",
        "http://testserver/transactions",
        headers=[
            ("Authorization", f"Bearer {os.environ['SECRET_TOKEN']}"),
            ("Content-Type", "application/json"),
            ("Content-Length", "2"),
            ("Content-Length", "2"),
        ],
        content=b"{}",
    )
    async with security_test_client() as client:
        response = await client.send(request)

    assert response.status_code == 400
    assert response.json()["detail"]["code"] == "INVALID_CONTENT_LENGTH"


@pytest.mark.asyncio
async def test_method_override_and_trace_do_not_bypass_routing() -> None:
    async with security_test_client() as client:
        override = await client.post(
            "/transactions",
            headers={**authorization_header(), "X-HTTP-Method-Override": "GET"},
            json={},
        )
        trace = await client.request("TRACE", "/transactions", headers=authorization_header())

    assert override.status_code == 422
    assert trace.status_code == 405


@pytest.mark.asyncio
async def test_injection_payload_stays_data_and_does_not_change_query_shape() -> None:
    service = SecurityStubService()
    payload = "' OR 1=1 --"
    async with security_test_client(service) as client:
        response = await client.get(
            "/transactions",
            params={"accountId": payload},
            headers=authorization_header(),
        )

    assert response.status_code == 200
    assert response.json()["total"] == 0
    assert service.filters is not None
    assert service.filters.account_id == payload


@pytest.mark.asyncio
async def test_xss_payload_is_not_reflected_in_validation_error() -> None:
    payload = "<script>alert(document.domain)</script>"
    async with security_test_client() as client:
        response = await client.post(
            "/transactions",
            headers=authorization_header(),
            json={
                "accountId": "acc-security-test",
                "type": "TRANSFER",
                "amount": 1500,
                "currency": "MXN",
                "description": payload,
            },
        )

    assert response.status_code == 422
    assert payload not in response.text


def test_secret_is_required_strong_ascii_and_masked() -> None:
    with pytest.raises(ValidationError):
        Settings(secret_token="too-short")
    with pytest.raises(ValidationError):
        Settings(secret_token="á" * 32)
    with pytest.raises(ValidationError):
        Settings(secret_token="a" * 31 + " ")

    settings = Settings(secret_token=os.environ["SECRET_TOKEN"])
    assert os.environ["SECRET_TOKEN"] not in repr(settings)
    assert str(settings.secret_token) == "**********"
