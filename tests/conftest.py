from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.db import Database
from app.main import create_app


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(db_path=tmp_path / "pkm-test.db", release="test-release")


@pytest.fixture
def database(settings: Settings) -> Iterator[Database]:
    db = Database(settings.db_path)
    db.setup()
    yield db
    db.close()


@pytest.fixture
def conn(database: Database) -> Iterator[sqlite3.Connection]:
    """A committed-on-exit connection for exercising the repository directly."""
    with database.connect() as connection:
        yield connection


@pytest.fixture
def client(settings: Settings) -> Iterator[TestClient]:
    with TestClient(create_app(settings)) as test_client:
        yield test_client
