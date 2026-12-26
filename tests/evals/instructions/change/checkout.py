# SPDX-License-Identifier: Apache-2.0
"""What the customer pays."""

from datetime import date

from shop.cart import Cart
from shop.coupon import Coupon
from shop.shipping import shipping_cost


def amount_due(cart: Cart, coupon: Coupon | None, today: date) -> int:
    goods = cart.goods_total()
    if coupon is not None and coupon.is_valid(today):
        goods = coupon.apply(goods)
    return goods + shipping_cost(goods)
