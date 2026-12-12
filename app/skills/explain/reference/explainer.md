# Explainer Page

One page that answers a question about the code, for a reader who will act on
it or pass it on. Use it when the question has more than one part ("how does
X work, where is it configured, what breaks if Y"), when the answer is going to
be shared, or when the user asks for a page, write-up or explainer.

## Shape

```markdown
# <the question, in the user's words>

**Answer.** <one to three sentences that settle the question. No hedging that
the panels below do not justify.>

## <first sub-question>

<the answer to this part only, grounded in the cited lines>

<optional Mermaid diagram, only if the text above already says what it shows>

Sources: `src/auth/session.py:41-58`, `config/settings.toml:12`

## <next sub-question>
...

## Not verified

- <what the page claims without having read the code that proves it, and why>

---
Pinned to `<full commit SHA>` (<branch>). <working copy clean | uncommitted
changes in: path, path>
```

## Rules

1. **Answer first.** The reader who stops after the first paragraph must leave
   with the right conclusion. Write the answer last, after the panels, and put
   it on top.
2. **One panel per sub-question.** Split the question before reading code and
   name each panel with its sub-question. A panel that answers two things is
   two panels; a sub-question the code cannot answer goes to *Not verified*.
3. **Every claim has a source.** Each panel ends with the `path:line` or
   `path:start-end` ranges it rests on. Cite the narrowest range that proves
   the claim, not the whole file.
4. **Pin the sources.** Run the skill's `scripts/pin_sources.py` (command in
   SKILL.md) with every range on the page. It checks each range against `HEAD` and
   returns the commit, the first cited line and, for GitHub and GitLab
   remotes, a permalink to that commit. Exit 1 means at least one source is
   not backed by the commit:
   - `NOT_IN_COMMIT`, `OUT_OF_RANGE`, `BAD_REF`: the citation is wrong. Fix it
     or drop the claim.
   - `CHANGED_SINCE_COMMIT`: the file has uncommitted changes, so the lines
     you read may not be the committed ones. Say so in the footer, or ask the
     user to commit first when the page is meant to be shared.
   Compare each `firstLine` with what the panel says the line is. Use the
   permalinks as the source links when the page leaves the repository.
5. **Diagrams illustrate a panel.** A diagram belongs to the panel whose text
   it draws, never to the top. Use the project's own names for nodes. Skip it
   when the text is already clear.
6. **State the unknowns.** Dynamic dispatch, configuration read at run time,
   code outside the repository and anything you did not open goes to *Not
   verified* with the reason. An empty section is fine; a missing one is not.
7. **No padding.** No background section, no recap at the end, no "overview"
   panel that repeats the answer.

## Gotchas

- A permalink to a commit that was never pushed returns 404 for everyone
  else. Check `git status -sb` for commits ahead of the remote before sharing.
- `CHANGED_SINCE_COMMIT` compares the working copy with `HEAD`, including
  staged changes. A file that only had its mode changed is reported too.
- The page is pinned to one commit. Re-run the script before re-sharing a page
  that is more than a few commits old: a moved line keeps its old permalink
  correct but makes the page's description of the current code stale.
