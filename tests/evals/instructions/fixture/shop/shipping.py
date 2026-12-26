# SPDX-License-Identifier: Apache-2.0
"""Shipping cost for an order."""

FREE_FROM = 10_000
FLAT_RATE = 490


def shipping_cost(goods_total: int) -> int:
    """Return the shipping cost in cents for a goods total in cents."""
    if goods_total > FREE_FROM:
        return 0
    return FLAT_RATE
