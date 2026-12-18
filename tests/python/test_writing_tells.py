# SPDX-License-Identifier: Apache-2.0
# Copyright 2024-2026 Lukasz Krzemien (biuro@softspark.eu)
# Source: https://github.com/softspark/ai-toolkit

"""Tests for app/skills/brand-voice/scripts/tells.py and its before/after set."""
from __future__ import annotations

import importlib.util
import io
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "app" / "skills" / "brand-voice" / "scripts" / "tells.py"
FIXTURES = ROOT / "tests" / "fixtures" / "writing-rules"

_spec = importlib.util.spec_from_file_location("writing_tells", SCRIPT)
assert _spec is not None and _spec.loader is not None
tells = importlib.util.module_from_spec(_spec)
sys.modules["writing_tells"] = tells
_spec.loader.exec_module(tells)


def categories(text: str, lang: str = "auto") -> list[str]:
    return [tell.category for tell in tells.find_tells(text, lang)]


@pytest.mark.parametrize(
    ("category", "lang", "text"),
    [
        ("contrast", "en", "It's not just a cache, but a new way to work."),
        ("contrast", "en", "This is not a bug, it is a decision."),
        ("contrast", "pl", "To nie tylko poprawka, ale też nowy eksport."),
        ("contrast", "pl", "Liczy się nie szybkość, lecz wynik."),
        ("opening", "en", "It's worth noting that the port changed."),
        ("opening", "pl", "Warto zauważyć, że port się zmienił."),
        ("opening", "pl", "W dzisiejszych czasach każdy klub ma stronę."),
        ("closing", "en", "Overall, the release went well."),
        ("closing", "pl", "Podsumowując, wydanie się udało."),
        ("inflation", "en", "Search plays a crucial role here."),
        ("inflation", "pl", "Ta funkcja zmienia zasady gry."),
        ("tail", "en", "Pages are cached, ensuring speed."),
        ("tail", "pl", "Strony są w cache, co pozwala na szybsze ładowanie."),
        ("stock-word", "en", "A robust exporter."),
        ("stock-word", "pl", "Kompleksowa obsługa klubu."),
        ("copula", "en", "The bridge serves as a proxy."),
        ("copula", "pl", "Klub posiada osiem stołów."),
        ("authority", "en", "Studies show that users prefer it."),
        ("authority", "pl", "Eksperci podkreślają znaczenie kopii."),
        ("objection", "en", "Some might say this is slow."),
        ("objection", "pl", "Ktoś mógłby powiedzieć, że to wolne."),
        ("hedge", "en", "It could potentially fail."),
        ("hedge", "pl", "To może potencjalnie nie zadziałać."),
        ("dash", "en", "It is fast — and safe."),
        ("dash", "en", "It is fast -- and safe."),
        ("dash", "pl", "Alerty – wysyłka maili przez system."),
        ("chat", "en", "Great question! The port is 80."),
        ("chat", "pl", "Świetne pytanie! Port to 80."),
        ("decoration", "en", "## 🚀 Setup"),
        ("meta", "en", "This section describes the setup."),
        ("meta", "pl", "W niniejszym dokumencie opisano instalację."),
        ("calque", "pl", "To robi sens w oparciu o dane."),
        ("officialese", "pl", "Trzeba dokonać weryfikacji danych."),
    ],
)
def test_finds_the_tell(category: str, lang: str, text: str) -> None:
    assert category in categories(text, lang)


@pytest.mark.parametrize(
    "text",
    [
        "Rooms cost 20–25 EUR and the score was 7-2.",
        "Run `robust --seamless` or see https://example.com/robust.",
        "```\nit is robust — and seamless\n```",
        '---\ntitle: "A robust — guide"\n---\n\nThe port is 80.',
        'The old text said "a robust and seamless tool".',
        "Stary tekst mówił „warto zauważyć” i nic więcej.",
        "| Port | — |",
        "The site runs in Poland, Czechia and Slovakia.",
    ],
)
def test_leaves_protected_and_ordinary_text_alone(text: str) -> None:
    assert categories(text) == []


def test_weak_tell_counts_only_next_to_another() -> None:
    assert categories("The comprehensive report is out.", "en") == []
    assert categories("A comprehensive report on a crucial change.", "en") == ["stock-word"] * 2
    assert categories("The comprehensive report.\n\nA crucial change.", "en") == []


def test_overlapping_patterns_of_one_category_count_once() -> None:
    assert categories("Dobrze, nie tylko szybko, ale tanio.", "pl") == ["contrast"]


def test_repeated_openings_need_three_sentences() -> None:
    assert categories("It checks. It logs.", "en") == []
    assert categories("It checks. It logs. It reports.", "en") == ["repetition"]


def test_bold_labels_need_three_items_in_a_row() -> None:
    items = ["- **Speed:** faster.", "- **Safety:** safer.", "- **Price:** lower."]
    assert categories("\n".join(items[:2]), "en") == []
    assert categories("\n".join(items), "en") == ["bold-label"]
    assert categories("\n".join([*items[:2], "- plain", items[2]]), "en") == []


def test_reports_the_line_in_the_original_file() -> None:
    text = "---\ntitle: x\n---\n\n```\ncode\n```\n\nFirst line\nit is robust."
    assert [(t.line, t.category) for t in tells.find_tells(text, "en")] == [(10, "stock-word")]


def test_skip_ignores_a_category() -> None:
    assert tells.find_tells("A robust tool.", "en", frozenset({"stock-word"})) == []


@pytest.mark.parametrize(
    ("text", "lang"),
    [("Zażółć gęślą jaźń dla klubu.", "pl"), ("The club has eight tables.", "en"), ("", "en")],
)
def test_detects_the_language(text: str, lang: str) -> None:
    assert tells.detect_language(text) == lang


def test_extract_facts_reads_numbers_names_code_and_links() -> None:
    text = "1. Port 8080 of `api` (GDPR, BookingApp), 2.5 s, see https://example.com/a."
    assert tells.extract_facts(text) == {
        "8080", "api", "GDPR", "BookingApp", "2.5", "https://example.com/a",
    }


def write_pair(root: Path, before: str, after: str) -> None:
    (root / "one").mkdir()
    (root / "one" / "before.md").write_text(before, encoding="utf-8")
    (root / "one" / "after.md").write_text(after, encoding="utf-8")


@pytest.mark.parametrize(
    ("after", "code"),
    [
        ("Export takes 3 s.", 0),
        ("Export takes 4 s.", 1),
        ("Export is fast.", 1),
        ("A robust export takes 3 s.", 1),
    ],
    ids=["clean", "fact changed", "fact lost", "tell kept"],
)
def test_pairs_need_fewer_tells_and_the_same_facts(tmp_path: Path, after: str, code: int) -> None:
    write_pair(tmp_path, "A robust export takes 3 s.", after)
    assert tells.main(["--pairs", str(tmp_path)]) == code


def test_cli_limit_and_json(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    file = tmp_path / "a.md"
    file.write_text("A robust tool.", encoding="utf-8")
    assert tells.main([str(file)]) == 0
    assert tells.main([str(file), "--max", "0"]) == 1
    capsys.readouterr()
    assert tells.main([str(file), "--json"]) == 0
    assert json.loads(capsys.readouterr().out)[str(file)][0]["category"] == "stock-word"


def test_cli_reads_stdin(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    monkeypatch.setattr(sys, "stdin", io.StringIO("A robust tool."))
    assert tells.main(["-", "--max", "0"]) == 1
    assert "-: 1 tells (stock-word 1)" in capsys.readouterr().out


def test_cli_usage_errors(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "stdin", io.StringIO(""))
    assert tells.main([]) == 2
    assert tells.main(["-"]) == 2
    assert tells.main([str(tmp_path / "missing.md")]) == 2
    assert tells.main(["--pairs", str(tmp_path)]) == 2


PAIRS = sorted(p.parent.name for p in FIXTURES.glob("*/before.md"))


def test_shipped_set_covers_both_languages() -> None:
    assert len(PAIRS) >= 12
    assert {name.split("-")[0] for name in PAIRS} == {"en", "pl"}


@pytest.mark.parametrize("name", PAIRS)
def test_shipped_rewrite_drops_tells_and_keeps_facts(name: str) -> None:
    result = tells.compare_pair(FIXTURES / name, "auto", frozenset())
    assert result["ok"], result


@pytest.mark.parametrize("file", sorted((FIXTURES / "keep").glob("*.md")), ids=lambda f: f.stem)
def test_good_real_text_has_no_tells(file: Path) -> None:
    assert tells.find_tells(file.read_text(encoding="utf-8")) == []


def test_our_own_writing_rules_follow_the_rules() -> None:
    skill = SCRIPT.parents[1] / "SKILL.md"
    assert [t for t in tells.find_tells(skill.read_text(encoding="utf-8"), "en") if t.category == "dash"] == []
