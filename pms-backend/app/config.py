"""Ustawienia wczytywane ze zmiennych środowiskowych.

Sekrety kanałów nie mają wartości domyślnych. Kanał bez skonfigurowanego
sekretu odrzuca ruch (fail closed) zamiast przyjmować go bez uwierzytelnienia
- gateway jest wystawiony przez Cloudflare Tunnel na świat.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

DEFAULT_DB_PATH = Path("data/pms.db")
DEFAULT_VAULT_PATH = Path("vault")


@dataclass(frozen=True)
class Settings:
    db_path: Path = DEFAULT_DB_PATH
    host: str = "127.0.0.1"
    port: int = 8000
    # Zwracane przez /health, ustawiane przez deploy na SHA commita.
    release: str = "dev"

    # Katalog Vaulta Obsidiana; wszystkie target_path są względem niego.
    vault_path: Path = DEFAULT_VAULT_PATH

    # Wspólny sekret z wtyczką Templater/Shell Commands w Obsidianie.
    obsidian_webhook_secret: str | None = None

    telegram_bot_token: str | None = None
    # Tylko ten chat może zlecać zadania; reszta jest cicho ignorowana.
    telegram_allowed_chat_id: int | None = None
    # Telegram odsyła to w nagłówku X-Telegram-Bot-Api-Secret-Token,
    # jeśli podasz secret_token przy setWebhook.
    telegram_webhook_secret: str | None = None


def _optional(source: dict[str, str] | os._Environ[str], key: str) -> str | None:
    value = source.get(key, "").strip()
    return value or None


def settings_from_env(env: dict[str, str] | None = None) -> Settings:
    source = os.environ if env is None else env
    chat_id = _optional(source, "TELEGRAM_ALLOWED_CHAT_ID")
    return Settings(
        db_path=Path(source.get("PMS_DB_PATH", str(DEFAULT_DB_PATH))),
        host=source.get("PMS_HOST", "127.0.0.1"),
        port=int(source.get("PMS_PORT", "8000")),
        release=source.get("PMS_RELEASE", "dev"),
        vault_path=Path(source.get("PMS_VAULT_PATH", str(DEFAULT_VAULT_PATH))),
        obsidian_webhook_secret=_optional(source, "OBSIDIAN_WEBHOOK_SECRET"),
        telegram_bot_token=_optional(source, "TELEGRAM_BOT_TOKEN"),
        telegram_allowed_chat_id=int(chat_id) if chat_id else None,
        telegram_webhook_secret=_optional(source, "TELEGRAM_WEBHOOK_SECRET"),
    )
