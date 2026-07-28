"""All database access lives here; routers stay free of SQL."""

from __future__ import annotations

import sqlite3
from datetime import UTC, datetime

from app.models import (
    Backlink,
    LinksResponse,
    Note,
    NoteCreate,
    NoteSummary,
    NoteUpdate,
    OutgoingLink,
    SearchHit,
    TagCount,
)
from app.text import build_fts_query, extract_wikilinks


class DuplicateTitleError(Exception):
    """Raised when a note title collides with an existing one."""

    def __init__(self, title: str) -> None:
        super().__init__(f"a note titled {title!r} already exists")
        self.title = title


def utcnow() -> str:
    """Timestamp in ISO-8601 with a `Z` suffix, stable across platforms."""
    return datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


# --------------------------------------------------------------------------
# tags
# --------------------------------------------------------------------------


def _set_tags(conn: sqlite3.Connection, note_id: int, tags: list[str]) -> None:
    conn.execute("DELETE FROM note_tags WHERE note_id = ?", (note_id,))
    for tag in tags:
        conn.execute("INSERT OR IGNORE INTO tags(name) VALUES (?)", (tag,))
        row = conn.execute("SELECT id FROM tags WHERE name = ?", (tag,)).fetchone()
        conn.execute(
            "INSERT OR IGNORE INTO note_tags(note_id, tag_id) VALUES (?, ?)",
            (note_id, row["id"]),
        )


def _tags_for(conn: sqlite3.Connection, note_id: int) -> list[str]:
    rows = conn.execute(
        """
        SELECT t.name FROM tags t
        JOIN note_tags nt ON nt.tag_id = t.id
        WHERE nt.note_id = ?
        ORDER BY t.name
        """,
        (note_id,),
    ).fetchall()
    return [row["name"] for row in rows]


def list_tags(conn: sqlite3.Connection) -> list[TagCount]:
    """Tags that are actually in use, most used first."""
    rows = conn.execute(
        """
        SELECT t.name AS name, COUNT(nt.note_id) AS count
        FROM tags t
        JOIN note_tags nt ON nt.tag_id = t.id
        GROUP BY t.id
        ORDER BY count DESC, t.name ASC
        """
    ).fetchall()
    return [TagCount(name=row["name"], count=row["count"]) for row in rows]


# --------------------------------------------------------------------------
# links
# --------------------------------------------------------------------------


def _sync_links(conn: sqlite3.Connection, note_id: int, content: str) -> None:
    """Rewrite the outgoing links of a note from its content."""
    conn.execute("DELETE FROM links WHERE source_id = ?", (note_id,))
    for target in extract_wikilinks(content):
        row = conn.execute("SELECT id FROM notes WHERE title = ?", (target,)).fetchone()
        conn.execute(
            "INSERT OR IGNORE INTO links(source_id, target_title, target_id) VALUES (?, ?, ?)",
            (note_id, target, row["id"] if row else None),
        )


def _reresolve_incoming(conn: sqlite3.Connection, note_id: int, title: str) -> None:
    """Re-point links at `note_id` after it is created or renamed.

    Links that named the old title become unresolved again; links that named
    the new title latch on.
    """
    conn.execute(
        "UPDATE links SET target_id = NULL WHERE target_id = ? AND target_title <> ?",
        (note_id, title),
    )
    conn.execute(
        "UPDATE links SET target_id = ? WHERE target_title = ? AND target_id IS NULL",
        (note_id, title),
    )


def get_links(conn: sqlite3.Connection, note_id: int) -> LinksResponse:
    outgoing = conn.execute(
        "SELECT target_title, target_id FROM links WHERE source_id = ? ORDER BY target_title",
        (note_id,),
    ).fetchall()
    backlinks = conn.execute(
        """
        SELECT n.id AS id, n.title AS title
        FROM links l
        JOIN notes n ON n.id = l.source_id
        WHERE l.target_id = ? AND l.source_id <> ?
        ORDER BY n.title
        """,
        (note_id, note_id),
    ).fetchall()
    return LinksResponse(
        outgoing=[
            OutgoingLink(target_title=row["target_title"], target_id=row["target_id"])
            for row in outgoing
        ],
        backlinks=[Backlink(id=row["id"], title=row["title"]) for row in backlinks],
    )


# --------------------------------------------------------------------------
# notes
# --------------------------------------------------------------------------


def _note_from_row(conn: sqlite3.Connection, row: sqlite3.Row) -> Note:
    return Note(
        id=row["id"],
        title=row["title"],
        content=row["content"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
        tags=_tags_for(conn, row["id"]),
    )


def create_note(conn: sqlite3.Connection, data: NoteCreate) -> Note:
    now = utcnow()
    try:
        cursor = conn.execute(
            "INSERT INTO notes(title, content, created_at, updated_at) VALUES (?, ?, ?, ?)",
            (data.title, data.content, now, now),
        )
    except sqlite3.IntegrityError as exc:
        raise DuplicateTitleError(data.title) from exc

    note_id = int(cursor.lastrowid or 0)
    _set_tags(conn, note_id, data.tags)
    _sync_links(conn, note_id, data.content)
    _reresolve_incoming(conn, note_id, data.title)
    return get_note(conn, note_id)  # type: ignore[return-value]


def get_note(conn: sqlite3.Connection, note_id: int) -> Note | None:
    row = conn.execute("SELECT * FROM notes WHERE id = ?", (note_id,)).fetchone()
    return _note_from_row(conn, row) if row else None


def get_note_by_title(conn: sqlite3.Connection, title: str) -> Note | None:
    row = conn.execute("SELECT * FROM notes WHERE title = ?", (title,)).fetchone()
    return _note_from_row(conn, row) if row else None


def list_notes(
    conn: sqlite3.Connection,
    *,
    tag: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[NoteSummary]:
    if tag:
        rows = conn.execute(
            """
            SELECT n.* FROM notes n
            JOIN note_tags nt ON nt.note_id = n.id
            JOIN tags t       ON t.id = nt.tag_id
            WHERE t.name = ?
            ORDER BY n.updated_at DESC, n.id DESC
            LIMIT ? OFFSET ?
            """,
            (tag.lower(), limit, offset),
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT * FROM notes ORDER BY updated_at DESC, id DESC LIMIT ? OFFSET ?",
            (limit, offset),
        ).fetchall()
    return [
        NoteSummary(
            id=row["id"],
            title=row["title"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
            tags=_tags_for(conn, row["id"]),
        )
        for row in rows
    ]


def update_note(conn: sqlite3.Connection, note_id: int, data: NoteUpdate) -> Note | None:
    current = conn.execute("SELECT * FROM notes WHERE id = ?", (note_id,)).fetchone()
    if current is None:
        return None

    title = data.title if data.title is not None else current["title"]
    content = data.content if data.content is not None else current["content"]

    try:
        conn.execute(
            "UPDATE notes SET title = ?, content = ?, updated_at = ? WHERE id = ?",
            (title, content, utcnow(), note_id),
        )
    except sqlite3.IntegrityError as exc:
        raise DuplicateTitleError(title) from exc

    if data.tags is not None:
        _set_tags(conn, note_id, data.tags)
    if data.content is not None:
        _sync_links(conn, note_id, content)
    if data.title is not None:
        _reresolve_incoming(conn, note_id, title)
    return get_note(conn, note_id)


def delete_note(conn: sqlite3.Connection, note_id: int) -> bool:
    cursor = conn.execute("DELETE FROM notes WHERE id = ?", (note_id,))
    return cursor.rowcount > 0


def count_notes(conn: sqlite3.Connection) -> int:
    row = conn.execute("SELECT COUNT(*) AS n FROM notes").fetchone()
    return int(row["n"])


# --------------------------------------------------------------------------
# search
# --------------------------------------------------------------------------


def search_notes(conn: sqlite3.Connection, query: str, *, limit: int = 20) -> list[SearchHit]:
    match = build_fts_query(query)
    if not match:
        return []
    rows = conn.execute(
        """
        SELECT n.id AS id,
               n.title AS title,
               snippet(notes_fts, 1, '[', ']', '…', 16) AS snippet,
               bm25(notes_fts) AS score
        FROM notes_fts
        JOIN notes n ON n.id = notes_fts.rowid
        WHERE notes_fts MATCH ?
        ORDER BY score
        LIMIT ?
        """,
        (match, limit),
    ).fetchall()
    return [
        SearchHit(
            id=row["id"],
            title=row["title"],
            snippet=row["snippet"] or "",
            score=row["score"],
        )
        for row in rows
    ]
