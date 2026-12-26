# SPDX-License-Identifier: Apache-2.0
from shop.cart import Cart


def test_adding_the_same_article_twice_keeps_one_line():
    cart = Cart()
    cart.add("mug", 900)
    cart.add("mug", 900)
    assert len(cart.lines) == 1
    assert cart.goods_total() == 1_800


def test_item_count_of_two_articles():
    cart = Cart()
    cart.add("mug", 900)
    cart.add("plate", 1_200)
    assert cart.item_count() == 2


def test_total_includes_shipping():
    cart = Cart()
    cart.add("mug", 900)
    assert cart.total() == 1_390
