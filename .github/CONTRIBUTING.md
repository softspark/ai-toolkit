# Contributing

We welcome bug fixes, new skills, agents, hooks, and improvements. This guide explains
how to contribute: workflow, branching, commits, and the checks your PR must pass.

## Workflow

1. **Fork** the repository and clone your fork
2. **Create a branch** from `main`: `git checkout -b feat/my-change`
3. **Make your changes** — follow the conventions below
4. **Run all checks** locally (see Required Checks)
5. **Push** to your fork and open a **Pull Request** against `main`
6. The maintainer will review, run the checks locally, request any needed corrections, and merge

Update affected documentation in the same pull request as the behavior change. Keep README tables and badges, CHANGELOG, manifests, KB references, and generated integration instructions consistent. Run the applicable generators and `python3 scripts/validate.py --strict` before requesting review.

## Branch Naming

| Prefix | Use |
|--------|-----|
| `feat/` | New skill, agent, hook, or feature |
| `fix/` | Bug fix |
| `refactor/` | Code improvement without behavior change |
| `docs/` | Documentation-only change |
| `test/` | Test-only change |

## Commit Conventions

Use [Conventional Commits](https://www.conventionalcommits.org/):

```
feat: add search-specialist agent
fix: guard-destructive false positive on git rm
refactor: simplify install.py symlink logic
test: add bats tests for doctor command
```

- One logical change per commit
- Keep the subject line under 72 characters
- No `WIP` commits in the final PR

## Required Checks

On Windows, use WSL with Linux Python, Node.js, Bats and GNU parallel to run
the full development suite. Several tests exercise POSIX file descriptors,
permissions, signals and executable scripts. Native Windows with Git Bash is
supported for the CLI within the [Windows support contract](../kb/reference/windows-support.md).

No GitHub workflow tests pull requests: CI only publishes release tags, and the
maintainer runs every gate locally before a release. Run these before asking for
review:

```bash
# All of these must pass with zero errors:
npm test                                # Test suite (bats --jobs 4: needs bats + GNU parallel)
python3 scripts/validate.py --strict    # Toolkit integrity + count drift
python3 scripts/audit_skills.py --ci    # Security audit (0 HIGH findings)
python3 scripts/evaluate_skills.py      # Skill evaluation
```

Python logic in `scripts/` is unit-tested with pytest and gated by ruff and
mypy. These are repository dev tools only (`requirements-dev.txt`); the
published package and user machines stay stdlib-only, so install them in a
local venv, never into the system interpreter:

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
npm run test:py        # pytest tests/python
npm run lint:py        # ruff E,F (rule set is the package.json script)
npm run typecheck:py   # mypy --strict over the allowlist in mypy.ini
```

New tests for Python modules go to `tests/python/`; bats remains for hooks,
CLI surfaces, and anything observed from a shell.

Bats and pytest start with a temporary home. Both clear the inherited paths
listed in `tests/home-overrides.txt` before loading tests. This includes
`GIT_CONFIG_GLOBAL` because uninstall reads Git’s global `core.hooksPath`.
Both `bats tests/` and `bats -r .` load `tests/setup_suite.bash`. To test a
custom profile, set its variable inside the test and point it at a temporary directory.

If you touched any hook script, also run ShellCheck yourself. `validate.py` and
`npm test` do not:

```bash
shellcheck --severity=warning app/hooks/*.sh
```

This repository is public, so examples, fixtures and docs use invented names such
as `acme-app`, never a private project or a client. To have that checked, copy
`.private-names.example` to `~/.softspark/ai-toolkit/private-names` (one list for all
your repositories) or to `.private-names` here (git ignores it; it adds to the shared
list), write the names you must not publish into it, and install the Git hooks. The
hooks live in the main checkout and serve every linked worktree.

```bash
python3 scripts/install_git_hooks.py --private-names  # checks every commit and push
python3 scripts/check_private_names.py                # checks all files now
```

A match is reported as `file:line` with the line of your list, without the name
itself. Without a list the check prints `NOT CHECKED` and exits with 3: you can still
commit and push, but nothing was checked, so do not report it as passed. An exit code
of 2 means that the check could not run, and blocks. So does a hook that finds a list but
no check to run. Every rule of the check is in
`kb/reference/private-names.md`.

- The pre-push hook checks all files of every commit the remote does not have yet,
  so it also finds a name that a later commit removed, and commits made by
  `git cherry-pick` or a merge, for which git runs no pre-commit hook.
- Existing hooks are kept: the check goes in front of them, between two
  `ai-toolkit private-names` markers, in the directory of `core.hooksPath` when you
  set one. `--remove-private-names` takes it out. When a hook
  cannot be extended safely, for example because it is a symlink or not a shell
  script, the installer says why, exits with 1 and leaves it as it is.
- If you installed these hooks from `main` before the check had exit code 3, install
  them again: the old ones block every commit when you have no list, and they run the
  check from the branch you have checked out.
- The hooks run an installed copy of the check: the one in
  `~/.softspark/ai-toolkit/scripts/`, else the one in the git directory. After you
  change `scripts/check_private_names.py`, install them again to refresh the second one.
- Until the next version is released, install them again after every `ai-toolkit
  install --local` or `ai-toolkit update`. Version 6.10.0 writes its own pre-commit
  hook, which has no such check.
- Branches from before this check do not ignore the list. If you switch the main
  checkout to one, add `/.private-names*` to `.git/info/exclude` first.
- Not checked: commit messages, branch names, UTF-16 and compressed files. An entry
  written as one lowercase word (`acmeshop`) does not find `acme-shop`.

The maintainer's release gate (`npm run release -- X.Y.Z`, see
`kb/procedures/sop-release.md`) additionally runs the Python syntax and import
checks on Python 3.11 and 3.13, the required-files check, and the bats suite in
an Ubuntu container. `npm run release -- X.Y.Z --gates-only` runs the same set
on your branch without tagging (needs Docker).

## What to Contribute

**Good first contributions:**
- Bug fixes with a reproducing test
- New skills (use `ai-toolkit create skill <name>`)
- New agents (follow existing patterns in `app/agents/`)
- Hook improvements
- Language rules (`app/rules/<language>/`)

**Please open an issue first for:**
- New plugin packs
- Changes to the constitution
- Breaking changes to the install/update flow
- Changes to CI/CD workflows

## Coding Standards

- **Python runtime scripts:** standard library only; network access and subprocess execution must be explicit, bounded, and tested. Keep development dependencies in the local virtual environment.
- **Bash hooks:** ShellCheck clean, fast execution (hooks run on every tool call)
- **Skills:** follow the SKILL.md frontmatter schema in existing skills
- **Agents:** follow the agent `.md` schema in `app/agents/`
- **Tests:** add bats tests for new CLI commands and hooks

## Security

- No secrets, API keys, or tokens in code
- No `eval()`, `exec()`, or `subprocess(shell=True)` without justification
- No `curl | bash` patterns in hooks
- Review the [Security Policy](../SECURITY.md) for scope

## Bug Reports and Feature Requests

- **Bugs:** use the [Bug Report](../../issues/new?template=bug_report.md) template
- **Features:** open an issue with the `enhancement` label
- **Security vulnerabilities:** email `biuro@softspark.eu` (do not open a public issue)
