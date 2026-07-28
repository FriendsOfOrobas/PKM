"""HTTP surface: status codes, validation and wiring."""

from __future__ import annotations


def create(client, title, content="", tags=None):
    response = client.post("/notes", json={"title": title, "content": content, "tags": tags or []})
    assert response.status_code == 201, response.text
    return response.json()


class TestHealth:
    def test_reports_ok_with_release_and_count(self, client):
        create(client, "One")
        body = client.get("/health").json()
        assert body == {"status": "ok", "release": "test-release", "notes": 1}


class TestNotesApi:
    def test_create_returns_201_and_the_note(self, client):
        note = create(client, "Hello", "world", ["Inbox"])
        assert note["title"] == "Hello"
        assert note["tags"] == ["inbox"]

    def test_duplicate_title_returns_409(self, client):
        create(client, "Dup")
        assert client.post("/notes", json={"title": "Dup"}).status_code == 409

    def test_blank_title_returns_422(self, client):
        assert client.post("/notes", json={"title": "   "}).status_code == 422

    def test_missing_title_returns_422(self, client):
        assert client.post("/notes", json={"content": "orphan"}).status_code == 422

    def test_overlong_title_returns_422(self, client):
        assert client.post("/notes", json={"title": "x" * 201}).status_code == 422

    def test_get_returns_the_note(self, client):
        note = create(client, "Fetch me")
        assert client.get(f"/notes/{note['id']}").json()["title"] == "Fetch me"

    def test_get_missing_returns_404(self, client):
        assert client.get("/notes/9999").status_code == 404

    def test_list_returns_summaries(self, client):
        create(client, "Listed")
        body = client.get("/notes").json()
        assert len(body) == 1
        assert "content" not in body[0]

    def test_list_filters_by_tag(self, client):
        create(client, "Tagged", tags=["keep"])
        create(client, "Untagged")
        assert len(client.get("/notes", params={"tag": "keep"}).json()) == 1

    def test_list_rejects_a_zero_limit(self, client):
        assert client.get("/notes", params={"limit": 0}).status_code == 422

    def test_patch_updates_partially(self, client):
        note = create(client, "Before", "body")
        response = client.patch(f"/notes/{note['id']}", json={"content": "after"})
        assert response.status_code == 200
        updated = response.json()
        assert updated["content"] == "after"
        assert updated["title"] == note["title"]
        assert updated["created_at"] == note["created_at"]

    def test_patch_missing_returns_404(self, client):
        assert client.patch("/notes/9999", json={"content": "x"}).status_code == 404

    def test_patch_to_a_taken_title_returns_409(self, client):
        create(client, "Taken")
        note = create(client, "Free")
        assert client.patch(f"/notes/{note['id']}", json={"title": "Taken"}).status_code == 409

    def test_delete_returns_204_then_404(self, client):
        note = create(client, "Doomed")
        assert client.delete(f"/notes/{note['id']}").status_code == 204
        assert client.delete(f"/notes/{note['id']}").status_code == 404


class TestLinksApi:
    def test_returns_outgoing_and_backlinks(self, client):
        target = create(client, "Target")
        source = create(client, "Source", "see [[Target]]")

        outgoing = client.get(f"/notes/{source['id']}/links").json()
        assert outgoing["outgoing"] == [{"target_title": "Target", "target_id": target["id"]}]
        assert outgoing["backlinks"] == []

        incoming = client.get(f"/notes/{target['id']}/links").json()
        assert incoming["backlinks"] == [{"id": source["id"], "title": "Source"}]

    def test_missing_note_returns_404(self, client):
        assert client.get("/notes/9999/links").status_code == 404


class TestSearchApi:
    def test_finds_matching_notes(self, client):
        create(client, "Findable", "needle in a haystack")
        hits = client.get("/search", params={"q": "needle"}).json()
        assert [hit["title"] for hit in hits] == ["Findable"]

    def test_query_parameter_is_required(self, client):
        assert client.get("/search").status_code == 422

    def test_hostile_query_returns_200(self, client):
        create(client, "Note", "content")
        assert client.get("/search", params={"q": 'NEAR( "* ^'}).status_code == 200


class TestTagsApi:
    def test_lists_tags_with_counts(self, client):
        create(client, "A", tags=["shared", "solo"])
        create(client, "B", tags=["shared"])
        assert client.get("/tags").json() == [
            {"name": "shared", "count": 2},
            {"name": "solo", "count": 1},
        ]
