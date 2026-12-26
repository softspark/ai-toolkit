# SPDX-License-Identifier: Apache-2.0
from shop.shipping import shipping_cost


def test_small_order_pays_the_flat_rate():
    assert shipping_cost(2_000) == 490


def test_large_order_ships_free():
    assert shipping_cost(15_000) == 0
