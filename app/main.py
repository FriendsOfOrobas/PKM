"""Application factory."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app import __version__
from app.config import Settings, settings_from_env
from app.db import Database
from app.routers import health, notes, search, tags


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build an app instance. Tests pass their own settings to get an isolated DB."""
    resolved = settings or settings_from_env()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        database = Database(resolved.db_path)
        database.setup()
        app.state.database = database
        app.state.settings = resolved
        try:
            yield
        finally:
            database.close()

    app = FastAPI(
        title="PKM",
        version=__version__,
        summary="Self-hosted personal knowledge management",
        lifespan=lifespan,
    )
    app.include_router(health.router)
    app.include_router(notes.router)
    app.include_router(search.router)
    app.include_router(tags.router)
    return app


app = create_app()
