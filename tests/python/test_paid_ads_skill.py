# SPDX-License-Identifier: Apache-2.0
# Copyright 2024-2026 Lukasz Krzemien (biuro@softspark.eu)
# Source: https://github.com/softspark/ai-toolkit
"""The paid-ads texts: every platform fact is dated and sourced, and the script agrees with the facts."""
from __future__ import annotations

import importlib.util
import re
from pathlib import Path

import pytest

SKILL = Path(__file__).resolve().parents[2] / "app/skills/paid-ads"
FACTS = (SKILL / "reference/platform-facts.md").read_text(encoding="utf-8")
OFFICIAL = r"https://(support|developers)\.google\.com/|https://www\.google\.com/about/|https://www\.facebook\.com/|" \
           r"https://developers\.facebook\.com/|https://about\.fb\.com/|https://digital-markets-act\.ec\.europa\.eu/"
SECTIONS = {part.split("\n")[0]: part for part in FACTS.split("\n## ")[1:]}

_spec = importlib.util.spec_from_file_location("ads_math", SKILL / "scripts/ads_math.py")
assert _spec is not None and _spec.loader is not None
ads_math = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ads_math)


def rows(section: str) -> list[list[str]]:
    lines = [line for line in SECTIONS[section].splitlines() if line.startswith("| ")]
    return [[cell.strip() for cell in line.strip("|").split(" | ")] for line in lines[1:]]


@pytest.mark.parametrize("section", ["Google Ads", "Meta Ads"])
def test_every_platform_fact_has_a_status_a_date_and_an_official_link(section: str) -> None:
    found = rows(section)
    assert len(found) >= 13
    for fact, status, checked, source in found:
        assert status in ("official", "check in Ads Manager"), fact
        assert re.fullmatch(r"20\d\d-\d\d-\d\d", checked), fact
        assert re.search(OFFICIAL, source), fact


def test_practice_is_never_called_official() -> None:
    assert rows("Practice") and all(row[1] == "practice" for row in rows("Practice"))


def fact(start: str) -> list[int]:
    text = next(row[0] for row in rows("Google Ads") + rows("Meta Ads") if row[0].startswith(start))
    return [int(n) for n in re.findall(r"\d+", text)]


def test_script_limits_match_the_facts() -> None:
    rsa, pmax = ads_math.HARD["rsa"], ads_math.HARD["pmax"]
    assert fact("Responsive search ad") == [*rsa["headlines"], *rsa["descriptions"], *rsa["paths"][1:]]
    assert fact("Performance Max: ") == [*pmax["headlines"], ads_math.PMAX_SHORT_HEADLINE, *pmax["long_headlines"],
                                         *pmax["descriptions"], pmax["business_name"][2]]
    assert fact("Sitelink text") == [ads_math.SITELINK["text"]]
    assert fact("Sitelink descriptions")[-1] == ads_math.SITELINK["description1"] == ads_math.SITELINK["description2"]
    assert fact("Callout") == [ads_math.HARD_LISTS["callouts"][2]]
    assert fact("Structured snippet") == list(ads_math.HARD_LISTS["snippets"])
    assert fact("Recommended lengths") == list(ads_math.META_RECOMMENDED.values())
    assert str(ads_math.MONTH_DAYS) in next(r[0] for r in rows("Google Ads") if r[0].startswith("A day can cost"))


def test_every_linked_file_exists() -> None:
    for page in SKILL.rglob("*.md"):
        for link in re.findall(r"\]\((?!https?:)([^)#]+)", page.read_text(encoding="utf-8")):
            assert (page.parent / link).is_file(), f"{page.name}: {link}"
