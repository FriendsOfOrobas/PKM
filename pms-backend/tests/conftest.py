from __future__ import annotations

import sqlite3
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.db import Database
from main import create_app

OBSIDIAN_SECRET = "sekret-obsidiana-do-testow"
TELEGRAM_SECRET = "sekret-telegrama-do-testow"
ALLOWED_CHAT_ID = 424242


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    """W pełni skonfigurowany gateway - oba kanały aktywne."""
    return Settings(
        db_path=tmp_path / "pms-test.db",
        release="test-release",
        vault_path=tmp_path / "vault",
        obsidian_webhook_secret=OBSIDIAN_SECRET,
        telegram_bot_token="token-bota",
        telegram_allowed_chat_id=ALLOWED_CHAT_ID,
        telegram_webhook_secret=TELEGRAM_SECRET,
    )


@pytest.fixture
def database(settings: Settings) -> Iterator[Database]:
    db = Database(settings.db_path)
    db.setup()
    yield db
    db.close()


@pytest.fixture
def conn(database: Database) -> Iterator[sqlite3.Connection]:
    """Połączenie do bezpośredniego testowania queue_managera."""
    with database.connect() as connection:
        yield connection


@pytest.fixture
def client_factory() -> Iterator[Callable[[Settings], TestClient]]:
    """Buduje klienta na dowolnych ustawieniach - do testów braku konfiguracji."""
    opened: list[TestClient] = []

    def factory(custom: Settings) -> TestClient:
        client = TestClient(create_app(custom))
        client.__enter__()
        opened.append(client)
        return client

    yield factory

    for client in opened:
        client.__exit__(None, None, None)


@pytest.fixture
def client(settings: Settings, client_factory: Callable[[Settings], TestClient]) -> TestClient:
    return client_factory(settings)
