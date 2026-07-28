"""Parsowanie wikilinków, bez dotykania bazy."""

from __future__ import annotations

from app.text import extract_wikilinks


class TestExtractWikilinks:
    def test_plain_link(self):
        assert extract_wikilinks("see [[Zettelkasten]] for more") == ["Zettelkasten"]

    def test_aliased_link_uses_the_target_not_the_alias(self):
        assert extract_wikilinks("[[Zettelkasten|the method]]") == ["Zettelkasten"]

    def test_multiple_links_keep_first_seen_order(self):
        assert extract_wikilinks("[[B]] then [[A]] then [[C]]") == ["B", "A", "C"]

    def test_duplicates_collapse(self):
        assert extract_wikilinks("[[A]] and [[A]] again") == ["A"]

    def test_surrounding_whitespace_is_normalised(self):
        assert extract_wikilinks("[[  Spaced   Out  ]]") == ["Spaced Out"]

    def test_empty_and_malformed_links_are_ignored(self):
        assert extract_wikilinks("[[]] [[ ]] [single] [[unclosed") == []

    def test_no_links(self):
        assert extract_wikilinks("just prose, no links here") == []
