"""Request correlation, safe HTTP errors and timing at the ASGI boundary."""

import json
import logging
from time import perf_counter
from uuid import UUID, uuid4

from fastapi import Request
from fastapi.exceptions import RequestValidationError
from pydantic import BaseModel
from starlette.datastructures import MutableHeaders
from starlette.exceptions import HTTPException
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

logger = logging.getLogger("uvicorn.error.noviq")
_METHODS = {"GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"}
_CODES = {
    401: "unauthorized",
    404: "not_found",
    405: "method_not_allowed",
    409: "workspace_full",
    413: "upload_too_large",
    415: "unsupported_format",
    422: "invalid_request",
    500: "internal_error",
}


class APIError(BaseModel):
    error: str
    request_id: UUID


def _error(status: int, request_id: UUID) -> JSONResponse:
    error = APIError(error=_CODES.get(status, "http_error"), request_id=request_id)
    return JSONResponse(error.model_dump(mode="json"), status_code=status)


async def http_error(request: Request, exc: HTTPException) -> JSONResponse:
    response = _error(exc.status_code, request.state.request_id)
    if exc.status_code == 401:
        response.headers["WWW-Authenticate"] = "Bearer"
    if exc.status_code == 405 and exc.headers and "Allow" in exc.headers:
        response.headers["Allow"] = exc.headers["Allow"]
    return response


async def validation_error(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    # Validation details can contain raw user input.
    return _error(422, request.state.request_id)


class RequestLog:
    """Keep timing and response state local to each concurrent HTTP call."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        start = perf_counter()
        request_id = uuid4()
        scope.setdefault("state", {})["request_id"] = request_id
        status = None
        outcome = "interrupted"

        async def send_response(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                headers = MutableHeaders(scope=message)
                headers["X-Request-ID"] = str(request_id)
                headers["Cache-Control"] = "no-store"
            await send(message)

        try:
            await self.app(scope, receive, send_response)
            if status is not None:
                if status >= 500:
                    outcome = "server_error"
                elif status >= 400:
                    outcome = "client_error"
                else:
                    outcome = "success"
        except Exception:  # noqa: BLE001 - redact unexpected application errors here
            outcome = "server_error"
            if status is not None:
                # Headers already went out. Never send a second response or
                # pass a potentially sensitive exception message to Uvicorn.
                raise RuntimeError("Response interrupted") from None
            await _error(500, request_id)(scope, receive, send_response)
        finally:
            method = scope["method"]
            event = {
                "event": "http_request",
                "request_id": str(request_id),
                "method": method if method in _METHODS else "OTHER",
                "route": getattr(scope.get("route"), "path", None),
                "status": status,
                "outcome": outcome,
                "duration_ms": round((perf_counter() - start) * 1000, 3),
            }
            logger.info(json.dumps(event))
