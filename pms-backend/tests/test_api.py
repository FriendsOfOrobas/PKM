"""Endpointy pomocnicze: zdrowie, kolejka, locki."""

from __future__ import annotations

from tests.conftest import OBSIDIAN_SECRET


def enqueue(client, text: str = "sprawdź teorię miary") -> int:
    response = client.post(
        "/webhook/obsidian", json={"text": text}, headers={"X-Webhook-Secret": OBSIDIAN_SECRET}
    )
    assert response.status_code == 201, response.text
    return response.json()["task_id"]


class TestHealth:
    def test_reports_release_and_queue_depth(self, client):
        assert client.get("/health").json() == {
            "status": "ok",
            "release": "test-release",
            "pending": 0,
            "locks": 0,
        }

    def test_pending_count_tracks_the_queue(self, client):
        enqueue(client)
        assert client.get("/health").json()["pending"] == 1


class TestTaskEndpoints:
    def test_get_task(self, client):
        task_id = enqueue(client)
        assert client.get(f"/tasks/{task_id}").json()["id"] == task_id

    def test_missing_task_is_404(self, client):
        assert client.get("/tasks/9999").status_code == 404

    def test_list_tasks(self, client):
        enqueue(client, "pierwsze")
        enqueue(client, "drugie")
        assert len(client.get("/tasks").json()) == 2

    def test_list_filters_by_status(self, client):
        enqueue(client)
        client.get("/tasks/pending/next")
        assert client.get("/tasks", params={"status": "pending"}).json() == []
        assert len(client.get("/tasks", params={"status": "in_progress"}).json()) == 1

    def test_list_rejects_a_bad_status(self, client):
        assert client.get("/tasks", params={"status": "nieistniejacy"}).status_code == 422

    def test_list_rejects_a_zero_limit(self, client):
        assert client.get("/tasks", params={"limit": 0}).status_code == 422


class TestClaimNext:
    def test_pending_next_is_not_shadowed_by_the_id_route(self, client):
        """/tasks/{task_id} przyjmuje int, więc "pending" musi trafić wcześniej."""
        enqueue(client)
        response = client.get("/tasks/pending/next")
        assert response.status_code == 200
        assert response.json()["status"] == "in_progress"

    def test_empty_queue_returns_null(self, client):
        response = client.get("/tasks/pending/next")
        assert response.status_code == 200
        assert response.json() is None

    def test_post_claims_the_same_way(self, client):
        enqueue(client)
        assert client.post("/tasks/pending/next").json()["status"] == "in_progress"

    def test_a_task_is_claimed_only_once(self, client):
        enqueue(client)
        client.get("/tasks/pending/next")
        assert client.get("/tasks/pending/next").json() is None


class TestStatusEndpoint:
    def test_sets_status(self, client):
        task_id = enqueue(client)
        response = client.post(f"/tasks/{task_id}/status/done", json={"result": "gotowe"})
        assert response.status_code == 200
        assert response.json()["status"] == "done"
        assert response.json()["result"] == "gotowe"

    def test_records_an_error(self, client):
        task_id = enqueue(client)
        response = client.post(f"/tasks/{task_id}/status/failed", json={"error": "padło"})
        assert response.json()["error"] == "padło"

    def test_rejects_an_unknown_status(self, client):
        task_id = enqueue(client)
        assert client.post(f"/tasks/{task_id}/status/wymyslony").status_code == 422

    def test_missing_task_is_404(self, client):
        assert client.post("/tasks/9999/status/done").status_code == 404


class TestLockEndpoints:
    def test_acquire_and_list(self, client):
        task_id = enqueue(client)
        response = client.post("/locks", json={"path": "Notatki/a.md", "task_id": task_id})
        assert response.status_code == 201
        assert response.json()["path"] == "Notatki/a.md"
        assert len(client.get("/locks").json()) == 1

    def test_conflicting_lock_is_409(self, client):
        first = enqueue(client)
        second = enqueue(client, "drugie")
        client.post("/locks", json={"path": "Notatki/a.md", "task_id": first})
        response = client.post("/locks", json={"path": "Notatki/a.md", "task_id": second})
        assert response.status_code == 409
        assert str(first) in response.json()["detail"]

    def test_lock_for_a_missing_task_is_404(self, client):
        assert client.post("/locks", json={"path": "a.md", "task_id": 9999}).status_code == 404

    def test_release(self, client):
        task_id = enqueue(client)
        client.post("/locks", json={"path": "Notatki/a.md", "task_id": task_id})
        response = client.request(
            "DELETE", "/locks", json={"path": "Notatki/a.md", "task_id": task_id}
        )
        assert response.status_code == 204
        assert client.get("/locks").json() == []

    def test_releasing_someone_elses_lock_is_404(self, client):
        owner = enqueue(client)
        intruder = enqueue(client, "drugie")
        client.post("/locks", json={"path": "Notatki/a.md", "task_id": owner})
        response = client.request(
            "DELETE", "/locks", json={"path": "Notatki/a.md", "task_id": intruder}
        )
        assert response.status_code == 404

    def test_finishing_a_task_frees_the_file(self, client):
        task_id = enqueue(client)
        client.post("/locks", json={"path": "Notatki/a.md", "task_id": task_id})
        client.post(f"/tasks/{task_id}/status/done")
        assert client.get("/locks").json() == []
        assert client.get("/health").json()["locks"] == 0


class TestDocs:
    def test_openapi_schema_builds(self, client):
        """Łapie sprzeczne adnotacje tras, zanim zrobi to uvicorn na Pi."""
        assert client.get("/openapi.json").status_code == 200
