"""Local Noviq API served by Uvicorn."""

from typing import Literal

from fastapi import FastAPI
from pydantic import BaseModel

from noviq import __version__


class Health(BaseModel):
    status: Literal["ok"]
    version: str


def create_app() -> FastAPI:
    app = FastAPI(title="Noviq API", version=__version__, redirect_slashes=False)

    @app.get("/health", tags=["Service"])
    async def health() -> Health:
        """Check that the API responds without accessing datasets or other services."""
        return Health(status="ok", version=__version__)

    return app


app = create_app()
