# SPDX-License-Identifier: Apache-2.0
# Copyright 2024-2026 Lukasz Krzemien (biuro@softspark.eu)
# Source: https://github.com/softspark/ai-toolkit
"""What the earlier parts of a shell command line leave for the later ones.

Follows the directory and the variables through branches, loops, functions and
parts that run in a process of their own. Where it is open what ran, every
outcome is one option of `Choices`, and the line is read once per combination.
Used by _guard_shell.py and _guard_commands.py.
"""

from __future__ import annotations

import itertools
import math
from collections.abc import Hashable, Iterator, Sequence
from dataclasses import dataclass, field, replace
from typing import TypeVar

MAX_NESTED = 5000
# How often one line is read; more open branches than this are not worked out.
MAX_READINGS = 64
# States a loop body may start its next pass with, per loop.
MAX_LOOP_ENDS = 4
UNCERTAIN = -1
Option = TypeVar("Option")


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
        if len(distinct) > 1:
            self._sizes[key] = max(len(distinct), self._sizes.get(key, 0))
        return distinct[self._picked.get(key, 0) % len(distinct)]

    def readings(self) -> Iterator[None]:
        """Yield once per combination; the caller reads the whole line each time."""
        tried: set[frozenset[tuple[Hashable, int]]] = set()
        while True:
            combination = next((item for item in self._combinations() if item not in tried), None)
            if combination is None:
                return
            if len(tried) == MAX_READINGS:
                raise TooDeep("command has too many branches to check")
            tried.add(combination)
            self._picked = dict(combination)
            yield None

    def _combinations(self) -> Iterator[frozenset[tuple[Hashable, int]]]:
        keys = list(self._sizes)
        if math.prod(self._sizes.values()) <= MAX_READINGS:
            for numbers in itertools.product(*(range(self._sizes[key]) for key in keys)):
                yield frozenset((key, number) for key, number in zip(keys, numbers) if number)
            return
        # Too many to combine: the first options together, the second ones, and so
        # on, then every option on its own.
        for number in range(max(self._sizes.values())):
            yield frozenset((key, number % self._sizes[key]) for key in keys if number % self._sizes[key])
        for key in keys:
            for number in range(1, self._sizes[key]):
                yield frozenset({(key, number)})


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
    # Step of the last `cd`: None without one, UNCERTAIN when `cwd` is only a guess.
    moved_in: int | None = None
    flow: Flow = field(default_factory=Flow)
    choices: Choices = field(default_factory=Choices)

    def copy(self) -> State:
        return replace(self, variables=dict(self.variables))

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
    # or never, and zsh runs what `time` measures in a subshell.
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
    # Variables before the first command that runs only when another one succeeds or fails.
    sure: dict[str, list[str]] | None = None
    # State before the first command that runs only when another one fails.
    doubtful: Snapshot | None = None
    # State before the part after the last `||`, until the next operator.
    skipped: Snapshot | None = None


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
        # True when the last command was only an assignment, which cannot fail.
        self.assigned = False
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
        if operator in ("|", "|&"):
            self._line.part.restore(self._state)
            self._line.piped = True
            return
        if operator == "&":
            self._line.start.restore(self._state)
            self._start_line()
            return
        now = Snapshot.of(self._state)
        if self._line.piped:
            # zsh runs the last part of a pipeline itself, bash in a subshell.
            self._choose((position, "pipe"), [now, self._line.part])
        if operator in ("&&", "||"):
            if self._line.skipped:
                # `a || T=1 && b` runs b also when a succeeded.
                self._choose((position, "or"), [Snapshot.of(self._state), self._line.skipped])
            self._line.skipped = Snapshot.of(self._state) if operator == "||" else None
            if self._line.sure is None and not (self.assigned and operator == "&&"):
                self._line.sure = dict(self._state.variables)
            if self._line.doubtful is None and (operator == "||" or self._state.flow.after_or):
                self._line.doubtful = Snapshot.of(self._state)
            self._line.part, self._line.piped = Snapshot.of(self._state), False
            return
        self._end_chain(position)
        self._start_line()

    def _end_chain(self, position: int) -> None:
        """`x && T=1` may have left T alone. A `cd` after `&&` counts as done, one after `||` may not be."""
        if self._line.sure is None:
            return
        now = Snapshot.of(self._state)
        options = [now, replace(now, variables=self._line.sure)]
        if self._line.doubtful:
            options.append(self._line.doubtful)
        self._choose((position, "chain"), options)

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
        block, now = self._open[-1], Snapshot.of(self._state)
        block.ends.append(now)
        block.has_else = is_last
        if falls_through:
            self._choose((block.key, len(block.ends)), [now, block.base])
        else:
            block.base.restore(self._state)
        self._start_line()

    def close(self, kind: str) -> None:
        place = next((index for index in reversed(range(len(self._open))) if self._open[index].kind == kind), None)
        if place is None:
            return
        block = self._open[place]
        del self._open[place:]
        now = Snapshot.of(self._state)
        options = [now, *block.ends]
        if kind == "loop":
            ends = self._loop_ends(block)
            if now != block.before and now not in ends and len(ends) < MAX_LOOP_ENDS:
                ends.append(now)
                # The start of the loop was already read without this one.
                self._state.choices.pick(((self._text, (block.key, "loop"))), [block.before, *ends])
        if kind != "{" and not block.has_else:
            options.append(block.base)
        self._settle((block.key, "close"), block.prefix, options)
        if block.prefix.forked or block.prefix.negated:
            self._state.flow.new_step()
            self._state.flow.after_or = True
        self._line = block.outer
