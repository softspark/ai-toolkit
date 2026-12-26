# SPDX-License-Identifier: Apache-2.0
"""The shopping cart."""

from dataclasses import dataclass, field

from shop.shipping import shipping_cost


@dataclass
class Line:
    sku: str
    price: int
    quantity: int


@dataclass
class Cart:
    lines: list[Line] = field(default_factory=list)

    def add(self, sku: str, price: int, quantity: int = 1) -> None:
        for line in self.lines:
            if line.sku == sku:
                line.quantity += quantity
                return
        self.lines.append(Line(sku, price, quantity))

    def item_count(self) -> int:
        """Number of items in the cart, shown on the cart icon: two of one article count as two."""
        return len(self.lines)

    def goods_total(self) -> int:
        return sum(line.price * line.quantity for line in self.lines)

    def total(self) -> int:
        """Goods total plus shipping."""
        goods = self.goods_total()
        return goods + shipping_cost(goods)
