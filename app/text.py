"""Pure text helpers: wikilink parsing and FTS5 query construction.

Kept free of database access so they stay cheap to test directly.
"""

from __future__ import annotations

import re

# [[Target]] or [[Target|alias shown to the reader]]
WIKILINK_RE = re.compile(r"\[\[\s*([^\[\]|]+?)\s*(?:\|[^\[\]]*)?\]\]")


def extract_wikilinks(content: str) -> list[str]:
    """Return the link targets in `content`, de-duplicated, in first-seen order."""
    found: dict[str, None] = {}
    for match in WIKILINK_RE.finditer(content):
        target = " ".join(match.group(1).split())
        if target:
            found.setdefault(target, None)
    return list(found)


def build_fts_query(raw: str, *, prefix: bool = True) -> str:
    """Turn user input into a safe FTS5 MATCH expression.

    Every term is wrapped in a quoted phrase, so operators a user happens to
    type (``*``, ``NEAR``, ``-``, ``OR``) are matched literally instead of
    changing the shape of the query. Returns ``""`` when nothing is searchable.
    """
    terms: list[str] = []
    for token in raw.split():
        # A token with no word characters tokenizes to nothing and would make
        # FTS5 reject the whole query.
        if not any(char.isalnum() for char in token):
            continue
        escaped = token.replace('"', '""')
        terms.append(f'"{escaped}"*' if prefix else f'"{escaped}"')
    return " AND ".join(terms)
