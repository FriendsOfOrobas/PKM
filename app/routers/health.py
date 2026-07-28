"""Liveness endpoint, also used as the post-deploy smoke check."""

from __future__ import annotations

import sqlite3
from typing import Annotated

from fastapi import APIRouter, Depends

from app import repository
from app.config import Settings
from app.deps import get_db, get_settings
from app.models import Health

router = APIRouter(tags=["health"])

DbConn = Annotated[sqlite3.Connection, Depends(get_db)]
AppSettings = Annotated[Settings, Depends(get_settings)]


@router.get("/health", response_model=Health)
def health(conn: DbConn, settings: AppSettings) -> Health:
    # Counting notes proves the database is reachable and the schema is present.
    return Health(status="ok", release=settings.release, notes=repository.count_notes(conn))
