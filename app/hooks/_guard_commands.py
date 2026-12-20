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
from dataclasses import dataclass

from _guard_shell import MAX_DEPTH, UNKNOWN, Output, ShellReader, Simple, State, TooDeep

GIT_TIMEOUT_SECONDS = 5
MAX_GLOB_MATCHES = 1000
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
    "xargs": "-I -n -P -L -s -d -E -a --replace --max-args --max-procs --max-lines --delimiter --arg-file",
    "caffeinate": "-t -w",
    "watch": "-n --interval",
}
WRAPPER_POSITIONALS = {"timeout": 1, "gtimeout": 1, "flock": 1}
RUNNERS = frozenset({"uv", "poetry", "pipenv", "pdm", "rye", "hatch"})
CONTAINER_TOOLS = frozenset("docker podman nerdctl docker-compose kubectl oc".split())
CONTAINER_OPTIONS = (
    "-e -u -w -v -p -l -m -h -c -n -f -H --env --env-file --user --workdir --volume --publish --name "
    "--network --net --entrypoint --index --label --memory --cpus --mount --add-host --hostname "
    "--platform --restart --cap-add --cap-drop --security-opt --tmpfs --ulimit --link --gpus --pull "
    "--pid --ipc --shm-size --device --dns --log-driver --log-opt --container --namespace --context "
    "--file --project-name --profile --project-directory --host --kubeconfig"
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
WRITERS = frozenset("rm unlink shred truncate touch tee ed ex vi vim nano emacs patch".split())
COPIERS = frozenset("cp mv install ln rsync scp".split())
# Short options that name a file to write, and the others that take a value.
DOWNLOADERS = {"curl": ("ocD", "AbCdeEFhHKmPQrtTuUwxXyYz"), "wget": ("Ooa", "eiBtTwQPUlARDIX"), "sort": ("o", "ktST")}
OUTPUT_OPTIONS = ("--output", "--output-document", "--output-file", "--append-output", "--cookie-jar", "--dump-header")
# Stands for the branch that is checked out when the command line starts.
CURRENT = "HEAD"


@dataclass(frozen=True)
class Segment:
    """One program start: what runs, where, and what it reads."""

    argv: tuple[str, ...]
    cwd: str
    host: str | None
    stdin: str
    # Branches the command may see; None is an unknown one.
    branches: tuple[str | None, ...] = (CURRENT,)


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


def after_options(argv: list[str], valued: str) -> int:
    """Index of the first word after argv[0] that is no option or option value."""
    with_value = valued.split()
    index = 1
    while index < len(argv):
        word = argv[index]
        if word == "--":
            return index + 1
        if not word.startswith("-") or word == "-":
            return index
        index += 2 if word in with_value else 1
    return index


def option_values(argv: list[str], valued: str, names: tuple[str, ...]) -> list[str]:
    """Values of the given options, as `-C dir`, `-Cdir` or `--directory=dir`."""
    with_value = valued.split()
    found: list[str] = []
    index = 1
    while index < len(argv) and argv[index] != "--":
        word = argv[index]
        for name in names:
            if word == name:
                found.extend(argv[index + 1:index + 2])
            elif word.startswith(name + "="):
                found.append(word[len(name) + 1:])
            elif not name.startswith("--") and word.startswith(name):
                found.append(word[len(name):])
        index += 2 if word in with_value else 1
    return found


def positionals(argv: list[str], valued: str = "") -> list[str]:
    """Words after argv[0] that are neither options nor option values."""
    with_value = valued.split()
    words: list[str] = []
    index = 1
    while index < len(argv):
        word = argv[index]
        if word == "--":
            return words + argv[index + 1:]
        if word.startswith("-") and word != "-":
            index += 2 if word in with_value else 1
            continue
        words.append(word)
        index += 1
    return words


def short_values(argv: list[str], wanted: str, valued: str) -> list[str]:
    """Values of one-letter options, also clustered and attached: `-fsSLo file`, `-ofile`."""
    found: list[str] = []
    words = iter(argv[1:])
    for word in words:
        if word == "--":
            break
        if not word.startswith("-") or word.startswith("--"):
            continue
        for place, letter in enumerate(word[1:], 2):
            if letter in wanted or letter in valued:
                value = word[place:] or next(words, "")
                found += [value] if letter in wanted else []
                break
    return found


def downloaded_files(program: str, argv: list[str]) -> list[str]:
    """Files curl, wget or sort writes."""
    wanted, valued = DOWNLOADERS[program]
    targets = option_values(argv, "", OUTPUT_OPTIONS) + short_values(argv, wanted, valued)
    remote_name = any(re.fullmatch(r"-[a-zA-Z]*O[a-zA-Z]*|--remote-name(-all)?", word) for word in argv[1:])
    if remote_name if program == "curl" else program == "wget" and not targets:
        targets += [os.path.basename(word.partition("?")[0]) for word in positionals(argv) if "/" in word]
    return targets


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
    refspec = re.sub(r"\$(\{[^}]*\}|[A-Za-z0-9_]+)", "*", refspec)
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
        self._cwd = cwd
        self._created: set[str] = set()
        # Per git directory: every branch a switch in this line may have left.
        self._switched: dict[str, list[str | None]] = {}

    def read(self, text: str) -> None:
        ShellReader(text, State(self._cwd), self._handle).run()

    # -- wrappers ------------------------------------------------------------

    def _handle(self, command: Simple, state: State, depth: int) -> None:
        for target in command.writes:
            self._write(target, state)
        if not command.words:
            return
        if command.assignments.get("GIT_DIR"):
            state = state.copy()
            state.cwd = os.path.join(state.cwd, command.assignments["GIT_DIR"][0])
        self._resolve(command.words, command.stdin, state, depth)

    def _nested(self, text: str, stdin: Output, state: State, depth: int) -> None:
        ShellReader(text, state, self._handle, depth + 1).run(stdin)

    def _resolve(self, argv: list[str], stdin: Output, state: State, depth: int) -> None:
        while argv:
            program = os.path.basename(argv[0])
            if program in RUNNERS and "run" in argv[1:3]:
                argv = argv[argv.index("run"):]
                argv = argv[after_options(argv, "--with --project --directory --python -p"):]
            elif program in WRAPPERS:
                if program == "command" and argv[1:2] in (["-v"], ["-V"]):
                    return
                argv, state = self._unwrap(program, argv, stdin, state, depth)
            else:
                self._dispatch(program, argv, stdin, state, depth)
                return

    def _unwrap(self, program: str, argv: list[str], stdin: Output, state: State,
                depth: int) -> tuple[list[str], State]:
        valued = WRAPPERS[program]
        start = after_options(argv, valued)
        head = argv[:start]
        if program in ("env", "sudo"):
            for directory in option_values(head, valued, ("-C", "-D", "--chdir")):
                state = state.copy()
                state.cwd = os.path.join(state.cwd, directory)
        if program == "env":
            # The string may be followed by more words: env -S "make" deploy
            split = split_string(argv)
            if split:
                self._nested(" ".join([split[0], *map(shlex.quote, split[1:])]), stdin, state.copy(), depth)
                return [], state
        rest = argv[start + WRAPPER_POSITIONALS.get(program, 0):]
        while rest and VARIABLE.match(rest[0]):
            rest = rest[1:]
        if program == "xargs" and rest:
            rest = rest + stdin.text.split()
        return rest, state

    # -- programs ------------------------------------------------------------

    def _dispatch(self, program: str, argv: list[str], stdin: Output, state: State, depth: int) -> None:
        if program in ("cd", "pushd", "popd"):
            self._change_directory(program, argv, state)
        elif program == "set":
            self._set(argv, state)
        elif program in ("export", "declare", "typeset", "local", "readonly"):
            for word in filter(VARIABLE.match, argv[1:]):
                name, _, value = word.partition("=")
                state.variables[name] = [value]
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
        elif program == "git":
            self._git(argv, stdin, state, depth)
        elif program in ("make", "gmake"):
            self._make(argv, stdin, state)
        else:
            self._program(program, argv, stdin, state, depth)

    def _change_directory(self, program: str, argv: list[str], state: State) -> None:
        words = [word for word in argv[1:] if word == "-" or not word.startswith("-")]
        target = "-" if program == "popd" else words[0] if words else "~" if program == "cd" else "-"
        # An unresolved $VAR keeps the directory known so far.
        if "$" in target:
            return
        path = state.previous or state.cwd if target == "-" else os.path.expanduser(target)
        path = os.path.normpath(os.path.join(state.cwd, path))
        # A failing `cd` leaves the shell where it was, and `;` runs the next command there.
        if state.host is None and not state.container and not os.path.isdir(path) and not self._creates(path):
            return
        state.previous, state.cwd = state.cwd, path

    def _creates(self, path: str) -> bool:
        """True when an earlier command of this line made the directory."""
        return any(path == made or path.startswith(made + "/") or made.startswith(path + "/")
                   for made in self._created)

    def _add_created(self, names: list[str], state: State) -> None:
        self._created.update(os.path.normpath(os.path.join(state.cwd, name)) for name in names)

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
        self._file_writes(program, argv, state)
        if program == "mkdir":
            self._add_created(positionals(argv, "-m --mode"), state)
        elif program in ("source", "."):
            self._emit(argv[1:], stdin, state)
        elif INTERPRETER.fullmatch(program):
            start = after_options(argv, "-W -X -r -I")
            if not any(word in ("-c", "-m", "-e") for word in argv[1:start]):
                self._emit(argv[start:], stdin, state)
        elif program == "su":
            for text in option_values(argv, "-c -s -g --command", ("-c", "--command")):
                self._nested(text, stdin, state.copy(), depth)
        elif program == "find":
            for index, word in enumerate(argv):
                if word in ("-exec", "-execdir", "-ok", "-okdir"):
                    self._resolve(argv[index + 1:], stdin, state.copy(), depth)

    def _shell(self, argv: list[str], stdin: Output, state: State, depth: int) -> None:
        inner = state.copy()
        start = after_options(argv, "-o -O +o +O --rcfile --init-file")
        options = argv[1:start]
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
        if start >= len(argv):
            return
        remote = State(state.cwd, host=argv[start])
        # ssh also accepts options between the host and the command.
        rest = argv[start:]
        rest = rest[after_options(rest, SSH_OPTIONS):]
        if rest:
            self._nested(" ".join(rest), stdin, remote, depth)
        elif stdin.exact:
            self._nested(stdin.text, Output(), remote, depth)

    def _container(self, argv: list[str], stdin: Output, state: State, depth: int) -> None:
        self._emit(argv, stdin, state)
        inner = argv[after_options(argv, CONTAINER_OPTIONS):]
        if inner[:1] in (["compose"], ["container"]):
            inner = inner[after_options(inner, CONTAINER_OPTIONS):]
        if inner[:1] not in (["exec"], ["run"]):
            return
        inner = inner[after_options(inner, CONTAINER_OPTIONS) + 1:]
        if "--" in inner[:3]:
            inner = inner[inner.index("--") + 1:]
        state = state.copy()
        state.container = True
        self._resolve(inner, stdin, state, depth)

    def _make(self, argv: list[str], stdin: Output, state: State) -> None:
        state = state.copy()
        for directory in option_values(argv, MAKE_OPTIONS, ("-C", "--directory")):
            state.cwd = os.path.join(state.cwd, directory)
        targets = [word for word in positionals(argv, MAKE_OPTIONS) if not VARIABLE.match(word)]
        self._emit(["make", *targets], stdin, state)

    # -- git -----------------------------------------------------------------

    def _git(self, argv: list[str], stdin: Output, state: State, depth: int) -> None:
        if depth > MAX_DEPTH:
            raise TooDeep("git aliases nest too deeply to check")
        outer, state = state, state.copy()
        start = after_options(argv, GIT_OPTIONS)
        for directory in option_values(argv[:start], GIT_OPTIONS, ("-C", "--git-dir")):
            state.cwd = os.path.join(state.cwd, directory)
        command = argv[start:]
        alias = self._alias(argv[:start], command, state)
        if alias.startswith("!"):
            # Git runs a shell alias at the top of the work tree.
            state.cwd = git_path(state.cwd, "--show-toplevel") or state.cwd
            self._nested(" ".join([alias[1:], *map(shlex.quote, command[1:])]), stdin, state, depth)
            return
        if alias:
            self._git([*argv[:start], *self._words(alias), *command[1:]], stdin, outer, depth + 1)
            return
        self._emit(["git", *command], stdin, state)
        self._add_created(created_directories(command), state)
        if command[:1] in (["switch"], ["checkout"]):
            self._switch(command, state)
        if command[:1] in (["checkout"], ["restore"], ["rm"], ["mv"]):
            for word in positionals(command):
                self._write(word, state)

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
        if "$" in target or target == "-" or "@{" in target:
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

    def _emit(self, argv: list[str], stdin: Output, state: State) -> None:
        if argv:
            self.segments.append(Segment(tuple(argv), state.cwd, state.host, stdin.text, self._branches(state)))

    def _write(self, target: str, state: State) -> None:
        if state.host is not None or not target:
            return
        path = os.path.join(state.cwd, target)
        self.writes.append(path)
        if glob.has_magic(path):
            self.writes.extend(glob.glob(path)[:MAX_GLOB_MATCHES])

    def _file_writes(self, program: str, argv: list[str], state: State) -> None:
        words = positionals(argv)
        in_place = any(re.match(r"-[a-zA-Z]*i|--in-place", word) for word in argv[1:])
        if program in WRITERS or (program in ("sed", "gsed", "perl") and in_place):
            targets = words
        elif program in COPIERS and words:
            folders = option_values(argv, "-t --target-directory", ("-t", "--target-directory"))
            sources = words if folders else words[:-1]
            targets = folders or words[-1:]
            targets = targets + [os.path.join(targets[0], os.path.basename(word)) for word in sources]
            targets += sources if program == "mv" else []
        elif program == "dd":
            targets = [word[3:] for word in words if word.startswith("of=")]
        elif program in DOWNLOADERS:
            targets = downloaded_files(program, argv)
        else:
            return
        for target in targets:
            self._write(target, state)
