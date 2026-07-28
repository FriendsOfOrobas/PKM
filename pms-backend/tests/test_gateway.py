"""Normalizacja: klasyfikacja treści i bezpieczeństwo ścieżek."""

from __future__ import annotations

import pytest

from app import gateway
from app.models import TaskSource, TaskType


class TestFold:
    def test_strips_polish_diacritics(self):
        assert gateway.fold("Zażółć Gęślą Jaźń") == "zazolc gesla jazn"

    def test_handles_stroked_l(self):
        """`ł` nie ma dekompozycji unikodowej - musi być mapowane ręcznie."""
        assert gateway.fold("Miłość") == "milosc"

    def test_plain_text_is_only_lowercased(self):
        assert gateway.fold("Operator Pochodnej") == "operator pochodnej"


class TestClassifyText:
    @pytest.mark.parametrize(
        "text",
        [
            "Przeszukaj informacje o operatorze pochodnej",
            "sprawdź co wiadomo o przestrzeniach Banacha",
            "poszukaj publikacji o HDBSCAN",
            "zbadaj temat transformaty Fouriera",
            "opracuj notatkę o mierze Lebesgue'a",
        ],
    )
    def test_research_phrasing(self, text):
        assert gateway.classify_text(text) is TaskType.RESEARCH

    @pytest.mark.parametrize(
        "text",
        [
            "pokaż co mam o operatorach",
            "co mam o przestrzeniach Banacha",
            "znajdź notatkę o całce",
            "przypomnij mi definicję normy",
        ],
    )
    def test_vault_query_phrasing(self, text):
        assert gateway.classify_text(text) is TaskType.VAULT_QUERY

    def test_przeszukaj_is_research_not_a_vault_query(self):
        # Marker Vaulta "szukaj" siedzi w środku słowa "przeszukaj" - stąd
        # dopasowanie po granicy słowa w _contains_phrase.
        assert gateway.classify_text("Przeszukaj sieć o teorii miary") is TaskType.RESEARCH

    def test_szukaj_alone_is_a_vault_query(self):
        assert gateway.classify_text("szukaj notatek o mierze") is TaskType.VAULT_QUERY

    def test_unmatched_text_defaults_to_research(self):
        assert gateway.classify_text("operator pochodnej") is TaskType.RESEARCH

    def test_diacritics_are_irrelevant(self):
        assert gateway.classify_text("sprawdz cos") is gateway.classify_text("sprawdź coś")

    @pytest.mark.parametrize(
        ("command", "expected"),
        [("/vault", TaskType.VAULT_QUERY), ("/research", TaskType.RESEARCH)],
    )
    def test_commands_win_over_keywords(self, command, expected):
        # Treść po komendzie sugeruje przeciwny typ - komenda ma pierwszeństwo.
        assert gateway.classify_text(f"{command} przeszukaj co mam") is expected


class TestStripCommand:
    def test_removes_the_leading_command(self):
        assert gateway.strip_command("/vault operator pochodnej") == "operator pochodnej"

    def test_leaves_plain_text_alone(self):
        assert gateway.strip_command("  operator pochodnej  ") == "operator pochodnej"

    def test_unknown_command_is_kept(self):
        assert gateway.strip_command("/nieznana rzecz") == "/nieznana rzecz"

    def test_bare_command_yields_empty(self):
        assert gateway.strip_command("/vault") == ""


class TestSafeVaultPath:
    def test_accepts_a_relative_path(self):
        assert gateway.safe_vault_path("Notatki/operator.md") == "Notatki/operator.md"

    def test_normalises_backslashes_and_dot_segments(self):
        assert gateway.safe_vault_path("./Notatki\\a.md") == "Notatki/a.md"

    @pytest.mark.parametrize(
        "hostile",
        [
            "../etc/passwd",
            "Notatki/../../secret",
            "/etc/passwd",
            "..",
            "   ",
            "",
        ],
    )
    def test_rejects_escapes_and_blanks(self, hostile):
        with pytest.raises(gateway.UnsafePathError):
            gateway.safe_vault_path(hostile)


class TestNormalize:
    def test_builds_a_task_from_plain_text(self):
        task = gateway.normalize(TaskSource.TELEGRAM, "sprawdź teorię miary")
        assert task.source is TaskSource.TELEGRAM
        assert task.type is TaskType.RESEARCH
        assert task.text == "sprawdź teorię miary"

    def test_command_is_stripped_from_the_stored_text(self):
        task = gateway.normalize(TaskSource.TELEGRAM, "/vault operator pochodnej")
        assert task.type is TaskType.VAULT_QUERY
        assert task.text == "operator pochodnej"

    def test_bare_command_keeps_something_searchable(self):
        task = gateway.normalize(TaskSource.TELEGRAM, "/vault")
        assert task.text == "/vault"

    def test_target_path_is_validated(self):
        with pytest.raises(gateway.UnsafePathError):
            gateway.normalize(TaskSource.OBSIDIAN, "tekst", target_path="../../etc/passwd")

    def test_reply_to_is_carried_through(self):
        task = gateway.normalize(TaskSource.TELEGRAM, "tekst", reply_to="424242")
        assert task.reply_to == "424242"


class TestSubmit:
    def test_normalises_and_enqueues_in_one_step(self, conn):
        task = gateway.submit(conn, TaskSource.OBSIDIAN, "pokaż co mam o całkach")
        assert task.id > 0
        assert task.type is TaskType.VAULT_QUERY
        assert task.status.value == "pending"
