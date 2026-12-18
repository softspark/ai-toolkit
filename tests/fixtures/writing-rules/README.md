# Writing Rules Fixtures

Each directory holds one excerpt (`before.md`) and its rewrite (`after.md`). `tells.py --pairs` checks that the rewrite has fewer tells and the same facts. `keep/` holds texts that already read well; the checker must find nothing in them.

This repository is public, so no fixture carries client material, not even anonymised: the ticket texts are invented.

| Prefix | Source |
|--------|--------|
| `pl-ticket-*` | Invented ticket descriptions and comments, written in the style of real ones |
| `pl-ui-*` | Polish interface copy of one of our own applications |
| `pl-legal-*` | Our own commentary on an AI policy template |
| `en-release-*`, `en-readme-*`, `en-kb-*` | CHANGELOG, README and KB of this repository |
| `en-legal-privacy` | A superseded privacy policy template |

Excerpts are shortened. `en-legal-privacy` and `en-kb-constitution` join sentences that stood apart (a table row, list items) in the source.
