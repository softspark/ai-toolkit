# SPDX-License-Identifier: Apache-2.0
# Copyright 2024-2026 Lukasz Krzemien (biuro@softspark.eu)
# Source: https://github.com/softspark/ai-toolkit
"""What the earlier parts of a shell command line leave for the later ones.

Follows the directory and the variables through branches, loops, functions and
parts that run in a process of their own. Where it is open what ran, every
outcome is one option of `Choices`, and the line is read once per combination.
What is not worth following becomes `UNSURE`, which every rule takes as a match.
Used by _guard_shell.py and _guard_commands.py.
"""

from __future__ import annotations

import itertools
import math
from collections.abc import Hashable, Iterator, Sequence
from dataclasses import dataclass, field, replace
from typing import TypeVar

MAX_NESTED = 5000
# A line that may run in more ways than this is refused, not checked in part.
MAX_READINGS = 256
# After this many different passes of a loop, what they change is UNSURE.
MAX_LOOP_ENDS = 4
# Stands for text only the shell knows; a private character no real command has.
UNSURE = "\ue000"
# These stand in front of text the shell replaces with something the guard cannot tell:
# with PART it stays inside one word, with WORDS it may become any number of them.
PART = "\ue001"
WORDS = "\ue002"
MARKS = PART + WORDS
_UNMARKED = str.maketrans("", "", MARKS)
_AS_WORDS = str.maketrans(PART, WORDS)
_AS_PART = str.maketrans(WORDS, PART)
# Added to a name in `State.variables`, tells that it is an array.
ARRAY = "["
UNCERTAIN = -1
TOO_MANY_WAYS = "command may run in too many ways to check"
Option = TypeVar("Option")


def is_open(text: str) -> bool:
    """True when the shell replaces a part of the text with something the guard cannot tell."""
    return PART in text or WORDS in text


def plain(text: str) -> str:
    """The text as written, without marks."""
    return text.translate(_UNMARKED) if is_open(text) else text


def split_later(text: str) -> str:
    """A value used without quotes, which may become several words."""
    return text.translate(_AS_WORDS)


class TooDeep(ValueError):
    """The command nests deeper than any real command does."""


class Choices:
    """Picks one option wherever the line may go several ways, other ones in each reading."""

    def __init__(self) -> None:
        self._picked: dict[Hashable, int] = {}
        self._sizes: dict[Hashable, int] = {}
        self.loop_ends: dict[Hashable, list[Snapshot]] = {}

    def pick(self, key: Hashable, options: Sequence[Option]) -> Option:
        distinct: list[Option] = []
        for option in options:
            if option not in distinct:
                distinct.append(option)
            if len(distinct) > MAX_READINGS:
                raise TooDeep(TOO_MANY_WAYS)
        if len(distinct) > self._sizes.get(key, 1):
            self._sizes[key] = len(distinct)
            if math.prod(self._sizes.values()) > MAX_READINGS:
                # Some of the ways only would leave the others unchecked.
                raise TooDeep(TOO_MANY_WAYS)
        return distinct[self._picked.get(key, 0) % len(distinct)]

    def readings(self) -> Iterator[None]:
        """Yield once per combination; the caller reads the whole line each time."""
        tried: set[frozenset[tuple[Hashable, int]]] = set()
        while True:
            combination = next((item for item in self._combinations() if item not in tried), None)
            if combination is None:
                return
            tried.add(combination)
            self._picked = dict(combination)
            yield None

    def _combinations(self) -> Iterator[frozenset[tuple[Hashable, int]]]:
        keys = list(self._sizes)
        for numbers in itertools.product(*(range(self._sizes[key]) for key in keys)):
            yield frozenset((key, number) for key, number in zip(keys, numbers) if number)


@dataclass
class Flow:
    """Tells which earlier commands must have succeeded for this one to run.

    Commands joined by `&&` share a step. Any other separator starts a new one,
    unless `set -e` ends the script when a lone command fails.
    """

    step: int = 0
    last: int = 0
    chained: bool = False
    after_or: bool = False
    errexit: bool = False
    nested: int = 0
    # Branch a switch left behind, valid only within the step it ran in.
    certain: dict[str, tuple[int, str | None]] = field(default_factory=dict)

    def new_step(self) -> None:
        self.last += 1
        self.step = self.last
        self.chained = self.after_or = False

    def end_command(self) -> None:
        if not self.errexit or self.chained or self.after_or:
            self.new_step()

    def enter(self) -> tuple[Flow, dict[str, tuple[int, str | None]]]:
        """Start a nested list; it sees what is certain in the outer step."""
        self.nested += 1
        if self.nested > MAX_NESTED:
            raise TooDeep("command has too many nested parts to check")
        outer = replace(self)
        self.new_step()
        self.errexit = False
        known = {key: (self.step, branch) for key, (step, branch) in self.certain.items() if step == outer.step}
        self.certain = dict(known)
        return outer, known

    def leave(self, outer: Flow, known: dict[str, tuple[int, str | None]]) -> None:
        """Continue the outer step with the switches the nested list ended on."""
        certain = dict(outer.certain)
        for key, entry in self.certain.items():
            if entry is known.get(key):
                continue
            if entry[0] == self.step and not outer.after_or:
                certain[key] = (outer.step, entry[1])
            else:
                certain.pop(key, None)
        self.step, self.chained, self.after_or = outer.step, outer.chained, outer.after_or
        self.errexit, self.certain = outer.errexit, certain


@dataclass
class State:
    """What earlier parts of the command line changed for the later ones."""

    cwd: str
    variables: dict[str, list[str]] = field(default_factory=dict)
    host: str | None = None
    # Container or compose service; its directories are not the ones on this disk.
    container: str | None = None
    previous: str = ""
    # GIT_DIR in the environment of the command as written, empty when it has none.
    git_dir: str = ""
    # Step of the last `cd`: None without one, UNCERTAIN when `cwd` is only a guess.
    moved_in: int | None = None
    flow: Flow = field(default_factory=Flow)
    choices: Choices = field(default_factory=Choices)
    # True after a command that may have failed to change this state, until its line has counted both outcomes.
    may_have_failed: bool = False

    def copy(self) -> State:
        return replace(self, variables=dict(self.variables))

    def set_array(self, name: str, values: list[str] | None) -> None:
        """Remember an array; None when one of its elements changed and the rest is not followed."""
        self.variables[name] = [UNSURE] if values is None else values
        self.variables[name + ARRAY] = []

    def set_scalar(self, name: str, values: list[str]) -> None:
        """Assign to a name; bash changes one element when it is an array, zsh all of it."""
        # The shell splits no value here, only where it is used without quotes.
        self.variables[name] = ([UNSURE] if name + ARRAY in self.variables
                                else [value.translate(_AS_PART) for value in values])

    def append(self, name: str, value: str) -> None:
        """`name+=value`; what a name held that this line did not set is not known."""
        self.set_scalar(name, [before + value for before in self.variables.get(name) or [PART]])

    def is_directory_certain(self) -> bool:
        """False when an earlier `cd` may have failed, not run or gone elsewhere."""
        return self.moved_in is None or self.moved_in == self.flow.step


@dataclass(frozen=True)
class Snapshot:
    """The parts of a State that a subprocess or a skipped branch leaves alone."""

    cwd: str
    previous: str
    moved_in: int | None
    errexit: bool
    variables: dict[str, list[str]]

    @classmethod
    def of(cls, state: State) -> Snapshot:
        return cls(state.cwd, state.previous, state.moved_in, state.flow.errexit, dict(state.variables))

    def restore(self, state: State) -> None:
        state.cwd, state.previous, state.moved_in = self.cwd, self.previous, self.moved_in
        state.flow.errexit, state.variables = self.errexit, dict(self.variables)


@dataclass
class Prefix:
    """What stands before a command or block and decides whether its effects last."""

    # `!`: what follows `&&` runs when it failed.
    negated: bool = False
    function: bool = False
    # State from before a part that may leave it alone: a function body runs later
    # or never, zsh runs what `time` measures in a subshell, and `! cd x && y` runs
    # y where it was.
    maybe: Snapshot | None = None
    # State of the shell that starts a coprocess, which does not see its changes.
    forked: Snapshot | None = None


@dataclass
class Line:
    """The list of commands being read, up to the next `;`, `&` or line end."""

    start: Snapshot
    # Start of the current pipeline part.
    part: Snapshot
    piped: bool = False
    # The last `&&` or `||`, and the states the chain up to it may have succeeded and failed with.
    operator: str = ""
    passed: list[Snapshot] = field(default_factory=list)
    failed: list[Snapshot] = field(default_factory=list)


@dataclass
class Block:
    kind: str
    key: Hashable
    outer: Line
    prefix: Prefix
    before: Snapshot
    # State a branch starts with, and the states the finished branches ended with.
    base: Snapshot
    ends: list[Snapshot] = field(default_factory=list)
    has_else: bool = False


class Blocks:
    """The open `if`, loop, `case` and `{` blocks of one list, and what they do to its state."""

    def __init__(self, state: State, text: str) -> None:
        self._state = state
        self._text = text
        self._open: list[Block] = []
        self.prefix = Prefix()
        # True when the last command was only an assignment that cannot fail.
        self.assigned = False
        # True after `exit` or a finished `case` branch: nothing below continues from there.
        self.left = False
        # State from before the block that ended last, for a redirection behind it.
        self.before_closed: Snapshot | None = None
        self._start_line()

    def in_case(self) -> bool:
        return bool(self._open) and self._open[-1].kind == "case"

    def in_group(self) -> bool:
        """True inside `{ ... }` and function bodies."""
        return any(block.kind == "{" or block.prefix.function for block in self._open)

    def take_prefix(self) -> Prefix:
        prefix, self.prefix = self.prefix, Prefix()
        return prefix

    def _start_line(self) -> None:
        now = Snapshot.of(self._state)
        self._line = Line(now, now)

    def _choose(self, key: Hashable, options: list[Snapshot]) -> None:
        self._state.choices.pick((self._text, key), options).restore(self._state)

    def _reached(self) -> list[Snapshot]:
        """The current state, unless the shell has left it with `exit`."""
        return [] if self.left else [Snapshot.of(self._state)]

    def _settle(self, key: Hashable, prefix: Prefix, options: list[Snapshot]) -> None:
        """Leave what a finished command or block changed, as far as its prefix lets it."""
        if prefix.maybe:
            options = [*options, prefix.maybe]
        self._choose(key, [prefix.forked] if prefix.forked else options)

    def end_command(self, prefix: Prefix, position: int) -> None:
        if prefix.forked or prefix.maybe:
            self._settle((position, "command"), prefix, [Snapshot.of(self._state)])

    # -- separators ----------------------------------------------------------

    def separator(self, operator: str, position: int) -> None:
        """Settle what the commands before an operator or a line end changed."""
        line = self._line
        if operator in ("|", "|&"):
            self.left = False
            line.part.restore(self._state)
            line.piped = True
            return
        if operator == "&":
            self.left = False
            # bash runs the whole chain in the background, zsh only its last part.
            self._choose((position, "background"), [line.start, line.part, *line.passed, *line.failed])
            self._start_line()
            return
        if line.piped:
            # zsh runs the last part of a pipeline itself, bash in a subshell.
            self._choose((position, "pipe"), [Snapshot.of(self._state), line.part])
            line.piped = False
        if operator in ("&&", "||"):
            self._end_part()
            # A `cd` that failed left the shell where the chain began.
            options = line.passed if operator == "&&" else [*line.failed, line.start]
            if options:
                self._choose((position, "part"), options)
            line.operator, line.part = operator, Snapshot.of(self._state)
            return
        if line.operator or self._state.may_have_failed:
            self._end_part()
            self._choose((position, "chain"), [*line.passed, *line.failed] or [Snapshot.of(self._state)])
        self._start_line()

    def _end_part(self) -> None:
        """Sort the state after one part of a chain by whether the chain goes on from it."""
        line, reached = self._line, self._reached()
        fails = [] if self.assigned else reached
        if self._state.may_have_failed:
            fails, self._state.may_have_failed = [*fails, line.part], False
        if line.operator == "&&":
            line.passed, line.failed = reached, [*line.failed, *fails]
        elif line.operator == "||":
            line.passed, line.failed = [*line.passed, *reached], fails
        else:
            line.passed, line.failed = reached, fails
        self.left = False

    # -- blocks --------------------------------------------------------------

    def open(self, kind: str, position: int) -> None:
        now = Snapshot.of(self._state)
        block = Block(kind, position, self._line, self.take_prefix(), now, now)
        self._open.append(block)
        if kind == "loop":
            # A later pass sees what the one before it changed.
            self._choose((position, "loop"), [now, *self._loop_ends(block)])
        self._start_line()

    def _loop_ends(self, block: Block) -> list[Snapshot]:
        return self._state.choices.loop_ends.setdefault((self._text, block.key), [])

    def body(self) -> None:
        """`then` and `do`: the condition ran, the commands below may not."""
        if self._open:
            self._open[-1].base = Snapshot.of(self._state)
        self._start_line()

    def next_branch(self, is_last: bool = False, falls_through: bool = False) -> None:
        """`elif`, `else` and `;;`: start again from the state before the finished branch."""
        if not self._open:
            return
        block, reached = self._open[-1], self._reached()
        block.ends += reached
        self.left = False
        if is_last:
            block.has_else = True
        if falls_through:
            self._choose((self._state.flow.step, "next"), [*reached, block.base])
        else:
            block.base.restore(self._state)
        self._start_line()

    def close(self, kind: str) -> None:
        place = next((index for index in reversed(range(len(self._open))) if self._open[index].kind == kind), None)
        if place is None:
            return
        block = self._open[place]
        del self._open[place:]
        reached = self._reached()
        options = [*reached, *block.ends]
        if kind == "loop":
            self._end_loop(block, reached)
        if kind != "{" and not block.has_else:
            options.append(block.base)
        if options or block.prefix.maybe or block.prefix.forked:
            self.left = False
        else:
            options = [Snapshot.of(self._state)]
        self._settle((block.key, "close"), block.prefix, options)
        if block.prefix.forked or block.prefix.negated:
            self._state.flow.new_step()
            self._state.flow.after_or = True
        self._line = block.outer
        self.before_closed = block.before

    def redirected(self, position: int) -> None:
        """`{ ...; } < file`: without the file the block did not run."""
        if self.before_closed:
            self._choose((position, "redirect"), [Snapshot.of(self._state), self.before_closed])

    def _end_loop(self, block: Block, reached: list[Snapshot]) -> None:
        ends = self._loop_ends(block)
        new = [end for end in reached if end != block.before and end not in ends]
        if not new:
            return
        if len(ends) >= MAX_LOOP_ENDS:
            new = [self._blurred([block.before, *ends, *new])]
            if new[0] in ends:
                return
        ends += new
        # The start of the loop was already read without this one.
        self._state.choices.pick((self._text, (block.key, "loop")), [block.before, *ends])

    @staticmethod
    def _blurred(states: list[Snapshot]) -> Snapshot:
        """One state for all: every variable they disagree on is UNSURE."""
        first = states[0]
        if any((state.cwd, state.previous) != (first.cwd, first.previous) for state in states):
            raise TooDeep("command has a loop that keeps changing the directory")
        names = dict.fromkeys(name for state in states for name in state.variables)
        variables = {name: first.variables[name] if all(state.variables.get(name) == first.variables.get(name)
                                                        for state in states) else [UNSURE] for name in names}
        return replace(first, moved_in=UNCERTAIN, errexit=False, variables=variables)

    def matched(self, is_any: bool) -> None:
        """A `case` branch starts; with the pattern `*` one of the branches always runs."""
        self.left = False
        self._open[-1].has_else = self._open[-1].has_else or is_any
