"""VaultTask, statusy i typy zadań oraz kontrakty webhooków."""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, field_validator

TEXT_MAX = 4000


class TaskSource(StrEnum):
    """Kanał, którym przyszło zadanie."""

    OBSIDIAN = "obsidian"
    TELEGRAM = "telegram"


class TaskType(StrEnum):
    """Co system ma z zadaniem zrobić.

    VAULT_QUERY idzie docelowo prosto do Vector Store bez odpalania Crew;
    RESEARCH wymaga pełnego potoku z Manager Agentem.
    """

    RESEARCH = "research"
    VAULT_QUERY = "vault_query"


class TaskStatus(StrEnum):
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    DONE = "done"
    FAILED = "failed"


def _clean_text(value: str) -> str:
    cleaned = value.strip()
    if not cleaned:
        raise ValueError("treść zadania nie może być pusta")
    return cleaned


class NewTask(BaseModel):
    """Znormalizowane zadanie tuż przed zapisem do kolejki."""

    source: TaskSource
    type: TaskType
    text: str = Field(max_length=TEXT_MAX)
    target_path: str | None = None
    reply_to: str | None = None


class VaultTask(BaseModel):
    """Zadanie tak, jak leży w kolejce."""

    id: int
    source: TaskSource
    type: TaskType
    status: TaskStatus
    text: str
    target_path: str | None = None
    reply_to: str | None = None
    result: str | None = None
    error: str | None = None
    created_at: str
    updated_at: str


class TaskCreated(BaseModel):
    """Odpowiedź webhooka - celowo minimalna."""

    task_id: int
    status: TaskStatus


class FileLock(BaseModel):
    path: str
    task_id: int
    acquired_at: str


# --------------------------------------------------------------------------
# kanał: Obsidian
# --------------------------------------------------------------------------


class ObsidianWebhook(BaseModel):
    text: str = Field(max_length=TEXT_MAX)
    # Ścieżka względna w Vaulcie, jeśli wtyczka wie, której notatki dotyczy.
    target_path: str | None = None

    _norm_text = field_validator("text")(_clean_text)


# --------------------------------------------------------------------------
# kanał: Telegram
# --------------------------------------------------------------------------


class TelegramChat(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: int


class TelegramMessage(BaseModel):
    model_config = ConfigDict(extra="ignore")

    message_id: int
    chat: TelegramChat
    text: str | None = None


class TelegramUpdate(BaseModel):
    """Telegram dosyła sporo pól i dokłada nowe - bierzemy tylko swoje."""

    model_config = ConfigDict(extra="ignore")

    update_id: int
    message: TelegramMessage | None = None
    edited_message: TelegramMessage | None = None

    @property
    def effective_message(self) -> TelegramMessage | None:
        return self.message or self.edited_message


class WebhookAck(BaseModel):
    """Odpowiedź dla zdarzeń, których nie kolejkujemy."""

    status: str


class Health(BaseModel):
    status: str
    release: str
    pending: int
    locks: int
