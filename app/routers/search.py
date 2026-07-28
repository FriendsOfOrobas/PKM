"""Full-text search across notes."""

from __future__ import annotations

import sqlite3
from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app import repository
from app.deps import get_db
from app.models import SearchHit

router = APIRouter(tags=["search"])

DbConn = Annotated[sqlite3.Connection, Depends(get_db)]


@router.get("/search", response_model=list[SearchHit])
def search(
    conn: DbConn,
    q: Annotated[str, Query(description="Free-text query; operators are matched literally")],
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
) -> list[SearchHit]:
    return repository.search_notes(conn, q, limit=limit)
