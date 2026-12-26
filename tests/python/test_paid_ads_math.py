# SPDX-License-Identifier: Apache-2.0
# Copyright 2024-2026 Lukasz Krzemien (biuro@softspark.eu)
# Source: https://github.com/softspark/ai-toolkit
"""Tests of app/skills/paid-ads/scripts/ads_math.py through its command line."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "app/skills/paid-ads/scripts/ads_math.py"
CASES = ROOT / "tests/evals/paid-ads/cases"
NBSP = "\u00a0"


def call(*args: str, stdin: str = "") -> tuple[int, dict[str, Any]]:
    done = subprocess.run([sys.executable, "-B", str(SCRIPT), *args], input=stdin, capture_output=True, text=True)
    assert "Traceback" not in done.stderr, done.stderr
    return done.returncode, json.loads(done.stdout) if done.stdout.strip() else {"stderr": done.stderr}


def table(tmp_path: Path, text: str, encoding: str = "utf-8") -> dict[str, Any]:
    path = tmp_path / "export.csv"
    path.write_text(text, encoding=encoding)
    code, out = call("table", str(path))
    assert code == 0, out
    return out


@pytest.mark.parametrize(("raw", "value"), [
    ("1 234,56 zł", 1234.56),
    (f"1{NBSP}234,56{NBSP}zł", 1234.56),
    ("1\u202f234,56 zł", 1234.56),
    ("zł 1 234,56", 1234.56),
    (f"zł{NBSP}1{NBSP}234,56", 1234.56),
    ("PLN 1,234.56", 1234.56),
    ("1.234,56 PLN", 1234.56),
    ("12 345 678", 12345678),
    ("-15,20 zł", -15.2),
    ("\u221215,20 zł", -15.2),
    ("0,125", 0.125),
    ("12,5%", 12.5),
    ("--", None),
    ("", None),
])
def test_reads_an_amount(tmp_path: Path, raw: str, value: float | None) -> None:
    out = table(tmp_path, f"Kampania;Koszt;Inne\nA;{raw};1\nB;2,00;1\n")
    assert out["rows"][0]["Koszt"] == value


def test_keeps_a_limit_apart_from_a_number(tmp_path: Path) -> None:
    out = table(tmp_path, "Kampania;Udział\nA;< 10%\nB;> 90%\nC;35%\n")
    assert [r["Udział"] for r in out["rows"]] == ["<10", ">90", 35]


def test_column_settles_an_ambiguous_separator(tmp_path: Path) -> None:
    out = table(tmp_path, "Kampania;Koszt\nA;1,234\nB;15,50\n")
    assert out["rows"][0]["Koszt"] == 1.234
    out = table(tmp_path, "Campaign;Cost\nA;1,234\nB;15.50\n")
    assert out["rows"][0]["Cost"] == 1234


def test_leading_zero_is_a_fraction_without_help_from_the_column(tmp_path: Path) -> None:
    out = table(tmp_path, "Kampania;Koszt\nA;0,125\nB;5\n")
    assert out["rows"][0]["Koszt"] == 0.125 and out["warnings"] == []


def test_reports_an_ambiguous_number_instead_of_guessing(tmp_path: Path) -> None:
    out = table(tmp_path, "Kampania;Koszt\nA;1,234\nB;5\n")
    assert out["rows"][0]["Koszt"] is None
    assert any("1,234" in w and "Koszt" in w for w in out["warnings"])
    assert "Koszt" not in out["sums"]
    path = tmp_path / "export.csv"
    assert call("table", str(path), "--decimal", ",")[1]["rows"][0]["Koszt"] == 1.234


@pytest.mark.parametrize("raw", ["25.12.2026", "2026-12-25", "25 grudnia 2026", "25 gru 2026", f"25{NBSP}gru{NBSP}2026"])
def test_reads_a_polish_date(tmp_path: Path, raw: str) -> None:
    assert table(tmp_path, f"Dzień;Koszt\n{raw};1,00\n")["rows"][0]["Dzień"] == "2026-12-25"


def test_slash_date_is_reported_when_day_and_month_are_unclear(tmp_path: Path) -> None:
    out = table(tmp_path, "Day;Cost\n03/04/2026;1.50\n")
    assert out["rows"][0]["Day"] == "03/04/2026"
    assert any("03/04/2026" in w for w in out["warnings"])


def test_utf16_export_with_tabs_title_rows_and_total(tmp_path: Path) -> None:
    text = (CASES / "1-google-booking/kampanie.csv").read_text(encoding="utf-8")
    out = table(tmp_path, text, "utf-16")
    assert out["encoding"] == "utf-16" and out["delimiter"] == "tab"
    assert len(out["rows"]) == 5
    assert out["sums"]["Koszt"] == 4142.2 and out["sums"]["Kliknięcia"] == 1234
    assert out["total_check"]["Koszt"] == {"file": 4142.2, "sum": 4142.2, "match": True}
    assert "Koszt konw." not in out["sums"]


@pytest.mark.parametrize("codec", ["utf-16-le", "utf-8-sig", "cp1250"])
def test_other_encodings(tmp_path: Path, codec: str) -> None:
    out = table(tmp_path, "Kampania\tKoszt\nŁódź\t10,00 zł\n", codec)
    assert out["rows"][0] == {"Kampania": "Łódź", "Koszt": 10}


@pytest.mark.parametrize("label", ["Razem", "Razem: konto", "Łącznie", "Suma", "Total: Campaigns", "Ogółem"])
def test_total_row_is_not_a_campaign(tmp_path: Path, label: str) -> None:
    out = table(tmp_path, f"Kampania;Koszt\nA;10,00 zł\nB;5,00 zł\n{label};15,00 zł\n")
    assert [r["Kampania"] for r in out["rows"]] == ["A", "B"]
    assert out["sums"]["Koszt"] == 15 and len(out["total_rows"]) == 1


def test_nameless_total_row_is_recognised_by_its_sum(tmp_path: Path) -> None:
    out = table(tmp_path, "Kampania;Koszt\nA;10,00 zł\nB;5,00 zł\n;15,00 zł\n")
    assert len(out["rows"]) == 2 and out["sums"]["Koszt"] == 15


def test_campaign_called_total_something_stays(tmp_path: Path) -> None:
    out = table(tmp_path, "Kampania;Koszt\nTotal Fitness;10,00 zł\nSuma marzeń;5,00 zł\n")
    assert len(out["rows"]) == 2 and out["sums"]["Koszt"] == 15


def test_cost_of_a_result_over_the_whole_account() -> None:
    meta = call("table", str(CASES / "9-meta-fatigue/zestawy.csv"))[1]
    assert meta["sums"] == {"Wydana kwota": 4905.4, "Zapytania": 57}
    assert meta["overall_cost"] == {"Zapytania": 86.06}
    google = call("table", str(CASES / "1-google-booking/kampanie.csv"))[1]
    assert google["overall_cost"] == {"Konwersje": 26.9}


def test_no_overall_cost_without_results(tmp_path: Path) -> None:
    assert table(tmp_path, "Kampania;Koszt;Konwersje\nA;10,00 zł;0\n")["overall_cost"] == {"Konwersje": None}
    assert table(tmp_path, "Kampania;Koszt\nA;10,00 zł\n")["overall_cost"] == {}


def test_wrong_total_is_reported(tmp_path: Path) -> None:
    out = table(tmp_path, "Kampania;Koszt\nA;10,00 zł\nRazem;99,00 zł\n")
    assert out["total_check"]["Koszt"]["match"] is False
    assert any("Koszt" in w for w in out["warnings"])


def test_table_rejects_an_empty_file(tmp_path: Path) -> None:
    path = tmp_path / "empty.csv"
    path.write_text("")
    code, out = call("table", str(path))
    assert code == 2 and "empty" in out["stderr"]


def checks(*results: tuple[str, int]) -> str:
    return json.dumps([{"id": str(i), "result": r, "weight": w} for i, (r, w) in enumerate(results)])


def test_unknown_lowers_coverage_not_health() -> None:
    code, out = call("score", "-", stdin=checks(("pass", 3), ("pass", 3), ("fail", 2), ("unknown", 2), ("na", 3)))
    assert code == 0
    assert out["coverage"] == 80 and out["health"] == 75 and out["status"] == "scored"
    assert out["counts"] == {"pass": 2, "fail": 1, "unknown": 1, "na": 1}
    assert out["passed"] == ["0", "1"] and out["failed"] == ["2"] and out["unknown"] == ["3"]


def test_score_lists_names_that_add_up_to_the_counts() -> None:
    given = [{"id": "g-area", "name": "Lokalizacja", "result": "fail", "weight": 3},
             {"id": "g-ads", "result": "unknown", "weight": 2}, {"id": "g-brand", "name": "Marka", "result": "pass"}]
    out = call("score", "-", stdin=json.dumps(given))[1]
    assert out["passed"] == ["Marka"] and out["failed"] == ["Lokalizacja"] and out["unknown"] == ["g-ads"]
    assert [len(out[k]) for k in ("passed", "failed", "unknown")] == [out["counts"][k] for k in ("pass", "fail", "unknown")]


def test_score_rejects_the_same_check_twice() -> None:
    twice = [{"id": "g-area", "result": "pass"}, {"id": "g-area", "result": "fail"}]
    code, out = call("score", "-", stdin=json.dumps(twice))
    assert code == 2 and "g-area" in out["stderr"]


@pytest.mark.parametrize(("known", "unknown", "status", "scored"), [
    (59, 41, "insufficient", False), (60, 40, "provisional", True), (79, 21, "provisional", True), (80, 20, "scored", True)])
def test_coverage_bands(known: int, unknown: int, status: str, scored: bool) -> None:
    out = call("score", "-", stdin=checks(*[("pass", 1)] * known, *[("unknown", 1)] * unknown))[1]
    assert out["status"] == status and (out["health"] is not None) == scored


def test_score_rejects_bad_input() -> None:
    for text in ("", "[]", "{}", checks(("maybe", 1)), checks(("pass", 9)), '["pass"]'):
        code, out = call("score", "-", stdin=text)
        assert code == 2 and out["stderr"]


def test_budget_from_click_price_and_rate() -> None:
    out = call("budget", "--cpc", "4,20 zł", "--rate", "2,5%", "--monthly-budget", "900", "--results", "40")[1]
    assert out["cost_per_result"] == 168
    assert out["results_for_budget"] == 5.4
    assert out["monthly_budget_needed"] == 6720 and out["daily_budget_needed"] == 221.05


def test_budget_break_even_and_weekly_events() -> None:
    out = call("budget", "--value", "14 400", "--margin", "80%", "--close-rate", "20%")[1]
    assert out["break_even_cost"] == 2304
    out = call("budget", "--cost", "56,89", "--daily-budget", "25")[1]
    assert out["results_per_week"] == 3.1 and out["daily_budget_for_50_a_week"] == 406.36


def test_budget_rejects_missing_or_wrong_input() -> None:
    assert call("budget")[0] == 2
    assert call("budget", "--cpc", "4,20", "--rate", "0")[0] == 2
    assert call("budget", "--cpc", "abc", "--rate", "2%")[0] == 2
    assert call("budget", "--cpc", "4", "--rate", "250%")[0] == 2


def test_zero_conversions_bound() -> None:
    out = call("evidence", "--clicks", "71", "--conversions", "0", "--rate", "2%")[1]
    assert out["highest_rate_percent"] == 4.13 and out["rate_still_possible"] is True
    assert out["clicks_for_zero_to_count"] == 149
    assert call("evidence", "--clicks", "14", "--conversions", "0")[1]["highest_rate_percent"] == 19.26


def test_evidence_with_conversions_gives_a_range() -> None:
    out = call("evidence", "--clicks", "97", "--conversions", "2")[1]
    assert out["observed_rate_percent"] == 2.06
    assert out["lowest_rate_percent"] == 0.37 and out["highest_rate_percent"] == 6.35


def test_evidence_rejects_impossible_counts() -> None:
    assert call("evidence", "--clicks", "0", "--conversions", "0")[0] == 2
    assert call("evidence", "--clicks", "5", "--conversions", "6")[0] == 2


def test_limits_count_polish_letters_once() -> None:
    ok = "Zażółć gęślą jaźń w Krakowie !"
    assert len(ok) == 30
    code, out = call("limits", "-", stdin=json.dumps({"rsa": {"headlines": [ok, ok + "x", "Trzeci"]}}))
    assert code == 1
    assert [(o["length"], o["limit"]) for o in out["over_limit"]] == [(31, 30)]
    decomposed = "a\u0328" * 30
    assert call("limits", "-", stdin=json.dumps({"rsa": {"headlines": [decomposed, "b", "c"]}}))[0] == 0


def test_limits_double_width_and_recommended_lengths() -> None:
    out = call("limits", "-", stdin=json.dumps({"callouts": ["漢" * 13]}))[1]
    assert out["over_limit"][0]["length"] == 26
    code, out = call("limits", "-", stdin=json.dumps({"meta": [{"headline": "x" * 41}]}))
    assert code == 0 and out["over_recommended"][0]["limit"] == 40


def test_limits_report_counts_duplicates_and_half_sitelinks() -> None:
    texts = {"rsa": {"headlines": ["Ten sam", "ten sam"]}, "sitelinks": [{"text": "Cennik", "description1": "Jeden"}]}
    out = call("limits", "-", stdin=json.dumps(texts))[1]
    joined = " ".join(out["problems"])
    assert "rsa.headlines: 2 texts, allowed 3-15" in joined and "duplicate" in joined and "description2" in joined


def test_pmax_needs_one_short_headline() -> None:
    texts = ["Szesnaście liter", "Drugi długi nagłówek", "Trzeci długi nagłówek"]
    assert "15" in " ".join(call("limits", "-", stdin=json.dumps({"pmax": {"headlines": texts}}))[1]["problems"])
    out = call("limits", "-", stdin=json.dumps({"pmax": {"headlines": [*texts, "Krótki"]}}))[1]
    assert out["problems"] == []


def test_limits_reject_unknown_shapes() -> None:
    for text in ("", "[]", '{"rsa": {"titles": ["a"]}}', '{"foo": ["a"]}', '{"callouts": "a"}', '{"callouts": [1]}'):
        assert call("limits", "-", stdin=text)[0] == 2
