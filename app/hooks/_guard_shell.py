# SPDX-License-Identifier: Apache-2.0
# Copyright 2024-2026 Lukasz Krzemien (biuro@softspark.eu)
# Source: https://github.com/softspark/ai-toolkit
"""Read a shell command line and list the simple commands it would run.

Nothing is executed. Quoted text, here-document bodies and commit messages stay
arguments, so a word that is only data is never reported as a command. What a
command starts through a wrapper, a nested shell, ssh or a container is
reported as its own command. Used by _project-guards.py.
"""

from __future__ import annotations

import codecs
import fnmatch
import os
import re
from collections.abc import Callable
from dataclasses import dataclass, field, replace

MAX_DEPTH = 25
MAX_NESTED = 5000
MAX_TRIM_LENGTH = 1000
MAX_FILE_BYTES = 1_000_000
UNKNOWN = "$(...)"
UNCERTAIN = -1
WORD_END = frozenset(" \t\n;|&<>()")
NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*|[0-9@*]")
# `a[0]=1 make` starts make as well.
ASSIGNMENT = re.compile(r"([A-Za-z_][A-Za-z0-9_]*)(\[[^]\s]*\])?\+?=")
REDIRECT = re.compile(r"(?:[0-9]+|&)?(?:<<<|<<-|<<|<&|<>|>>|>\||>&|<(?!\()|>(?!\())")
# Anything the shell may still change: expansions, globs, brace lists, substitutions.
EXPANDS = re.compile(r"[$`{*?\[(]")
RESERVED = frozenset("if then else elif do while until ! { } done fi esac function coproc".split())
# A command, with its assignments, may still follow these.
BEFORE_COMMAND = RESERVED | {"time", "-p", "--"}
CLOSERS = frozenset({"}", "done", "fi", "esac"})
CONDITIONS = frozenset({"if", "elif", "while", "until", "!"})
# After these words it is open whether the commands before them ran.
BRANCHES = frozenset({"else", "elif", "fi", "done", "esac"})


class TooDeep(ValueError):
    """The command nests deeper than any real command does."""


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

    def copy(self) -> State:
        return replace(self, variables=dict(self.variables))

    def is_directory_certain(self) -> bool:
        """False when an earlier `cd` may have failed, not run or gone elsewhere."""
        return self.moved_in is None or self.moved_in == self.flow.step


@dataclass(frozen=True)
class Output:
    """Text a command feeds onward; exact when it is known word for word."""

    text: str = ""
    exact: bool = True


@dataclass
class Simple:
    """One simple command as written, before wrappers are removed."""

    words: list[str] = field(default_factory=list)
    assignments: dict[str, list[str]] = field(default_factory=dict)
    writes: list[str] = field(default_factory=list)
    reads: list[str] = field(default_factory=list)
    stdin: Output = field(default_factory=Output)
    # Every assignment before the command in order, repeated names included.
    environment: list[tuple[str, str]] = field(default_factory=list)
    # False when the shell may still change a word or an assignment.
    literal: bool = True


Handler = Callable[[Simple, State, int], None]


def read_text(path: str) -> str:
    try:
        if not os.path.isfile(path):
            return ""
        with open(path, encoding="utf-8", errors="replace") as handle:
            return handle.read(MAX_FILE_BYTES)
    except OSError:
        return ""


def file_output(path: str) -> Output:
    """Content of a file; not exact when the file cannot be read in full here."""
    known = path == os.devnull or (os.access(path, os.R_OK) and os.path.isfile(path)
                                   and os.path.getsize(path) <= MAX_FILE_BYTES)
    return Output(read_text(path), known)


def join_outputs(parts: list[Output]) -> Output:
    return Output("\n".join(p.text for p in parts if p.text), all(p.exact for p in parts))


def output_of(command: Simple, cwd: str) -> Output:
    """What the command prints, as far as it can be told without running it."""
    argv = command.words
    if not argv:
        return command.stdin
    program = os.path.basename(argv[0])
    if program == "echo":
        words, escapes = argv[1:], False
        while words and re.fullmatch(r"-[neE]+", words[0]):
            escapes = escapes or "e" in words.pop(0)
        return Output(unescape(" ".join(words)) if escapes else " ".join(words))
    if program == "printf":
        return Output(printf(argv[1:]))
    if program == "which" or argv[:2] == ["command", "-v"]:
        return Output(argv[-1])
    files = [command.stdin if word == "-" else file_output(os.path.join(cwd, word))
             for word in argv[1:] if word == "-" or not word.startswith("-")]
    if program == "cat":
        return join_outputs(files or [command.stdin])
    return Output("\n".join([" ".join(argv), *(item.text for item in files), command.stdin.text]), exact=False)


def unescape(text: str) -> str:
    """Resolve the escapes echo -e and printf share, as far as they split words."""
    return re.sub(r"\\([nrt\\])", lambda match: {"n": "\n", "r": "\r", "t": "\t", "\\": "\\"}[match.group(1)], text)


def printf(words: list[str]) -> str:
    """What printf prints; width and number formatting are left out."""
    words = words[1:] if words[:1] == ["--"] else words
    if not words:
        return ""
    template = re.split(r"(%[-+ #0-9.]*[a-zA-Z%])", words[0])
    values = words[1:]
    printed: list[str] = []
    while True:
        before = len(values)
        for part in template:
            if not re.fullmatch(r"%[-+ #0-9.]*[a-zA-Z%]", part):
                printed.append(unescape(part))
            elif part.endswith("%"):
                printed.append("%")
            elif values:
                printed.append(values.pop(0))
        # The format repeats until it has used every value.
        if not values or len(values) == before:
            return "".join(printed)


def trim(value: str, operator: str, pattern: str) -> str:
    """`${value#pattern}` and its relatives `##`, `%` and `%%`."""
    cuts = range(len(value) + 1)
    if operator[0] == "#":
        for cut in reversed(cuts) if operator == "##" else cuts:
            if fnmatch.fnmatchcase(value[:cut], pattern):
                return value[cut:]
    else:
        for cut in cuts if operator == "%%" else reversed(cuts):
            if fnmatch.fnmatchcase(value[cut:], pattern):
                return value[:cut]
    return value


class ShellReader:
    """Recursive reader for one command string."""

    def __init__(self, text: str, state: State, handler: Handler, depth: int = 0) -> None:
        if depth > MAX_DEPTH:
            raise TooDeep("command nests too deeply to check")
        self.text = text
        self.state = state
        self.handler = handler
        self.depth = depth
        self.pos = 0
        self.heredocs_end = 0
        self.heredoc_line = -1
        self.line_ended = False
        self.groups = 0

    # -- lists and pipelines -------------------------------------------------

    def run(self, stdin: Output | None = None, closer: str = "") -> Output:
        """Read commands up to `closer` (or the end) and return their output."""
        outer, known = self.state.flow.enter()
        try:
            return self._list(stdin or Output(), closer)
        finally:
            self.state.flow.leave(outer, known)

    def _list(self, given: Output, closer: str) -> Output:
        feed, outputs = given, [Output()]
        after_command = False
        while self._skip_blank():
            if self.line_ended and after_command:
                self.state.flow.end_command()
                after_command = False
                feed = given
            char = self.text[self.pos]
            if char == closer:
                self.pos += 1
                break
            if char in ";&|)" and not REDIRECT.match(self.text, self.pos):
                piped = self._operator()
                feed = (outputs.pop() if outputs else given) if piped else given
                after_command = False
                continue
            if char == "(":
                self.pos += 1
                outputs.append(self._nested(feed, ")"))
            else:
                self._simple(feed, outputs)
            after_command = True
        return join_outputs(outputs)

    def _operator(self) -> bool:
        """Step over a separator; True when it is a pipe."""
        flow = self.state.flow
        operator = self.text[self.pos:self.pos + 2]
        if operator not in ("&&", "||", "|&", ";;"):
            operator = operator[:1]
        self.pos += len(operator)
        if operator == "&&":
            flow.chained = True
        elif operator == ";":
            flow.end_command()
        else:
            flow.new_step()
            flow.after_or = operator == "||"
        return operator in ("|", "|&")

    def _nested(self, stdin: Output, closer: str) -> Output:
        """Read a subshell: its directory and variables do not leak out."""
        self.depth += 1
        if self.depth > MAX_DEPTH:
            raise TooDeep("command nests too deeply to check")
        outer, self.state = self.state, self.state.copy()
        try:
            return self.run(stdin, closer)
        finally:
            self.state = outer
            self.depth -= 1

    def _skip_blank(self) -> bool:
        """Move to the next command; False at the end of the text."""
        self.line_ended = False
        while self.pos < len(self.text):
            char = self.text[self.pos]
            if char == "\n":
                self._newline()
                self.line_ended = True
            elif char in " \t\r":
                self.pos += 1
            elif self.text.startswith("\\\n", self.pos):
                self.pos += 2
            elif char == "#":
                self._comment()
            else:
                return True
        return False

    def _comment(self) -> None:
        end = self.text.find("\n", self.pos)
        self.pos = len(self.text) if end < 0 else end

    def _newline(self) -> None:
        """Step over a line end and the here-document bodies below it."""
        if self.pos == self.heredoc_line:
            self.pos = self.heredocs_end
            self.heredoc_line = -1
        else:
            self.pos += 1

    # -- simple commands -----------------------------------------------------

    def _simple(self, feed: Output, outputs: list[Output]) -> None:
        command = Simple(stdin=feed)
        while self.pos < len(self.text):
            char = self.text[self.pos]
            redirect = REDIRECT.match(self.text, self.pos)
            if redirect:
                self.pos = redirect.end()
                self._redirect(redirect.group().lstrip("0123456789"), command)
            elif char in " \t\r":
                self.pos += 1
            elif self.text.startswith("\\\n", self.pos):
                self.pos += 2
            elif char in "\n;|&)":
                break
            elif char == "#":
                self._comment()
            elif char == "(":
                # `name()` starts a function body, which is read as commands.
                # It may run later or never, so `set -e` proves nothing from here.
                self.state.flow.errexit = False
                self.pos += 1
                command.words.clear()
                break
            else:
                self._argument(command)
        self._finish(command, outputs)

    def _argument(self, command: Simple) -> None:
        start = self.pos
        assignment = ASSIGNMENT.match(self.text, self.pos)
        # An array after a keyword is read as commands by _simple, which finds what it holds.
        if assignment and (not command.words or (BEFORE_COMMAND.issuperset(command.words)
                                                 and not self.text.startswith("(", assignment.end()))):
            if assignment.group(2):
                # One element says nothing certain about the array, only its substitutions run.
                self._word()
                command.literal = False
                return
            self.pos = assignment.end()
            if self.text.startswith("(", self.pos):
                self.pos += 1
                values = self._array()
            else:
                values = [" ".join(self._word())]
            command.assignments[assignment.group(1)] = values
            command.environment.append((assignment.group(1), " ".join(values)))
            if assignment.group().endswith("+="):
                command.literal = False
        else:
            command.words.extend(self._word())
        if EXPANDS.search(self.text, start, self.pos):
            command.literal = False

    def _array(self) -> list[str]:
        values: list[str] = []
        while self._skip_blank():
            if self.text[self.pos] in ";|&<>()":
                self.pos += 1
                break
            values.extend(self._word())
        return values

    def _redirect(self, operator: str, command: Simple) -> None:
        while self.text[self.pos:self.pos + 1] in (" ", "\t"):
            self.pos += 1
        if operator in ("<<", "<<-"):
            command.stdin = self._heredoc(operator == "<<-")
            return
        target = " ".join(self._word())
        if operator == "<<<":
            command.stdin = Output(target)
        elif operator == "<":
            command.reads.append(target)
            command.stdin = file_output(os.path.join(self.state.cwd, target))
        elif operator != "<&" and not re.fullmatch(r"[0-9]+-?|-", target):
            command.writes.append(target)

    def _heredoc(self, strip_tabs: bool) -> Output:
        delimiter, quoted = self._delimiter()
        if self.heredoc_line < self.pos:
            self.heredoc_line = self.text.find("\n", self.pos)
            self.heredocs_end = self.heredoc_line + 1
        if self.heredoc_line < 0:
            return Output()
        body: list[str] = []
        cursor = self.heredocs_end
        while cursor < len(self.text):
            end = self.text.find("\n", cursor)
            end = len(self.text) if end < 0 else end
            line = self.text[cursor:end]
            cursor = min(end + 1, len(self.text))
            line = line.lstrip("\t") if strip_tabs else line
            if line == delimiter:
                break
            body.append(line)
        self.heredocs_end = cursor
        text = "\n".join(body)
        return Output(text if quoted else self._expand_text(text))

    def _delimiter(self) -> tuple[str, bool]:
        """Read a here-document delimiter: quotes are removed, nothing expands."""
        delimiter, quoted = "", False
        while self.pos < len(self.text) and self.text[self.pos] not in WORD_END:
            char = self.text[self.pos]
            if char in "'\"":
                delimiter, quoted = delimiter + self._until(char), True
            elif char == "\\":
                delimiter, quoted = delimiter + self.text[self.pos + 1:self.pos + 2], True
                self.pos += 2
            else:
                delimiter += char
                self.pos += 1
        return delimiter, quoted

    def _expand_text(self, text: str) -> str:
        """Expand an unquoted here-document body; its $(...) parts do run."""
        reader = ShellReader(text, self.state, self.handler, self.depth + 1)
        return " ".join(reader._double_quoted(closer=""))

    def _finish(self, command: Simple, outputs: list[Output]) -> None:
        flow = self.state.flow
        after_keyword = False
        while command.words and command.words[0] in RESERVED:
            after_keyword = True
            word = command.words.pop(0)
            if word == "{":
                self.groups += 1
            elif word == "}":
                self.groups -= 1
            if word in CLOSERS:
                # `{ a; b; } | c` feeds everything the block printed to c.
                outputs[:] = [join_outputs(outputs)]
            if word in BRANCHES:
                flow.new_step()
            if word in CONDITIONS:
                # `set -e` does not stop the script when a condition fails.
                flow.chained = True
            if word == "!":
                # `! cd x && make` runs make only when the `cd` failed.
                flow.after_or = True
        # A group may be a function body, which runs later, elsewhere or never.
        if self.groups:
            command.literal = False
        words = command.words
        if words[:1] in (["for"], ["select"]) and len(words) > 1:
            # One pass over every value is enough to see each command.
            self.state.variables[words[1]] = words[3:]
            return
        if not words:
            # After a keyword it may not have run, so an earlier value stays the known one.
            if not after_keyword:
                self.state.variables.update(command.assignments)
            if not command.writes and not command.reads:
                return
        cwd = self.state.cwd
        self.handler(command, self.state, self.depth)
        if words:
            outputs.append(output_of(command, cwd))

    # -- words ---------------------------------------------------------------

    def _word(self) -> list[str]:
        """Read one word; unquoted expansions may turn it into several."""
        fields, empty = [""], True
        while self.pos < len(self.text):
            char = self.text[self.pos]
            if char in WORD_END:
                if char in "<>" and self.text.startswith("(", self.pos + 1):
                    self.pos += 2
                    self._nested(Output(), ")")
                    fields[-1] += UNKNOWN
                    empty = False
                    continue
                break
            before = self.pos
            if char == "\\":
                fields[-1] += self.text[self.pos + 1:self.pos + 2].replace("\n", "")
                self.pos += 2
            elif char == "'":
                fields[-1] += self._until("'")
            elif self.text.startswith("$'", self.pos):
                fields[-1] += self._ansi_c()
            elif char == '"' or self.text.startswith('$"', self.pos):
                self.pos += 1 if char == '"' else 2
                self._append(fields, self._double_quoted())
            elif char in "$`":
                values = self._expansion()
                split = [part for value in values for part in value.split()]
                self._append(fields, split or [""])
                empty = empty and not split
                continue
            else:
                fields[-1] += char
                self.pos += 1
            empty = empty and self.pos == before
        if fields == [""] and empty:
            return []
        if fields[0] == "~" or fields[0].startswith("~/"):
            fields[0] = os.path.expanduser("~") + fields[0][1:]
        return fields

    @staticmethod
    def _append(fields: list[str], values: list[str]) -> None:
        fields[-1] += values[0] if values else ""
        fields.extend(values[1:])

    def _until(self, quote: str) -> str:
        start = self.pos + 1
        end = self.text.find(quote, start)
        end = len(self.text) if end < 0 else end
        self.pos = end + 1
        return self.text[start:end]

    def _ansi_c(self) -> str:
        match = re.compile(r"\$'((?:[^'\\]|\\.)*)'?", re.DOTALL).match(self.text, self.pos)
        if match is None:
            self.pos += 2
            return ""
        self.pos = match.end()
        return codecs.decode(match.group(1).encode("latin-1", "backslashreplace"), "unicode_escape", "replace")

    def _double_quoted(self, closer: str = '"') -> list[str]:
        fields = [""]
        while self.pos < len(self.text):
            char = self.text[self.pos]
            if char == closer:
                self.pos += 1
                break
            if char == "\\":
                following = self.text[self.pos + 1:self.pos + 2]
                if following != "\n":
                    fields[-1] += following if following in '$`"\\' else char + following
                self.pos += 2
            elif char in "$`":
                self._append(fields, self._expansion())
            else:
                fields[-1] += char
                self.pos += 1
        return fields

    def _expansion(self) -> list[str]:
        """Read `$...` or a backtick part and return the words it stands for."""
        text = self.text
        if text[self.pos] == "`":
            match = re.compile(r"`((?:[^`\\]|\\.)*)`?", re.DOTALL).match(text, self.pos)
            source = match.group(1) if match else ""
            self.pos = match.end() if match else self.pos + 1
            inner = re.sub(r"\\([`$\\])", r"\1", source)
            reader = ShellReader(inner, self.state.copy(), self.handler, self.depth + 1)
            return self._known(reader.run())
        if text.startswith("$((", self.pos):
            return self._arithmetic()
        if text.startswith("$(", self.pos):
            self.pos += 2
            return self._known(self._nested(Output(), ")"))
        if text.startswith("${", self.pos):
            return self._braced()
        name = NAME.match(text, self.pos + 1)
        if name is None:
            self.pos += 1
            return ["$"]
        self.pos = name.end()
        return self._lookup(name.group()) or ["$" + name.group()]

    @staticmethod
    def _known(output: Output) -> list[str]:
        return [output.text if output.exact and output.text else UNKNOWN]

    def _arithmetic(self) -> list[str]:
        """Read `$((...))`; commands inside it run, its value is not needed."""
        start = self.pos
        self.pos += 3
        depth = 0
        while self.pos < len(self.text):
            char = self.text[self.pos]
            if char in "$`":
                self._expansion()
                continue
            if char == ")" and depth == 0:
                if self.text.startswith("))", self.pos):
                    self.pos += 2
                    break
                # `$((a) | b)` is a command substitution that starts a subshell.
                self.pos = start + 2
                return self._known(self._nested(Output(), ")"))
            depth += {"(": 1, ")": -1}.get(char, 0)
            self.pos += 1
        return ["0"]

    def _braced(self) -> list[str]:
        start = self.pos
        name = NAME.match(self.text, start + 2)
        self.pos = name.end() if name else start + 2
        rest = " ".join(self._double_quoted(closer="}"))
        unknown = self.text[start:self.pos]
        if name is None:
            return [unknown]
        return self._parameter(self._lookup(name.group()), rest, unknown)

    @staticmethod
    def _parameter(values: list[str] | None, rest: str, unknown: str) -> list[str]:
        """Apply what follows the name in `${name...}`."""
        if rest in ("", "[@]", "[*]"):
            return values or [unknown]
        index = re.fullmatch(r"\[([0-9]+)\]", rest)
        if index and values is not None:
            return values[int(index.group(1)):][:1] or [""]
        operator = re.match(r":?[-=+?]|##?|%%?", rest)
        if operator is None:
            return [unknown]
        word = rest[operator.end():]
        sign = operator.group()
        is_empty = values is None or (sign[0] == ":" and not any(values))
        if sign[-1] in "-=":
            return [word] if is_empty else values or [""]
        if sign[-1] == "+":
            return [""] if values is not None and is_empty else [word]
        if values is None or sign[-1] == "?" or any(len(value) > MAX_TRIM_LENGTH for value in values):
            return values or [unknown]
        return [trim(value, sign, word) for value in values]

    def _lookup(self, name: str) -> list[str] | None:
        if name in self.state.variables:
            return self.state.variables[name] or [""]
        known = {"PWD": self.state.cwd, "HOME": os.path.expanduser("~")}
        return [known[name]] if name in known else None
