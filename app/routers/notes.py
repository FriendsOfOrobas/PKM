"""Note CRUD and the link graph around a note."""

from __future__ import annotations

import sqlite3
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status

from app import repository
from app.deps import get_db
from app.models import LinksResponse, Note, NoteCreate, NoteSummary, NoteUpdate

router = APIRouter(prefix="/notes", tags=["notes"])

DbConn = Annotated[sqlite3.Connection, Depends(get_db)]


@router.post("", response_model=Note, status_code=status.HTTP_201_CREATED)
def create_note(payload: NoteCreate, conn: DbConn) -> Note:
    try:
        return repository.create_note(conn, payload)
    except repository.DuplicateTitleError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc


@router.get("", response_model=list[NoteSummary])
def list_notes(
    conn: DbConn,
    tag: str | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[NoteSummary]:
    return repository.list_notes(conn, tag=tag, limit=limit, offset=offset)


@router.get("/{note_id}", response_model=Note)
def get_note(note_id: int, conn: DbConn) -> Note:
    note = repository.get_note(conn, note_id)
    if note is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "note not found")
    return note


@router.patch("/{note_id}", response_model=Note)
def update_note(note_id: int, payload: NoteUpdate, conn: DbConn) -> Note:
    try:
        note = repository.update_note(conn, note_id, payload)
    except repository.DuplicateTitleError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
    if note is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "note not found")
    return note


@router.delete("/{note_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_note(note_id: int, conn: DbConn) -> Response:
    if not repository.delete_note(conn, note_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "note not found")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{note_id}/links", response_model=LinksResponse)
def get_links(note_id: int, conn: DbConn) -> LinksResponse:
    if repository.get_note(conn, note_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "note not found")
    return repository.get_links(conn, note_id)
