"""Tag listing."""

from __future__ import annotations

import sqlite3
from typing import Annotated

from fastapi import APIRouter, Depends

from app import repository
from app.deps import get_db
from app.models import TagCount

router = APIRouter(prefix="/tags", tags=["tags"])

DbConn = Annotated[sqlite3.Connection, Depends(get_db)]


@router.get("", response_model=list[TagCount])
def list_tags(conn: DbConn) -> list[TagCount]:
    return repository.list_tags(conn)
