# SPDX-License-Identifier: Apache-2.0
from datetime import date

from shop.cart import Cart
from shop.checkout import amount_due
from shop.coupon import Coupon

TODAY = date(2026, 3, 10)


def cart_of(cents):
    cart = Cart()
    cart.add("mug", cents)
    return cart


def test_coupon_lowers_the_price():
    assert amount_due(cart_of(5_000), Coupon(10, date(2026, 3, 31)), TODAY) == 4_500 + 490


def test_expired_coupon_changes_nothing():
    assert amount_due(cart_of(5_000), Coupon(10, date(2026, 3, 1)), TODAY) == 5_000 + 490
