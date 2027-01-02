"""Local Noviq API served by Uvicorn."""

from pathlib import Path
from typing import Literal

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from pydantic import BaseModel
from starlette.exceptions import HTTPException

from noviq import __version__
from noviq.api import analytics, datasets
from noviq.api.requests import APIError, RequestLog, http_error, validation_error
from noviq.workspace import WORKSPACE


class Health(BaseModel):
    status: Literal["ok"]
    version: str


def create_app(workspace: Path = WORKSPACE) -> FastAPI:
    app = FastAPI(
        title="Noviq API",
        version=__version__,
        redirect_slashes=False,
        responses={500: {"model": APIError}},
    )
    app.add_middleware(RequestLog)
    app.add_exception_handler(HTTPException, http_error)
    app.add_exception_handler(RequestValidationError, validation_error)
    app.state.workspace = workspace.resolve()
    app.include_router(datasets.router)
    app.include_router(analytics.router)

    @app.get("/health", tags=["Service"])
    async def health() -> Health:
        """Check that the API responds without accessing datasets or other services."""
        return Health(status="ok", version=__version__)

    return app


app = create_app()
