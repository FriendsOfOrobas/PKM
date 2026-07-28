"""Request and response schemas."""

from __future__ import annotations

from pydantic import BaseModel, Field, field_validator

TITLE_MAX = 200


def _clean_title(value: str) -> str:
    cleaned = " ".join(value.split())
    if not cleaned:
        raise ValueError("title must not be blank")
    return cleaned


def _clean_tags(values: list[str]) -> list[str]:
    """Normalise to lowercase, drop blanks, preserve first-seen order."""
    seen: dict[str, None] = {}
    for value in values:
        tag = " ".join(value.split()).lower().lstrip("#")
        if tag:
            seen.setdefault(tag, None)
    return list(seen)


class NoteCreate(BaseModel):
    title: str = Field(max_length=TITLE_MAX)
    content: str = ""
    tags: list[str] = Field(default_factory=list)

    _norm_title = field_validator("title")(_clean_title)
    _norm_tags = field_validator("tags")(_clean_tags)


class NoteUpdate(BaseModel):
    """Partial update; omitted fields are left untouched."""

    title: str | None = Field(default=None, max_length=TITLE_MAX)
    content: str | None = None
    tags: list[str] | None = None

    @field_validator("title")
    @classmethod
    def _norm_title(cls, value: str | None) -> str | None:
        return None if value is None else _clean_title(value)

    @field_validator("tags")
    @classmethod
    def _norm_tags(cls, value: list[str] | None) -> list[str] | None:
        return None if value is None else _clean_tags(value)


class Note(BaseModel):
    id: int
    title: str
    content: str
    created_at: str
    updated_at: str
    tags: list[str] = Field(default_factory=list)


class NoteSummary(BaseModel):
    id: int
    title: str
    created_at: str
    updated_at: str
    tags: list[str] = Field(default_factory=list)


class SearchHit(BaseModel):
    id: int
    title: str
    snippet: str
    # FTS5 bm25 score; lower is a better match.
    score: float


class Backlink(BaseModel):
    """A note that links to the note being inspected."""

    id: int
    title: str


class OutgoingLink(BaseModel):
    target_title: str
    # None when the link points at a note that does not exist yet.
    target_id: int | None


class LinksResponse(BaseModel):
    outgoing: list[OutgoingLink] = Field(default_factory=list)
    backlinks: list[Backlink] = Field(default_factory=list)


class TagCount(BaseModel):
    name: str
    count: int


class Health(BaseModel):
    status: str
    release: str
    notes: int
