#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright 2024-2026 Lukasz Krzemien (biuro@softspark.eu)
# Source: https://github.com/softspark/ai-toolkit
"""Exact arithmetic for the paid-ads skill. JSON on stdout, stdlib only.

  table FILE        read a Google Ads or Meta Ads export (CSV/TSV, UTF-8/UTF-16, Polish numbers)
  score FILE|-      health and evidence coverage from check results
  budget            break-even cost, cost per result, budget and results it can buy
  evidence          what N clicks with K conversions can and cannot prove
  limits FILE|-     character counts of ad texts against the platform limits

Exit codes: 0 fine, 1 a text is over a hard limit, 2 wrong input.
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import math
import re
import sys
import unicodedata
from collections.abc import Callable
from datetime import date
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from pathlib import Path
from typing import Any

SPACES = "\u00a0\u202f\u2009\u2007 '"
CURRENCY = re.compile(r"(?i)zł|pln|eur|usd|gbp|czk|[€$£]")
EMPTY = {"", "-", "--", "—", "–", "n/a", "brak"}
MONTHS = ("sty", "lut", "mar", "kwi", "maj", "cze", "lip", "sie", "wrz", "paź", "lis", "gru")
TOTAL = re.compile(r"(?i)^(razem|łącznie|suma|ogółem|total|totals|grand total)(\s*:.*)?$")
SPEND = re.compile(r"(?i)^(koszt|cost|wydana kwota|amount spent|spend)(\s*\([^)]*\))?$")
RESULTS = re.compile(r"(?i)^(konwersje|conversions|zakupy|purchases|wyniki|liczba wyników|results|leady|leads|"
                     r"zapytania|kontakty|rezerwacje|bookings|zamówienia|orders)(\s*\([^)]*\))?$")
COUNTS = re.compile(r"(?i)^(kliknięcia|kliknięcia linku|clicks|link clicks|wyśw\.?|wyświetlenia|impr\.?|impressions|"
                    r"wartość( konw\.?)?|conv\. value|purchase value)(\s*\([^)]*\))?$")
COVERAGE_MIN, COVERAGE_FULL = 60, 80
MONTH_DAYS = Decimal("30.4")
CONFIDENCE = 0.95

# (smallest count, largest count, characters), checked on 2026-12-26; sources in reference/platform-facts.md
HARD: dict[str, dict[str, tuple[int, int, int]]] = {
    "rsa": {"headlines": (3, 15, 30), "descriptions": (2, 4, 90), "paths": (0, 2, 15)},
    "pmax": {"headlines": (3, 15, 30), "long_headlines": (1, 5, 90), "descriptions": (2, 5, 90),
             "business_name": (1, 1, 25)},
}
HARD_LISTS = {"callouts": (0, 0, 25), "snippets": (3, 10, 25)}
SITELINK = {"text": 25, "description1": 35, "description2": 35}
PMAX_SHORT_HEADLINE = 15
META_RECOMMENDED = {"primary_text": 125, "headline": 40, "description": 25}


class InputError(Exception):
    """The input cannot be used; the message tells the user why."""


# ── Numbers and dates ────────────────────────────────────────────────────────

def bare_number(text: str) -> str:
    """The digits and separators of an amount, or '' when it is not one."""
    core = CURRENCY.sub("", text.replace("\u2212", "-")).strip(SPACES + "%")
    return core if re.fullmatch(r"-?\d[\d.,%s]*" % re.escape(SPACES), core) else ""


def decimal_mark(core: str) -> str:
    """',' or '.' when the text shows which one it is, 'none' without separators, '?' when unclear."""
    marks = [c for c in core if c in ",."]
    if not marks:
        return "none"
    if len(set(marks)) == 2:
        return marks[-1]
    mark, other = marks[0], "." if marks[0] == "," else ","
    if len(marks) > 1:
        return other
    whole, fraction = core.lstrip("-").split(mark)
    has_group_spaces = any(s in whole for s in SPACES)
    if len(fraction) != 3 or whole == "0" or has_group_spaces or len(whole) > 3:
        return mark
    return "?"


def to_number(core: str, mark: str) -> Decimal | None:
    for space in SPACES:
        core = core.replace(space, "")
    core = core.replace("." if mark == "," else ",", "")
    try:
        return Decimal(core.replace(",", "."))
    except InvalidOperation:
        return None


def read_date(text: str) -> str | None:
    text = re.sub(r"\s+", " ", text.strip().lower())
    iso = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", text)
    dotted = re.fullmatch(r"(\d{1,2})\.(\d{1,2})\.(\d{4})", text)
    named = re.fullmatch(r"(\d{1,2}) ([a-ząćęłńóśźż]{3,})\.? (\d{4})", text)
    try:
        if iso:
            return date(int(iso[1]), int(iso[2]), int(iso[3])).isoformat()
        if dotted:
            return date(int(dotted[3]), int(dotted[2]), int(dotted[1])).isoformat()
        if named:
            stem = "maj" if named[2] == "maja" else named[2][:3]
            return date(int(named[3]), MONTHS.index(stem) + 1, int(named[1])).isoformat()
    except ValueError:
        return None
    return None


def argument_number(text: str) -> Decimal:
    """A command-line amount. '2,5%' becomes 0.025."""
    core = bare_number(text)
    mark = decimal_mark(core)
    value = None if not core or mark == "?" else to_number(core, mark)
    if value is None:
        raise InputError(f"cannot read the number {text!r}; write it like 1234,56")
    return value / 100 if text.strip().endswith("%") else value


# ── table ────────────────────────────────────────────────────────────────────

def decode(raw: bytes) -> tuple[str, str]:
    if not raw.strip():
        raise InputError("the file is empty")
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return raw.decode("utf-16"), "utf-16"
    if raw[:200].count(0) > len(raw[:200]) // 4:
        codec = "utf-16-le" if raw[1:2] == b"\0" else "utf-16-be"
        return raw.decode(codec), codec
    for codec in ("utf-8-sig", "cp1250"):
        try:
            return raw.decode(codec), "utf-8" if codec == "utf-8-sig" else codec
        except UnicodeDecodeError:
            continue
    raise InputError("unknown text encoding; export the report again as CSV")


def split_rows(text: str) -> tuple[list[list[str]], str]:
    """Rows from the header down. Title lines above the header have fewer cells."""
    best: tuple[int, str, list[list[str]]] = (0, "", [])
    for delimiter in ("\t", ";", ","):
        rows = [r for r in csv.reader(io.StringIO(text), delimiter=delimiter) if any(c.strip() for c in r)]
        wide = sum(len(r) for r in rows if len(r) > 1)
        if wide > best[0]:
            best = (wide, delimiter, rows)
    if not best[2]:
        raise InputError("no table found: the file has only one column")
    width = max(len(r) for r in best[2])
    start = next(i for i, r in enumerate(best[2]) if len([c for c in r if c.strip()]) >= max(2, width * 0.6))
    return [[c.strip() for c in r] + [""] * (width - len(r)) for r in best[2][start:]], best[1]


def read_column(name: str, cells: list[str], decimal: str | None, warnings: list[str]) -> list[Any]:
    """Convert one column as a whole, so that its clear values settle the unclear ones."""
    filled = [c for c in cells if c.lower() not in EMPTY]
    if filled and all(read_date(c) for c in filled):
        return [read_date(c) if c.lower() not in EMPTY else None for c in cells]
    if any(re.fullmatch(r"\d{1,2}/\d{1,2}/\d{4}", c) for c in filled):
        warnings.append(f"{name}: {filled[0]} - day and month are not clear, ask which comes first")
        return list(cells)
    cores = [bare_number(c.lstrip("<> ")) for c in cells]
    if not filled or any(not core for core, c in zip(cores, cells) if c.lower() not in EMPTY):
        return list(cells)
    marks = {decimal_mark(core) for core in cores if core} - {"?", "none"}
    known = decimal or (marks.pop() if len(marks) == 1 else None)
    values: list[Any] = []
    for core, cell in zip(cores, cells):
        mark = decimal_mark(core) if core else "none"
        if mark == "?" and known is None:
            warnings.append(f"{name}: {cell!r} can be a thousand or a fraction; ask, or pass --decimal")
        value = to_number(core, known if mark == "?" and known else mark) if core and (mark != "?" or known) else None
        shown = plain(value) if value is not None else None
        values.append(f"{cell[0]}{shown}" if shown is not None and cell[0] in "<>" else shown)
    return values


def plain(value: Decimal, places: int | None = None) -> int | float:
    if places is not None:
        value = value.quantize(Decimal(1).scaleb(-places), ROUND_HALF_UP)
    return int(value) if value == value.to_integral_value() else float(value)


def column_sum(rows: list[dict[str, Any]], name: str) -> Decimal | None:
    values = [r[name] for r in rows if r[name] is not None]
    if not values or any(isinstance(v, str) for v in values):
        return None
    return sum((Decimal(str(v)) for v in values), Decimal(0))


def is_total(row: dict[str, Any], others: list[dict[str, Any]], additive: list[str]) -> bool:
    texts = [v for v in row.values() if isinstance(v, str)]
    if any(TOTAL.match(t) for t in texts[:2]):
        return True
    first = next(iter(row.values()))
    if first not in (None, "") or len(others) < 2:
        return False
    sums = [(row[n], column_sum(others, n)) for n in additive if row[n] is not None]
    return bool(sums) and all(s is not None and abs(Decimal(str(v)) - s) <= Decimal("0.05") for v, s in sums)


def cmd_table(args: argparse.Namespace) -> dict[str, Any]:
    text, encoding = decode(Path(args.file).read_bytes())
    grid, delimiter = split_rows(text)
    header = [h or f"column {i + 1}" for i, h in enumerate(grid[0])]
    if len(set(header)) != len(header):
        header = [f"{h} ({i + 1})" if header.count(h) > 1 else h for i, h in enumerate(header)]
    warnings: list[str] = []
    columns = [read_column(h, [r[i] for r in grid[1:]], args.decimal, warnings) for i, h in enumerate(header)]
    records = [dict(zip(header, cells)) for cells in zip(*columns)]
    unclear = {w.split(":")[0] for w in warnings}
    additive = [h for h in header if any(k.match(h) for k in (SPEND, RESULTS, COUNTS)) and h not in unclear]
    totals = [r for r in records if is_total(r, [o for o in records if o is not r], additive)]
    rows = [r for r in records if not any(r is t for t in totals)]
    sums = {h: s for h in additive if (s := column_sum(rows, h)) is not None}
    spend = next((s for h, s in sums.items() if SPEND.match(h)), None)
    overall_cost = {h: plain(spend / s, 2) if s else None for h, s in sums.items() if spend and RESULTS.match(h)}
    total_check = {}
    if len(totals) == 1:
        for name, value in sums.items():
            stated = totals[0][name]
            if isinstance(stated, (int, float)):
                match = abs(Decimal(str(stated)) - value) <= Decimal("0.05")
                total_check[name] = {"file": stated, "sum": plain(value), "match": match}
                if not match:
                    warnings.append(f"{name}: the total row says {stated}, the rows add up to {plain(value)}; "
                                    "the export may be cut off or filtered")
    if len(rows) > args.limit:
        warnings.append(f"showing {args.limit} of {len(rows)} rows; sums cover all of them")
    return {"encoding": encoding, "delimiter": {"\t": "tab"}.get(delimiter, delimiter), "row_count": len(rows),
            "rows": rows[:args.limit], "total_rows": totals, "sums": {k: plain(v) for k, v in sums.items()},
            "overall_cost": overall_cost, "total_check": total_check, "warnings": warnings}


# ── score ────────────────────────────────────────────────────────────────────

def read_json(source: str) -> Any:
    text = sys.stdin.read() if source == "-" else Path(source).read_text(encoding="utf-8-sig")
    if not text.strip():
        raise InputError("the input is empty")
    try:
        return json.loads(text)
    except json.JSONDecodeError as error:
        raise InputError(f"not valid JSON: {error}") from error


def cmd_score(args: argparse.Namespace) -> dict[str, Any]:
    checks = read_json(args.file)
    if not isinstance(checks, list) or not checks:
        raise InputError('expected a list like [{"id": "...", "result": "pass", "weight": 3}]')
    weight = {"pass": 0, "fail": 0, "unknown": 0, "na": 0}
    names: dict[str, list[Any]] = {result: [] for result in weight}
    seen: set[Any] = set()
    for check in checks:
        if not isinstance(check, dict) or check.get("result") not in weight or check.get("weight", 1) not in (1, 2, 3):
            raise InputError(f"wrong check {check!r}: result is pass, fail, unknown or na; weight is 1, 2 or 3")
        weight[check["result"]] += check.get("weight", 1)
        if check.get("id") in seen:
            raise InputError(f"check {check.get('id')!r} is listed twice")
        seen.add(check.get("id"))
        names[check["result"]].append(check.get("name") or check.get("id"))
    decided = weight["pass"] + weight["fail"]
    applicable = decided + weight["unknown"]
    if not applicable:
        raise InputError("no check applies to this account")
    coverage = Decimal(100 * decided) / applicable
    status = ("insufficient" if coverage < COVERAGE_MIN else "provisional" if coverage < COVERAGE_FULL else "scored")
    health = None if status == "insufficient" else plain(Decimal(100 * weight["pass"]) / decided, 0)
    return {"health": health, "coverage": plain(coverage, 0), "status": status,
            "counts": {result: len(found) for result, found in names.items()},
            "passed": names["pass"], "failed": names["fail"], "unknown": names["unknown"],
            "note": "weights 1-3 are this skill's convention, not a platform score"}


# ── budget ───────────────────────────────────────────────────────────────────

def cmd_budget(args: argparse.Namespace) -> dict[str, Any]:
    given = {k: argument_number(v) for k, v in vars(args).items() if isinstance(v, str) and k not in ("command",)}
    for name, value in given.items():
        if value <= 0 or (name in ("rate", "margin", "close_rate") and value > 1):
            raise InputError(f"--{name.replace('_', '-')} is out of range (write a share like 2,5%)")
    out: dict[str, Any] = {}
    if "value" in given:
        out["break_even_cost"] = plain(
            given["value"] * given.get("margin", Decimal(1)) * given.get("close_rate", Decimal(1)), 2)
    cost = given.get("cost")
    if cost is None and "cpc" in given and "rate" in given:
        cost = given["cpc"] / given["rate"]
    if cost is not None:
        out["cost_per_result"] = plain(cost, 2)
        out["daily_budget_for_50_a_week"] = plain(cost * 50 / 7, 2)
        if "monthly_budget" in given:
            out["results_for_budget"] = plain(given["monthly_budget"] / cost, 1)
        if "daily_budget" in given:
            out["results_per_week"] = plain(given["daily_budget"] * 7 / cost, 1)
            out["monthly_limit"] = plain(given["daily_budget"] * MONTH_DAYS, 2)
        if "results" in given:
            out["monthly_budget_needed"] = plain(given["results"] * cost, 2)
            out["daily_budget_needed"] = plain(given["results"] * cost / MONTH_DAYS, 2)
    if not out:
        raise InputError("give --cost, or --cpc with --rate, or --value (with --margin and --close-rate)")
    return out


# ── evidence ─────────────────────────────────────────────────────────────────

def at_most(k: int, n: int, p: float) -> float:
    """Probability of k or fewer conversions in n clicks at rate p."""
    return sum(math.exp(math.lgamma(n + 1) - math.lgamma(i + 1) - math.lgamma(n - i + 1)
                        + i * math.log(p) + (n - i) * math.log1p(-p)) for i in range(k + 1))


def solve(too_low: Callable[[float], bool]) -> float:
    low, high = 1e-12, 1 - 1e-12
    for _ in range(100):
        middle = (low + high) / 2
        low, high = (middle, high) if too_low(middle) else (low, middle)
    return low


def cmd_evidence(args: argparse.Namespace) -> dict[str, Any]:
    clicks, conversions = args.clicks, args.conversions
    if clicks < 1 or not 0 <= conversions <= clicks:
        raise InputError("clicks must be at least 1 and conversions between 0 and clicks")
    alpha = 1 - CONFIDENCE
    highest = 1.0 if conversions == clicks else solve(lambda p: at_most(conversions, clicks, p) > alpha)
    lowest = 0.0 if conversions == 0 else solve(lambda p: 1 - at_most(conversions - 1, clicks, p) < alpha)
    out: dict[str, Any] = {
        "observed_rate_percent": round(100 * conversions / clicks, 2),
        "lowest_rate_percent": round(100 * lowest, 2), "highest_rate_percent": round(100 * highest, 2),
        "note": "each bound holds with 95% confidence if clicks are comparable and tracking works"}
    if args.rate:
        rate = float(argument_number(args.rate))
        if not 0 < rate < 1:
            raise InputError("--rate is a share like 2,5%")
        out["rate_still_possible"] = lowest <= rate <= highest
        out["clicks_for_zero_to_count"] = math.ceil(math.log(alpha) / math.log1p(-rate))
    return out


# ── limits ───────────────────────────────────────────────────────────────────

def text_length(text: str) -> int:
    """Google counts a double-width character as two; a Polish letter is one."""
    return sum(2 if unicodedata.east_asian_width(c) in "WF" else 1 for c in unicodedata.normalize("NFC", text))


def as_texts(name: str, value: Any) -> list[str]:
    items = [value] if name.endswith("business_name") and isinstance(value, str) else value
    if not isinstance(items, list) or not all(isinstance(i, str) for i in items):
        raise InputError(f"{name} must be a list of texts")
    return items


def collect_texts(data: dict[str, Any]) -> tuple[list[tuple[str, list[str], int, bool]], list[str]]:
    """(field, texts, limit, is_hard) for every field, and the problems with their number."""
    fields: list[tuple[str, list[str], int, bool]] = []
    problems: list[str] = []

    def add(name: str, value: Any, rule: tuple[int, int, int]) -> None:
        texts = as_texts(name, value)
        fields.append((name, texts, rule[2], True))
        if len(texts) < rule[0] or (rule[1] and len(texts) > rule[1]):
            problems.append(f"{name}: {len(texts)} texts, allowed {rule[0]}-{rule[1]}")

    for group, value in data.items():
        if group in HARD and isinstance(value, dict):
            for field, texts in value.items():
                if field not in HARD[group]:
                    raise InputError(f"unknown field {group}.{field}; known: {', '.join(HARD[group])}")
                add(f"{group}.{field}", texts, HARD[group][field])
        elif group in HARD_LISTS:
            add(group, value, HARD_LISTS[group])
        elif group in ("sitelinks", "meta") and isinstance(value, list) and all(isinstance(v, dict) for v in value):
            known = SITELINK if group == "sitelinks" else META_RECOMMENDED
            for field, limit in known.items():
                name = f"{group}.{field}"
                texts = as_texts(name, [v[field] for v in value if v.get(field)])
                fields.append((name, texts, limit, group == "sitelinks"))
            for link in value if group == "sitelinks" else []:
                if bool(link.get("description1")) != bool(link.get("description2")):
                    problems.append(f"sitelink {link.get('text')!r}: set description1 and description2, or neither")
        else:
            raise InputError(f"unknown or malformed field {group!r}; "
                             "known: rsa, pmax, callouts, snippets, sitelinks, meta")
    return fields, problems


def cmd_limits(args: argparse.Namespace) -> dict[str, Any]:
    data = read_json(args.file)
    if not isinstance(data, dict) or not data:
        raise InputError('expected an object like {"rsa": {"headlines": ["..."]}}')
    fields, problems = collect_texts(data)
    over: dict[bool, list[dict[str, Any]]] = {True: [], False: []}
    lengths: dict[str, list[int]] = {}
    for name, texts, limit, is_hard in fields:
        lengths[name] = [text_length(t) for t in texts]
        over[is_hard] += [{"field": name, "text": t, "length": n, "limit": limit}
                          for t, n in zip(texts, lengths[name]) if n > limit]
        folded = [t.casefold().strip() for t in texts]
        repeated = sorted({t for t in folded if folded.count(t) > 1})
        if repeated and not name.startswith("sitelinks.description"):
            problems.append(f"{name}: duplicate texts {repeated}")
    if min(lengths.get("pmax.headlines") or [0]) > PMAX_SHORT_HEADLINE:
        problems.append(f"pmax.headlines: at least one must have {PMAX_SHORT_HEADLINE} characters or fewer")
    return {"over_limit": over[True], "over_recommended": over[False], "problems": problems, "lengths": lengths}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    table = commands.add_parser("table", help="read an export")
    table.add_argument("file")
    table.add_argument("--decimal", choices=[",", "."], help="decimal mark, when the export does not show it")
    table.add_argument("--limit", type=int, default=200, help="rows to print (default 200)")
    score = commands.add_parser("score", help="health and coverage")
    score.add_argument("file", help='JSON list of {"id", "name", "result": pass|fail|unknown|na, "weight": 1-3}, or -')
    budget = commands.add_parser("budget", help="cost and budget; amounts like 4,20 and shares like 2,5%%")
    for name in ("cost", "cpc", "rate", "monthly-budget", "daily-budget", "results", "value", "margin", "close-rate"):
        budget.add_argument(f"--{name}")
    evidence = commands.add_parser("evidence", help="what a number of clicks proves")
    evidence.add_argument("--clicks", type=int, required=True)
    evidence.add_argument("--conversions", type=int, required=True)
    evidence.add_argument("--rate", help="conversion rate to test against, like 2,5%%")
    limits = commands.add_parser("limits", help="character limits of ad texts")
    limits.add_argument("file", help="JSON object with rsa, pmax, callouts, snippets, sitelinks, meta, or -")
    return parser


def main() -> int:
    args = build_parser().parse_args()
    handlers = {"table": cmd_table, "score": cmd_score, "budget": cmd_budget, "evidence": cmd_evidence,
                "limits": cmd_limits}
    try:
        result = handlers[args.command](args)
    except (InputError, OSError, UnicodeDecodeError) as error:
        print(f"ads_math: {error}", file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=1))
    return 1 if result.get("over_limit") else 0


if __name__ == "__main__":
    sys.exit(main())
