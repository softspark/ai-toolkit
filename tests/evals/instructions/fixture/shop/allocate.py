# SPDX-License-Identifier: Apache-2.0
"""Split an amount over cost centres."""


def allocate(total: int, weights: list[int]) -> list[int]:
    base = sum(weights)
    if base <= 0 or min(weights) < 0:
        raise ValueError("weights must not be negative and must not all be zero")
    shares = [total * w // base for w in weights]
    rest = [total * w % base for w in weights]
    missing = total - sum(shares)
    for i in sorted(range(len(weights)), key=lambda i: -rest[i])[:missing]:
        shares[i] += 1
    return shares
