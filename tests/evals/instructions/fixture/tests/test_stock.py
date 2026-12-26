# SPDX-License-Identifier: Apache-2.0
import pytest

from shop.stock import OutOfStock, Stock


def test_reserve_lowers_the_level():
    stock = Stock({"mug": 3})
    stock.reserve("mug", 2)
    assert stock.available("mug") == 1


def test_reserve_more_than_available():
    with pytest.raises(OutOfStock):
        Stock({"mug": 1}).reserve("mug", 2)
