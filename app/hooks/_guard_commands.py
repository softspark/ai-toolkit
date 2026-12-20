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
import subprocess
from dataclasses import dataclass

from _guard_shell import Output, ShellReader, Simple, State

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
NEW_BRANCH_OPTIONS = ("-c", "-C", "-b", "-B", "--create", "--force-create", "--orphan")
# Git ignores aliases for its own commands; these need no lookup.
GIT_COMMON = frozenset("add branch checkout commit diff fetch log merge push show status switch".split())
WRITERS = frozenset("rm unlink shred truncate touch tee ed ex vi vim nano emacs patch".split())
COPIERS = frozenset("cp mv install ln rsync scp".split())


@dataclass(frozen=True)
class Segment:
    """One program start: what runs, where, and what it reads."""

    argv: tuple[str, ...]
    cwd: str
    host: str | None
    stdin: str
    branch: str | None = None


@functools.lru_cache(maxsize=None)
def git_output(cwd: str, *args: str) -> str | None:
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    try:
        result = subprocess.run(["git", "-C", cwd, *args], capture_output=True, text=True,
                                timeout=GIT_TIMEOUT_SECONDS, env=env, check=False)
    except (OSError, ValueError, subprocess.SubprocessError):
        return None
    return result.stdout.strip() if result.returncode == 0 else None


def git_path(cwd: str, flag: str) -> str | None:
    value = git_output(cwd, "rev-parse", flag)
    return os.path.realpath(os.path.join(cwd, value)) if value else None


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


def push_destinations(segment: Segment) -> list[str | None]:
    """Remote branches a `git push` writes; "*" is every one, None an unknown one."""
    words = list(segment.argv[1:])
    if any(word in ("--all", "--branches", "--mirror") for word in words):
        return ["*"]
    refspecs = positionals(words, PUSH_OPTIONS)
    if not option_values(words, PUSH_OPTIONS, ("--repo",)):
        refspecs = refspecs[1:]
    if not refspecs:
        configured = None if segment.host else git_output(
            segment.cwd, "rev-parse", "--abbrev-ref", "@{push}")
        return [segment.branch, *([configured.partition("/")[2]] if configured else [])]
    destinations: list[str | None] = []
    for refspec in refspecs:
        target = refspec.lstrip("+").rpartition(":")[2]
        if target in ("HEAD", "@"):
            destinations.append(segment.branch)
        else:
            destinations.append(target.removeprefix("refs/").removeprefix("heads/") or "*")
    return destinations


class CommandResolver:
    """Turns a command line into the program starts and file writes it stands for."""

    def __init__(self, cwd: str) -> None:
        self.segments: list[Segment] = []
        self.writes: list[str] = []
        self._cwd = cwd
        self._branches: dict[str, str] = {}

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
            for index, word in enumerate(head):
                if word in ("-S", "--split-string"):
                    self._nested(" ".join(argv[index + 1:]), stdin, state.copy(), depth)
        rest = argv[start + WRAPPER_POSITIONALS.get(program, 0):]
        while rest and VARIABLE.match(rest[0]):
            rest = rest[1:]
        if program == "xargs" and rest:
            rest = rest + stdin.text.split()
        return rest, state

    # -- programs ------------------------------------------------------------

    def _dispatch(self, program: str, argv: list[str], stdin: Output, state: State, depth: int) -> None:
        if program in ("cd", "pushd"):
            target = next((word for word in argv[1:] if not word.startswith("-")), "~")
            # An unresolved $VAR keeps the directory known so far.
            if "$" not in target:
                state.cwd = os.path.normpath(os.path.join(state.cwd, os.path.expanduser(target)))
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

    def _program(self, program: str, argv: list[str], stdin: Output, state: State, depth: int) -> None:
        self._emit(argv, stdin, state)
        self._file_writes(program, argv, state)
        if program in ("source", "."):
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
        self._resolve(inner, stdin, state.copy(), depth)

    def _make(self, argv: list[str], stdin: Output, state: State) -> None:
        state = state.copy()
        for directory in option_values(argv, MAKE_OPTIONS, ("-C", "--directory")):
            state.cwd = os.path.join(state.cwd, directory)
        targets = [word for word in positionals(argv, MAKE_OPTIONS) if not VARIABLE.match(word)]
        self._emit(["make", *targets], stdin, state)

    # -- git -----------------------------------------------------------------

    def _git(self, argv: list[str], stdin: Output, state: State, depth: int) -> None:
        state = state.copy()
        start = after_options(argv, GIT_OPTIONS)
        for directory in option_values(argv[:start], GIT_OPTIONS, ("-C", "--git-dir")):
            state.cwd = os.path.join(state.cwd, directory)
        command = argv[start:]
        alias = self._alias(argv[:start], command, state)
        if alias.startswith("!"):
            self._nested(" ".join([alias[1:], *command[1:]]), stdin, state, depth)
            return
        command = alias.split() + command[1:] if alias else command
        self._emit(["git", *command], stdin, state)
        if command[:1] in (["switch"], ["checkout"]):
            self._switch(command, state)
        if command[:1] in (["checkout"], ["restore"], ["rm"], ["mv"]):
            for word in positionals(command):
                self._write(word, state)

    @staticmethod
    def _alias(options: list[str], command: list[str], state: State) -> str:
        """What a git alias stands for, empty when the subcommand is none."""
        if not command or command[0] in GIT_COMMON or state.host is not None:
            return ""
        name = f"alias.{command[0]}"
        inline = [value.partition("=")[2] for value in option_values(options, GIT_OPTIONS, ("-c",))
                  if value.partition("=")[0] == name]
        return (inline[-1] if inline else git_output(state.cwd, "config", "--get", name)) or ""

    def _switch(self, command: list[str], state: State) -> None:
        """Remember a branch switch: later commands in the line see that branch."""
        if state.host is not None or "--" in command:
            return
        created = option_values(command, " ".join(NEW_BRANCH_OPTIONS), NEW_BRANCH_OPTIONS)
        names = positionals(command, "--conflict")
        target = created[0] if created else names[0] if len(names) == 1 else ""
        known = bool(created) or bool(target and (
            git_output(state.cwd, "rev-parse", "--verify", "--quiet", "refs/heads/" + target)
            or git_output(state.cwd, "for-each-ref", "refs/remotes/*/" + target)))
        top = git_path(state.cwd, "--show-toplevel")
        if known and top:
            self._branches[top] = target

    # -- results -------------------------------------------------------------

    def _emit(self, argv: list[str], stdin: Output, state: State) -> None:
        if not argv:
            return
        branch = None
        if argv[0] == "git" and state.host is None:
            top = git_path(state.cwd, "--show-toplevel") or ""
            branch = self._branches.get(top) or git_output(
                state.cwd, "symbolic-ref", "--quiet", "--short", "HEAD")
        self.segments.append(Segment(tuple(argv), state.cwd, state.host, stdin.text, branch))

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
        elif program in ("curl", "wget", "sort"):
            targets = [word.partition("=")[2] for word in argv if word.startswith("--output")]
            targets += [value for option, value in zip(argv, argv[1:])
                        if re.fullmatch(r"-[a-zA-Z]*[oO]|--output(-document)?", option)]
        else:
            return
        for target in targets:
            self._write(target, state)
