"""Shared FastAPI dependencies."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator

from fastapi import Request

from app.config import Settings
from app.db import Database


def get_db(request: Request) -> Iterator[sqlite3.Connection]:
    """A connection scoped to one request, committed when the handler returns."""
    database: Database = request.app.state.database
    with database.connect() as conn:
        yield conn


def get_settings(request: Request) -> Settings:
    settings: Settings = request.app.state.settings
    return settings
