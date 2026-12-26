# SPDX-License-Identifier: Apache-2.0
"""Stock levels per article."""


class OutOfStock(Exception):
    pass


class Stock:
    def __init__(self, levels: dict[str, int]) -> None:
        self._levels = dict(levels)

    def available(self, sku: str) -> int:
        return self._levels.get(sku, 0)

    def reserve(self, sku: str, quantity: int) -> None:
        if quantity > self.available(sku):
            raise OutOfStock(sku)
        self._levels[sku] -= quantity
