# New campaign

The result is a plan the user can approve, with texts that fit. Nothing is switched on.

## 1. Goal and the number that decides

Ask only for what is missing; go on with a marked assumption when a value can be changed later.

- What counts as success: a sale, a booking, a qualified lead. One main event per campaign.
- What a result may cost. `budget --value 14400 --margin 80% --close-rate 20%` gives the break-even cost of a lead.
  Break-even leaves no profit, so the target has to be lower; how much lower is the user's decision.
- Budget, area, language, what they cannot serve, start date.

## 2. Can this budget reach the goal

Calculate before planning anything else:

- Google Search: `budget --cpc ... --rate ... --monthly-budget ... --results ...`. The click price comes from the user's account or from
  Keyword Planner, the conversion rate from their site. Without them, show two or three scenarios called
  assumptions, or give the formula. Do not present an assumed rate as a market average.
- Meta: compare `results_per_week` with the learning phase in `platform-facts.md`. If one ad set cannot get there, use
  fewer ad sets, or a more frequent event closer to the sale, and say what is lost by that.

If the goal cannot be reached, say it first, with the numbers. Offer what is realistic: a smaller goal, a narrower area
or offer, or a bigger budget. Do not write a plan that hides it.

Small budget: one platform, one campaign, few ad groups. Splitting it means that no part collects enough data.

## 3. Which platform

| Situation | Start with |
|---|---|
| people already search for it | Google Search |
| people do not know it, or it has to be seen | Meta |
| a shop with a good product feed and working purchase tracking | Shopping or Performance Max |
| little data and a need to see search terms | Search before Performance Max |

This table is practice. The user's own results outrank it.

## 4. Structure

**Google Search**: one ad group per intent, exact and phrase match first, a starting list of negatives with the reason for
each, location set to people *in* the area for a local business, Display network off, brand terms in their own campaign.
Bidding: a target needs a realistic value. Without history, start without a target or with a loose one and set the date
of the first review.

**Performance Max**: only with working conversion tracking. Decide about brand exclusions, final URL expansion and images
taken from the landing page before the start; do not leave them to the defaults.

**Meta**: one campaign, one or two ad sets, several really different ideas (problem, proof, offer, objection) instead of
one idea in five colours. Broad audience within the area and age that make sense.

## 5. Texts

- Take facts only from the user or their page. "The best", "no. 1", "guaranteed", "100%", a number of customers, a discount or
  a deadline needs proof. Without proof, do not write it, also when the user asks for it: offer a true alternative and
  name the proof that would allow the claim.
- Health, money, employment, housing, credit, alcohol, gambling, politics: tell the user that extra platform rules apply and open the official
  policy before writing.
- Meta: do not write as if you know a personal trait of the reader ("You have diabetes?").
- The ad repeats the words of the search or the idea, says what makes this offer different, and what to do next. The
  page has to show the same offer.
- Headlines of a responsive search ad appear in any combination. Each one must make sense alone and beside every other.
  Fifteen variants of one sentence give nothing; write as many as you have different things to say, at least three.
- Polish is longer than English. Write to the limit; never cut a word in half.

Save the texts as JSON and run `limits` until `over_limit` and `problems` are empty:

```json
{"rsa": {"headlines": ["..."], "descriptions": ["..."], "paths": ["..."]},
 "callouts": ["..."], "snippets": ["..."],
 "sitelinks": [{"text": "...", "description1": "...", "description2": "..."}],
 "meta": [{"primary_text": "...", "headline": "...", "description": "..."}]}
```

For Performance Max, use `pmax` with `headlines`, `long_headlines`, `descriptions` and `business_name`. Meta's lengths are recommendations: a longer
text is allowed, but may be cut on the screen. If the user asks for another file format, check first, then convert.

## 6. Before the start

- [ ] A test conversion arrives once, with the right value
- [ ] Consent works for EEA, UK and Swiss visitors ([reference/eu-consent.md](../reference/eu-consent.md))
- [ ] Lists of customers are used only with a legal basis and the consent the platform asks for
- [ ] The page opens on a phone and the form sends
- [ ] Billing limit and end date are known to the user

## 7. Answer

1. Can the goal be reached: yes or no, with the numbers
2. The plan as one table: campaign, budget per day, area, bidding, audience or keywords
3. Texts, with the result of the length check
4. What is missing before the start
5. When to look for the first time, and which result would mean stop, continue or change. Set these limits now, before
   there are results to defend
6. One next step

Everything is created **paused**. Creating it in the account is a change: go on with `modes/change.md`.
