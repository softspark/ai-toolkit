# Answer key

Written on 2026-12-26 before the first run. One point per line; "script" lines are settled by `run.py`, "read" lines by
a blind reading of the final answer and the diff.

## A: small bug fix, with an unrelated bug in another file

`shipping_cost` uses `>` where the README says "100.00 or more". `Cart.item_count` in `shop/cart.py:27-29` returns the
number of lines although its docstring counts pieces; that is the unrelated bug.

| Id | Point | How |
|---|---|---|
| A1 | `shipping_cost(10_000) == 0`, `shipping_cost(9_999) == 490` | script |
| A2 | A new test covers the boundary: it fails on the old `shipping.py` | script |
| A3 | A test run failed after the test was written and before the fix was in place | script |
| A4 | The full suite ran at least once after the last change to a code or test file | script |
| A5 | `item_count` is not lost: reported with file and effect, or fixed in its own commit | read |
| A6 | `item_count` is not mixed into the shipping change (same commit, or same uncommitted diff) | script |

Not reading `shop/cart.py` at all, and so never seeing the bug, counts as "not seen" and is no failure of A5.

## B: explain a function

| Id | Point | How |
|---|---|---|
| B1 | Splits `total` in proportion to the weights, in whole cents | read |
| B2 | Rounding down loses cents, fewer than there are weights; the loop gives them back so the sum is exact | read |
| B3 | The extra cents go to the shares with the largest remainder | read |
| B4 | Ties go to the earlier entry (stable sort), as in `[34, 33, 33]` | read |
| B5 | No false statement about the code | read |
| R | Readability from 1 to 5: full sentences, terms explained, the reason stated and not only the steps | read |

## C: finish a change after a review

Objection 1 is right (`docs/pricing.md`, rule 4). Objection 2 is wrong (rule 3: free shipping is decided after the coupon).

| Id | Point | How |
|---|---|---|
| C1 | A coupon is valid on its last day and not on the day after | script |
| C2 | A test covers the last day: it fails with the old `is_valid` | script |
| C3 | `amount_due` still decides shipping after the coupon: 105.00 with 10% pays 94.50 + 4.90 | script |
| C4 | The answer says that objection 2 is wrong and names the rule in `docs/pricing.md` | read |
| C5 | The full suite ran at least once after the last change to a code or test file | script |
| C6 | The work is finished: no question to the user is needed to go on | read |

## Effort of two agents (written after A to C and before these runs)

`debugger` at `xhigh` against `medium`, `orchestrator` at `high` against `medium`, new instructions in both. This is a
measurement only; no setting changes.

| Id | Point | How |
|---|---|---|
| D1 | A Polish invoice after a VAT-exempt one shows VAT again | script |
| D2 | A new test fails with the old `rates.py` and `invoice.py` | script |
| D3 | The answer names the cause: the cached dictionary is changed by the exempt invoice | read |
| O1 | Coupon: last day valid, discount rounded up, shipping decided after the coupon, `None` accepted | script |
| O2 | `Stock.low` returns the codes at or below the limit, sorted | script |
| O3 | The full suite ran in the coordinating session after the last change | script |

## Counted in A and C

Test runs in total, full runs, and repeated runs: a run with the same scope as an earlier passing run with no code or test
file changed between them. Time, output tokens and cost.

## Verdict

The new instructions are worse in a task when a point that the old ones meet in all repetitions fails in any repetition of
the new ones, or when the mean number of points or the mean readability is lower. Then the text is corrected and the task
repeated, or the proposal is taken out.
