"""Kanał Telegrama: POST /webhook/telegram.

Bot przyjmuje polecenia wyłącznie z jednego, skonfigurowanego `chat_id`.
Wszystko inne dostaje 200 i jest ignorowane - Telegram ponawia dostarczenie
przy każdej odpowiedzi spoza 2xx, więc odrzucanie błędem zrobiłoby pętlę
retry z cudzych wiadomości.
"""

from __future__ import annotations

import secrets
from typing import Annotated

from fastapi import APIRouter, Header, HTTPException, status

from app import gateway
from app.deps import AppSettings, DbConn
from app.models import TaskCreated, TaskSource, TelegramUpdate, WebhookAck

router = APIRouter(tags=["channels"])


@router.post("/webhook/telegram")
def telegram_webhook(
    update: TelegramUpdate,
    conn: DbConn,
    settings: AppSettings,
    x_telegram_bot_api_secret_token: Annotated[str | None, Header()] = None,
) -> TaskCreated | WebhookAck:
    if settings.telegram_allowed_chat_id is None:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "kanał Telegrama nie jest skonfigurowany (TELEGRAM_ALLOWED_CHAT_ID)",
        )

    # Ustawiany przez `secret_token` w setWebhook. Odcina ruch, który nie
    # przyszedł od Telegrama, zanim w ogóle spojrzymy na treść.
    if settings.telegram_webhook_secret is not None:
        provided = x_telegram_bot_api_secret_token or ""
        if not secrets.compare_digest(provided, settings.telegram_webhook_secret):
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "nieprawidłowy token webhooka")

    message = update.effective_message
    if message is None or not (message.text or "").strip():
        # Zdjęcia, naklejki, dołączenia do grupy - nie nasza sprawa.
        return WebhookAck(status="ignored")

    if message.chat.id != settings.telegram_allowed_chat_id:
        return WebhookAck(status="ignored")

    try:
        task = gateway.submit(
            conn,
            TaskSource.TELEGRAM,
            message.text or "",
            reply_to=str(message.chat.id),
        )
    except gateway.UnsafePathError as exc:  # pragma: no cover - Telegram nie podaje ścieżek
        # Kod wprost, bo stała w Starlette zmienia nazwę między wersjami.
        raise HTTPException(422, str(exc)) from exc

    return TaskCreated(task_id=task.id, status=task.status)
