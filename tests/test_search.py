"""Full-text search, including the cases that make FTS5 awkward."""

from __future__ import annotations

from app import repository
from app.models import NoteCreate, NoteUpdate


def make(conn, title, content=""):
    return repository.create_note(conn, NoteCreate(title=title, content=content))


def titles(hits):
    return [hit.title for hit in hits]


class TestSearch:
    def test_finds_by_content(self, conn):
        make(conn, "Note", "the mitochondria is the powerhouse")
        assert titles(repository.search_notes(conn, "mitochondria")) == ["Note"]

    def test_finds_by_title(self, conn):
        make(conn, "Mitochondria", "unrelated body")
        assert titles(repository.search_notes(conn, "mitochondria")) == ["Mitochondria"]

    def test_is_case_insensitive(self, conn):
        make(conn, "Note", "PowerHouse")
        assert len(repository.search_notes(conn, "powerhouse")) == 1

    def test_prefix_matching(self, conn):
        make(conn, "Note", "powerhouse")
        assert len(repository.search_notes(conn, "power")) == 1

    def test_multiple_terms_must_all_match(self, conn):
        make(conn, "Both", "alpha and beta")
        make(conn, "One", "alpha only")
        assert titles(repository.search_notes(conn, "alpha beta")) == ["Both"]

    def test_no_match_returns_empty(self, conn):
        make(conn, "Note", "content")
        assert repository.search_notes(conn, "absent") == []

    def test_blank_query_returns_empty_without_erroring(self, conn):
        make(conn, "Note", "content")
        assert repository.search_notes(conn, "   ") == []

    def test_snippet_is_returned(self, conn):
        make(conn, "Note", "a long body mentioning mitochondria somewhere inside")
        hit = repository.search_notes(conn, "mitochondria")[0]
        assert "mitochondria" in hit.snippet.lower()

    def test_limit_is_honoured(self, conn):
        for i in range(5):
            make(conn, f"Note {i}", "shared term")
        assert len(repository.search_notes(conn, "shared", limit=2)) == 2


class TestSearchIsInjectionSafe:
    """User input must never be interpreted as FTS5 syntax."""

    def test_quotes_do_not_break_the_query(self, conn):
        make(conn, "Note", "content")
        assert repository.search_notes(conn, 'quo"te') == []

    def test_bare_operators_do_not_raise(self, conn):
        make(conn, "Note", "alpha")
        for hostile in ["*", "^", "NEAR(", "alpha OR", "-alpha", "()", '"']:
            repository.search_notes(conn, hostile)  # must not raise

    def test_or_is_treated_as_a_literal_word(self, conn):
        make(conn, "Has both", "alpha beta")
        make(conn, "Has one", "alpha")
        # If OR were syntax, "Has one" would match too.
        assert titles(repository.search_notes(conn, "alpha OR beta")) == []


class TestDiacritics:
    def test_unaccented_query_matches_accented_text(self, conn):
        make(conn, "Note", "gęślą jaźń")
        assert len(repository.search_notes(conn, "gesla")) == 1
        assert len(repository.search_notes(conn, "jazn")) == 1

    def test_stroked_l_is_not_folded(self, conn):
        """`ł` has no Unicode decomposition, so FTS5 cannot fold it to `l`."""
        make(conn, "Note", "miłość")
        assert repository.search_notes(conn, "milosc") == []
        assert len(repository.search_notes(conn, "miłość")) == 1


class TestIndexStaysInSync:
    def test_updated_content_is_reindexed(self, conn):
        note = make(conn, "Note", "original")
        repository.update_note(conn, note.id, NoteUpdate(content="replacement"))
        assert repository.search_notes(conn, "original") == []
        assert len(repository.search_notes(conn, "replacement")) == 1

    def test_renamed_title_is_reindexed(self, conn):
        note = make(conn, "Before", "body")
        repository.update_note(conn, note.id, NoteUpdate(title="After"))
        assert repository.search_notes(conn, "Before") == []
        assert len(repository.search_notes(conn, "After")) == 1

    def test_deleted_notes_leave_the_index(self, conn):
        note = make(conn, "Note", "vanishing")
        repository.delete_note(conn, note.id)
        assert repository.search_notes(conn, "vanishing") == []
