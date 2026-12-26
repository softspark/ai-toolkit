# Consent in the EU

What the platforms ask for, not legal advice. For the wording of a policy or a disputed basis, send the user to their lawyer or data
protection officer. Consent for e-mail and SMS marketing is a separate consent: see the `security-patterns` skill.

Links and check dates are in [platform-facts.md](platform-facts.md).

## Google

- For visitors from the EEA, the UK and Switzerland, Google's policy asks for consent to cookies and to personal
  data for personalised ads, for records of it, and for a clear way to withdraw it.
- Consent mode passes on four signals: `ad_storage`, `analytics_storage`, `ad_user_data`, `ad_personalization`. It is not a
  banner; it needs one that sets the signals.
- **Basic**: tags wait for the consent. **Advanced**: tags load before it and send signals without cookies. Which one is
  acceptable is a decision for the site's owner, not a setting to optimise.
- Modelled conversions need 700 ad clicks in 7 days for each country and domain. Many small accounts never get there, so part of their
  conversions stays invisible. Compare with real orders instead of promising that modelling fills the gap.

Quick check without access: in a private window open the page and look at the requests to Google before and after the
choice. Look for a default state set before the first tag and an update after the choice. Mark the result *to check*
until the site's developer confirms it.

## Meta

- Pixel and Conversions API both carry personal data. Sending events from the server does not remove the need for consent: a
  visitor who refused must be left out of both.
- People in the EU can choose less personalised ads. Meta says these can be less relevant, so advice written for other
  markets may not carry over.

## Customer lists

Before a list is uploaded to Customer Match or a Custom Audience, the user confirms in writing in the conversation:

1. where the data comes from, and that it was collected by them and not bought
2. the legal basis for giving it to this platform for ads. A newsletter sign-up or a purchase is not automatically that
3. that people who withdrew consent or objected are taken out, and how the list is kept current
4. Google, EEA: `ad_user_data` and `ad_personalization` are both granted. Missing counts as not granted

Without this, do not upload it, and do not plan a campaign that depends on it. An alternative without a list: contextual
targeting, Search, a broad audience in the area, or visitors who gave consent.

Never ask for the list itself. A file with personal data does not belong in the chat, also not hashed.

Do not build an audience from health, beliefs, sex life, union membership or similar data, or from a page visit that
reveals them.
