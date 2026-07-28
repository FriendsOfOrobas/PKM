"""Kanały wejścia: uwierzytelnianie i to, co trafia do kolejki."""

from __future__ import annotations

from dataclasses import replace

from tests.conftest import ALLOWED_CHAT_ID, OBSIDIAN_SECRET, TELEGRAM_SECRET


def obsidian_headers(secret: str = OBSIDIAN_SECRET) -> dict[str, str]:
    return {"X-Webhook-Secret": secret}


def telegram_headers(secret: str = TELEGRAM_SECRET) -> dict[str, str]:
    return {"X-Telegram-Bot-Api-Secret-Token": secret}


def update(text: str | None, chat_id: int = ALLOWED_CHAT_ID, **extra) -> dict:
    message = {"message_id": 1, "chat": {"id": chat_id, "type": "private"}}
    if text is not None:
        message["text"] = text
    return {"update_id": 1, "message": message, **extra}


class TestObsidianAuth:
    def test_valid_secret_is_accepted(self, client):
        response = client.post(
            "/webhook/obsidian",
            json={"text": "Przeszukaj informacje o operatorze pochodnej"},
            headers=obsidian_headers(),
        )
        assert response.status_code == 201
        assert response.json() == {"task_id": 1, "status": "pending"}

    def test_missing_secret_is_rejected(self, client):
        response = client.post("/webhook/obsidian", json={"text": "cokolwiek"})
        assert response.status_code == 401

    def test_wrong_secret_is_rejected(self, client):
        response = client.post(
            "/webhook/obsidian",
            json={"text": "cokolwiek"},
            headers=obsidian_headers("nie-ten-sekret"),
        )
        assert response.status_code == 401

    def test_unconfigured_channel_refuses_instead_of_opening_up(self, settings, client_factory):
        """Brak sekretu w konfiguracji nie może znaczyć "wpuszczaj wszystkich"."""
        open_client = client_factory(replace(settings, obsidian_webhook_secret=None))
        response = open_client.post("/webhook/obsidian", json={"text": "cokolwiek"})
        assert response.status_code == 503


class TestObsidianPayload:
    def test_task_lands_in_the_queue(self, client):
        client.post(
            "/webhook/obsidian",
            json={"text": "pokaż co mam o całkach"},
            headers=obsidian_headers(),
        )
        task = client.get("/tasks/1").json()
        assert task["source"] == "obsidian"
        assert task["type"] == "vault_query"
        assert task["text"] == "pokaż co mam o całkach"

    def test_target_path_is_stored(self, client):
        client.post(
            "/webhook/obsidian",
            json={"text": "uzupełnij", "target_path": "Notatki/operator.md"},
            headers=obsidian_headers(),
        )
        assert client.get("/tasks/1").json()["target_path"] == "Notatki/operator.md"

    def test_path_traversal_is_rejected(self, client):
        response = client.post(
            "/webhook/obsidian",
            json={"text": "uzupełnij", "target_path": "../../etc/passwd"},
            headers=obsidian_headers(),
        )
        assert response.status_code == 422

    def test_blank_text_is_rejected(self, client):
        response = client.post(
            "/webhook/obsidian", json={"text": "   "}, headers=obsidian_headers()
        )
        assert response.status_code == 422

    def test_missing_text_is_rejected(self, client):
        response = client.post("/webhook/obsidian", json={}, headers=obsidian_headers())
        assert response.status_code == 422


class TestTelegramAuth:
    def test_allowed_chat_is_queued(self, client):
        response = client.post(
            "/webhook/telegram", json=update("sprawdź teorię miary"), headers=telegram_headers()
        )
        assert response.status_code == 200
        assert response.json() == {"task_id": 1, "status": "pending"}

    def test_foreign_chat_is_ignored_with_200(self, client):
        """200, bo Telegram ponawia dostarczenie przy każdej odpowiedzi spoza 2xx."""
        response = client.post(
            "/webhook/telegram",
            json=update("wpuść mnie", chat_id=999999),
            headers=telegram_headers(),
        )
        assert response.status_code == 200
        assert response.json() == {"status": "ignored"}
        assert client.get("/tasks").json() == []

    def test_wrong_webhook_token_is_rejected(self, client):
        response = client.post(
            "/webhook/telegram", json=update("cokolwiek"), headers=telegram_headers("zly-token")
        )
        assert response.status_code == 401

    def test_missing_webhook_token_is_rejected(self, client):
        response = client.post("/webhook/telegram", json=update("cokolwiek"))
        assert response.status_code == 401

    def test_token_check_is_skipped_when_not_configured(self, settings, client_factory):
        relaxed = client_factory(replace(settings, telegram_webhook_secret=None))
        response = relaxed.post("/webhook/telegram", json=update("sprawdź coś"))
        assert response.status_code == 200
        assert response.json()["task_id"] == 1

    def test_unconfigured_channel_refuses(self, settings, client_factory):
        unconfigured = client_factory(replace(settings, telegram_allowed_chat_id=None))
        response = unconfigured.post(
            "/webhook/telegram", json=update("cokolwiek"), headers=telegram_headers()
        )
        assert response.status_code == 503


class TestTelegramPayload:
    def test_non_text_updates_are_ignored(self, client):
        response = client.post("/webhook/telegram", json=update(None), headers=telegram_headers())
        assert response.json() == {"status": "ignored"}

    def test_blank_text_is_ignored(self, client):
        response = client.post("/webhook/telegram", json=update("   "), headers=telegram_headers())
        assert response.json() == {"status": "ignored"}

    def test_update_without_a_message_is_ignored(self, client):
        response = client.post(
            "/webhook/telegram", json={"update_id": 7}, headers=telegram_headers()
        )
        assert response.json() == {"status": "ignored"}

    def test_edited_message_is_accepted(self, client):
        payload = {
            "update_id": 3,
            "edited_message": {
                "message_id": 2,
                "chat": {"id": ALLOWED_CHAT_ID},
                "text": "sprawdź teorię miary",
            },
        }
        response = client.post("/webhook/telegram", json=payload, headers=telegram_headers())
        assert response.json()["task_id"] == 1

    def test_unknown_telegram_fields_do_not_break_parsing(self, client):
        payload = update("sprawdź coś")
        payload["message"]["from"] = {"id": 1, "is_bot": False, "first_name": "Szymon"}
        payload["channel_post"] = {"nieznane": "pole"}
        response = client.post("/webhook/telegram", json=payload, headers=telegram_headers())
        assert response.json()["task_id"] == 1

    def test_chat_id_is_recorded_for_the_reply(self, client):
        client.post("/webhook/telegram", json=update("sprawdź coś"), headers=telegram_headers())
        assert client.get("/tasks/1").json()["reply_to"] == str(ALLOWED_CHAT_ID)

    def test_command_is_classified_and_stripped(self, client):
        client.post(
            "/webhook/telegram",
            json=update("/vault operator pochodnej"),
            headers=telegram_headers(),
        )
        task = client.get("/tasks/1").json()
        assert task["type"] == "vault_query"
        assert task["text"] == "operator pochodnej"
