# Audit

Read-only. The result is a short report that a business owner understands and can act on.

## 1. Collect

Take what the user has. Do not send them away for a perfect export. Read every file and note they gave, then run `table`
on each CSV and read its `warnings` before its rows. For a screenshot, write out the values you read and mark the ones
you are unsure of.

Ask at most three questions, and only if the answers can change the conclusion. Give the audit in the same reply, with the
gaps marked. The most useful three are usually: what is a customer worth to you (margin, order value, share of leads that
buy), how many real orders or leads came in the same period, what changed recently.

## 2. Can the numbers be trusted

Decide this first. Compare platform results with real orders, bookings or leads of the same period and the same source.

| Verdict | When |
|---|---|
| trusted | platform results are close to the real ones and the gap has an explanation |
| doubtful | a gap without an explanation, or a setting that can count twice |
| broken | the count is shown to be wrong: the same sale counted by two actions, no results while sales come in |
| cannot tell | nothing to compare with |

- More platform results than **all** real orders proves over-counting. Fewer proves little: consent, blocked tags and the
  attribution window all lower the count.
- All shop orders include customers who did not come from ads. "Spend / all orders" is therefore the *lowest* the real
  cost per order can be, not the real cost. Say so.
- Count what the platform really counts. A "secondary" action still counts and steers bidding in a campaign that uses it
  through a custom goal; name such a campaign and what its results really are (a click on a phone number is not a call).
- If the verdict is not "trusted", efficiency numbers stay in the report but are called provisional, and no advice to
  raise, cut or pause rests on them.

## 3. Checks

Give each check one result: **pass** (shown to be fine), **fail** (shown to be wrong), **unknown** (the data cannot say),
**na** (does not apply to this account). Not seeing a problem is not a pass.

Weights: 3 = makes the numbers wrong or loses money every day, 2 = lowers results, 1 = tidiness. The weights are our
convention.

### Google Ads

| Check | Weight | Look for |
|---|---|---|
| g-double-count | 3 | two actions for one event (website tag and Analytics import), both counted as conversions |
| g-goal | 3 | bidding follows an action that is worth money. A secondary action still steers bidding when it is in a custom goal the campaign uses |
| g-counting | 2 | "every" for sales, "one" for leads |
| g-real-results | 3 | platform conversions against real ones |
| g-area | 3 | spend outside the area served; "presence or interest" for a local business |
| g-search-terms | 3 | visible terms with no link to the offer; compare visible clicks with all clicks first |
| g-negatives | 2 | negatives fit the terms; none blocks something that sells |
| g-brand | 2 | brand and non-brand results apart, also inside Performance Max |
| g-networks | 2 | Search campaigns that also run on partners or Display |
| g-bidding | 2 | the strategy fits the goal and the target is reachable against past results |
| g-budget-limit | 2 | impression share lost to budget, on a campaign that earns its cost |
| g-ads | 2 | ad promises match the keywords and the page; approved, no expired offer |
| g-landing | 2 | the page opens, on a phone too, shows the offer, and its form works |
| g-consent | 2 | consent signals for EEA, UK and Swiss visitors |

### Meta Ads

| Check | Weight | Look for |
|---|---|---|
| m-real-results | 3 | platform purchases or leads against real ones |
| m-dedup | 3 | Pixel and server send the same event with the same name and event ID |
| m-event | 3 | optimisation for the event that is worth money, not for clicks or views |
| m-attribution | 2 | the same attribution setting in every row that is compared |
| m-level | 2 | with an Advantage+ campaign budget, judged at campaign level |
| m-learning | 2 | enough results a week for the number of ad sets; no significant edit in the last days |
| m-overlap | 2 | several ad sets for the same people that split a small budget |
| m-audience | 2 | area, age and exclusions fit the offer; existing customers seen apart |
| m-creative | 2 | results spread over more than one idea; frequency read together with the trend of results |
| m-landing | 2 | the page repeats the ad's offer and works on a phone |
| m-consent | 2 | Pixel and server events respect the visitor's choice |
| m-lists | 2 | a legal basis for each uploaded list |

Save the results as `[{"id": "g-area", "result": "fail", "weight": 3}, ...]` and run `score`.

- Below 60% coverage: no health number. Say which data would make one possible.
- 60-79%: the number is provisional.
- Explain coverage in half a sentence: the share of our checklist that this data can answer.
- Show health and coverage side by side. Never merge them, never turn them into a letter grade.

## 4. Before you write a finding

- Is the sample large enough? Run `evidence`. Zero conversions in a few clicks proves nothing.
- Is the period complete? Recent days miss conversions that will still arrive. Is it the same length and season as the
  period it is compared with?
- What changed in the period? List each change with its date. The effect of a change younger than one full conversion delay
  cannot be judged, neither as good nor as bad. Say that before you advise keeping or reverting it; a target that rests on a
  wrong count is a separate reason, and has to be named as one.
- A drop or a jump: put the dates side by side first. What began before the change was not caused by it. Then the
  conversions that are still missing, the season and holidays, and only then a cause.
- Is it a problem or a trade-off? An expensive campaign can be the one that brings new customers.
- Would the user lose something by following the advice? Then say what.
- A healthy account gets a short report that says so. Do not fill the list, also when the user asks for ten problems.

## 5. Report

Use this order. Translate the headings. Aim for one page; the user can ask for more. If the user asked something specific,
part 1 answers it, point by point when there are several; the other parts still follow, as short as possible.

1. **Short answer**: two or three sentences. What is the state, what is the main cause, what to do first.
2. **Can the numbers be trusted**: the verdict and the numbers that led to it.
3. **Health and coverage**: two numbers, or coverage alone with the reason. One line that the weights are ours.
4. **Findings**: at most seven, the costliest first. Each has: what is wrong, the quoted value, how sure (*in the data*,
   *likely*, *to check*), what to do. Give an amount only when the data allows it, and never add up amounts that overlap.
5. **Cannot be judged yet**: what, which data is missing, and when to look again, as a number of clicks or conversions or as
   a date.
6. **One next step**: who does what, and how they will see that it worked. Later steps belong to the findings, not here.
7. **Not assessed**: the unknown checks that matter, each with the *name* of the export or screen that would decide it.

Before you send it, look for these. They are taught above and still get lost:

- [ ] A campaign that uses a custom goal, or a secondary action: what it really counts and bids for
- [ ] Search terms: how many of all clicks the report shows ("466 of 1 234")
- [ ] Each change made in the period: its date, and whether its effect can be judged yet
- [ ] Each campaign, ad or term with few clicks that the user could read as bad: "too early"
- [ ] Each item under "not assessed": the name of the export or screen

Leave out an empty section. If the user wants something carried out, go on with `modes/change.md`.
