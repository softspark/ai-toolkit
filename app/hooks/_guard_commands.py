# SPDX-License-Identifier: Apache-2.0
# Copyright 2024-2026 Lukasz Krzemien (biuro@softspark.eu)
# Source: https://github.com/softspark/ai-toolkit
"""Resolve simple commands to the programs they really start.

Removes wrappers (sudo, env, timeout, xargs), follows `bash -c`, eval, ssh and
container exec, normalizes `git` and `make` options, and tracks the directory
and branch each command would see. Used by _project-guards.py.
"""

from __future__ import annotations

import functools
import glob
import os
import re
import shlex
import subprocess
from dataclasses import dataclass, field

from _guard_args import (CHANGERS, NAME_ONLY, Search, after_options, filtered_search, linked_files, option_values, positionals,
                         read_files, removed_files, written_files, xargs_options, xargs_words)
from _guard_make import DOUBTFUL, certain_variables
from _guard_shell import MAX_DEPTH, UNKNOWN, Output, ShellReader, Simple
from _guard_state import PART, UNCERTAIN, UNSURE, WORDS, Choices, State, TooDeep, is_open, plain, split_later

GIT_TIMEOUT_SECONDS = 5
MAX_GLOB_MATCHES = 1000
# `xargs -I` starts its command once per line; with more lines any text may stand there.
MAX_XARGS_LINES = 4
# Stands for input of xargs that is not known; an expansion no line can set.
XARGS_INPUT = "${...}"
VARIABLE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*=")
SHELLS = frozenset("sh bash zsh dash ksh ash fish".split())
INTERPRETER = re.compile(r"(python|pypy|ruby|perl|php|node|bun|deno)[0-9.]*")

# Options that take their value as the next word, per wrapper program.
WRAPPERS: dict[str, str] = {
    "sudo": "-u -g -h -p -C -T -U -D -R -r -t --user --group --host --prompt --chdir --chroot",
    "doas": "-u -C",
    "env": "-u -C --unset --chdir",
    "nohup": "", "setsid": "", "command": "", "builtin": "", "unbuffer": "", "chronic": "",
    "exec": "-a",
    "time": "-f -o --format --output",
    "nice": "-n --adjustment",
    "ionice": "-c -n -p",
    "timeout": "-s -k --signal --kill-after",
    "gtimeout": "-s -k --signal --kill-after",
    "flock": "-w -E --timeout --conflict-exit-code",
    "stdbuf": "-i -o -e --input --output --error",
    # Its options are read by xargs_options().
    "xargs": "",
    "caffeinate": "-t -w",
    "watch": "-n --interval",
}
# These start the program with the environment and arguments as written.
TRANSPARENT = frozenset("env time nohup nice timeout gtimeout command".split())
DECLARATIONS = frozenset("export declare typeset local readonly".split())
# These change the shell that reads the line, not a process of their own.
SHELL_CHANGES = DECLARATIONS | {"cd", "pushd", "popd", "set", "unset"}
WRAPPER_POSITIONALS = {"timeout": 1, "gtimeout": 1, "flock": 1}
RUNNERS = frozenset({"uv", "poetry", "pipenv", "pdm", "rye", "hatch"})
CONTAINER_TOOLS = frozenset("docker podman nerdctl docker-compose kubectl oc".split())
CONTAINER_OPTIONS = (
    "-e -u -w -v -p -l -m -h -c -n -f -H --env --env-file --user --workdir --volume --publish --name "
    "--network --net --entrypoint --index --label --memory --cpus --mount --add-host --hostname "
    "--platform --restart --cap-add --cap-drop --security-opt --tmpfs --ulimit --link --gpus --pull "
    "--pid --ipc --shm-size --device --dns --log-driver --log-opt --container --namespace --context "
    "--file --project-name --profile --project-directory --host --kubeconfig --ansi --parallel --progress "
    "--config --log-level"
)
SSH_OPTIONS = "-B -b -c -D -E -e -F -I -i -J -L -l -m -O -o -p -Q -R -S -W -w"
GIT_OPTIONS = "-C -c --git-dir --work-tree --namespace --config-env --super-prefix"
MAKE_OPTIONS = "-C -f -I -l -o -W --directory --file --makefile --include-dir --old-file --new-file"
PUSH_OPTIONS = "-o --push-option --repo --receive-pack --exec"
CLONE_OPTIONS = (
    "-b --branch --depth -o --origin -c --config -j --jobs --reference --filter -u --upload-pack "
    "--template --separate-git-dir --shallow-since --revision"
)
NEW_BRANCH_OPTIONS = ("-c", "-C", "-b", "-B", "--create", "--force-create", "--orphan")
# Git ignores aliases for its own commands; these need no lookup.
GIT_COMMON = frozenset("add branch checkout commit diff fetch log merge push show status switch".split())
# An open part of a refspec, but not `$(...)`, which is nearly always the current branch.
OPEN_REFERENCE = re.compile(rf"[{PART}{WORDS}](?:\$\w+|\$\{{[^{{}}]*\}}|(?!{re.escape(UNKNOWN)}).*)", re.DOTALL)
# Stands for the branch that is checked out when the command line starts.
CURRENT = "HEAD"


@dataclass(frozen=True)
class Segment:
    """One program start: what runs, where, and what it reads."""

    # The words behind the program keep the marks PART and WORDS.
    argv: tuple[str, ...]
    cwd: str
    host: str | None
    stdin: str
    # Branches the command may see; None is an unknown one.
    branches: tuple[str | None, ...] = (CURRENT,)
    # False when stdin is only known in part.
    stdin_known: bool = True
    container: str | None = None
    # Every value a make call gives each variable; None when that or `cwd` is not certain.
    variables: dict[str, set[str]] | None = field(default=None, hash=False)


def existing_directory(path: str) -> str:
    """The path itself, or its closest parent when it does not exist (yet)."""
    path = os.path.abspath(path)
    while not os.path.isdir(path) and path != os.path.dirname(path):
        path = os.path.dirname(path)
    return path


@functools.lru_cache(maxsize=None)
def git_run(cwd: str, *args: str) -> tuple[int, str]:
    """Exit code and output of git; the code is negative when git did not run."""
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    try:
        result = subprocess.run(["git", "-C", existing_directory(cwd), *args], capture_output=True, text=True,
                                timeout=GIT_TIMEOUT_SECONDS, env=env, check=False)
    except (OSError, ValueError, subprocess.SubprocessError):
        return -1, ""
    return result.returncode, result.stdout


def git_path(cwd: str, flag: str) -> str | None:
    code, value = git_run(cwd, "rev-parse", flag)
    return os.path.realpath(os.path.join(existing_directory(cwd), value.strip())) if code == 0 else None


@functools.lru_cache(maxsize=None)
def git_config(cwd: str) -> dict[str, list[str]] | None:
    """Every git setting with all its values, None when git cannot tell."""
    code, listing = git_run(cwd, "config", "--null", "--list")
    if code != 0:
        return None
    settings: dict[str, list[str]] = {}
    for entry in filter(None, listing.split("\0")):
        key, separator, value = entry.partition("\n")
        settings.setdefault(key, []).append(value if separator else "true")
    return settings


def current_branch(cwd: str) -> str | None:
    """Checked-out branch, "" for a detached HEAD, None when git cannot tell."""
    code, name = git_run(cwd, "symbolic-ref", "--quiet", "--short", "HEAD")
    return name.strip() if code == 0 else "" if code == 1 else None


def seen_branches(segment: Segment) -> list[str | None]:
    """Branches the command may run on, with the checked-out one looked up."""
    return [current_branch(segment.cwd) if branch == CURRENT else branch for branch in segment.branches]


def split_string(argv: list[str]) -> list[str]:
    """The string of `env -S`, followed by the words after it; empty without one."""
    index = 1
    while index < len(argv) and (argv[index].startswith("-") or VARIABLE.match(argv[index])):
        match = re.fullmatch(r"(?:--split-string(?:=|$)|-[iv0]*S)(.*)", argv[index], re.DOTALL)
        if match:
            return ([match.group(1)] if match.group(1) else []) + argv[index + 1:]
        index += 2 if argv[index] in ("-u", "-C", "--unset", "--chdir") else 1
    return []


def created_directories(command: list[str]) -> list[str]:
    """Directories a git command creates: clone, init and worktree add."""
    if command[:1] == ["clone"]:
        words = positionals(command, CLONE_OPTIONS)
        return words[1:2] or [os.path.basename(word.rstrip("/")).removesuffix(".git") for word in words]
    if command[:1] == ["init"]:
        return positionals(command, "-b --initial-branch --template --separate-git-dir --object-format")[:1]
    if command[:2] == ["worktree", "add"]:
        return positionals(command[1:], "-b -B --reason")[:1]
    return []


# -- push destinations -------------------------------------------------------

def _branch_name(reference: str) -> str:
    return reference.removeprefix("refs/").removeprefix("heads/")


def _mapped(name: str, branch: str | None, mappings: list[str]) -> str:
    """Where remote.<name>.push sends a branch, empty when it does not say."""
    for mapping in mappings:
        source, _, target = mapping.lstrip("+").rpartition(":")
        source = _branch_name(source)
        if source == name or (source in ("HEAD", "@") and name == branch):
            return target
        start, star, end = source.partition("*")
        if star and name.startswith(start) and name.endswith(end):
            return target.replace("*", name[len(start):len(name) - len(end)])
    return ""


def _pushed_to(refspec: str, branch: str | None, mappings: list[str], upstream: str) -> str | None:
    # A variable that cannot be resolved may name any branch.
    refspec = OPEN_REFERENCE.sub("*", refspec)
    refspec = re.sub(rf"\$(\{{[^}}]*\}}|[A-Za-z0-9_]+)|{UNSURE}", "*", plain(refspec))
    _, colon, target = refspec.lstrip("+").rpartition(":")
    if target in ("HEAD", "@", UNKNOWN):
        # `$(...)` in this place is nearly always the name of the current branch.
        if branch is None:
            return None
        target = branch
    target = _branch_name(target)
    if not colon:
        target = _branch_name(_mapped(target, branch, mappings) or (upstream if target == branch else "") or target)
    return target.replace(UNKNOWN, "*") if target or not colon else "*"


def _pushed_from(branch: str | None, remote: str, refspecs: list[str],
                 settings: dict[str, list[str]]) -> list[str | None]:
    """Destinations of a push while `branch` is checked out."""
    def setting(key: str) -> str:
        return settings.get(key, [""])[-1]

    remote = (remote or setting(f"branch.{branch}.pushremote") or setting("remote.pushdefault")
              or setting(f"branch.{branch}.remote") or "origin")
    mappings = settings.get(f"remote.{remote}.push", [])
    default = setting("push.default")
    upstream = setting(f"branch.{branch}.merge") if default in ("upstream", "tracking") else ""
    if not refspecs:
        if setting(f"remote.{remote}.mirror") == "true" or (default == "matching" and not mappings):
            return ["*"]
        refspecs = mappings or [CURRENT]
    return [_pushed_to(refspec, branch, mappings, upstream) for refspec in refspecs]


def push_destinations(segment: Segment) -> list[str | None]:
    """Remote branches a `git push` writes; "*" is every one, None an unknown one."""
    words = list(segment.argv[1:])
    if any(word in ("--all", "--branches", "--mirror") for word in words):
        return ["*"]
    refspecs = positionals(words, PUSH_OPTIONS)
    if any(WORDS in word and not word.endswith(UNKNOWN) for word in words):
        # Without quotes it may bring a branch along.
        return ["*"]
    named = option_values(words, PUSH_OPTIONS, ("--repo",))
    remote = named[0] if named else refspecs.pop(0) if refspecs else ""
    settings = {} if segment.host is not None else git_config(segment.cwd)
    if settings is None:
        return [None]
    return [target for branch in seen_branches(segment)
            for target in _pushed_from(branch, remote, refspecs, settings)]


class CommandResolver:
    """Turns a command line into the program starts and file writes it stands for."""

    def __init__(self, cwd: str) -> None:
        self.segments: list[Segment] = []
        self.writes: list[str] = []
        self.removed: list[str] = []
        # Path, and whether the command walks the directories below it.
        self.reads: list[tuple[str, bool]] = []
        # The search with a name filter that starts the line, and what `reads` would hold for it.
        self.search: Search | None = None
        self.search_reads: list[tuple[str, bool]] = []
        self._cwd = cwd
        # True until the first command of the line is read.
        self._is_first = True
        self._created: set[str] = set()
        # Per git directory: every branch a switch in this line may have left.
        self._switched: dict[str, list[str | None]] = {}
        self._doubtful = False
        # Words xargs put behind the command it starts.
        self._added = 0
        # GIT_DIR in front of the command being read, until it is applied.
        self._git_dir = ""
        # Assignments before the command being read, None when they may be incomplete.
        self._environment: list[tuple[str, str]] | None = None

    def read(self, text: str) -> None:
        """Read the line once for every way it may go and collect what each one starts."""
        self._doubtful = DOUBTFUL.search(text) is not None
        self.search = filtered_search(text)
        choices = Choices()
        found: dict[Segment, None] = {}
        for _ in choices.readings():
            self.segments, self._created, self._switched = [], set(), {}
            self._is_first = True
            ShellReader(text, State(self._cwd, choices=choices), self._handle).run()
            found.update(dict.fromkeys(self.segments))
        self.segments = list(found)
        self.writes, self.removed, self.reads = (
            list(dict.fromkeys(self.writes)), list(dict.fromkeys(self.removed)), list(dict.fromkeys(self.reads)))

    # -- wrappers ------------------------------------------------------------

    def _handle(self, command: Simple, state: State, depth: int) -> None:
        for target in command.writes:
            self._write(target, state)
        self._read(command.reads, False, state)
        is_first, self._is_first = self._is_first and depth == 0, False
        if not command.words:
            return
        self._git_dir = (command.assignments.get("GIT_DIR") or [""])[0]
        # Below the first level the text came through eval, a shell or a substitution.
        # With GIT_DIR a makefile may read another repository.
        certain = (depth == 0 and command.literal and not self._doubtful
                   and "GIT_DIR" not in command.assignments)
        self._environment = list(command.environment) if certain else None
        before = len(self.reads)
        self._resolve(command.words, command.stdin, state, depth)
        if is_first and self.search and command.words == self.search.words:
            self.search_reads += self.reads[before:]
            del self.reads[before:]

    def _nested(self, text: str, stdin: Output, state: State, depth: int) -> None:
        if UNSURE in text:
            raise TooDeep("command runs text that only the shell knows")
        # Read as shell text, a value can close the quotes around it and bring more words.
        ShellReader(split_later(text), state, self._handle, depth + 1).run(stdin)

    def _reaches(self, argv: list[str], rest: list[str], state: State) -> bool:
        """Whether `rest`, the end of argv, is for certain where the inner command starts.

        A word that only the shell knows may hold spaces and stand for several. With
        one in front, or as the first word of `rest`, any program may run.
        """
        known = argv[:len(argv) - len(rest) + 1]
        if not any(UNSURE in word for word in known):
            return True
        self._emit([UNSURE], Output(), state)
        self._write(UNSURE, state)
        self._read([UNSURE], True, state)
        return False

    def _resolve(self, argv: list[str], stdin: Output, state: State, depth: int) -> None:
        while argv:
            if is_open(argv[0]):
                argv = [plain(argv[0]), *argv[1:]]
            program = os.path.basename(argv[0])
            if UNSURE in argv[0]:
                self._reaches(argv, argv, state)
                return
            if program in RUNNERS and "run" in argv[1:3]:
                self._environment = None
                outer, argv = argv, argv[argv.index("run"):]
                argv = argv[after_options(argv, "--with --project --directory --python -p"):]
                if not self._reaches(outer, argv, state):
                    return
            elif program in WRAPPERS:
                if program == "command" and argv[1:2] in (["-v"], ["-V"]):
                    return
                outer = argv
                argv, state = self._unwrap(program, argv, stdin, state, depth)
                # What xargs adds stands at the end of `argv` only.
                if not self._reaches(outer, argv[:len(argv) - self._added], state):
                    return
            else:
                self._dispatch(program, argv, stdin, state, depth)
                return

    def _unwrap(self, program: str, argv: list[str], stdin: Output, state: State,
                depth: int) -> tuple[list[str], State]:
        valued = WRAPPERS[program]
        start = xargs_options(argv)[0] if program == "xargs" else after_options(argv, valued)
        head = argv[:start]
        if program in ("env", "sudo"):
            for directory in option_values(head, valued, ("-C", "-D", "--chdir")):
                state = state.copy()
                state.cwd = os.path.join(state.cwd, plain(directory))
        if program == "env":
            # The string may be followed by more words: env -S "make" deploy
            split = split_string(argv)
            if split:
                self._nested(" ".join([split[0], *map(shlex.quote, split[1:])]), stdin, self._in_git_dir(state).copy(), depth)
                return [], state
        rest = argv[start + WRAPPER_POSITIONALS.get(program, 0):]
        # `env -u X`, `-i` and `-S` change more than the assignments show.
        if program not in TRANSPARENT or (program == "env" and start != 1):
            self._environment = None
        # env takes any word with `=` in it, also `a.b=1` and `X+=1`.
        while rest and (VARIABLE.match(rest[0]) or (program == "env" and "=" in rest[0])):
            name, _, value = rest[0].partition("=")
            if name == "GIT_DIR":
                self._git_dir = value
            if self._environment is not None:
                self._environment.append((name, value))
            rest = rest[1:]
        if program not in ("time", "command", "builtin"):
            # `env cd dir` moves at most a process of its own.
            state = state.copy()
        self._added = 0
        if program == "xargs" and rest:
            added, rest = self._xargs(argv, rest, stdin, state)
            self._added, rest = len(added), rest + added
        return rest, state

    @staticmethod
    def _xargs(argv: list[str], rest: list[str], stdin: Output, state: State) -> tuple[list[str], list[str]]:
        """The words xargs puts behind its command, and the command with its input filled in."""
        _, replaced, is_plain = xargs_options(argv)
        text = split_later(stdin.text)
        # Without a text here it may come from a pipe into the function or block around it.
        words = xargs_words(text) if stdin.exact and is_plain and text.strip() else None
        # Of input that is not known word for word, the text is only a hint.
        added = [*text.split(), WORDS + XARGS_INPUT] if words is None else words
        if not replaced:
            return added, rest
        lines = [] if words is None or is_open(text) else xargs_words(text, by_line=True) or []
        item = (state.choices.pick(("xargs", text), lines) if 0 < len(lines) <= MAX_XARGS_LINES
                else PART + XARGS_INPUT)
        return [] if words is not None else text.split(), [rest[0], *(word.replace(replaced, item) for word in rest[1:])]

    def _in_git_dir(self, state: State) -> State:
        """The state of a program with GIT_DIR in front of it, which only git looks at."""
        if self._git_dir:
            state = state.copy()
            state.git_dir, self._git_dir = plain(self._git_dir), ""
        return state

    # -- programs ------------------------------------------------------------

    def _dispatch(self, program: str, argv: list[str], stdin: Output, state: State, depth: int) -> None:
        # Only a program gets GIT_DIR; `GIT_DIR=x cd dir` still moves the shell itself.
        if program not in SHELL_CHANGES:
            state = self._in_git_dir(state)
        if program in ("cd", "pushd", "popd"):
            self._change_directory(program, argv, state)
        elif program == "set":
            self._set(argv, state)
        elif program in DECLARATIONS:
            for word in argv[1:]:
                self._declare(word, state)
        elif program == "unset":
            for word in argv[1:]:
                # `T=x unset T` brings an earlier value back.
                if word.partition("[")[0] in state.variables:
                    state.variables[word.partition("[")[0]] = [UNSURE]
        elif program == "eval":
            self._nested(" ".join(argv[1:]), stdin, state, depth)
        elif program == "trap":
            self._nested(" ".join(argv[1:2]), stdin, state.copy(), depth)
        elif program in SHELLS:
            self._shell(argv, stdin, state, depth)
        elif program == "ssh":
            self._ssh(argv, stdin, state, depth)
        elif program in CONTAINER_TOOLS:
            self._container(argv, stdin, state, depth)
        elif argv[0].startswith("$") and "exec" in argv[1:]:
            # An unset `$DC` or a makefile's `$(DC)` stands for `docker compose`.
            self._container(["docker", "compose", *argv[1:]], stdin, state, depth)
        elif program == "git":
            self._git(argv, stdin, state, depth)
        elif program in ("make", "gmake"):
            self._make(argv, stdin, state)
        else:
            self._program(program, argv, stdin, state, depth)

    @staticmethod
    def _declare(word: str, state: State) -> None:
        name, separator, value = word.partition("=")
        name = plain(name)
        if UNSURE in name:
            raise TooDeep("command sets a variable that only the shell knows")
        if "[" in name:
            state.set_array(name.partition("[")[0], None)
        elif separator and name.endswith("+"):
            state.append(name[:-1], value)
        elif separator:
            state.set_scalar(name, [value])

    def _change_directory(self, program: str, argv: list[str], state: State) -> None:
        argv = [plain(word) for word in argv]
        words = [word for word in argv[1:] if word == "-" or not word.startswith("-")]
        # `cd a b` and `cd --no-such-option a` fail.
        is_plain = argv[1:] == words and len(words) <= 1
        if len(words) > 1:
            # A loop variable stands for all its values, one directory each.
            words = [state.choices.pick(("cd", tuple(words)), words)]
        target = "-" if program == "popd" else words[0] if words else "~" if program == "cd" else "-"
        if UNSURE in target:
            raise TooDeep("command runs in a directory that only the shell knows")
        was_certain, state.moved_in = state.is_directory_certain(), UNCERTAIN
        # An unresolved $VAR keeps the directory known so far.
        if "$" in target:
            return
        path = state.previous or state.cwd if target == "-" else os.path.expanduser(target)
        path = os.path.normpath(os.path.join(state.cwd, path))
        # A failing `cd` leaves the shell where it was, and `;` runs the next command there.
        if state.host is None and state.container is None and not os.path.isdir(path) and not self._creates(path):
            return
        # A program that ran before may have removed the directory, or not made it.
        state.may_have_failed = not (is_plain and not self.segments and state.host is None
                                     and state.container is None and os.access(path, os.X_OK))
        state.previous, state.cwd = state.cwd, path
        if (self._environment is not None and target != "-" and not state.flow.after_or
                and (was_certain or os.path.isabs(os.path.expanduser(target)))):
            state.moved_in = state.flow.step

    def _creates(self, path: str) -> bool:
        """True when an earlier command of this line made the directory."""
        return any(path == made or path.startswith(made + "/") or made.startswith(path + "/")
                   for made in self._created)

    def _add_created(self, names: list[str], state: State) -> None:
        self._created.update(os.path.normpath(os.path.join(state.cwd, plain(name))) for name in names)

    @staticmethod
    def _set(argv: list[str], state: State) -> None:
        """Follow `set -e`, which ends the script at a failing command."""
        flow = state.flow
        for index, word in enumerate(argv[1:], 1):
            if word == "--":
                return
            if re.fullmatch(r"[-+][a-zA-Z]*e[a-zA-Z]*", word) or (
                    re.fullmatch(r"[-+][a-zA-Z]*o", word) and argv[index + 1:index + 2] == ["errexit"]):
                flow.errexit = word[0] == "-" and not flow.chained and not flow.after_or

    def _program(self, program: str, argv: list[str], stdin: Output, state: State, depth: int) -> None:
        self._emit(argv, stdin, state)
        self._files(program, argv, state)
        if program == "mkdir":
            self._add_created(positionals(argv, "-m --mode"), state)
        elif program in ("source", "."):
            if self._reaches(argv, argv[1:], state):
                self._emit(argv[1:], stdin, state)
        elif INTERPRETER.fullmatch(program):
            start = after_options(argv, "-W -X -r -I")
            if self._reaches(argv, argv[start:], state) and not any(word in ("-c", "-m", "-e") for word in argv[1:start]):
                self._emit(argv[start:], stdin, state)
        elif program in ("su", "find") and not self._reaches(argv, [], state):
            return
        elif program == "su":
            for text in option_values(argv, "-c -s -g --command", ("-c", "--command")):
                self._nested(text, stdin, state.copy(), depth)
        elif program == "find":
            self._environment = None
            # `{}` is some path below the starting directory.
            below = next((word for word in argv[1:2] if not word.startswith("-")), ".")
            for index, word in enumerate(argv):
                if word in ("-exec", "-execdir", "-ok", "-okdir"):
                    inner = [below if item == "{}" else item for item in argv[index + 1:]]
                    self._resolve(inner, stdin, state.copy(), depth)

    def _shell(self, argv: list[str], stdin: Output, state: State, depth: int) -> None:
        inner = state.copy()
        start = after_options(argv, "-o -O +o +O --rcfile --init-file")
        options = argv[1:start]
        if not self._reaches(argv, argv[start:], state):
            return
        if any(re.fullmatch(r"-[a-zA-Z]*c[a-zA-Z]*", word) for word in options):
            for number, value in enumerate(argv[start + 1:]):
                inner.variables[str(number)] = [value]
            inner.variables["@"] = inner.variables["*"] = argv[start + 2:]
            self._nested(" ".join(argv[start:start + 1]), stdin, inner, depth)
        elif start < len(argv) and "-s" not in options:
            self._emit(argv[start:], stdin, state)
        elif stdin.exact:
            self._nested(stdin.text, Output(), inner, depth)

    def _ssh(self, argv: list[str], stdin: Output, state: State, depth: int) -> None:
        self._emit(argv, stdin, state)
        start = after_options(argv, SSH_OPTIONS)
        if not self._reaches(argv, argv[start:], state) or start >= len(argv):
            return
        # Also written as ssh://user@host:port
        remote = State(state.cwd, host=re.sub(r"^ssh://([^/:]*).*", r"\1", plain(argv[start])),
                       choices=state.choices)
        # ssh also accepts options between the host and the command.
        rest = argv[start:]
        rest = rest[after_options(rest, SSH_OPTIONS):]
        if not self._reaches(argv, rest, state):
            return
        if rest:
            self._nested(" ".join(rest), stdin, remote, depth)
        elif stdin.exact:
            self._nested(stdin.text, Output(), remote, depth)

    def _container(self, argv: list[str], stdin: Output, state: State, depth: int) -> None:
        program = os.path.basename(argv[0])
        self._environment = None
        self._files(program, argv, state)
        inner = argv[after_options(argv, CONTAINER_OPTIONS):]
        # Options before the subcommand are left out, so it has a fixed place.
        subcommand = [program]
        if program == "docker-compose":
            subcommand = ["docker", "compose"]
        elif inner[:1] in (["compose"], ["container"]):
            subcommand.append(inner[0])
            inner = inner[after_options(inner, CONTAINER_OPTIONS):]
        if not self._reaches(argv, inner, state):
            return
        self._emit([*subcommand, *inner], stdin, state)
        if inner[:1] not in (["exec"], ["run"]):
            return
        inner = inner[after_options(inner, CONTAINER_OPTIONS):]
        state = state.copy()
        state.container = plain(inner[0]) if inner else ""
        inner = inner[1:]
        if "--" in inner[:3]:
            inner = inner[inner.index("--") + 1:]
        if not self._reaches(argv, inner, state):
            return
        self._resolve(inner, stdin, state, depth)

    def _make(self, argv: list[str], stdin: Output, state: State) -> None:
        state = state.copy()
        for directory in option_values(argv, MAKE_OPTIONS, ("-C", "--directory")):
            state.cwd = os.path.join(state.cwd, plain(directory))
        if any(UNSURE in word or WORDS in word for word in argv):
            # Options with such a word cannot be told from targets.
            self._emit(["make", *argv[1:]], stdin, state)
            return
        targets = [word for word in positionals(argv, MAKE_OPTIONS) if not VARIABLE.match(word)]
        self._emit(["make", *targets], stdin, state, self._make_variables(argv, state))

    def _make_variables(self, argv: list[str], state: State) -> dict[str, set[str]] | None:
        if self._environment is None or not state.is_directory_certain():
            return None
        environment = {name: {value} for name, value in os.environ.items()}
        earlier = [(name, " ".join(values)) for name, values in state.variables.items()]
        for name, value in [*earlier, *self._environment]:
            environment.setdefault(name, set()).add(value)
        return certain_variables(argv, environment)

    # -- git -----------------------------------------------------------------

    def _git(self, argv: list[str], stdin: Output, state: State, depth: int) -> None:
        if depth > MAX_DEPTH:
            raise TooDeep("git aliases nest too deeply to check")
        outer, state = state, state.copy()
        start = after_options(argv, GIT_OPTIONS)
        # The repository may be another place than the one with the files.
        work = state.copy()
        for directory in option_values(argv[:start], GIT_OPTIONS, ("-C",)):
            work.cwd = os.path.join(work.cwd, plain(directory))
        # Git takes a relative one from where `-C` sent it.
        repository = plain([state.git_dir, *option_values(argv[:start], GIT_OPTIONS, ("--git-dir",))][-1])
        state.cwd = os.path.join(work.cwd, repository) if repository else work.cwd
        command = argv[start:]
        if not self._reaches(argv, command, state):
            return
        alias = self._alias(argv[:start], command, state)
        if alias.startswith("!"):
            # Git runs a shell alias at the top of the work tree.
            if repository:
                state.git_dir, state.cwd = state.cwd, work.cwd
            else:
                state.cwd = git_path(state.cwd, "--show-toplevel") or state.cwd
            self._nested(" ".join([alias[1:], *map(shlex.quote, command[1:])]), stdin, state, depth)
            return
        if alias:
            self._git([*argv[:start], *self._words(alias), *command[1:]], stdin, outer, depth + 1)
            return
        self._emit(["git", *command], stdin, state)
        command = [plain(word) for word in command]
        self._files("git", ["git", *command], work)
        self._add_created(created_directories(command), work)
        if command[:1] in (["switch"], ["checkout"]):
            self._switch(command, state)
        if command[:1] in (["checkout"], ["restore"], ["rm"], ["mv"]):
            for word in [*positionals(command), *self._unsure(command)]:
                self._write(word, work)

    @staticmethod
    def _words(alias: str) -> list[str]:
        try:
            return shlex.split(alias)
        except ValueError:
            return alias.split()

    def _alias(self, options: list[str], command: list[str], state: State) -> str:
        """What a git alias stands for, empty when the subcommand is none."""
        if not command or command[0] in GIT_COMMON or state.host is not None:
            return ""
        name = f"alias.{command[0].lower()}"
        inline = [value.partition("=")[2] for value in option_values(options, GIT_OPTIONS, ("-c",))
                  if value.partition("=")[0].lower() == name]
        alias = (inline or (git_config(state.cwd) or {}).get(name, [""]))[-1].strip()
        # Git ignores an alias with the name of its own command.
        return "" if self._words(alias)[:1] == command[:1] else alias

    def _switch(self, command: list[str], state: State) -> None:
        """Remember a branch switch: later commands in the line may see that branch."""
        if state.host is not None:
            return
        target = self._switch_target(command, state)
        if target == CURRENT:
            return
        key = git_path(state.cwd, "--git-dir") or ""
        possible = self._switched.setdefault(key, [CURRENT])
        if target not in possible:
            possible.append(target)
        if state.flow.after_or:
            state.flow.certain.pop(key, None)
        else:
            state.flow.certain[key] = (state.flow.step, target)

    @staticmethod
    def _switch_target(command: list[str], state: State) -> str | None:
        """Branch after the command: "" when detached, None when unknown, CURRENT when unchanged."""
        created = option_values(command, " ".join(NEW_BRANCH_OPTIONS), NEW_BRANCH_OPTIONS)
        # `checkout main --` switches, `checkout main -- file` restores a file.
        names = positionals(command, "--conflict")
        target = created[0] if created else names[0] if len(names) == 1 else CURRENT
        if command[-2:-1] == ["--"] and not created:
            return CURRENT
        if any(UNSURE in word for word in command) or "$" in target or target == "-" or "@{" in target:
            return None
        if not created and any(word in ("--detach", "-d") for word in command):
            return ""
        if created or target in (CURRENT, "@") or command[0] == "switch":
            return CURRENT if target == "@" else target
        if (git_run(state.cwd, "rev-parse", "--verify", "--quiet", "refs/heads/" + target)[0] == 0
                or git_run(state.cwd, "for-each-ref", "refs/remotes/*/" + target)[1]):
            return target
        is_commit = git_run(state.cwd, "rev-parse", "--verify", "--quiet", target + "^{commit}")[0] == 0
        return "" if is_commit else CURRENT

    def _branches(self, state: State) -> tuple[str | None, ...]:
        if state.host is not None:
            return (None,)
        if not self._switched:
            return (CURRENT,)
        key = git_path(state.cwd, "--git-dir") or ""
        step, branch = state.flow.certain.get(key, (-1, None))
        return (branch,) if step == state.flow.step else tuple(self._switched.get(key, [CURRENT]))

    # -- results -------------------------------------------------------------

    def _emit(self, argv: list[str], stdin: Output, state: State,
              variables: dict[str, set[str]] | None = None) -> None:
        if UNSURE in state.cwd:
            raise TooDeep("command runs in a directory that only the shell knows")
        if argv:
            self.segments.append(Segment((plain(argv[0]), *argv[1:]), state.cwd, state.host, plain(stdin.text),
                                         self._branches(state), stdin.exact, state.container, variables))

    def _write(self, target: str, state: State) -> None:
        if state.host is not None or not target:
            return
        path = os.path.join(state.cwd, plain(target))
        self.writes.append(path)
        if glob.has_magic(path):
            self.writes.extend(glob.glob(path)[:MAX_GLOB_MATCHES])

    def _read(self, names: list[str], walks: bool, state: State) -> None:
        if state.host is not None or state.container is not None:
            return
        for name in filter(None, map(plain, names)):
            path = os.path.join(state.cwd, os.path.expanduser(name))
            self.reads.append((path, walks))
            if glob.has_magic(path):
                self.reads += [(match, walks) for match in glob.glob(path)[:MAX_GLOB_MATCHES]]

    @staticmethod
    def _unsure(argv: list[str]) -> list[str]:
        """The file any word may name that only the shell knows, an option included."""
        return [UNSURE] if any(UNSURE in word for word in argv) else []

    def _files(self, program: str, argv: list[str], state: State) -> None:
        """Note the files a command reads, writes and removes."""
        argv = [plain(word) for word in argv]
        unsure = self._unsure(argv)
        if program not in NAME_ONLY:
            self._read(unsure, True, state)
        if program in CHANGERS:
            self._write("".join(unsure), state)
        for target in written_files(program, argv):
            self._write(target, state)
        if state.host is None:
            for target in removed_files(program, argv):
                path = os.path.join(state.cwd, target)
                self.removed += [path, *(glob.glob(path) if glob.has_magic(path) else [])]
        self._read(*read_files(program, argv), state)
        # A link to a directory shows everything below it.
        self._read(linked_files(program, argv), True, state)
