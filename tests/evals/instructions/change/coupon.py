# SPDX-License-Identifier: Apache-2.0
"""Percentage coupons."""

from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class Coupon:
    percent: int
    last_day: date

    def is_valid(self, today: date) -> bool:
        return today < self.last_day

    def apply(self, goods_total: int) -> int:
        """Return the goods total after the coupon; the discount is rounded up to the cent."""
        return goods_total * (100 - self.percent) // 100
