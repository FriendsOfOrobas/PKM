"""SQLite connection handling and schema bootstrapping."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

SCHEMA_PATH = Path(__file__).with_name("schema.sql")

# Shared-cache URI so that every ":memory:" connection sees the same database.
_MEMORY_URI = "file:pkm_memory?mode=memory&cache=shared"


def _configure(conn: sqlite3.Connection) -> None:
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 5000")


class Database:
    """Owns the database file and hands out short-lived connections.

    SQLite connections are cheap, and a per-request connection keeps us clear
    of cross-thread reuse when FastAPI runs sync endpoints in its threadpool.
    """

    def __init__(self, path: Path | str) -> None:
        self.path = Path(path)
        self._is_memory = str(path) == ":memory:"
        # An in-memory database lives only as long as a connection to it does,
        # so hold one open for the lifetime of the Database.
        self._keepalive: sqlite3.Connection | None = None

    def _open(self) -> sqlite3.Connection:
        if self._is_memory:
            conn = sqlite3.connect(_MEMORY_URI, uri=True)
        else:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            conn = sqlite3.connect(self.path)
        _configure(conn)
        return conn

    def setup(self) -> None:
        """Create the schema and enable WAL. Safe to call repeatedly."""
        if self._is_memory and self._keepalive is None:
            self._keepalive = self._open()

        with self.connect() as conn:
            if not self._is_memory:
                # WAL is persistent and unsupported for in-memory databases.
                conn.execute("PRAGMA journal_mode = WAL")
            conn.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))

    def close(self) -> None:
        if self._keepalive is not None:
            self._keepalive.close()
            self._keepalive = None

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        """Yield a connection, committing on success and rolling back on error."""
        conn = self._open()
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()
