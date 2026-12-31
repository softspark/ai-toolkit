# Splitting Very Large Source Files

Reference for `/refactor`. A method for source files over the project's size
limit (1000 lines when the project sets none), written for an agent that works
alone. No step waits for an interview: what you would ask goes into the verdict
table or the residual risks.

A request to split the files is the approval to do it. A request to look,
list or plan ends after the verdict table and the ordered steps. The same holds
when your session cannot write files, run tests or commit: deliver the plan and
say which of the three is missing.

## 1. List the candidates

Run the skill's scan with `--oversized` (command in SKILL.md). It prints every
source file over the limit, longest first, and lists oversized generated files
apart under `skipped_generated`. The list names candidates. It does not say that
any of them should be split.

## 2. Pick at most three

Plan three files at a time unless the task names another number. Finish or
abandon those before you open the next three.

Rank by change frequency times size, or times complexity when the project
already has a tool for it. Size alone puts a 4000-line table nobody touches
above a 900-line controller edited every week.

```bash
git rev-list --count --since="12 months ago" HEAD -- path/to/file
```

Drop a file down the list when another open branch is changing it: the split
would turn that branch's edits into conflicts.

## 3. Give each file a verdict before any change

| Verdict | When | What you record |
|---------|------|-----------------|
| SPLIT | The file holds two or more concepts that change for different reasons | Named target modules, each with its one responsibility |
| KEEP | One cohesive concept that happens to be long: a state machine, a parser, a lookup table | The reason, so the next run does not ask again |
| GENERATED | A tool writes it | The generator or its input, which is where the change goes. Never split the output by hand |

Read the whole file and its callers first. Targets follow boundaries that are
already there: groups of methods sharing the same fields, a nested widget with
its own state, a section that one caller uses. Use the project's existing
folders and naming.

**Never split only to lower the line count.** A split that only moves lines is a
failure. Signs of one:

- targets named `part1`, `helpers2`, `misc`, `utils_more`
- two new files that import each other, or always change together
- a private member made public only so the other half can reach it
- a reader who now opens four files to follow one path

When you cannot name a target by what it is responsible for, the verdict is
KEEP.

## 4. Put the safety net in first

1. Run the existing tests and record the result. Red or flaky tests come first;
   nothing moves on top of them.
2. Find the pinch point: the one entry point most paths through the file pass
   through, such as a controller action, a widget's `build`, an exported
   function.
3. Write characterization tests there. They pin what the code does today,
   including results that look wrong. Break one line of the code on purpose,
   see a test fail, then undo it.
4. Commit the tests alone, before any production code moves.

If the task also needs new behaviour, do not weave it into the old code. Sprout
it (a new function or class with its own tests, called from one line) or wrap it
(a new function that calls the old one), in its own commit, before the split.

## 5. One named move per commit

| Move | Typical use |
|------|-------------|
| extract widget | A subtree of a `build` method with its own inputs |
| extract class | Fields and the methods that use only them |
| move function to module | A function that needs nothing from the file's state |
| split test file by group | One `describe`, `group` or test class per file; same number of tests before and after |

For every move:

1. Check that the files of the step are clean in `git status --short`. Changes
   you did not make are somebody else's: leave that file alone.
2. Make the one move. Keep the old import path working with a re-export where
   the language has one.
3. Run the existing tests **unchanged**, then the type checker or analyzer. All
   green, or go to section 6.
4. Read the diff with `git diff --color-moved=dimmed-zebra`: besides moved lines
   it should show only imports, declarations and call sites.
5. Commit, naming the move: `refactor: extract InvoiceTotals from OrderService`.

Rules for the history:

- **Tests and production code never change in the same commit.** When a test has
  to import from the new path, change it in a test-only commit while the
  re-export still works, then remove the re-export in a third one. A re-export
  that nothing uses is dead code.
- A whole-file move or rename is a commit of its own without content edits, so
  `git log --follow` keeps working. An extracted part starts a new history;
  `git blame -C -C` still finds where its lines came from.
- Bulk mechanical commits (a codemod, a formatter) go into
  `.git-blame-ignore-revs` by full hash, in a later commit. A squash or rebase
  changes the hash, so add it once the commit has its final one.

For a 4000-line file start with what depends on least: constants and types, then
functions without state, then classes or widgets, and the entry point last. Read
the file again after every few moves. Stop when what is left is one concept,
even if it is still over the limit, and record it as KEEP.

### Tools before freehand edits

Where the language has a deterministic tool for a rename or a move, use it: the
analyzer or IDE refactoring, a codemod, `ast-grep`. Use what the project or
machine already has. Afterwards grep the old name and the old path for
references no tool sees: strings, reflection, container and route configuration,
test mocks, build files.

| Language | What tends to break |
|----------|---------------------|
| Dart/Flutter | `_private` names are private to the library, so a new file cannot see them. `part` hides this and leaves one library: no real split. Keep `const` constructors and widget keys |
| PHP | Under PSR-4 the path must match the class name, and letter case matters on Linux. Class names live on as strings in configuration, queued jobs and stored morph types |
| TypeScript | New import cycles through a barrel file, changed order of module side effects, and mocks that name the old module path |

## 6. When a step breaks

1. Revert **only the files of that step**:
   `git restore --staged --worktree -- <files>`, and delete only the new files
   the step created. **Never** `git checkout .`, `git restore .`,
   `git reset --hard`, `git clean` or a bare `git stash`: they can throw away
   work that is not yours.
2. Write down what the step needs first: "InvoiceTotals needs the tax table out
   of OrderService".
3. Do that as its own move, commit it green, then try the step again. If it
   breaks too, the same rule applies one level down (the Mikado method).

Do not repair a broken move by piling edits on it. After three failed attempts
at one step, leave the tree at the last green commit and report the step with
its prerequisites.

## 7. A bug found on the way

Record it and keep moving the code as it is, bug included. Fix it in its own
commit with its own test, before or after the moves, never folded into one. This
is the one case where a test and the code change together: the commit is a fix,
not a move. It also updates the characterization test that pinned the wrong
result, and its message says so. When the right behaviour is unclear, report it
instead of guessing.

## 8. What you hand back

```markdown
## Verdicts
| File | Lines | Verdict | Target modules or reason |
|------|-------|---------|--------------------------|
| src/OrderService.php | 2140 | SPLIT | InvoiceTotals (amounts and tax), OrderExport (CSV) |
| src/Parser.ts | 910 | KEEP | One grammar; every function shares the token cursor |
| lib/api/client.dart | 3300 | GENERATED | Written from openapi.yaml; change the generator config |

## Steps
| # | Commit message | Verification | Result |
|---|----------------|--------------|--------|
| 1 | test: pin OrderService::place totals | phpunit --filter OrderService | 14 passed |
| 2 | refactor: extract InvoiceTotals from OrderService | same tests, unchanged; phpstan | 14 passed, 0 errors |

## Tests run
Each command with its result, including the full suite at the end.

## Residual risks
Paths without a test, dynamic references you could not check, bugs recorded and
not fixed, files left over the limit and why.
```

Write "not run" where a check did not run. A planned step has no result yet.

## Sources

The text and the scan are ours. These skills gave the ideas; nothing was copied
from them.

| Skill | Idea | Licence |
|-------|------|---------|
| [large-file-refactor](https://github.com/PaulRBerg/agent-skills/tree/main/skills/large-file-refactor) (PaulRBerg/agent-skills) | Verdict per file, three files at a time | MIT |
| [oma-refactor](https://github.com/first-fluke/oh-my-agent/tree/main/.agents/skills/oma-refactor) (first-fluke/oh-my-agent) | Ranking by change frequency, separate test commits, blame-ignore list | MIT + NO CLAUDE (MITNC-1.0) |
| [refactor-legacy-code](https://github.com/peizh/refactor-legacy-code) (peizh) | Characterization tests at the pinch point, sprout and wrap | MIT |
| [mikado-method](https://github.com/bsene/skills/tree/main/mikado-method) (bsene/skills) | Revert, note the prerequisite, do it first | None published |
