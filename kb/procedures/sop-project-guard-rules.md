---
title: "SOP: Project Guard Rules"
category: procedures
service: ai-toolkit
tags: [hooks, guards, permissions, policy, deploy, secrets, git]
version: "1.16.1"
created: "2026-12-20"
last_updated: "2026-12-30"
description: "How to give one project its own deny and ask rules in .claude/guards.json: schema, matching, behaviour without a person at the prompt, validation, and what the rules cannot see."
---

# SOP: Project Guard Rules

A sentence in `AGENTS.md` is advice; an agent can break it. A rule that must
always hold belongs in a hook. `.claude/guards.json` lets a project add such
rules to the two guards it already has:

| Guard | Reads | Checks |
|---|---|---|
| `guard-destructive.sh` | `command` and `path` rules | Shell commands, and the files they write |
| `guard-path.sh` | `path` rules | File tools that write (Edit, Write, NotebookEdit, `mcp__filesystem__*`), and for rules with `"access": "any"` the ones that read (Read, Grep) |

Without the file both guards behave as before, except that they protect their own
scripts (section 4). Rules only add limits: a command
the built-in checks block stays blocked.

## 1. Write the file

Create `.claude/guards.json` in the project root:

```json
{
  "version": 1,
  "rules": [
    {
      "id": "confirm-push",
      "command": "git push",
      "branch": "main",
      "decision": "ask",
      "message": "A push to main needs a confirmation."
    },
    {
      "id": "deploy-copy",
      "command": "make deploy",
      "checkout": "worktree",
      "decision": "deny",
      "message": "A git worktree may be out of date: deploy from the main directory."
    },
    {
      "id": "signing-keys",
      "path": "config/*.key",
      "decision": "deny",
      "message": "Signing keys are replaced outside the repository."
    }
  ]
}
```

A longer example is `tests/fixtures/guards/acme-app.json` in the
[ai-toolkit repository](https://github.com/softspark/ai-toolkit/tree/main/tests/fixtures/guards).

### Schema

| Key | Required | Meaning |
|---|---|---|
| `id` | yes | Unique name, shown with the decision |
| `decision` | yes | `deny` blocks; `ask` shows a permission prompt |
| `message` | yes | Sentence shown to the user and to the agent |
| `command` | one of the two | Command pattern, see below |
| `path` | one of the two | Path pattern relative to the project root, or starting with `$HOME/` for a file in the user's home directory |
| `access` | no, `path` only | `write` (default): the file may be read, not changed. `any`: neither read nor changed |
| `branch` | no, `command` only | For `git push`, the branch written on the remote. For any other command, the branch checked out where it runs |
| `checkout` | no, `command` only | `main` or `worktree`: the kind of git checkout the command runs in |
| `host` | no, `command` only | The command must run on this host through `ssh`. One pattern or a list of them, compared with `user@host` and `host`. List every name and address of the server |
| `container` | no, `command` only | The command must run in this container or compose service, through `docker exec`, `docker run` or their compose forms. One pattern or a list |
| `sql` | no, command `psql` only | `"write"`: the SQL may change the database, see below |
| `contains` | no, `command` only | Regular expression, case-insensitive, searched in the arguments and in what the command reads on stdin |
| `unless` | no, command `make` only | Make variables and their values, for example `{"DRY_RUN": "1"}`. The rule does not apply when every one of them certainly has exactly that value, see [below](#make-variables). Since ai-toolkit 6.11.0 |

All conditions of a rule must hold. When several rules match, `deny` wins.
Unknown or repeated keys, a missing message or a bad value make the whole file
invalid.

**Which branch counts.** A branch switch earlier in the same command line counts
only when the later command cannot run without it: `git switch feat/x && git
commit`, or a script under `set -e`. After `;`, a newline or `||` the switch may
have failed, so the old and the new branch both count. Join the two with `&&`.
A push without a refspec is followed through `remote.<name>.push`,
`remote.<name>.mirror`, `push.default` and the branch's remote and upstream
settings.

**Unknown counts as matched.** When git fails in the repository (timeout, unsafe
owner) or the branch cannot be told, `branch` and `checkout` hold, so the rule
applies. A `cd` into a directory that does not exist leaves the command where it
was, as in the shell.

### Command patterns

`"make release*"` is a program followed by arguments, each with `*`, `?` and
`[...]` wildcards.

- The first word is the program name. With a `/` in it (`deploy/run.py`) it is a
  script path, matched whether the script is started directly or through an
  interpreter, from any directory.
- The other words must appear among the arguments in that order; other arguments
  may stand between them. `make ci-full` matches `make -j4 build ci-full`.
- The word after `git` or `docker` must be the subcommand, and after
  `docker compose` the next one too: `docker compose build` does not match
  `docker compose exec app npm run build`. Options before the subcommand are
  left out, and `docker-compose` is read as `docker compose`.

The guard reads the command line the way a shell does, so a pattern also matches
behind `&&`, `;`, a pipe, a subshell, `cd dir &&`, `make -C dir`, `git -C dir`,
`VAR=1`, `env`, `sudo`, `timeout`, `xargs`, `bash -c`, `eval`, a git alias,
`$(...)`, `ssh host '...'` and `docker exec`. Assignments and wrappers in front of
the command change nothing, also after `if`, `then`, `do`, `!`, `time`, `{`,
`coproc`, a `case` pattern, `f() {` or `function f {`: `if X=1 make deploy; then` is
`make deploy`. The same words as data (a commit message, a `grep` pattern, an
`echo`, a quoted here-document) do not match.

**Which value a variable has.** An assignment that certainly ran replaces the
earlier value: after `T=build; if …; then T=deploy; make $T` the target is
`deploy`. Where that is open, every possible value is checked, and one that breaks
a rule is enough: after an `if`, `case`, loop or function body, and after
`x && T=…` or `x || T=…` once the chain has ended. No value at all is one of the
possibilities, so `if …; then B=feat; fi; git push origin $B` counts as a push to
any branch, and `if …; then T=build; fi; make $T` may be any target. After a `case` with a plain `*)` branch the earlier value is not counted.

**Which directory a command runs in.** A `cd` that may not have run or may have
failed leaves both directories to check until the end of the line: after
`x && cd dir; git commit`, after `||`, a branch, a loop or a function body, and
when a program ran before it in the line (`git fetch; cd dir; git commit`) or it has
a redirection, which may fail (`cd dir 2>/dev/null; git commit`). Write
`cd dir && git commit` or `cd dir || exit 1` to leave one. A `cd` to an existing
directory at the start of the line counts as done.

**An argument the guard cannot resolve counts as a match.** A value set earlier in
the same line is filled in: `T=build; make $T` is `make build`. Anything else the
shell would still replace may be what the rule names. That covers a function
parameter, a variable that this line does not set, `$(…)` or backticks whose output
is not known, `${T/x/y}` and similar forms, and a list in braces:

| Command, with a rule for `make release` | Result |
|---|---|
| `f() { make $1; }; f release`, `make "$TARGET"`, `make $(cat target)`, `make {build,release}` | rule applies |
| `make ${TARGET:-build}` | rule applies: `TARGET` may be set in the session |
| `make -j$(nproc) build`, `make build VERSION=$V` | rule applies: without quotes the value may be several words |
| `make -j"$(nproc)" build`, `make build VERSION="$V"`, `make "qa-$NAME"` | allowed: one word, and it cannot be `release` |
| `T+=lease; make "$T"`, `make "re${T:+build}lease"` | rule applies: the session may have set `T` |
| `bash -c "make VERSION='$V' build"` | rule applies: the inner shell reads the value as text of the command, so it can close the quotes |
| `bash -c 'make VERSION="$V" build'` | allowed: the inner shell fills the value in, and it stays one word |
| `T=; make "${T+release}"` | rule applies: `T` is set, although empty. `T=; make "${T-release}"` is allowed |
| `C=(); make "${C-release}"` | rule applies: bash takes an empty array for a name that is not set |
| `cat targets \| xargs make`, `cat targets \| xargs -I{} make {}` | rule applies: the text comes from outside the line |
| `echo "'release'" \| xargs make` | rule applies: `xargs` removes the quotes |
| `echo build \| xargs make` | allowed: the text is known |
| `make '$TARGET'`, `make "{build,release}"` | allowed: text |

**Rules for `python* -m module`.** Python reads its own options only up to the script, `-c code`
or `-`; every word behind them goes to that program. So `python3 tool.py $FILE`,
`python3 - $DIR <<'E'` and `python3 "$DIR/tool.py"` do not match a rule for
`python* -m snapshots load`. A script path that starts with a value counts as a path when a `/` stands
behind the value. `-Im snapshots` and `-msnapshots` are read like `-m snapshots`. The rule still
applies when a value stands where python reads its options or its module (`python3 $ARGS`,
`python3 -m $MODULE load`), and when a `-m` is written behind the script, because a wrapper may
pass it on. What the guard does not see: a session variable that holds options and is written as a
directory (`python3 $DIR/tool.py` with `DIR='-m snapshots load x'` from an earlier call).

So write a value out, set it in the same line, or put it in quotes. `"$@"` and
`"${LIST[@]}"` are several words in quotes too. Quotes do not help in text that a shell or
another program splits again: `eval`, `sh -c`, `trap`, `env -S`, `ssh`, a here-document or pipe into a
shell, and `xargs`. A range such as `{1..3}` or `{a..c}` is written out up to 100 words; a larger
one, or one with a step, counts as a list in braces. What `xargs` adds is known when the line
itself writes it, with no backslash in it and without `-0`, `-d`, `-a` or `-J`; anything else counts as
several unknown words. With `-I{}` the text of a line fills the place of `{}` as one word, so
`cat names | xargs -I{} make "qa-{}"` is allowed. The subcommand after `git` and `docker`
still decides: `git log $REF` is no `git stash drop`, `git $COMMAND` may be one. A rule
whose words may come after other arguments has no such limit: with a rule for
`npm publish`, `npm install $PACKAGE` counts, in quotes too.

The conditions of the rule must still hold:

- `branch`: a push goes to any branch when an unresolved value is the branch, the
  subcommand, or stands anywhere without quotes. `git push origin "feat/$T"` is a push to
  `feat/…`, `git push "$REMOTE" feat` one to `feat`, and `$(…)` as the branch is taken to be the
  current one. For other commands the branch that is checked out counts;
- `sql`: a value without quotes counts as a change; for the rest see
  [below](#sql-that-changes-data);
- `contains`: holds, because the value may be any text;
- `host`, `container`, `checkout`: compared as before.

**Values that count as unknown.** Some values are not followed. Where such a value
stands anywhere in a command that a rule names, also inside a word or as the value
of an option, the rule applies as if it matched: without quotes the value may be
several words. In front of the program that `sudo`, `env`, `ssh`, `docker exec` or
another wrapper starts, any program may run, so every rule applies. In other
commands an unknown value changes nothing. Unknown are:

- an array after any change but `C=(…)` and `C+=(…)`: `C[1]=x`, `C=([2]=x)`,
  `C=x`, `C+=x`, `declare C[1]=x`, `unset 'C[1]'`, and after `declare -a C=(…)`;
- an element with any index but a plain number (`${C[$i]}`, `${C[-1]}`, `${C[010]}`); for a
  number both the element bash and the one zsh takes are checked;
- a variable that a loop still changes after four different results, as in
  `for i in …; do T=${T}x; done`. The number of passes is not counted.

What a `( … )`, `$( … )`, coprocess, `… &` or pipeline part assigns, or where
it goes with `cd`, does not reach the commands after it. For the last part of a
pipeline, for `time …` and for the start of a chain that ends in `&` both outcomes
are checked, because bash and zsh differ.

**A line that is too open is denied.** The guard does not check a part of the
outcomes and pass the rest. It denies a command line, with the reason, when:

- the values and directories left open allow more than 256 combinations;
- the check takes longer than 3 seconds, so it ends before an editor stops the hook.
  Thousands of file names are fine; on a slow mounted disk a pipe that starts with
  about 1,000 existing files (`grep x <files> | head`) can reach the limit;
- the command is longer than 1,000,000 bytes, line ends included. This holds in every
  project. Only the command counts, so a file tool may write a larger file;
- a loop still changes the directory after four different results. Use a
  subshell in the loop: `(cd "$d" && …)`;
- a directory or the text for `eval` or `bash -c` holds an unknown value;
- `$((…))` holds a substitution that makes it unclear whether it is arithmetic;
- an array index holds an unquoted `;`, `|` or `&` (`a[; make deploy; ]=x`), which
  `sh` reads as separate commands.

Split such a line into several calls.

### Make variables

Assignments are left out before a pattern is compared, so `make release` also
matches `make release DRY_RUN=1` and `DRY_RUN=0 make release`, and `contains`
does not see them. To allow a dry run and refuse the real release, name the
value that lifts the rule:

```json
{
  "id": "release",
  "command": "make release",
  "unless": {"DRY_RUN": "1"},
  "decision": "deny",
  "message": "Only the owner releases. A dry run is allowed: make release VERSION=X.Y.Z DRY_RUN=1"
}
```

| Command | Result |
|---|---|
| `make release VERSION=1.2.3 DRY_RUN=1`, `make DRY_RUN=1 release` | allowed |
| `if make release DRY_RUN=1; then …`, `! make release DRY_RUN=1` | allowed: a keyword does not change what make gets |
| `make -j4 release DRY_RUN=1`, `make DRY_RUN=1 clean release` | allowed |
| `cd <project root> && make release DRY_RUN=1`, `make -C <project root> release DRY_RUN=1` | allowed |
| `make release`, `make release DRY_RUN=0`, `make release DRY_RUN=` | denied |
| `DRY_RUN=1 make release`, `env DRY_RUN=1 make release`, `if DRY_RUN=1 make release; then …` | denied: a plain `DRY_RUN = 0` in the makefile wins |
| `make -f other.mk release DRY_RUN=1`, `make -C api release DRY_RUN=1` | denied: another makefile |
| `make release dry_run=1`, `make release VERSION="1.2.3 DRY_RUN=1"` | denied: another variable |

Names and values are compared exactly, letter case included. A value is made of
letters, digits and `_ . , : / @ % + -`. With several variables all of them must
have their value. The rule is lifted for the whole pattern, so
`make release*` also lets `make release-docs DRY_RUN=1` through. Other rules
that match the same command still apply.

**Condition for using `unless`.** The guard does not read the makefile. Use
`unless` only when the makefile in the project root, with everything it includes:

- has no `override` for the variable. `override DRY_RUN = 0` beats
  `make release DRY_RUN=1`, so the guard would let a real release through;
- really makes no release with that value, also in the scripts it calls, and
  refuses values it does not know.

Whoever can change the makefile can change what the dry run does, so review such
changes, or protect the file with a `path` rule.

**Any doubt keeps the rule in force:**

- the variable is not an argument of make: `DRY_RUN=1 make release`,
  `env DRY_RUN=1 make release`, `export DRY_RUN=1; make release`, or only the
  session's environment has it;
- it is given more than once with different values, on the command line, before
  the command, or earlier in the same line (`export DRY_RUN=0; …`), or the
  session's environment has another value;
- make does not certainly run in the directory that holds `.claude/guards.json`:
  `make -C api`, `cd api && make …`, `cd "$DIR" && make …`, or `cd dir; make …`,
  where the `cd` may have failed. Join them with `&&`. `if cd dir; then make …`,
  `! cd dir && make …`, `env cd dir && make …`, `coproc cd dir && make …`,
  `x | cd dir && make …` and `time cd dir && make …` are not certain either. In a session whose
  project is the main checkout, this also denies a dry run in a worktree;
- make reads another makefile: any `-f` (also `-f Makefile`), `-I`, `--eval`,
  or `MAKEFILES`;
- any word of the command holds `$`, a backtick, `(`, `{`, `*`, `?` or `[`, also in
  quotes and also when the guard could work it out: `DRY_RUN=$D`,
  `VERSION=$(cat version)`. Write the values out;
- any assignment on the command line is not a plain `NAME=value`: `:=`, `::=`,
  `?=`, `+=`, `!=`, or spaces around the `=`;
- the command line mentions `MAKEFLAGS`, `GNUMAKEFLAGS`, `MFLAGS`,
  `MAKEOVERRIDES` or `MAKEFILES`, or the session has one of them set, even as
  `MAKEFLAGS=-j8`;
- make gets an option other than `-C`, `-j`, `-B`, `-i`, `-k`, `-n`, `-s`,
  `-S`, `-w` and their long forms, for example `-e` or `--`;
- the command runs through `eval`, `sh -c`, `xargs`, `sudo`, `find -exec`,
  `env -i`, `env -u`, `env -S`, `uv run`, a container or `ssh`, or inside
  `( … )`, `{ …; }`, a function or `$( … )`. `env NAME=value`, `time`, `nohup`, `nice`,
  `timeout` and `command` are fine;
- the line defines an alias or a function called `make`.

**Which value make uses.** An assignment on the command line beats the
environment, also with `make -e`, and a plain assignment in the makefile. The
last one on the command line wins, and it holds for every goal of that call. Each
make call is checked on its own: `make release DRY_RUN=1; make release` is denied.
The environment beats only `?=` in the makefile.

**Older versions.** ai-toolkit up to 6.10.0 does not know `unless` and treats the
file as invalid, which blocks every shell command and file edit in the project.
Commit the key in this order:

1. Update ai-toolkit to 6.11.0 or newer on every machine that works on the
   project, runners and Dispatch hosts included.
2. On each of them run the check of [section 2](#2-validate-it) on a file with the
   key; an older version answers `unknown key 'unless'`.
3. Only then commit the key. Until that moment the rule without `unless` denies
   the dry run too, which is the safe side.

If the file arrived too early, update the toolkit on that machine; do not
remove the rule.

### SQL that changes data

```json
{
  "id": "live-sql",
  "command": "psql",
  "host": ["db.example.com", "203.0.113.10"],
  "sql": "write",
  "decision": "ask",
  "message": "This command changes data on the live server."
}
```

`"sql": "write"` reads the SQL from `-c`, stdin and `-v`, takes out string
values, quoted names and comments, and looks for changing statements (`UPDATE`,
`DELETE`, `INSERT`, DDL, `COPY ... FROM`, `DO`, `CALL` and similar).
`WHERE action = 'DELETE'` is a read. SQL the guard cannot see counts as a
change: `-f file.sql`, `\i`, an unresolved `$SQL`, any argument with an unresolved value
outside quotes (`psql $DATABASE -c …`; write `"$DATABASE"`), or the output of another
program. Pass such a query with `-c` or `< query.sql` to have it read. A read
that calls a function with side effects (`SELECT setval(...)`) is not noticed,
and `SELECT ... FOR UPDATE` counts as a change.

### Path patterns

`*` stays inside one directory, `**` crosses directories. Letter case is
ignored and symlinks are followed. Reading a protected file stays allowed unless
the rule says `"access": "any"`:

```json
{
  "id": "private-ssh",
  "path": "$HOME/.ssh/**",
  "access": "any",
  "decision": "deny",
  "message": "SSH keys are private."
}
```

With `any`, a command that is given the file, or that walks a directory holding
it (`grep -r x ~`), counts as reading it. Listing names (`ls`, `stat`, `test`)
and signing in with a key (`ssh -i`, `scp -i`, `ssh-add`) stay allowed. In
shell commands the guard sees redirections, `tee`, `cp`, `mv`, `rm`, `sed -i`,
`dd`, `curl -o`, `wget -O`, `git checkout` and similar writers.

### What counts as a read

For a rule with `"access": "any"` the guard has to tell which words of a command are paths. It
does not know every option of every program, so a word that may be a path counts as one. With
the rule for `deploy/.env.secrets`:

| Command | Result |
|---|---|
| `grep -rn foo kb`, `grep -rn -A 3 foo kb`, `grep -r -e foo kb`, `rg -t py foo scripts` | allowed: a path is given |
| `grep -r -e foo`, `grep -rn -A 3 foo`, `rg -t py foo`, `grep -d recurse foo`, `ugrep foo` | rule applies: the search reads the current directory |
| `grep --reg=foo deploy/.env.secrets` | rule applies: `--reg` is `--regexp`, so the next word is a file |
| `rsync -a -i deploy /tmp/x`, `rsync -r -t deploy /tmp/x`, `rsync -a deploy deploy` | rule applies: `deploy` is a source |
| `rsync -a kb/ /tmp/x`, `rsync -a -i kb /tmp/x --delete` | allowed |
| `tar -v -cf x.tar deploy`, `tar -f x.tar -c deploy`, `tar --create --file x.tar .` | rule applies: the archive holds the file |
| `tar -xf x.tar -C .`, `tar -tf x.tar`, `tar -v -cf x.tar kb` | allowed |
| `ln -s ../deploy kb/x`, `ln -s deploy x`, `ln -s .. kb/up` | rule applies: the link shows everything below its target |
| `ln -s kb/a.md x`, `ln -s ../scripts kb/s` | allowed |

- **A search without a path reads the current directory.** That holds for `grep` with `-r`, `-R`,
  `-d recurse` or a short form of `--recursive`, and always for `rg`, `ag`, `ack`, `ugrep` and
  `ug`. A path counts as given only when a word is left after the pattern and after every
  option that may take the next word as its value. The guard knows the options without a value
  of `grep`, `egrep`, `fgrep` and `zgrep`, the one-letter options of `rg` and 36 of its long ones.
  Any other option without `=` may take the next word, so `ag -i foo kb` and
  `rg --multiline-dotall foo kb` are denied, and `ag foo kb` and `rg -U foo kb` are allowed.
- **A short form of a long option is read like the full one**: `--reg=foo`, `--rec`, `--dir=recurse`.
- **`rsync` writes to its last word and reads all the others.** The last word is left out only when
  the word before it is no option that may take it as a value. `-t` and `-i` take no value in
  `rsync`. A source with the same name as the target is read.
- **`tar` packs unless it certainly unpacks or lists.** That needs `x`, `t`, `--extract`, `--get` or
  `--list`, and no `c`, `r`, `u`, `A` or `d` among the option letters and no long option that starts
  like `--create`, `--append`, `--update`, `--catenate`, `--concatenate`, `--diff` or `--compare`.
  `bsdtar` and `gtar` are read the same way.
- **The target of `ln` counts from the directory of the link**, and a link to a directory counts
  as reading everything below it. A link to the project root or to a directory above it is denied
  too.

Reads are not counted for a rule without `"access": "any"`, and a project without a rule file is
not affected.

### Where a copy writes

`rsync`, `cp`, `install`, `ln` and `scp` write to their last operand, and options may stand behind
it: `rsync -a new.env deploy/.env.secrets -e ssh` writes the protected file, and `ssh` is the value
of `-e`. The guard does not know which options take a value. A word behind a plain word is an
operand for certain, a word behind an option may be its value. So the guard goes back from the end
of the command to the first word that is an operand for certain, and counts that word and every
word behind it as a possible target. With a rule for `deploy/.env.secrets` and no `"access"`:

| Command | Result |
|---|---|
| `rsync -a new.env deploy/.env.secrets -e ssh`, `rsync -t new.env deploy/.env.secrets`, `cp new.env deploy/.env.secrets -S .bak`, `install new.env deploy/.env.secrets -m 600` | rule applies: the file is the target |
| `rsync -a in/.env.secrets deploy --exclude y`, `cp -at deploy in/.env.secrets`, `mv --target deploy in/.env.secrets` | rule applies: the copy lands in `deploy` under the same name |
| `rsync -a new.env deploy/.env.secrets $OPTS`, `rsync -a new.env deploy/.env.secrets {-e,ssh}` | rule applies: the shell may turn the last word into options |
| `rsync -a deploy/.env.secrets /tmp/x -e ssh`, `cp -p deploy/.env.secrets /tmp/x -v`, `install -m 600 deploy/.env.secrets -t /tmp/x`, `cp deploy/.env.secrets "$BACKUP/"` | allowed: the file is only read |
| `cp deploy/.env.secrets -v /tmp/x`, `rsync deploy/.env.secrets --progress /tmp/x`, `cp deploy/.env.secrets $BACKUP` | rule applies, although the file is only read |

- **An option between the protected file and the target makes the file a possible target.** The
  guard cannot tell that `-v` takes no value, so in `cp deploy/.env.secrets -v /tmp/x` the target
  may be the value of `-v`. Put the options in front of the paths or behind them.
- **A last word that starts with a variable or a command substitution, or holds a list in braces,
  may become options or nothing.** Then the word in front of it may be the target, so
  `cp deploy/.env.secrets $BACKUP` and `cp deploy/.env.secrets $NAME.bak` are denied. A `/` or a
  `:` written behind the expansion makes the word a path or a host: `"$BACKUP/"`, `$BOX:/srv/x`
  and `/tmp/$NAME` count as one.
- **The value of an option may form the protected path with the name of a source.** In
  `rsync -a in/.env.secrets /tmp/x --exclude deploy` the guard cannot rule out that `deploy` is
  the target, and denies the command.
- **`-t` is `--times` in `rsync`**, which has no option that names the target. The word behind
  `-t` still counts as written, as it did before, so `rsync -t deploy/.env.secrets /tmp/x` stays
  denied.
- **In `cp`, `mv`, `install` and `ln`, `-t` names the target directory**, also in a group of
  letters (`-at deploy`) and as a short form of `--target-directory` (`--target deploy`). A word
  like `-tmp` behind another option may be the value of that option (`cp new.env
  deploy/.env.secrets -S -tmp`), so the last operand counts as a target there too. That denies
  `cp -a -tkb deploy/.env.secrets`, which only reads the file; `cp -a -t kb deploy/.env.secrets`
  is allowed.
- **More than 32 possible targets also count as a write to any file.** A copy with that many
  options behind its paths gets the answer of every path rule in the rule files the guard finds:
  those above the directory the command runs in, and above and directly inside each possible
  target. It also gets the answer of the rule that protects the rule file itself, so a project
  with only command rules is asked as well. Each possible target still counts as written itself.
  Only the last operand, or the first directory named with `-t`, is still joined with the names
  of the sources. Put the options in front.

`rsync` 3.5.0, GNU coreutils 9.7 and OpenSSH 10.0 on Linux were run against these cases. The
`scp` of that OpenSSH refuses options behind its paths, so it fails where the guard denies.
`openrsync` and the `cp`, `install` and `ln` of macOS were not run.

`tests/fixtures/guard_write_cases.py` runs a fixed list of these copies with the real programs in
`npm test`. Where `rsync` is not installed, it checks only the decisions of the guard and prints
`NOT CHECKED`. After a change to the files a copy is said to write, also run the random
comparison by hand. It is in no gate and needs `rsync`, `cp`, `install`, `ln` and `mv`. Both runs
together take under a minute:

```bash
# Decisions of the hooks before the change, here those of the commit BASE:
mkdir /tmp/base && git archive BASE app/hooks | tar -x -C /tmp/base
python3 tests/fixtures/guard_write_random.py "$(mktemp -d)" --count 600 --seed 479 \
    --hooks /tmp/base/app/hooks --save /tmp/before.json
# The hooks of the working tree, compared with them:
python3 tests/fixtures/guard_write_random.py "$(mktemp -d)" --count 600 --seed 479 --before /tmp/before.json
```

A run exits with 1 when an allowed command changed the protected file, so the first one does
when the old hooks let a write through. The second also exits with 1 when a decision is milder
than before (`deny` to `ask` or `allow`, `ask` to `allow`), and lists the commands that are
decided more strictly although the file stays as it was. Exit code 3 means nothing was checked or
compared: a program is missing, or the saved file holds other commands than this run.

### Name filters in a search

The guard counts every word of a command as a possible path, so the `*` of `--include='*'`
matches the rule although `grep` uses it only to choose file names. For a plain `grep` the
guard then checks what is really there: it lists everything below the searched paths and drops
the match when none of it is protected. With the rule for `deploy/.env.secrets`:

| Command | Result |
|---|---|
| `grep -rn x kb --include='*'`, `grep -rn x kb --include=*`, `grep -rn x kb --include '*'` | allowed |
| `grep -rn x --include='*'`, `grep -rn x kb deploy --include='*'` | rule applies: the current directory or `deploy` is read |
| `grep -rn x kb --include *` | rule applies: the shell puts file names there, and `grep` takes all but the first as paths |

All of these must hold, otherwise the filter still counts as a path:

- The line starts with `grep`, `egrep` or `fgrep`. After `cd`, `sudo`, `env`, `xargs` or
  another command it does not.
- Every option is a name filter or made of these letters, which take no value:
  `r R n l L i E F H h w x s c o v q I`. `-A 3`, `-e x`, `--`, long options and short forms
  such as `--inc` are not on the list.
- The filter is `--include`, `--exclude` or `--exclude-dir`, with its value behind `=` or as the
  next word in quotes. A value in the next word must not be the name of a protected file or its
  directory.
- The search has no variable, substitution, brace, `~`, backslash outside quotes, or pattern in
  a path, and no redirection except `2>/dev/null` and `2>&1`. It does not run in the background.
- The searched paths exist, contain no `..`, are not reached through a symlink, and hold no
  symlink and at most 5,000 files and directories.
- `POSIXLY_CORRECT` is not set, and no file in the current directory has a name that starts
  with `-`. Otherwise `grep` may take an option for a path.

The guard looks at the files before the command runs. It does not notice a file that another
process replaces with a symlink between the check and the search. Creating a symlink to the
protected file itself is a command that matches the rule.

`rg`, `tar`, `rsync`, `ag`, `ack`, `ugrep` and `zip` have filters too; theirs count as any other
word of the command. When a harmless command is denied for its filter, use a filter that matches no protected name,
such as `--include='*.md'`, or `git grep x -- kb`, which needs no filter.

## 2. Validate it

```bash
python3 ~/.softspark/ai-toolkit/hooks/_project-guards.py --check .claude/guards.json
```

Exit 0 means valid; exit 1 lists every problem. An invalid file does not
silently switch the rules off: shell commands and file edits in the project are
blocked with the same list until it is fixed. Editing the rule file itself with
the file tools is possible for that purpose, and asks like every change to it
(section 4).

## 3. Make sure every checkout has it

Rules are read from the checkout the command runs in, so the file must be
committed. When the project ignores `.claude/`, add the one file by force and
leave `.gitignore` as it is:

```bash
git add -f .claude/guards.json
```

Git tracks the file from then on; later changes need no `-f`.

A worktree on a branch from before the file was added has no rules until that
branch gets the commit.

The lookup starts in the session's directory, the directory each command runs
in, the directory of a script started by path and the directory of each written
file, and goes up to the git root. All files found on the way apply, so a
session outside the project is checked when it reaches into it. `~/.claude/guards.json` is never read.

## 4. The rules protect themselves

No rule is needed for this. An agent that edits, overwrites, moves or deletes an
existing `.claude/guards.json` triggers a built-in `ask` (`guard-files`), with
the file tools and in the shell (`>`, `sed -i`, `mv`, `rm`, `chmod`,
`git checkout --`, `git rm`). The same holds in every project for the installed
guard scripts (`guard-*`, `_guard_*`, `_project-guards*`, `_hook-io.sh`).
Reading them, and writing the first rule file of a project, stay free. To forbid
changes altogether, add a `deny` rule for the path `.claude/guards.json`.

Switching the guards off is the same risk, so a second built-in `ask`
(`guard-settings`) covers Claude Code's settings, also in projects without a
rule file:

- a file tool that changes `hooks` or `disableAllHooks` in
  `~/.claude/settings.json`, or `disableAllHooks` in any other
  `.claude/settings.json` or `.claude/settings.local.json`. An edit whose result
  cannot be worked out (text not found, not JSON, a patch) counts as a change;
- deleting or moving one of these files with a file tool;
- any shell command that writes, moves or deletes one of them, since the guard
  cannot tell what a command writes into the file.

Reading the settings, and file-tool edits of their other keys (`model`,
`permissions`, project hooks), stay free.

A third built-in `ask` (`guard-toolkit-settings`) covers shell commands that write,
move or delete `.ai-toolkit/config.json`, which sets the gates of the project. File
tools cannot change that file at all: `guard-config.sh` denies it. Reading it stays
free. [Project Settings](../reference/project-settings.md#who-may-change-the-file)
lists the routes that neither of them sees.

## Who answers an `ask`

| Session | Result of `ask` |
|---|---|
| Interactive Claude Code (`CLAUDE_CODE_SESSION_ATTENDED=1`) | Permission prompt |
| Claude Code under SoftSpark Dispatch (`DISPATCH_SESSION_ID` set) | Question card; the session waits for the owner |
| Everything below | `deny` |

Nothing waits for an answer in:

- `claude -p` and the Agent SDK outside Dispatch, CI, and `dontAsk` mode;
- injected skill commands (`PreSkillShellCommand`);
- other editors that run these guards (Codex, Gemini, Augment, Devin, opencode).

A session that does not state that a person attends it
(`CLAUDE_CODE_SESSION_ATTENDED=1`) also counts as non-interactive. A `deny` cannot be
lifted from the conversation: the owner runs the command, or changes the rule.

### Contract with SoftSpark Dispatch

1. Dispatch sets `DISPATCH_SESSION_ID` (not empty) for the sessions it starts.
   The hook looks at nothing else to recognize Dispatch, apart from
   `CLAUDE_CODE_ENTRYPOINT`, which Claude Code sets: hooks of other runtimes only
   pass on exit codes and get a `deny`.
2. The hook exits 0 and prints
   `{"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "ask", "permissionDecisionReason": "<message> (project rule '<id>')"}}`,
   with one line in the reason for each matching rule.
3. Claude Code passes the question to the program that started it. Started with
   `--input-format stream-json --output-format stream-json
   --permission-prompt-tool stdio`, it writes a `control_request` with
   `request.subtype` `can_use_tool`, the tool, its input and the reason as
   `decision_reason`, and waits for the matching `control_response` with
   `behavior` `allow` (plus `updatedInput`) or `deny` (plus `message`).
4. Only the owner's answer may allow the call, given on the card or earlier with
   Allow always. Without that channel Claude Code
   denies the call itself, also with `bypassPermissions`, so an older Dispatch
   fails closed (seen on Claude Code 2.1.353).

On the Dispatch side (Dispatch's own docs are the reference):

- Dispatch opens the channel only for trusted Claude turns in FULL mode. In
  EDIT (`acceptEdits`) and PLAN mode, in Codex and Antigravity sessions, and in
  sandbox and side-question forks, Claude Code denies the `ask` itself.
- Dispatch answers every request whose `decision_reason_type` is not `hook`
  with `decision_reason_hook_event` `PreToolUse` with an immediate `deny`, with
  no card.
- The card shows the rule ids, the reason, the tool and the exact command or
  path, with Allow once, Allow always and Deny. Deny returns the hook's reason as
  `message`. Only the owner can answer; a session or the supervisor cannot.
- Allow always holds for the whole project, until the owner takes it back in the
  settings of Dispatch. The rule in `.claude/guards.json` does not change: the hook still
  returns `ask`, and other clients still show their own prompt. It is never offered for
  the rule about the rule file itself (`guard-files`, section 4), so each such change
  needs its own answer. A `deny` rule shows no card, so nothing can allow it this way.
- There is no timeout. Stopping the session, restarting Dispatch or ending the
  turn closes the card, and the call is never allowed. Claude Code also denies a
  request that arrives after the turn's result.

A command on a remote host is checked without knowing the branch or checkout
there. `branch` and `checkout` then count as matched, unless the command itself
names the branch.

## What the rules cannot see

The guard stops ordinary mistakes; it is not a sandbox, and a command written to
get past it will. It reads the command line and does not run anything. It
misses:

- what a script or Makefile target does inside (`./ship.sh` that calls
  `make deploy`), so give wrappers their own rule;
- what a makefile does with a variable that `unless` names: `override DRY_RUN = 0`
  in it or in an included file, or a recipe that ignores the value. The
  same goes for a similarly named variable (`RELEASE_DRY_RUN`) that a script reads;
- another program in the place of make: a changed `PATH`, a function or alias
  from the shell profile, or a sourced file that sets `MAKEFLAGS`;
- code passed to an interpreter (`python3 -c "..."`) or downloaded and run;
- a program name it cannot know before the command runs: `$TOOL release`, `{make,release}`,
  `f() { "$@"; }; f make release`, also behind a wrapper (`env $X make release`). Only
  arguments count as a match when they are not known;
- a push whose branch comes from `$(...)` and is not the current one:
  `git push origin "$(...)"` is checked as a push of the current branch;
- the directory in `cd "$DIR"` or `git -C "$DIR"`. The guard keeps the directory it knows,
  so `branch` and `checkout` are checked there;
- a command that a value brings into text a shell reads again: `bash -c "echo $V"` with
  `V='x; make release'`. Only the arguments of the command as written count as open;
- `GIT_DIR` set by an earlier `export` or by the session, or taken away by `env -u GIT_DIR`. In front
  of the command, also through `env`, it names the repository for git and changes nothing for other
  programs. Like git, the guard takes a relative one from the directory of `git -C`;
- a new value from a command it does not follow: `read T`, `printf -v T`, `mapfile`, `local T` or
  `typeset T` without a value. When the line has set `T` before, that value still counts;
- a shell that treats a value in its own way. The guard splits a value without quotes like bash, so
  `T='build release'; git push $T` names a branch, while zsh pushes the current branch to one
  remote with that name. A changed `IFS`, and `repeat` or `noglob` in zsh, are not followed either;
- a loop over remotes, `for r in origin backup; do git push $r; done`: the second word is read as a branch;
- a host or container in a variable (`ssh "$HOST" …`), which matches no `host` or
  `container` pattern;
- words that come from a pattern for file names (`make rel*`);
- a program name that `xargs` gets from text the guard does not know (`cat commands | xargs env`);
- `printf` number and width formats, and arithmetic. `${x#a}`, `${x%a}` and `${x:-a}` are read;
- a branch moved without `git switch` or `git checkout` (`git branch -M main`,
  `git symbolic-ref`), and push settings given inline (`git -c remote.x.push=…`);
- a `cd` whose directory an unseen program creates in the same command line; the
  guard then assumes the old directory, so run the `cd` in a later call;
- from a session outside the project, a path it cannot read in the command text,
  such as a brace list or the output of another command;
- a host behind an alias in `~/.ssh/config`, unless the alias is in the rule too;
- changes to a database by other programs (`pg_restore`, `dropdb`, a migration);
- `$(DC) build` with an unset `DC`. With `exec`, an unresolved first word is
  read as `docker compose`;
- protected files reached through a directory: `mv deploy old`, `git checkout .`,
  `find ~ -name credentials.json -exec cat {} \;`, a copy of a whole directory over the one that
  holds the file (`rsync -a in/ deploy/`, `cp -r in/. deploy`) or `rsync --delete in/ deploy/`;
- writes that are no copy to the last operand: `tar -xf x.tar` over the file, a source that
  `rsync --remove-source-files` deletes, an option that names a file to write
  (`rsync --log-file=deploy/.env.secrets`), a target inside a list in braces
  (`cp new.env {deploy/.env.secrets,-v}`), a last word that is a pattern without a match
  in a shell that drops such words (`shopt -s nullglob; cp new.env deploy/.env.secrets *.none`),
  or `ln` with one operand, which makes the link in the current directory
  (`cd deploy && ln -sf ../in/.env.secrets`);
- options a program takes from its environment or from a configuration file, such as
  `GREP_OPTIONS`, `TAR_OPTIONS` or the file named in `RIPGREP_CONFIG_PATH`;
- changes to what runs the guards, such as the hook entries in
  `~/.claude/settings.json`;
- other ways to the same result, such as `git merge` next to a `git commit` rule.

Keep server-side protection (branch protection, deploy credentials) for what
must hold against more than a mistake.

### Known ways past a rule

The shell runs `make release` in each of these lines and a rule for it stays silent.
They fall into four classes. Arguments that are not known (`f() { make $1; }; f release`) are
not among them, they count as a match.

1. **A program name the guard leaves as it is written.** `f() { $1 release; }; f make`,
   `f() { "$@"; }; f make release`, `f() { env $1 release; }; f make`, and in bash
   `{make,release}`. Commands start with a variable far more often than a rule is meant, so
   counting them would ask all the time.
2. **A known value that is out of date.** A builtin writes the variable and the guard
   keeps the earlier value: `T=build; printf -v T release; make $T`, the same with
   `read T`. A function sees the value from its definition:
   `T=build; f() { make $T; }; T=release; f`, and in `bash -c '…' x build` also `$1` after
   `set -- release` or in a function. In bash also `readonly T=release; T=build; make $T` on separate lines, where the
   second assignment fails.
3. **Single constructs.** A changed `IFS` (`IFS=,; C=make,release; $C`,
   `T=buildxrelease; IFS=x; make $T`), forms only zsh
   has (`repeat 2 make release`, `noglob make release`), all but the first directory in
   `for d in a b; do git -C $d commit; done` (with `(cd "$d" && git commit)` in the loop
   every directory is checked), all but the first remote in `for r in origin backup; do git push $r; done`,
   because the loop is read once with all its values, a value with spaces that zsh leaves whole
   (`T='build release'; git push x$T` has no branch there, but the guard reads two words as bash does), and a runner whose own subcommand is an unknown value
   (`C[1]='run make release'; uv ${C[1]}`): `uv run` and the like are recognised
   by their literal words.
4. **What the command line does not show.** Scripts, makefiles, code for an interpreter,
   aliases and functions from the shell profile.

### Questions that were not needed

A command with an unresolved argument may be harmless, and the rule still applies:
`make $T` with `T=build` set in an earlier call, or `npm pack --pack-destination $DIR` with a
rule for `npm publish`. A written value always avoids that; quotes do when the one word cannot
complete what the rule names.

A redirection may fail, and then a block does not run: after
`{ cd other; } <input && git commit` the guard still counts the first repository,
although `&&` proves that the `cd` ran. It may ask or deny there, but it lets nothing
through. Write `cd other && git commit <input`.

### What ends a check that takes too long

A thread ends the check after 3 seconds. It cannot interrupt one long operation inside
Python itself, such as a single regular expression search, because that holds the
interpreter lock. Then only the editor's limit for hooks remains: 600 seconds in Claude
Code, where `onFailure: "block"` in `app/hooks.json` turns the timeout into a refusal.
Other editors have their own limits and may run the command. When the operation ends
before that limit, either the refusal or the finished decision counts, although the message about
the 3 seconds was already printed. The finished decision is a complete check, not a part of one.

Commands of ordinary shape do not get there, because the guard reads them in linear
time and stops at 1,000,000 bytes. Of 180 extreme inputs of 900 KB (one construct
repeated to the end) one did: `psql -c` with hundreds of thousands of unclosed `/*`,
and only with an `sql` rule. The other way is a `contains` pattern that backtracks
without end, such as `(a+)+$`, so keep these patterns simple.

## Related

- [Hooks Catalog](../reference/hooks-catalog.md)
- [Gate Before Main](sop-pre-commit.md)
