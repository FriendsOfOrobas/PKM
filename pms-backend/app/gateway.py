"""Normalizacja żądań z kanałów do wspólnego `VaultTask` i wstawienie do kolejki.

Kanały (Obsidian, Telegram) różnią się tylko sposobem uwierzytelnienia i
kształtem body. Od momentu wejścia tutaj zadanie wygląda tak samo,
niezależnie skąd przyszło.
"""

from __future__ import annotations

import re
import sqlite3
import unicodedata
from pathlib import PurePosixPath

from app import queue_manager
from app.models import NewTask, TaskSource, TaskType, VaultTask

# Polskie "ł" nie ma dekompozycji unikodowej, więc NFKD go nie rozłoży -
# trzeba je odwzorować ręcznie, inaczej "znajdź" i "znajdz" rozjadą się.
_MANUAL_FOLD = str.maketrans({"ł": "l", "Ł": "L"})

# Komendy mają pierwszeństwo przed heurystyką na słowach kluczowych.
COMMAND_TYPES: dict[str, TaskType] = {
    "/vault": TaskType.VAULT_QUERY,
    "/research": TaskType.RESEARCH,
}

# Pytania o to, co już jest w Vaulcie - docelowo trafią wprost do Vector
# Store, bez odpalania pełnej Crew.
VAULT_QUERY_MARKERS = (
    "pokaz",
    "co mam",
    "co wiem",
    "znajdz",
    "wyszukaj",
    "szukaj",
    "przypomnij",
)

# Zlecenia researchu na zewnątrz. Sprawdzane przed markerami Vaulta, bo
# "przeszukaj" i "poszukaj" są bliskie "szukaj".
RESEARCH_MARKERS = (
    "sprawdz",
    "przeszukaj",
    "poszukaj",
    "zbadaj",
    "research",
    "dowiedz sie",
    "opracuj",
)


def fold(text: str) -> str:
    """Małe litery bez znaków diakrytycznych - do dopasowywania słów kluczowych."""
    lowered = text.translate(_MANUAL_FOLD).lower()
    decomposed = unicodedata.normalize("NFKD", lowered)
    return "".join(char for char in decomposed if not unicodedata.combining(char))


def _contains_phrase(haystack: str, phrase: str) -> bool:
    """Dopasowanie po granicy słowa, żeby "szukaj" nie łapało "przeszukaj"."""
    return re.search(rf"(?<!\w){re.escape(phrase)}(?!\w)", haystack) is not None


def classify_text(text: str) -> TaskType:
    """Zgaduje typ zadania na podstawie treści.

    To celowo prosta heurystyka. Manager Agent (Krok 4) i tak podejmie
    ostateczną decyzję - tutaj chodzi tylko o to, żeby krótkie pytanie o
    Vault nie odpalało pełnego researchu.
    """
    folded = fold(text.strip())

    first_word = folded.split(maxsplit=1)[0] if folded.split() else ""
    if first_word in COMMAND_TYPES:
        return COMMAND_TYPES[first_word]

    if any(_contains_phrase(folded, marker) for marker in RESEARCH_MARKERS):
        return TaskType.RESEARCH
    if any(_contains_phrase(folded, marker) for marker in VAULT_QUERY_MARKERS):
        return TaskType.VAULT_QUERY
    # Research jest głównym potokiem systemu, więc jest domyślny.
    return TaskType.RESEARCH


def strip_command(text: str) -> str:
    """Usuwa wiodącą komendę, zostawiając samą treść zlecenia."""
    stripped = text.strip()
    parts = stripped.split(maxsplit=1)
    if parts and fold(parts[0]) in COMMAND_TYPES:
        return parts[1].strip() if len(parts) > 1 else ""
    return stripped


class UnsafePathError(ValueError):
    """Ścieżka próbuje wyjść poza Vault."""


def safe_vault_path(raw: str) -> str:
    """Sprawdza, że ścieżka jest względna i nie ucieka z Vaulta.

    Agenci zapisują pod tą ścieżką pliki, więc `../../etc/cokolwiek` albo
    ścieżka bezwzględna muszą odpaść tutaj, zanim ktokolwiek dotknie dysku.
    """
    candidate = raw.strip().replace("\\", "/")
    if not candidate:
        raise UnsafePathError("ścieżka jest pusta")

    path = PurePosixPath(candidate)
    if path.is_absolute():
        raise UnsafePathError("ścieżka musi być względna wobec Vaulta")
    parts = [part for part in path.parts if part not in (".",)]
    if any(part == ".." for part in parts):
        raise UnsafePathError("ścieżka nie może wychodzić poza Vault")
    if not parts:
        raise UnsafePathError("ścieżka jest pusta")
    return str(PurePosixPath(*parts))


def normalize(
    source: TaskSource,
    text: str,
    *,
    target_path: str | None = None,
    reply_to: str | None = None,
) -> NewTask:
    """Zamienia surowe wejście z kanału na jednolity `NewTask`."""
    task_type = classify_text(text)
    body = strip_command(text)
    return NewTask(
        source=source,
        type=task_type,
        text=body or text.strip(),
        target_path=safe_vault_path(target_path) if target_path else None,
        reply_to=reply_to,
    )


def submit(
    conn: sqlite3.Connection,
    source: TaskSource,
    text: str,
    *,
    target_path: str | None = None,
    reply_to: str | None = None,
) -> VaultTask:
    """Normalizuje i kolejkuje - jedyna droga, którą kanały tworzą zadania."""
    task = normalize(source, text, target_path=target_path, reply_to=reply_to)
    return queue_manager.enqueue(conn, task)
