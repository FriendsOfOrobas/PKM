"""Lock/Queue Manager - kolejka zadań i blokady na plikach Vaulta.

Cały dostęp do SQLite mieszka tutaj. Kanały i gateway nie widzą SQL-a.

Krok 4 (Manager Agent w CrewAI) będzie wołał `next_pending()` i
`set_status()` bezpośrednio z Pythona; endpointy HTTP w `main.py` są tylko
tymczasową obwodnicą do ręcznych testów bez Crew.
"""

from __future__ import annotations

import sqlite3
from datetime import UTC, datetime, timedelta

from app.models import FileLock, NewTask, TaskStatus, VaultTask

# Statusy, po których zadanie nie wróci już do obiegu.
TERMINAL_STATUSES = (TaskStatus.DONE, TaskStatus.FAILED)


def utcnow() -> str:
    """Znacznik czasu ISO-8601 z sufiksem Z, sortowalny leksykograficznie."""
    return datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _task(row: sqlite3.Row) -> VaultTask:
    return VaultTask(
        id=row["id"],
        source=row["source"],
        type=row["type"],
        status=row["status"],
        text=row["text"],
        target_path=row["target_path"],
        reply_to=row["reply_to"],
        result=row["result"],
        error=row["error"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


# --------------------------------------------------------------------------
# kolejka
# --------------------------------------------------------------------------


def enqueue(conn: sqlite3.Connection, task: NewTask) -> VaultTask:
    """Wstawia zadanie na koniec kolejki ze statusem `pending`."""
    now = utcnow()
    row = conn.execute(
        """
        INSERT INTO tasks(source, type, status, text, target_path, reply_to,
                          created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        RETURNING *
        """,
        (
            task.source.value,
            task.type.value,
            TaskStatus.PENDING.value,
            task.text,
            task.target_path,
            task.reply_to,
            now,
            now,
        ),
    ).fetchone()
    return _task(row)


def get_task(conn: sqlite3.Connection, task_id: int) -> VaultTask | None:
    row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
    return _task(row) if row else None


def list_tasks(
    conn: sqlite3.Connection,
    *,
    status: TaskStatus | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[VaultTask]:
    """Najnowsze zadania jako pierwsze - kolejność do wglądu, nie do pracy."""
    if status is None:
        rows = conn.execute(
            "SELECT * FROM tasks ORDER BY id DESC LIMIT ? OFFSET ?",
            (limit, offset),
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT * FROM tasks WHERE status = ? ORDER BY id DESC LIMIT ? OFFSET ?",
            (status.value, limit, offset),
        ).fetchall()
    return [_task(row) for row in rows]


def next_pending(conn: sqlite3.Connection) -> VaultTask | None:
    """Pobiera najstarsze oczekujące zadanie i oznacza je jako `in_progress`.

    Pojedynczy UPDATE ... RETURNING jest niepodzielny - SQLite serializuje
    pisarzy, więc dwóch odbiorców nigdy nie dostanie tego samego zadania.
    Rozbicie tego na SELECT, a potem UPDATE, otwierałoby dokładnie ten wyścig.
    """
    row = conn.execute(
        """
        UPDATE tasks
           SET status = ?, updated_at = ?
         WHERE id = (
               SELECT id FROM tasks
                WHERE status = ?
                ORDER BY id
                LIMIT 1
         )
        RETURNING *
        """,
        (TaskStatus.IN_PROGRESS.value, utcnow(), TaskStatus.PENDING.value),
    ).fetchone()
    return _task(row) if row else None


def set_status(
    conn: sqlite3.Connection,
    task_id: int,
    status: TaskStatus,
    *,
    result: str | None = None,
    error: str | None = None,
) -> VaultTask | None:
    """Zmienia status zadania; przy statusie końcowym zwalnia jego locki.

    Automatyczne zwolnienie jest celowe: zadanie, które padło, nie może
    zostawić pliku zablokowanego na zawsze.
    """
    row = conn.execute(
        """
        UPDATE tasks
           SET status = ?,
               result = COALESCE(?, result),
               error  = COALESCE(?, error),
               updated_at = ?
         WHERE id = ?
        RETURNING *
        """,
        (status.value, result, error, utcnow(), task_id),
    ).fetchone()
    if row is None:
        return None
    if status in TERMINAL_STATUSES:
        release_task_locks(conn, task_id)
    return _task(row)


def count_by_status(conn: sqlite3.Connection, status: TaskStatus) -> int:
    row = conn.execute(
        "SELECT COUNT(*) AS n FROM tasks WHERE status = ?", (status.value,)
    ).fetchone()
    return int(row["n"])


# --------------------------------------------------------------------------
# locki na plikach
# --------------------------------------------------------------------------


def acquire_lock(conn: sqlite3.Connection, path: str, task_id: int) -> bool:
    """Bierze lock na ścieżce. Zwraca False, jeśli plik jest już zajęty.

    Wyłączność wymusza klucz główny tabeli, nie sprawdzenie w Pythonie -
    dzięki temu nie ma okna między "sprawdź" a "zajmij".
    """
    try:
        conn.execute(
            "INSERT INTO file_locks(path, task_id, acquired_at) VALUES (?, ?, ?)",
            (path, task_id, utcnow()),
        )
    except sqlite3.IntegrityError:
        return False
    return True


def is_locked(conn: sqlite3.Connection, path: str) -> bool:
    row = conn.execute("SELECT 1 FROM file_locks WHERE path = ?", (path,)).fetchone()
    return row is not None


def get_lock(conn: sqlite3.Connection, path: str) -> FileLock | None:
    row = conn.execute("SELECT * FROM file_locks WHERE path = ?", (path,)).fetchone()
    if row is None:
        return None
    return FileLock(path=row["path"], task_id=row["task_id"], acquired_at=row["acquired_at"])


def release_lock(conn: sqlite3.Connection, path: str, task_id: int) -> bool:
    """Zwalnia lock, ale tylko jeśli należy do wskazanego zadania."""
    cursor = conn.execute("DELETE FROM file_locks WHERE path = ? AND task_id = ?", (path, task_id))
    return cursor.rowcount > 0


def release_task_locks(conn: sqlite3.Connection, task_id: int) -> int:
    """Zwalnia wszystkie locki zadania. Zwraca liczbę zwolnionych."""
    cursor = conn.execute("DELETE FROM file_locks WHERE task_id = ?", (task_id,))
    return cursor.rowcount


def list_locks(conn: sqlite3.Connection) -> list[FileLock]:
    rows = conn.execute("SELECT * FROM file_locks ORDER BY acquired_at, path").fetchall()
    return [
        FileLock(path=row["path"], task_id=row["task_id"], acquired_at=row["acquired_at"])
        for row in rows
    ]


def count_locks(conn: sqlite3.Connection) -> int:
    row = conn.execute("SELECT COUNT(*) AS n FROM file_locks").fetchone()
    return int(row["n"])


def release_stale_locks(conn: sqlite3.Connection, *, max_age_seconds: int) -> int:
    """Sprząta locki starsze niż `max_age_seconds`.

    Zabezpieczenie przed agentem, który padł bez zwolnienia blokady i
    zostawił notatkę nieedytowalną na stałe. Do wywołania z crona razem
    z Defragmenterem.
    """
    cutoff = datetime.now(UTC) - timedelta(seconds=max_age_seconds)
    stamp = cutoff.replace(microsecond=0).isoformat().replace("+00:00", "Z")
    cursor = conn.execute("DELETE FROM file_locks WHERE acquired_at < ?", (stamp,))
    return cursor.rowcount
