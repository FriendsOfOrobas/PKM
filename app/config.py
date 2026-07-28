"""Runtime configuration, read from the environment."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

DEFAULT_DB_PATH = Path("data/pkm.db")


@dataclass(frozen=True)
class Settings:
    """Everything the app needs to know about its environment."""

    db_path: Path = DEFAULT_DB_PATH
    host: str = "127.0.0.1"
    port: int = 8000
    # Returned by /health so a deploy can assert the running build.
    release: str = "dev"

    @property
    def is_memory_db(self) -> bool:
        return str(self.db_path) == ":memory:"


def settings_from_env(env: dict[str, str] | None = None) -> Settings:
    """Build settings from environment variables, falling back to defaults."""
    source = os.environ if env is None else env
    return Settings(
        db_path=Path(source.get("PKM_DB_PATH", str(DEFAULT_DB_PATH))),
        host=source.get("PKM_HOST", "127.0.0.1"),
        port=int(source.get("PKM_PORT", "8000")),
        release=source.get("PKM_RELEASE", "dev"),
    )
