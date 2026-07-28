"""Wspólne zależności FastAPI."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, Request

from app.config import Settings
from app.db import Database


def get_db(request: Request) -> Iterator[sqlite3.Connection]:
    """Połączenie na czas jednego żądania, zatwierdzane po powrocie handlera."""
    database: Database = request.app.state.database
    with database.connect() as conn:
        yield conn


def get_settings(request: Request) -> Settings:
    settings: Settings = request.app.state.settings
    return settings


DbConn = Annotated[sqlite3.Connection, Depends(get_db)]
AppSettings = Annotated[Settings, Depends(get_settings)]
