import json
import secrets
from typing import Any

from fastapi import FastAPI
from starlette.types import ASGIApp, Message, Receive, Scope, Send


class RequestBodyTooLarge(Exception):
    pass


class SecurityMiddleware:
    """Autentica cada solicitud HTTP y aplica medidas de refuerzo a nivel de transporte."""

    def __init__(
        self,
        app: ASGIApp,
        *,
        secret_token: str,
        max_request_body_bytes: int,
    ) -> None:
        self._app = app
        self._secret_token = secret_token.encode("ascii")
        self._max_request_body_bytes = max_request_body_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self._app(scope, receive, send)
            return

        path = scope.get("path", "/")
        scheme = scope.get("scheme", "http")
        headers = scope.get("headers", [])

        if not self._is_authorized(headers):
            await self._json_response(
                send,
                status_code=401,
                code="UNAUTHORIZED",
                message="Credenciales inválidas.",
                path=path,
                scheme=scheme,
                extra_headers=[(b"www-authenticate", b"Bearer")],
            )
            return

        content_lengths = [value for name, value in headers if name.lower() == b"content-length"]
        if len(content_lengths) > 1:
            await self._json_response(
                send,
                status_code=400,
                code="INVALID_CONTENT_LENGTH",
                message="La longitud de la solicitud no es válida.",
                path=path,
                scheme=scheme,
            )
            return

        if content_lengths:
            try:
                content_length = int(content_lengths[0].decode("ascii"))
                if content_length < 0:
                    raise ValueError
            except (UnicodeDecodeError, ValueError):
                await self._json_response(
                    send,
                    status_code=400,
                    code="INVALID_CONTENT_LENGTH",
                    message="La longitud de la solicitud no es válida.",
                    path=path,
                    scheme=scheme,
                )
                return
            if content_length > self._max_request_body_bytes:
                await self._payload_too_large(send, path=path, scheme=scheme)
                return

        received_bytes = 0
        response_started = False

        async def limited_receive() -> Message:
            nonlocal received_bytes
            message = await receive()
            if message["type"] == "http.request":
                received_bytes += len(message.get("body", b""))
                if received_bytes > self._max_request_body_bytes:
                    raise RequestBodyTooLarge
            return message

        async def secure_send(message: Message) -> None:
            nonlocal response_started
            if message["type"] == "http.response.start":
                response_started = True
                security_headers = self._security_headers(path=path, scheme=scheme)
                protected_names = {name for name, _ in security_headers}
                response_headers = [
                    (name, value)
                    for name, value in message.get("headers", [])
                    if name.lower() not in protected_names
                ]
                message["headers"] = response_headers + security_headers
            await send(message)

        try:
            await self._app(scope, limited_receive, secure_send)
        except RequestBodyTooLarge:
            if response_started:
                raise
            await self._payload_too_large(send, path=path, scheme=scheme)

    def _is_authorized(self, headers: list[tuple[bytes, bytes]]) -> bool:
        values = [value for name, value in headers if name.lower() == b"authorization"]
        if len(values) != 1:
            return False

        value = values[0]
        if len(value) > len(self._secret_token) + 16:
            return False

        auth_scheme, separator, credentials = value.partition(b" ")
        if separator != b" " or auth_scheme.lower() != b"bearer" or not credentials:
            return False
        if b" " in credentials or b"\t" in credentials:
            return False
        return secrets.compare_digest(credentials, self._secret_token)

    async def _payload_too_large(self, send: Send, *, path: str, scheme: str) -> None:
        await self._json_response(
            send,
            status_code=413,
            code="PAYLOAD_TOO_LARGE",
            message="El cuerpo de la solicitud excede el límite permitido.",
            path=path,
            scheme=scheme,
        )

    async def _json_response(
        self,
        send: Send,
        *,
        status_code: int,
        code: str,
        message: str,
        path: str,
        scheme: str,
        extra_headers: list[tuple[bytes, bytes]] | None = None,
    ) -> None:
        body = json.dumps(
            {"detail": {"code": code, "message": message}},
            ensure_ascii=False,
            separators=(",", ":"),
        ).encode("utf-8")
        headers = [
            (b"content-type", b"application/json; charset=utf-8"),
            (b"content-length", str(len(body)).encode("ascii")),
            *(extra_headers or []),
            *self._security_headers(path=path, scheme=scheme),
        ]
        await send(
            {
                "type": "http.response.start",
                "status": status_code,
                "headers": headers,
            }
        )
        await send({"type": "http.response.body", "body": body})

    @staticmethod
    def _security_headers(*, path: str, scheme: str) -> list[tuple[bytes, bytes]]:
        if path.startswith(("/docs", "/redoc")):
            content_security_policy = (
                "default-src 'none'; "
                "script-src 'self' https://cdn.jsdelivr.net; "
                "style-src 'self' https://cdn.jsdelivr.net 'unsafe-inline'; "
                "img-src 'self' data: https://fastapi.tiangolo.com; "
                "connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"
            )
        else:
            content_security_policy = (
                "default-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"
            )

        headers = [
            (b"cache-control", b"no-store"),
            (b"pragma", b"no-cache"),
            (b"content-security-policy", content_security_policy.encode("ascii")),
            (b"permissions-policy", b"camera=(), geolocation=(), microphone=()"),
            (b"referrer-policy", b"no-referrer"),
            (b"x-content-type-options", b"nosniff"),
            (b"x-frame-options", b"DENY"),
            (b"x-permitted-cross-domain-policies", b"none"),
        ]
        if scheme == "https":
            headers.append(
                (b"strict-transport-security", b"max-age=31536000; includeSubDomains")
            )
        return headers


def configure_openapi_security(app: FastAPI) -> None:
    original_openapi = app.openapi

    def secured_openapi() -> dict[str, Any]:
        schema = original_openapi()
        components = schema.setdefault("components", {})
        security_schemes = components.setdefault("securitySchemes", {})
        security_schemes["BearerAuth"] = {
            "type": "http",
            "scheme": "bearer",
            "description": "Valor exacto configurado en SECRET_TOKEN.",
        }
        schema["security"] = [{"BearerAuth": []}]
        return schema

    app.openapi = secured_openapi
