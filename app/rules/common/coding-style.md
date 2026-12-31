---
language: common
category: coding-style
version: "2.0.0"
---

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
