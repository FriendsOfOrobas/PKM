"""Kanał Obsidiana: POST /webhook/obsidian.

Wtyczka Templater/Shell Commands wysyła treść z Inbox.md razem ze wspólnym
sekretem w nagłówku `X-Webhook-Secret`.
"""

from __future__ import annotations

import secrets
from typing import Annotated

from fastapi import APIRouter, Header, HTTPException, status

from app import gateway
from app.deps import AppSettings, DbConn
from app.models import ObsidianWebhook, TaskCreated, TaskSource

router = APIRouter(tags=["channels"])


@router.post(
    "/webhook/obsidian",
    response_model=TaskCreated,
    status_code=status.HTTP_201_CREATED,
)
def obsidian_webhook(
    payload: ObsidianWebhook,
    conn: DbConn,
    settings: AppSettings,
    x_webhook_secret: Annotated[str | None, Header()] = None,
) -> TaskCreated:
    if settings.obsidian_webhook_secret is None:
        # Brak sekretu w konfiguracji nie może oznaczać "wpuszczaj wszystkich".
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "kanał Obsidiana nie jest skonfigurowany (OBSIDIAN_WEBHOOK_SECRET)",
        )

    provided = x_webhook_secret or ""
    if not secrets.compare_digest(provided, settings.obsidian_webhook_secret):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "nieprawidłowy sekret webhooka")

    try:
        task = gateway.submit(
            conn,
            TaskSource.OBSIDIAN,
            payload.text,
            target_path=payload.target_path,
        )
    except gateway.UnsafePathError as exc:
        # Kod wprost, bo stała w Starlette zmienia nazwę między wersjami.
        raise HTTPException(422, str(exc)) from exc

    return TaskCreated(task_id=task.id, status=task.status)
