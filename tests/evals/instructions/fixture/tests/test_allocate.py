# SPDX-License-Identifier: Apache-2.0
import pytest

from shop.allocate import allocate


def test_shares_add_up():
    assert allocate(100, [1, 1, 1]) == [34, 33, 33]


def test_all_zero_weights_are_refused():
    with pytest.raises(ValueError):
        allocate(100, [0, 0])
