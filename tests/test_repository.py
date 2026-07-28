"""Repository behaviour against a real SQLite file."""

from __future__ import annotations

import pytest

from app import repository
from app.models import NoteCreate, NoteUpdate


def make(conn, title, content="", tags=None):
    return repository.create_note(conn, NoteCreate(title=title, content=content, tags=tags or []))


class TestNoteCrud:
    def test_create_returns_a_populated_note(self, conn):
        note = make(conn, "First note", "hello", ["Inbox", "idea"])
        assert note.id > 0
        assert note.title == "First note"
        assert note.content == "hello"
        assert note.tags == ["idea", "inbox"]  # lowercased, sorted
        assert note.created_at == note.updated_at

    def test_get_by_id_and_title(self, conn):
        created = make(conn, "Findable")
        assert repository.get_note(conn, created.id).id == created.id
        assert repository.get_note_by_title(conn, "Findable").id == created.id

    def test_title_lookup_is_case_insensitive(self, conn):
        created = make(conn, "Zettelkasten")
        assert repository.get_note_by_title(conn, "zettelkasten").id == created.id

    def test_missing_note_is_none(self, conn):
        assert repository.get_note(conn, 9999) is None

    def test_duplicate_title_is_rejected_regardless_of_case(self, conn):
        make(conn, "Unique")
        with pytest.raises(repository.DuplicateTitleError):
            make(conn, "UNIQUE")

    def test_update_is_partial(self, conn):
        note = make(conn, "Original", "body", ["a"])
        updated = repository.update_note(conn, note.id, NoteUpdate(content="new body"))
        assert updated.title == "Original"
        assert updated.content == "new body"
        assert updated.tags == ["a"]

    def test_update_can_replace_tags(self, conn):
        note = make(conn, "Tagged", tags=["old"])
        updated = repository.update_note(conn, note.id, NoteUpdate(tags=["fresh", "new"]))
        assert updated.tags == ["fresh", "new"]

    def test_update_rejects_a_colliding_title(self, conn):
        make(conn, "Taken")
        other = make(conn, "Free")
        with pytest.raises(repository.DuplicateTitleError):
            repository.update_note(conn, other.id, NoteUpdate(title="Taken"))

    def test_update_missing_note_is_none(self, conn):
        assert repository.update_note(conn, 9999, NoteUpdate(content="x")) is None

    def test_delete(self, conn):
        note = make(conn, "Doomed")
        assert repository.delete_note(conn, note.id) is True
        assert repository.get_note(conn, note.id) is None
        assert repository.delete_note(conn, note.id) is False


class TestListing:
    def test_lists_most_recently_updated_first(self, conn):
        make(conn, "Older")
        newer = make(conn, "Newer")
        repository.update_note(conn, newer.id, NoteUpdate(content="touched"))
        titles = [n.title for n in repository.list_notes(conn)]
        assert titles[0] == "Newer"

    def test_filter_by_tag(self, conn):
        make(conn, "Has tag", tags=["project"])
        make(conn, "No tag")
        found = repository.list_notes(conn, tag="project")
        assert [n.title for n in found] == ["Has tag"]

    def test_tag_filter_is_case_insensitive(self, conn):
        make(conn, "Has tag", tags=["Project"])
        assert len(repository.list_notes(conn, tag="PROJECT")) == 1

    def test_limit_and_offset(self, conn):
        for i in range(5):
            make(conn, f"Note {i}")
        page = repository.list_notes(conn, limit=2, offset=2)
        assert len(page) == 2

    def test_count_notes(self, conn):
        assert repository.count_notes(conn) == 0
        make(conn, "One")
        assert repository.count_notes(conn) == 1


class TestTags:
    def test_counts_reflect_usage(self, conn):
        make(conn, "A", tags=["shared", "solo"])
        make(conn, "B", tags=["shared"])
        counts = {t.name: t.count for t in repository.list_tags(conn)}
        assert counts == {"shared": 2, "solo": 1}

    def test_tags_of_deleted_notes_disappear_from_counts(self, conn):
        note = make(conn, "A", tags=["ephemeral"])
        repository.delete_note(conn, note.id)
        assert repository.list_tags(conn) == []

    def test_hash_prefix_is_stripped(self, conn):
        note = make(conn, "A", tags=["#hashed"])
        assert note.tags == ["hashed"]


class TestLinks:
    def test_link_to_existing_note_resolves_immediately(self, conn):
        target = make(conn, "Target")
        source = make(conn, "Source", "see [[Target]]")
        links = repository.get_links(conn, source.id)
        assert links.outgoing[0].target_title == "Target"
        assert links.outgoing[0].target_id == target.id

    def test_link_to_a_missing_note_stays_unresolved(self, conn):
        source = make(conn, "Source", "see [[Not yet written]]")
        links = repository.get_links(conn, source.id)
        assert links.outgoing[0].target_id is None

    def test_creating_the_target_later_resolves_the_link(self, conn):
        source = make(conn, "Source", "see [[Future]]")
        future = make(conn, "Future")
        links = repository.get_links(conn, source.id)
        assert links.outgoing[0].target_id == future.id

    def test_backlinks_are_reported_on_the_target(self, conn):
        target = make(conn, "Target")
        source = make(conn, "Source", "see [[Target]]")
        backlinks = repository.get_links(conn, target.id).backlinks
        assert [b.id for b in backlinks] == [source.id]

    def test_a_note_is_not_its_own_backlink(self, conn):
        note = make(conn, "Recursive", "see [[Recursive]]")
        assert repository.get_links(conn, note.id).backlinks == []

    def test_editing_content_rewrites_outgoing_links(self, conn):
        make(conn, "Old target")
        make(conn, "New target")
        source = make(conn, "Source", "see [[Old target]]")
        repository.update_note(conn, source.id, NoteUpdate(content="see [[New target]]"))
        titles = [o.target_title for o in repository.get_links(conn, source.id).outgoing]
        assert titles == ["New target"]

    def test_renaming_a_target_unresolves_links_that_named_the_old_title(self, conn):
        target = make(conn, "Target")
        source = make(conn, "Source", "see [[Target]]")
        repository.update_note(conn, target.id, NoteUpdate(title="Renamed"))
        assert repository.get_links(conn, source.id).outgoing[0].target_id is None

    def test_renaming_into_a_pending_title_picks_up_waiting_links(self, conn):
        note = make(conn, "Placeholder")
        source = make(conn, "Source", "see [[Wanted]]")
        repository.update_note(conn, note.id, NoteUpdate(title="Wanted"))
        assert repository.get_links(conn, source.id).outgoing[0].target_id == note.id

    def test_deleting_a_target_leaves_the_link_but_clears_the_id(self, conn):
        target = make(conn, "Target")
        source = make(conn, "Source", "see [[Target]]")
        repository.delete_note(conn, target.id)
        outgoing = repository.get_links(conn, source.id).outgoing
        assert outgoing[0].target_title == "Target"
        assert outgoing[0].target_id is None

    def test_deleting_a_source_removes_its_links(self, conn):
        target = make(conn, "Target")
        source = make(conn, "Source", "see [[Target]]")
        repository.delete_note(conn, source.id)
        assert repository.get_links(conn, target.id).backlinks == []
