"""JSON boundaries shared by the read-only analytics routes."""

import json
from collections.abc import AsyncIterator, Callable, Coroutine
from typing import Any

from fastapi import HTTPException, Request, Response
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute

from noviq.analytics.numeric import parse_number
from noviq.api.requests import APIError

MAX_ARGUMENT_BYTES = 16 * 1024
MAX_RESULT_BYTES = 128 * 1024


def _object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("Duplicate JSON field.")
    return result


def _number(token: str) -> float:
    # Check the original token before JSON decoding can round a filter threshold.
    value = parse_number(token)
    if value is None:
        raise ValueError("Unsupported numeric threshold.")
    return value


class _AnalysisRequest(Request):
    async def stream(self) -> AsyncIterator[bytes]:
        size = 0
        async for chunk in super().stream():
            size += len(chunk)
            if size > MAX_ARGUMENT_BYTES:
                raise HTTPException(413)
            yield chunk

    async def json(self) -> object:
        try:
            return json.loads(
                (await self.body()).decode("utf-8"),
                object_pairs_hook=_object,
                parse_float=_number,
                parse_constant=_number,
            )
        except (ValueError, RecursionError):
            raise HTTPException(422) from None


class AnalysisRoute(APIRoute):
    """Check the final serialized result before sending any bytes to the client."""

    def get_route_handler(self) -> Callable[[Request], Coroutine[Any, Any, Response]]:
        handle = super().get_route_handler()

        async def bounded(request: Request) -> Response:
            if request.method == "POST":
                media = request.headers.get("content-type", "").partition(";")[0]
                if media.strip().lower() != "application/json":
                    raise HTTPException(415)
            try:
                response = await handle(
                    _AnalysisRequest(request.scope, request.receive)
                )
            except HTTPException as exc:
                if exc.status_code != 413:
                    raise
                error = APIError(
                    error="request_too_large", request_id=request.state.request_id
                )
                return JSONResponse(error.model_dump(mode="json"), status_code=413)
            if len(response.body) > MAX_RESULT_BYTES:
                error = APIError(
                    error="result_too_large", request_id=request.state.request_id
                )
                return JSONResponse(error.model_dump(mode="json"), status_code=422)
            return response

        return bounded
