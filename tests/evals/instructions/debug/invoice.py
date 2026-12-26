# SPDX-License-Identifier: Apache-2.0
"""Invoice lines with VAT."""

from dataclasses import dataclass

from shop.rates import rates_for


@dataclass
class Item:
    name: str
    net: int
    kind: str = "standard"


def effective_rates(country: str, vat_exempt: bool) -> dict[str, int]:
    rates = rates_for(country)
    if vat_exempt:
        for kind in rates:
            rates[kind] = 0
    return rates


def gross_total(items: list[Item], country: str, vat_exempt: bool = False) -> int:
    rates = effective_rates(country, vat_exempt)
    return sum(item.net + round(item.net * rates[item.kind] / 100) for item in items)
