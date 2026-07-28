"""Parsowanie wikilinków w treści notatek.

Bez dostępu do bazy, żeby dało się to testować wprost.

Gateway (Krok 3) tego nie używa - to narzędzie dla Vault Managera, który w
Kroku 4 wstawia `[[...]]` do notatek i musi umieć odczytać, co już tam jest.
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
