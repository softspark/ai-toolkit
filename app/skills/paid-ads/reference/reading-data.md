# Reading the data

## Which export to ask for

Ask for one at a time, the one that decides the most.

| Question | Google Ads | Meta Ads Manager |
|---|---|---|
| where the money goes | Campaigns, last 30 full days: cost, clicks, conversions, value, impression share lost to budget and to rank | Campaigns and Ad sets: amount spent, results, cost per result, attribution setting, last significant edit |
| can the count be trusted | Goals > Conversions: name, source, primary or secondary, counting, conversions | Events Manager: event, Pixel and server, deduplication |
| what is wasted | Search terms: term, match type, campaign, cost, conversions | Breakdown by age, placement, region (see below) |
| who sees the ads | Locations, user location report | Frequency and reach by week |
| what changed | Change history | Activity history |

Plus the count of real orders, bookings or leads for the same days. Without customer names, e-mails and phone numbers.

## What `table` does

- reads UTF-8, UTF-16 with tabs, CP1250; semicolons, commas, tabs; title lines above the header
- reads `1 234,56 zł`, `zł 1 234,56`, no-break spaces, `12,5%`, Polish dates; `--` is empty, never zero
- keeps `< 10%` and `> 90%` as text, because they are limits and not values
- takes the total row out of the rows and compares it with their sum. A gap means a filter, a cut-off export or rows the platform hides
- reports `1,234` as unclear when nothing in the column settles it. Ask, or pass `--decimal`

`sums` holds only columns that can be added. Never add or average rates, cost per result, frequency or reach: divide the sums.
`overall_cost` is the spend divided by each kind of result over the whole file. Columns with other names are not in `sums`; add
them from `rows`.

## Traps

| Trap | Read it like this |
|---|---|
| **Search terms are a sample.** Google leaves out terms with little activity and gives no threshold | Compare the clicks in the report with all clicks. Say "of the visible terms", never "of all terms" |
| **Google dates a conversion by the click**, not by the sale | Recent days look worse than they are. Compare only after the usual delay has passed, or use the columns "by conv. time" |
| **Fractions of conversions** | Attribution splits one sale over several clicks; it is not an error |
| **Attribution differs** between platforms, and between Meta rows | Do not add Google and Meta results; both can claim the same sale. Do not rank Meta rows with different settings |
| **Averages under a shared budget.** The platform moves money to where the *next* result is cheapest; an ad set with a dear average may still win cheap ones | Judge at the level where the budget is set. Do not pause one ad set or placement because its average is high |
| **Performance Max mixes** brand, remarketing and new customers | A good result can be people who were coming anyway. Check brand terms |
| **View-through results** | Somebody saw the ad and bought later. Show them apart |
| **Reach and frequency** | Cannot be added over rows or weeks |
| **Two changes in one week** | The effect cannot be assigned to either |
| **A share of a small number** | "+100%" can be one sale more. Give the counts |

## Small numbers

`evidence --clicks N --conversions K --rate R` gives the lowest and the highest conversion rate that fit the data, each with 95%
confidence.

- Tell the user in words what the range means: "between about 8% and 16%; each end holds with 95% confidence".
- **Zero conversions**: `highest_rate_percent` is what is still possible. If it is above the rate the user needs, the
  answer is "cannot be judged yet". `clicks_for_zero_to_count` says how many clicks without a result would be enough.
- **Two rows** (ads, audiences, search terms): run it for both. If their ranges overlap widely, do not name a winner and do not switch
  off the "worse" one for its result. If the count is known to be wrong, use the corrected count.
- **Zero in one row, results in a similar one**: use the rate of the similar row as `--rate`.
- Money is a separate question. A row that already spent several times the affordable cost of a result can be paused as a
  decision about risk. Call it that; the data has not proved that it does not work.
- Checking many rows finds a "bad" one by chance. Look at the few that cost the most.
- An irrelevant search term needs no statistics. Its meaning is enough to exclude it.

Too few results for a verdict: join periods, campaigns with the same goal, or use an earlier event (form opened, added to
cart), and say that this event is only a stand-in for a sale.

## The user's own yardstick

- Lead: value of a customer x margin x share of leads that buy = the most a lead may cost.
- Shop: 1 / margin = the ROAS at which ads only pay for themselves. With a 40% margin that is 2.5. Check whether the
  value the platform reports contains VAT and delivery; margin and revenue must be counted the same way.
- Repeat purchases raise what a new customer may cost, but only with the user's own data on them.
