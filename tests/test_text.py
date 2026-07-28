"""The pure helpers, exercised without touching a database."""

from __future__ import annotations

import pytest

from app.text import build_fts_query, extract_wikilinks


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


class TestBuildFtsQuery:
    def test_single_term_is_quoted_with_a_prefix_wildcard(self):
        assert build_fts_query("note") == '"note"*'

    def test_terms_are_anded(self):
        assert build_fts_query("alpha beta") == '"alpha"* AND "beta"*'

    def test_prefix_can_be_disabled(self):
        assert build_fts_query("alpha", prefix=False) == '"alpha"'

    def test_embedded_quotes_are_escaped_by_doubling(self):
        assert build_fts_query('say"hi') == '"say""hi"*'

    def test_punctuation_only_tokens_are_dropped(self):
        assert build_fts_query("real *** ---") == '"real"*'

    def test_blank_input_yields_an_empty_query(self):
        assert build_fts_query("   ") == ""

    @pytest.mark.parametrize("operator", ["AND", "OR", "NOT", "NEAR"])
    def test_word_operators_become_quoted_search_terms(self, operator):
        """A user typing OR wants to find the word "OR", not a disjunction."""
        built = build_fts_query(f"alpha {operator} beta")
        assert f'"{operator}"*' in built
        # Three quoted terms, so the operator was not treated as syntax.
        assert built.count('"*') == 3

    @pytest.mark.parametrize("operator", ["*", "^", "-", "()"])
    def test_symbol_operators_are_dropped(self, operator):
        built = build_fts_query(f"alpha {operator} beta")
        assert built == '"alpha"* AND "beta"*'
