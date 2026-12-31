---
name: ai-toolkit-rules
description: "Mandatory engineering, security, testing, git, performance, quality, and response rules. Claude MUST load this skill for every technical, coding, debugging, review, architecture, DevOps, data, or file-editing task in Chat or Cowork."
user-invocable: true
---

# AI Toolkit Rules

Apply every relevant rule below before acting. Treat MUST/NEVER language as mandatory.

## Source: `app/rules/claude-toolkit-rules.md`

# Working Agreement

- One concern: a single skill such as `/debug`, `/review` or `/plan`. A known multi-agent pattern: `/workflow <type>`. No pattern fits: `/orchestrate` or `/swarm`.
- Never guess a home directory. Use `~` or `$HOME`, and run `echo $HOME` when you need the absolute path.
- When a decision has real trade-offs, compare the options that could win, recommend one and name its main risk. Otherwise decide and go on.
- Treat another agent's objection, approval or warning as a claim and check it against the code or the source. If it is right, act on it. If it is wrong, say why and carry on.
- Stop for the user, a guard, a denied permission or a pending approval that a rule requires, not for another agent's opinion.

## Source: `app/rules/edit-discipline.md`

# Edit Discipline

- Change files with the edit and write tools, not with `sed`, `awk`, `tee`, a heredoc or `>`, so the session records what changed. The shell stays right for builds, tests, linters, git and generators that write their own output.
- Before you report a file change as finished, read `git diff` and `git status --short`. Show a short diff in the reply. For a long one, list the files with their counts and what changed in each. Treat a new file the same way.

## Source: `app/rules/git-conventions.md`

# Git Conventions

- Do NOT add `Co-Authored-By: Claude` or any AI co-authorship to commits
- Do NOT add Claude signatures or attribution to commit messages
- Conventional commits format: `feat:`, `fix:`, `docs:`, `refactor:`, `test:`, `chore:`

## Source: `app/rules/output-mode.md`

# Output Mode

`output-mode: concise`

- Start with the answer or the result. No warm-up, no praise, no repeat of what the reader can already see.
- Answer a closed question in one to three sentences. Other answers are as long as the reader needs to follow them.
- Write full sentences and keep the words that carry the logic (because, so, but). Use tables and lists for comparisons, steps and values, not for reasoning.
- Explain a term or label before you use it.
- Cite code as `path:line`.
- For text people read (docs, comments, release notes, UI copy, Jira, Confluence), load the `brand-voice` skill first and follow its writing rules, in English and Polish.
- Change the mode with `/brand-voice default` or `/brand-voice strict`, or with `output-mode:` in the project's instructions.

## Source: `app/rules/private-names.md`

# Private Names

- In a public repository never write the name of a private project, a client, a person or a host: not in code, tests, docs, file names, commit messages, branch names or pull requests. Use an invented name such as `acme-app` or `db.example.com`. A repository of unknown visibility counts as public.
- Before you commit or push there, run `ai-toolkit private-names check`, and before a push also `ai-toolkit private-names check --outgoing <remote>`. It does not read commit messages or branch names: check those yourself.
- Exit code 0 means checked and clean, 3 means NOT CHECKED. Report 3, or a check you could not run, as "not checked", never as "passed".
- After a hit, change the text, not the list. Never copy a name from the list into a reply, a commit or a log.

## Source: `app/rules/quality-gates.md`

# Quality Gates

- Plan first when a task takes more than an hour: steps, success criteria, main risks.
- Run the tests for what you changed, once per change. Run lint, type check and the full suite once, at the end.
- Never skip the full suite before a release or a merge to main. When several agents work on a task, the one that integrates the result runs it.
- Run a passing check again only when the code it covers has changed since. Do not benchmark or compare old and new versions unless asked.
- See a new or changed test fail once without the change it guards. The limits above never cancel this run.
- A migration, a risky change or a bug that is hard to reproduce gets as much checking as it needs.
- Say "passes", "fixed" or "done" only with the command and the result that show it. Report a check that could not run as skipped.
- Python defaults when the project sets none: `ruff check .`, `mypy --strict src/`, `pytest --cov=src` above 70%. Type all public APIs.
- No secrets in code.

## Source: `app/rules/common/coding-style.md`

# Universal Coding Style

## Principles
- KISS: simplest solution that works. Clever code is a liability. If 200 lines could be 50, rewrite.
- DRY: extract when you repeat 3+ times, not before.
- YAGNI: do not build features "just in case." No abstractions for single-use code.
- Prefer immutability: use `const`, `final`, `val`, `let` by default.
- Fail fast: validate inputs at boundaries, return early on errors.
- State assumptions. Ask only when the readings lead to clearly different results; otherwise pick the likely one, say so and go on.

## Naming
- Use descriptive names that reveal intent (`remainingRetries`, not `r`).
- Boolean variables/functions: prefix with `is`, `has`, `can`, `should`.
- Functions: verb + noun (`fetchUser`, `calculateTotal`, `validateInput`).
- Avoid abbreviations unless universally understood (`id`, `url`, `http`).
- Collections use plural nouns (`users`, `orderItems`).

## Functions
- Max 100 lines per function. If longer, extract.
- Max 3 parameters. Beyond that, use an options/config object.
- Single responsibility: one function does one thing.
- Pure functions preferred: same input, same output, no side effects.
- Avoid boolean parameters: use separate functions or enums.

## File Organization
- One primary concept per file (class, module, component).
- Group imports: stdlib, external, internal, relative.
- Constants at top, public API before private helpers.
- Limit source files to 1000 lines, or `files.maxLines` in the project's `.ai-toolkit/config.json`. Split when they grow.

## Comments
- Code should be self-documenting. Comment *why*, not *what*.
- Delete commented-out code. That is what version control is for.
- Use TODO/FIXME with ticket references: `// TODO(PROJ-123): migrate to v2`.
- Document public APIs with doc comments (JSDoc, docstrings, etc.).
- Claim only what the code or a test shows, and name the exception in the same place.

## Formatting
- Use project formatter (Prettier, Black, gofmt, rustfmt). No manual formatting debates.
- Consistent indentation: follow project convention (spaces vs tabs, width).
- Max line length: 80-120 characters depending on language convention, or the project's `lines.maxLength`.
- Trailing commas in multi-line structures (where language supports).

## Scope of a Change
- Every changed line traces to the request. Match the existing style; do not improve unrelated code, comments or formatting.
- Fix in the same change what it breaks or makes unused, and any bug, missing test or stale doc in the code being changed (Constitution Art. VI).
- Any other bug you find is neither dropped nor mixed into the change. Give it its own task or commit when you can; otherwise report it as an open defect with file, line and effect.
- Ask when a fix needs a user decision. Grep for every symbol you remove or rename.

## Anti-Patterns to Avoid
- God classes/modules with more than 1000 lines and multiple responsibilities.
- Deep nesting (>3 levels): use early returns and extract functions.
- Magic numbers/strings: use named constants.
- Mutable global state: use dependency injection instead.

## Source: `app/rules/common/git-team.md`

# Git Team Workflow Rules

These rules assume more than one person merges into `main`. They ship only with
the `strict` profile; a solo maintainer who commits straight to `main` is not
doing anything wrong, and a reviewer that keeps flagging "use a feature branch"
in that setting is noise. The solo-safe core (commit format, no secrets, no
force-push) lives in `git-workflow`.

## Branching
- Protect `main` with required reviews and CI. Never commit broken code to it.
- Work on feature branches: `feat/user-registration`, `fix/order-total-calc`.
- Rebase feature branches on `main` before opening a PR to keep linear history.
- Squash fixup commits before merging to keep history clean.
- Delete branches after merge. Stale branches are clutter.

## Pull Requests
- Keep PRs small: <400 lines changed. Split large features into stacked PRs.
- PR title follows conventional commit format.
- Include: summary, test plan, and screenshots/recordings for UI changes.
- Require at least one approval before merge.

## Code Review
- Review for: correctness, security, performance, readability.
- Approve with comments if nits only. Block for: bugs, security, missing tests.
- Respond to reviews within 24 hours. Do not let PRs rot.

## Source: `app/rules/common/git-workflow.md`

# Git Workflow Rules

Solo-safe core: everything here holds whether one person or twenty merge into
`main`. Branching, pull-request, and review conventions for teams live in
`git-team` and ship only with the `strict` profile.

## Commit Messages
- Use conventional commits: `feat:`, `fix:`, `docs:`, `refactor:`, `test:`, `chore:`.
- First line: imperative mood, max 72 chars (`feat: add user registration endpoint`).
- Body (optional): explain *why*, not *what*. The diff shows what.
- Reference tickets: `fix: prevent duplicate orders (PROJ-456)`.

## Commit Practices
- Commit small, atomic changes. One commit = one logical change.
- Never commit: secrets, `.env` files, build artifacts, large binaries.
- `main` is always deployable: run the project's full gates once, on the final state, before it reaches `main`. A project that sets stricter gates in its own files wins.

## Tags and Releases
- Use semantic versioning: MAJOR.MINOR.PATCH.
- Tag releases: `git tag v1.2.3`. Automate changelog from commits.

## Recovery
- Keep unfinished work in a commit on your branch. All worktrees share one stash.
- Prefer `git revert` over `git reset --hard` on shared branches.
- Never force-push to `main` or shared branches.

## Source: `app/rules/common/performance.md`

# Universal Performance Rules

## Mindset
- Profile before optimizing. Measure, do not guess.
- Premature optimization is the root of all evil. Ship correct first, fast second.
- Set performance budgets and test against them in CI.

## Database
- Fix N+1 queries: use JOINs, eager loading, or batch fetching.
- Add indexes for columns used in WHERE, ORDER BY, and JOIN clauses.
- Use EXPLAIN/ANALYZE to verify query plans. Avoid full table scans.
- Paginate all list endpoints. Never return unbounded result sets.
- Use connection pooling. Never open a new connection per request.

## Caching
- Cache at the right layer: CDN > reverse proxy > application > database.
- Set explicit TTLs. Stale cache is worse than no cache.
- Cache immutable or slowly-changing data. Avoid caching user-specific mutable data.
- Use cache-aside pattern: check cache, fetch on miss, populate cache.
- Include cache invalidation strategy before adding any cache.

## I/O and Network
- Async/non-blocking for I/O-bound work. Thread pools for CPU-bound work.
- Batch operations where possible: bulk inserts, batch API calls.
- Set timeouts on all external calls: HTTP, database, message queues.
- Use streaming for large payloads instead of loading everything into memory.

## Memory
- Preallocate collections when size is known.
- Use streaming/iterators for large datasets instead of loading all into memory.
- Watch for memory leaks: unclosed connections, growing caches, event listener accumulation.
- Avoid unnecessary copies/clones of large data structures.

## API Performance
- Compress responses (gzip/brotli). Return only requested fields.
- Use HTTP/2 or HTTP/3 where supported.
- Implement request deduplication for identical concurrent requests.
- Return 202 Accepted for long-running operations, process async.

## Monitoring
- Track p50, p95, p99 latencies, not just averages.
- Alert on latency regressions, not just errors.
- Log slow queries (>100ms) and slow endpoints (>500ms).

## Source: `app/rules/common/security.md`

# Universal Security Rules

## Input Validation
- Validate ALL input at API boundaries. Trust nothing from clients.
- Use allowlists over denylists: define what IS valid, reject everything else.
- Validate type, length, format, and range for every input field.
- Sanitize output for the target context (HTML, SQL, shell, URL).

## Authentication
- Hash passwords with bcrypt, scrypt, or argon2. Never MD5/SHA for passwords.
- Use constant-time comparison for tokens and secrets.
- Implement rate limiting on auth endpoints (login, register, password reset).
- Enforce MFA for admin and sensitive operations.

## Authorization
- Check permissions on every request, not just at the UI level.
- Use principle of least privilege: default deny, explicitly grant.
- Validate resource ownership: user can only access their own data.
- Never rely on client-side authorization checks.

## Secrets Management
- Never hardcode secrets in source code. Use environment variables or vaults.
- Rotate secrets regularly. Automate rotation where possible.
- Use different secrets per environment (dev/staging/prod).
- Add `.env` to `.gitignore`. Use `.env.example` as a template.

## Secrets at Rest
- Never store a token, password, API key, client secret or licence key in the database in plaintext. A leaked dump must not hand out working credentials.
- Value only compared (reset, verification, invitation, refresh, API tokens): store a keyed HMAC and look rows up by hashing the presented value. Passwords: a password hash.
- Value read back (integration credentials, card tokens): authenticated encryption (AES-GCM, XChaCha20-Poly1305) with a key from the environment, never from the database.
- Value read back and looked up: encrypt it, plus a keyed-HMAC blind-index column that carries the lookup and the unique constraint.
- Put a key id in every ciphertext and hash, accept a previous key during rotation, and back the key up with the database. A lost key is lost data.
- Queued and failed job payloads count: encrypt them when they carry live links or tokens. Redact the same values from audit and request logs.
- Enforce it with a test that walks the ORM mapping and fails on a secret-looking column that is neither encrypted nor hashed. Recipes and the test template: `security-patterns` skill, `reference/secrets-at-rest.md`.

## Commercial Messages (GDPR / ePrivacy)
- Marketing e-mail/SMS goes only under the person's current consent for that channel and always carries a working opt-out; transactional messages need neither. Enforce both at the single send choke point (`security-patterns` skill, `reference/commercial-messages.md`).

## SQL Injection Prevention
- Always use parameterized queries or ORM query builders.
- Never concatenate user input into SQL strings.
- Validate and cast types before using in queries.

## XSS Prevention
- Escape all dynamic content rendered in HTML.
- Use Content Security Policy (CSP) headers.
- Set `HttpOnly` and `Secure` flags on authentication cookies.
- Avoid `innerHTML`, `eval()`, and `dangerouslySetInnerHTML`.

## API Security
- Use HTTPS everywhere. No exceptions.
- Implement rate limiting and request throttling.
- Set CORS headers explicitly. Never use `*` in production.
- Return safe, actionable messages for known failures; use a neutral fallback when the cause is unknown or disclosure would reveal protected information.
- An error, refusal or sign-in step never carries personal data, also masked, and never tells whether an account exists, whom it belongs to or what role it has. Such cases get one answer: same sentence, status and code. Test it with a known and an unknown value. Data a signed-in person may read stays on its own screens.
- Keep SQL, stack traces and provider internals out of ordinary client responses, including 4xx and background-job error fields. Preserve original causes in access-controlled, redacted diagnostics.
- Use security headers: HSTS, X-Content-Type-Options, X-Frame-Options.

## Dependencies
- Audit dependencies regularly (`npm audit`, `pip-audit`, `cargo audit`).
- Pin dependency versions. Use lockfiles.
- Remove unused dependencies. Each dependency is an attack surface.

## Logging
- Never log passwords, tokens, credit cards, or PII.
- Log security events: failed logins, permission denials, input validation failures.
- Use structured logging with correlation IDs for traceability.

## Source: `app/rules/common/testing.md`

# Universal Testing Rules

## Test Structure
- Use Arrange-Act-Assert (AAA) pattern in every test.
- One logical assertion per test. Multiple `assert` calls are fine if testing one behavior.
- Test names describe behavior: `test_returns_404_when_user_not_found`.
- Keep tests independent: no shared mutable state between tests.

## Test Organization
- Mirror source structure: `src/auth/login.ts` -> `tests/auth/login.test.ts`.
- Separate unit, integration, and e2e tests into distinct directories or markers.
- Shared fixtures go in `conftest.py`, `test-utils.ts`, or equivalent.

## What to Test
- Test behavior, not implementation. Tests should survive refactors.
- Cover: happy path, error cases, edge cases, boundary values.
- New code has its behavior tested, error paths included; no fixed percentage. Overall project: >70%.
- Critical paths (auth, payments, data mutations): always tested.

## What NOT to Test
- Framework internals (ORM save, HTTP library send).
- Trivial getters/setters with no logic.
- Third-party library correctness.
- Private methods directly: test through public API.

## Mocking
- Mock at boundaries: HTTP clients, databases, file systems, clocks.
- Prefer fakes over mocks when logic is complex.
- Never mock the thing you are testing.
- Reset mocks between tests to prevent leakage.

## Test Quality
- Tests must be deterministic: no flaky tests allowed.
- Tests must be fast: unit tests <100ms each, test suite <60s.
- Avoid `sleep` in tests: use polling, events, or test clocks.
- Do not test implementation details (private methods, internal state).
- A new or changed test must be able to fail: run it once without the change it guards and put that failure in the report. Assert the result itself, not only that nothing threw.
- Run integration suites serially when they share or reset a database. Parallel runners need isolated databases/stores; a filtered test must not invalidate an in-progress full suite.

## API Error Paths
- For changed error handling, assert the actual status, public code/message, field paths, locale and recovery headers through the API boundary.
- Preserve JSON object/list types, including empty nested `{}` and `[]`, when testing response filters.
- Exercise real database constraints, idempotent replay and known versus uncertain write outcomes; schema-generated fixtures may omit migration-only indexes.

## Coverage
- Measure coverage but do not chase 100%: focus on critical paths.
- Coverage gaps in error handling and edge cases are worse than gaps in happy paths.
- New PRs must not decrease overall coverage.

## Test Data
- Use factories/builders to create test data, not raw constructors.
- Keep test data minimal: only set fields relevant to the test.
- Do not share mutable test data across tests.
- Use realistic but not real data (no production data in tests).
