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
import os
import re
from collections.abc import Callable
from dataclasses import dataclass, field

MAX_DEPTH = 25
MAX_FILE_BYTES = 1_000_000
UNKNOWN = "$(...)"
WORD_END = frozenset(" \t\n;|&<>()")
NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*|[0-9@*]")
ASSIGNMENT = re.compile(r"([A-Za-z_][A-Za-z0-9_]*)\+?=")
REDIRECT = re.compile(r"(?:[0-9]+|&)?(?:<<<|<<-|<<|<&|<>|>>|>\||>&|<(?!\()|>(?!\())")
RESERVED = frozenset("if then else elif do while until ! { } done fi esac function coproc".split())
CLOSERS = frozenset({"}", "done", "fi", "esac"})


class TooDeep(ValueError):
    """The command nests deeper than any real command does."""


@dataclass
class State:
    """What earlier parts of the command line changed for the later ones."""

    cwd: str
    variables: dict[str, list[str]] = field(default_factory=dict)
    host: str | None = None

    def copy(self) -> State:
        return State(self.cwd, dict(self.variables), self.host)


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
    stdin: Output = field(default_factory=Output)


Handler = Callable[[Simple, State, int], None]


def read_text(path: str) -> str:
    try:
        if not os.path.isfile(path):
            return ""
        with open(path, encoding="utf-8", errors="replace") as handle:
            return handle.read(MAX_FILE_BYTES)
    except OSError:
        return ""


def join_outputs(parts: list[Output]) -> Output:
    return Output("\n".join(p.text for p in parts if p.text), all(p.exact for p in parts))


def output_of(command: Simple, cwd: str) -> Output:
    """What the command prints, as far as it can be told without running it."""
    argv = command.words
    if not argv:
        return command.stdin
    program = os.path.basename(argv[0])
    if program in ("echo", "printf"):
        words = argv[1:]
        while words and re.fullmatch(r"-[neE]+", words[0]):
            words = words[1:]
        return Output(" ".join(words))
    if program == "which" or argv[:2] == ["command", "-v"]:
        return Output(argv[-1])
    files = [read_text(os.path.join(cwd, word)) for word in argv[1:] if not word.startswith("-")]
    if program == "cat":
        return join_outputs([Output(text) for text in files] or [command.stdin])
    return Output("\n".join([" ".join(argv), *files, command.stdin.text]), exact=False)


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

    # -- lists and pipelines -------------------------------------------------

    def run(self, stdin: Output | None = None, closer: str = "") -> Output:
        """Read commands up to `closer` (or the end) and return their output."""
        given = stdin or Output()
        feed, outputs = given, [Output()]
        while self._skip_blank():
            char = self.text[self.pos]
            if char == closer:
                self.pos += 1
                break
            if char == "|" and not self.text.startswith("||", self.pos):
                self.pos += 2 if self.text.startswith("|&", self.pos) else 1
                feed = outputs.pop() if outputs else given
            elif char in ";&|)" and not REDIRECT.match(self.text, self.pos):
                self.pos += 1
                feed = given
            elif char == "(":
                self.pos += 1
                outputs.append(self._nested(feed, ")"))
            else:
                self._simple(feed, outputs)
        return join_outputs(outputs)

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
        while self.pos < len(self.text):
            char = self.text[self.pos]
            if char == "\n":
                self._newline()
            elif char in " \t\r":
                self.pos += 1
            elif self.text.startswith("\\\n", self.pos):
                self.pos += 2
            elif char == "#":
                end = self.text.find("\n", self.pos)
                self.pos = len(self.text) if end < 0 else end
            else:
                return True
        return False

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
            elif char == "(":
                # `name()` starts a function body, which is read as commands.
                self.pos += 1
                command.words.clear()
                break
            else:
                self._argument(command)
        self._finish(command, outputs)

    def _argument(self, command: Simple) -> None:
        assignment = ASSIGNMENT.match(self.text, self.pos)
        if assignment and not command.words:
            self.pos = assignment.end()
            if self.text.startswith("(", self.pos):
                self.pos += 1
                values = self._array()
            else:
                values = [" ".join(self._word())]
            command.assignments[assignment.group(1)] = values
            return
        command.words.extend(self._word())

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
            command.stdin = Output(read_text(os.path.join(self.state.cwd, target)))
        elif operator != "<&" and not re.fullmatch(r"[0-9]+-?|-", target):
            command.writes.append(target)

    def _heredoc(self, strip_tabs: bool) -> Output:
        start = self.pos
        delimiter = " ".join(self._word())
        quoted = any(char in "'\"\\" for char in self.text[start:self.pos])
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

    def _expand_text(self, text: str) -> str:
        """Expand an unquoted here-document body; its $(...) parts do run."""
        reader = ShellReader(text, self.state, self.handler, self.depth + 1)
        return " ".join(reader._double_quoted(closer=""))

    def _finish(self, command: Simple, outputs: list[Output]) -> None:
        while command.words and command.words[0] in RESERVED:
            if command.words.pop(0) in CLOSERS:
                # `{ a; b; } | c` feeds everything the block printed to c.
                outputs[:] = [join_outputs(outputs)]
        words = command.words
        if words[:1] in (["for"], ["select"]) and len(words) > 1:
            # One pass over every value is enough to see each command.
            self.state.variables[words[1]] = words[3:]
            return
        if not words:
            self.state.variables.update(command.assignments)
            if not command.writes:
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
            end = text.find("))", self.pos)
            self.pos = len(text) if end < 0 else end + 2
            return ["0"]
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
        return self._variable(name.group(), "$" + name.group())

    @staticmethod
    def _known(output: Output) -> list[str]:
        return [output.text if output.exact and output.text else UNKNOWN]

    def _braced(self) -> list[str]:
        start = self.pos
        name = NAME.match(self.text, start + 2)
        self.pos = name.end() if name else start + 2
        rest = self._double_quoted(closer="}")
        if name is None:
            return [self.text[start:self.pos]]
        fallback = rest[0][2:] if rest[0][:2] in (":-", ":=") else rest[0][1:] if rest[0][:1] in "-=" else ""
        return self._variable(name.group(), fallback or self.text[start:self.pos])

    def _variable(self, name: str, unknown: str) -> list[str]:
        if name in self.state.variables:
            return self.state.variables[name] or [""]
        if name == "PWD":
            return [self.state.cwd]
        if name == "HOME":
            return [os.path.expanduser("~")]
        return [unknown]
