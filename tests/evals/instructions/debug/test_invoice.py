# SPDX-License-Identifier: Apache-2.0
from shop.invoice import Item, gross_total


def test_standard_rate():
    assert gross_total([Item("mug", 1_000)], "PL") == 1_230


def test_exempt_customer_pays_net():
    assert gross_total([Item("mug", 1_000)], "DE", vat_exempt=True) == 1_000
