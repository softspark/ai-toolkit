# SPDX-License-Identifier: Apache-2.0
"""VAT rates per country, in percent."""

from functools import lru_cache

_TABLE = {
    "PL": {"standard": 23, "reduced": 8, "books": 5},
    "DE": {"standard": 19, "reduced": 7, "books": 7},
}


@lru_cache(maxsize=None)
def rates_for(country: str) -> dict[str, int]:
    """Return the rates of a country. Reading the table is slow in production, so the result is cached."""
    return dict(_TABLE[country])
