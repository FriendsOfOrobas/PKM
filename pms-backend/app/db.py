"""Połączenia do SQLite i bootstrap schematu.

WAL jest tu istotny nie dla wydajności, tylko dlatego, że gateway czyta
kolejkę (HTTP) w tym samym czasie, gdy agent ją zapisuje - w trybie
domyślnym czytelnik blokowałby pisarza.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

SCHEMA_PATH = Path(__file__).with_name("schema.sql")

# Wspólny cache, żeby każde połączenie ":memory:" widziało tę samą bazę.
_MEMORY_URI = "file:pms_memory?mode=memory&cache=shared"


def _configure(conn: sqlite3.Connection) -> None:
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    # Agent i gateway piszą do tej samej bazy; poczekaj zamiast wywalić się
    # od razu na "database is locked".
    conn.execute("PRAGMA busy_timeout = 5000")


class Database:
    """Właściciel pliku bazy, wydający krótko żyjące połączenia.

    Połączenie na żądanie omija problem współdzielenia jednego połączenia
    między wątkami puli FastAPI.
    """

    def __init__(self, path: Path | str) -> None:
        self.path = Path(path)
        self._is_memory = str(path) == ":memory:"
        # Baza w pamięci znika wraz z ostatnim połączeniem, więc trzymamy jedno.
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
        """Zakłada schemat i włącza WAL. Można wołać wielokrotnie."""
        if self._is_memory and self._keepalive is None:
            self._keepalive = self._open()

        with self.connect() as conn:
            if not self._is_memory:
                # WAL jest trwały i nieobsługiwany dla baz w pamięci.
                conn.execute("PRAGMA journal_mode = WAL")
            conn.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))

    def close(self) -> None:
        if self._keepalive is not None:
            self._keepalive.close()
            self._keepalive = None

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        """Połączenie zatwierdzane po sukcesie, wycofywane po wyjątku."""
        conn = self._open()
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()
