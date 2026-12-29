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
from dataclasses import dataclass, field

from _guard_state import ARRAY, MARKS, PART, UNSURE, WORDS, Blocks, Snapshot, State, TooDeep, is_open, plain, split_later

MAX_DEPTH = 25
MAX_TRIM_LENGTH = 1000
MAX_FILE_BYTES = 1_000_000
UNKNOWN = "$(...)"
WORD_END = frozenset(" \t\n;|&<>()")
NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*|[0-9@*]")
ASSIGNED_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*(?=\[|\+?=)")
REDIRECT = re.compile(r"(?:[0-9]+|&)?(?:<<<|<<-|<<|<&|<>|>>|>\||>&|<(?!\()|>(?!\())")
# Anything the shell may still change: expansions, globs, brace lists, substitutions.
EXPANDS = re.compile(r"[$`{*?\[(]")
# `$?`, `${#name}` and the like give a number or option letters, never a name.
COUNTED = re.compile(r"\$\{(?:#[A-Za-z0-9_@*\[\]]*|[?$!-])\}")
# zsh changes how a value is split with a sign in front of its name.
ZSH_FLAG = re.compile(r"\$[=~^]+(?=[A-Za-z_{])")
# A word with one plain range, `x{1..3}`; larger ones and other forms are not written out.
RANGE = re.compile(r"([\w./:=@%+-]*)\{(?:([0-9]{1,9})\.\.([0-9]{1,9})|([a-z])\.\.([a-z])|([A-Z])\.\.([A-Z]))\}"
                   r"([\w./:=@%+-]*)", re.ASCII)
MAX_RANGE = 100
OPERATOR = re.compile(r"&&|\|\||\|&|;;&|;;|;&")
WORD_BREAK = r"(?=[\s;|&<>()]|\\\n|$)"
KEYWORD = re.compile(r"(?:if|then|elif|else|fi|while|until|for|select|do|done|case|esac|function|coproc|time|[!{}])"
                     + WORD_BREAK)
# Without one of these options `time` is the keyword; with another it is a program.
TIME_OPTIONS = re.compile(r"(?:[ \t]+(?:-p|--)(?=\s))*(?![ \t]*-)")
PARAMETERS = re.compile(r"\([ \t]*\)")
FUNCTION_NAME = re.compile(r"[ \t]+[^\s(){};|&<>]+(?:[ \t]*\([ \t]*\))?")
COMPOUND = r"(?:\{|if|while|until|for|select|case)"
COPROCESS_NAME = re.compile(rf"[ \t]+(?!{COMPOUND}\s)[A-Za-z_][A-Za-z0-9_]*[ \t]+(?=\(|{COMPOUND}\s)")
CASE_IN = re.compile("in" + WORD_BREAK)
ESAC = re.compile("esac" + WORD_BREAK)
# The kind of block each keyword opens or closes; `for` and `case` need more reading.
OPENERS = {"if": "if", "while": "loop", "until": "loop", "{": "{"}
CLOSERS = {"fi": "if", "done": "loop", "esac": "case", "}": "{"}
CONDITIONS = frozenset({"if", "elif", "while", "until", "!"})
# After these words it is open whether the commands before them ran.
BRANCHES = frozenset({"else", "elif", "fi", "done", "esac"})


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
    # A redirection that fails keeps the command from running.
    is_redirected: bool = False
    # Names in `assignments` that become arrays.
    arrays: set[str] = field(default_factory=set)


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
    path = plain(path)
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


def range_words(source: str) -> list[str] | None:
    """The words a small range in braces stands for, None for anything else."""
    match = RANGE.fullmatch(source)
    if match is None:
        return None
    before, *ends, after = match.groups()
    first, last = [end for end in ends if end is not None]
    is_number = first.isdigit()
    start, stop = (int(first), int(last)) if is_number else (ord(first), ord(last))
    if abs(stop - start) >= MAX_RANGE:
        return None
    # A leading zero gives every number the same width.
    width = max(len(first), len(last)) if any(len(end) > 1 and end[0] == "0" for end in (first, last)) else 0
    step = 1 if stop >= start else -1
    return [before + (str(number).zfill(width) if is_number else chr(number)) + after
            for number in range(start, stop + step, step)]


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
        self.blocks = Blocks(state, text)
        self.last_pipe = text.rfind("|")

    # -- lists and pipelines -------------------------------------------------

    def run(self, stdin: Output | None = None, closer: str = "") -> Output:
        """Read commands up to `closer` (or the end) and return their output."""
        outer, known = self.state.flow.enter()
        blocks, self.blocks = self.blocks, Blocks(self.state, self.text)
        try:
            outputs = self._list(stdin or Output(), closer)
            self.blocks.separator(";", self.pos)
            return outputs
        finally:
            self.blocks = blocks
            self.state.flow.leave(outer, known)

    def _list(self, given: Output, closer: str) -> Output:
        feed, outputs = given, [Output()]
        after_command = False
        while self._skip_blank():
            if self.line_ended and after_command:
                self.blocks.separator(";", self.pos)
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
                self.blocks.take_prefix()
                self.blocks.left = False
            else:
                self._simple(feed, outputs)
            after_command = True
        return join_outputs(outputs)

    def _operator(self) -> bool:
        """Step over a separator; True when it is a pipe."""
        flow = self.state.flow
        found = OPERATOR.match(self.text, self.pos)
        operator = found.group() if found else self.text[self.pos]
        if operator == ";&" and not self.blocks.in_case():
            operator = ";"
        start = self.pos
        self.pos += len(operator)
        self.blocks.separator(operator, start)
        if operator == "&&":
            flow.chained = True
        elif operator == ";":
            flow.end_command()
        else:
            flow.new_step()
            flow.after_or = operator == "||"
        if operator in (";;", ";&", ";;&") and self.blocks.in_case():
            self.blocks.next_branch(falls_through=operator != ";;")
            self.blocks.left = True
            self._pattern()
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
            elif char in " \t\r" or char in MARKS:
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
                if self._parenthesis(command):
                    break
            else:
                self._argument(command, outputs)
        self._finish(command, outputs)

    def _parenthesis(self, command: Simple) -> bool:
        """Read a `(` that belongs to a command; True when the command ends there."""
        parameters = PARAMETERS.match(self.text, self.pos)
        if parameters and len(command.words) <= 1:
            self.pos = parameters.end()
            command.words.clear()
            self._function()
            return False
        if not command.words:
            # A subshell after a keyword, read by _list.
            return True
        if command.words in (["for"], ["select"]) and self.text.startswith("((", self.pos):
            self.pos -= 1
            self._arithmetic()
            return False
        self.state.flow.errexit = False
        declared = ASSIGNED_NAME.match(command.words[-1])
        if declared:
            # `declare -a name=(...)`
            self.state.set_array(declared.group(), None)
        self.pos += 1
        command.words.clear()
        # They were for this command only.
        command.assignments.clear()
        # Read up to its own `)`, which must not end the list around the command.
        self._nested(Output(), ")")
        # A `!` or `coproc` before it says nothing about the next command.
        self.blocks.take_prefix()
        return True

    def _function(self) -> None:
        # Its body may run later or never, so `set -e` proves nothing from here.
        self.state.flow.errexit = False
        self.blocks.prefix.function = True
        self.blocks.prefix.maybe = Snapshot.of(self.state)

    def _argument(self, command: Simple, outputs: list[Output]) -> None:
        start = self.pos
        if not command.words:
            keyword = KEYWORD.match(self.text, self.pos)
            if keyword and not command.assignments and self._keyword(keyword.group(), command, outputs):
                return
            if self._assignment(command):
                if EXPANDS.search(self.text, start, self.pos):
                    command.literal = False
                return
        command.words.extend(self._word())
        if EXPANDS.search(self.text, start, self.pos):
            command.literal = False

    # -- keywords ------------------------------------------------------------

    def _keyword(self, word: str, command: Simple, outputs: list[Output]) -> bool:
        """Step over a reserved word; False when it is an ordinary one here."""
        flow, blocks, start = self.state.flow, self.blocks, self.pos
        self.pos += len(word)
        if word == "time":
            options = TIME_OPTIONS.match(self.text, self.pos)
            if options is None:
                self.pos = start
                return False
            self.pos = options.end()
            blocks.prefix.maybe = blocks.prefix.maybe or Snapshot.of(self.state)
        elif word == "case":
            return self._case(start)
        elif word in ("for", "select"):
            blocks.open("loop", start)
            command.words.append(word)
        elif word in OPENERS:
            blocks.open(OPENERS[word], start)
        elif word in ("then", "do"):
            blocks.body()
        elif word in ("elif", "else"):
            blocks.next_branch(is_last=word == "else")
        elif word in CLOSERS:
            # `{ a; b; } | c` feeds everything the block printed to c.
            outputs[:] = [join_outputs(outputs)]
            blocks.close(CLOSERS[word])
        elif word == "function":
            name = FUNCTION_NAME.match(self.text, self.pos)
            self.pos = name.end() if name else self.pos
            self._function()
        elif word == "coproc":
            name = COPROCESS_NAME.match(self.text, self.pos)
            self.pos = name.end() if name else self.pos
            blocks.prefix.forked = Snapshot.of(self.state)
        elif word == "!":
            blocks.prefix.negated = True
            blocks.prefix.maybe = blocks.prefix.maybe or Snapshot.of(self.state)
        if word in BRANCHES:
            flow.new_step()
        if word in CONDITIONS:
            # `set -e` does not stop the script when a condition fails.
            flow.chained = True
        if word in ("!", "coproc"):
            # `! cd x && make` runs make only when the `cd` failed, and nobody waits for a coprocess.
            flow.after_or = True
        return True

    def _case(self, start: int) -> bool:
        """Read `case word in` and the first pattern."""
        self._skip_blank()
        self._word()
        if not self._skip_blank() or not CASE_IN.match(self.text, self.pos):
            self.pos = start
            return False
        self.pos += 2
        self.blocks.open("case", start)
        self._pattern()
        self.state.flow.new_step()
        return True

    def _pattern(self) -> None:
        """Step over a case pattern and its `)`; only substitutions in it run."""
        first, depth = True, 0
        # The words of one alternative as written, up to `|` or `)`; a lone `*` matches always.
        alternative: list[str] = []
        is_any = False
        while self._skip_blank():
            char, start = self.text[self.pos], self.pos
            if first and ESAC.match(self.text, self.pos):
                return
            if char in "|)" and depth == 0:
                is_any, alternative = is_any or alternative == ["*"], []
            if char == ")" and depth == 0:
                self.blocks.matched(is_any)
                self.pos += 1
                return
            if char in WORD_END:
                alternative += [] if first or char == "|" else [char]
                depth += 0 if first else {"(": 1, ")": -1}.get(char, 0)
                self.pos += 1
            else:
                self._word()
                self.pos = max(self.pos, start + 1)
                alternative.append(self.text[start:self.pos])
            first = False

    # -- assignments ---------------------------------------------------------

    def _assignment(self, command: Simple) -> bool:
        """Read `name=value`, `name+=value` or `name[index]=value`; False when there is none."""
        start = self.pos
        head = ASSIGNED_NAME.match(self.text, self.pos)
        if head is None:
            return False
        name, index = head.group(), None
        self.pos = head.end()
        if self.text.startswith("[", self.pos):
            index = self._subscript()
        operator = re.compile(r"\+?=").match(self.text, self.pos)
        if operator is None:
            self.pos = start
            return False
        self.pos = operator.end()
        is_array = self.text.startswith("(", self.pos)
        if is_array:
            self.pos += 1
            values = self._array()
        else:
            values = [" ".join(self._word())]
        command.environment.append((name, " ".join(values)))
        appends = operator.group() == "+="
        was_array = name in command.arrays or name + ARRAY in self.state.variables
        if index is not None or (was_array and not is_array):
            # Which place that is depends on the shell, the index and the gaps before it.
            command.literal, values = False, [UNSURE]
        elif appends:
            command.literal = False
            before = command.assignments.get(name) or self.state.variables.get(name) or []
            # A name this line did not set may hold something already.
            mark = "" if name in command.assignments or name in self.state.variables else WORDS
            values = [mark + value for value in values[:1]] + values[1:]
            values = [*before, *values] if is_array else ["".join([*before[:1], *values]), *before[1:]]
        command.assignments[name] = values
        if is_array or index is not None:
            command.arrays.add(name)
        return True

    def _subscript(self) -> str | None:
        """Read `[index]` with everything nested in it; None when it does not end."""
        start, depth, separated = self.pos + 1, 0, False
        while self.pos < len(self.text) and self.text[self.pos] != "\n":
            char = self.text[self.pos]
            if char in ";|&":
                separated = True
            if char in "$`":
                self._expansion()
                continue
            if char == "'":
                self._until("'")
                continue
            self.pos += 2 if char == "\\" else 1
            if char == '"':
                self._double_quoted()
            depth += {"[": 1, "]": -1}.get(char, 0)
            if depth == 0:
                if separated and re.compile(r"\+?=").match(self.text, self.pos):
                    # bash and zsh see an index here, sh a list of commands.
                    raise TooDeep("command has a separator in an array index")
                return self.text[start:self.pos - 1]
        return None

    def _array(self) -> list[str]:
        """Read `(...)`; with an index of its own for a word, `([2]=x)`, the order is not known."""
        values: list[str] = []
        is_sure = True
        while self._skip_blank():
            if self.text[self.pos] in ";|&<>()":
                self.pos += 1
                break
            is_sure = is_sure and self.text[self.pos] != "["
            values.extend(self._word())
        return values if is_sure else [UNSURE]

    def _redirect(self, operator: str, command: Simple) -> None:
        command.is_redirected = True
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
        words = command.words
        if command.is_redirected and not words and not command.assignments:
            self.blocks.redirected(self.pos)
        if not (words or command.assignments or command.writes or command.reads):
            # Only keywords: what they say holds for the block or command that follows.
            return
        self.blocks.before_closed = None
        prefix = self.blocks.take_prefix()
        # A group may be a function body, which runs later, elsewhere or never.
        if self.blocks.in_group():
            command.literal = False
        # `T=$(cmd)` fails with its command.
        self.blocks.assigned = not words and command.literal and not prefix.negated
        self.blocks.left = words[:1] == ["exit"]
        if words[:1] in (["for"], ["select"]) and len(words) > 1:
            # One pass over every value is enough to see each command.
            self.state.set_scalar(words[1], words[3:])
            return
        if not words:
            for name, values in command.assignments.items():
                if name in command.arrays:
                    self.state.set_array(name, values)
                else:
                    self.state.set_scalar(name, values)
        if words or command.writes or command.reads:
            cwd = self.state.cwd
            self.handler(command, self.state, self.depth)
            # What the line prints at its end feeds nothing, so its files stay unread.
            if words and (self.depth or self.pos <= self.last_pipe):
                outputs.append(output_of(command, cwd))
        self.state.may_have_failed = self.state.may_have_failed or command.is_redirected
        self.blocks.end_command(prefix, self.pos)

    # -- words ---------------------------------------------------------------

    def _word(self) -> list[str]:
        """Read one word; unquoted expansions may turn it into several."""
        fields, empty, start = [""], True, self.pos
        # For each open `{`, whether a separator followed it; a list in braces becomes several words.
        braces: list[bool] = []
        is_list = False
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
                values = [split_later(value) for value in self._expansion()]
                split = [part for value in values for part in value.split()]
                self._append(fields, split or [""])
                empty = empty and not split
                continue
            else:
                if char == "{":
                    braces.append(False)
                elif braces and (char == "," or self.text.startswith("..", self.pos)):
                    braces[-1] = True
                elif braces and char == "}":
                    is_list = braces.pop() or is_list
                fields[-1] += char
                self.pos += 1
            empty = empty and self.pos == before
        if fields == [""] and empty:
            return []
        if is_list:
            written_out = range_words(self.text[start:self.pos])
            fields = written_out or [*fields[:-1], fields[-1] + WORDS]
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
        """Read `$...` or a backtick part and return the words it stands for, marked where they are not known."""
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
            flag = ZSH_FLAG.match(text, self.pos)
            self.pos += 1
            return [PART + "$"] if flag else ["$"]
        self.pos = name.end()
        return self._lookup(name.group()) or [self._unknown("$" + name.group())]

    @staticmethod
    def _unknown(source: str) -> str:
        """An expansion as written, with its mark; `"$@"` gives several words in quotes too."""
        return source if COUNTED.fullmatch(source) else (WORDS if "@" in source else PART) + source

    @staticmethod
    def _known(output: Output) -> list[str]:
        return [output.text if output.exact and output.text else PART + UNKNOWN]

    def _arithmetic(self) -> list[str]:
        """Read `$((...))`; commands inside it run, its value is not needed."""
        start = self.pos
        self.pos += 3
        depth, is_open = 0, False
        while self.pos < len(self.text):
            char = self.text[self.pos]
            if char in "$`":
                is_open = is_open or re.compile(r"`|\$\((?!\()").match(self.text, self.pos) is not None
                self._expansion()
                continue
            if char == ")" and depth == 0:
                if self.text.startswith("))", self.pos):
                    self.pos += 2
                    if is_open:
                        self._read_as_commands(start + 2)
                    break
                # `$((a) | b)` is a command substitution that starts a subshell.
                self.pos = start + 2
                return self._known(self._nested(Output(), ")"))
            depth += {"(": 1, ")": -1}.get(char, 0)
            self.pos += 1
        return ["0"]

    def _read_as_commands(self, start: int) -> None:
        """Read `$((...))` once more: a `)` in a substitution in it can make it commands."""
        end, self.pos = self.pos, start
        self._nested(Output(), ")")
        if self.pos != end:
            raise TooDeep("command has arithmetic that may be commands")

    def _braced(self) -> list[str]:
        start = self.pos
        name = NAME.match(self.text, start + 2)
        self.pos = name.end() if name else start + 2
        rest = " ".join(self._double_quoted(closer="}"))
        unknown = self._unknown(self.text[start:self.pos])
        if name is None:
            return [unknown]
        values = self._lookup(name.group())
        # `[010]` is octal in bash.
        index = re.fullmatch(r"\[(0|[1-9][0-9]{0,5})\]", rest)
        if index and values and UNSURE not in "".join(values):
            # bash counts from 0, zsh from 1.
            places = {int(index.group(1)), max(int(index.group(1)) - 1, 0)}
            return self.state.choices.pick((self.text, start, "index"), [values[place:place + 1] or [""]
                                                                         for place in sorted(places)])
        if self.state.variables.get(name.group()) == [] and rest[:1] in tuple("-=+"):
            # bash takes an array without elements for a name that is not set, zsh does not.
            if rest[0] == "=":
                self.state.set_scalar(name.group(), [rest[1:]])
            return self.state.choices.pick((self.text, start, "unset"), [[""], [rest[1:]]])
        found = self._parameter(values, rest, unknown)
        if values is not None and not any(values) and re.match(":?=", rest):
            self.state.set_scalar(name.group(), found)
        if values and rest[:2] in (":-", ":=") and ("$" in "".join(values) or is_open("".join(values))):
            # A value that is not known here may be empty.
            return self.state.choices.pick((self.text, start, "default"), [found, [rest[2:]]])
        return found

    @staticmethod
    def _parameter(values: list[str] | None, rest: str, unknown: str) -> list[str]:
        """Apply what follows the name in `${name...}`."""
        if rest in ("", "[@]", "[*]"):
            return values or [unknown]
        if values and any(UNSURE in value for value in values):
            return [UNSURE]
        if rest.startswith("[") and values is not None:
            return [UNSURE]
        operator = re.match(r":?[-=+?]|##?|%%?", rest)
        if operator is None:
            return [unknown]
        word = rest[operator.end():]
        sign = operator.group()
        is_empty = values is None or (sign[0] == ":" and not any(values))
        if sign[-1] in "-=":
            # A name not set in this line may still have a value.
            return [unknown[0] + word] if values is None else [word] if is_empty else values
        if sign[-1] == "+":
            if values is None or (sign[0] == ":" and is_open("".join(values))):
                # Without a value it gives nothing.
                return [PART + word]
            return [""] if is_empty else [word]
        if values is None or sign[-1] == "?" or any(len(value) > MAX_TRIM_LENGTH for value in values):
            return values or [unknown]
        return [(PART if is_open(value) else "") + trim(value, sign, word) for value in values]

    def _lookup(self, name: str) -> list[str] | None:
        if name in self.state.variables:
            return self.state.variables[name] or [""]
        known = {"PWD": self.state.cwd, "HOME": os.path.expanduser("~")}
        return [known[name]] if name in known else None
