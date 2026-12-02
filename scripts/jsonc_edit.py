# SPDX-License-Identifier: Apache-2.0
# Copyright 2024-2026 Lukasz Krzemien (biuro@softspark.eu)
# Source: https://github.com/softspark/ai-toolkit
"""Lossless, targeted edits for JSON with comments and trailing commas.

The parser keeps source spans for object members and array items. Mutations
replace only the owned span, leaving unrelated whitespace, comments, ordering,
and trailing-comma style byte-for-byte unchanged.
"""
from __future__ import annotations

import json
import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import NoReturn


@dataclass(slots=True)
class JsoncNode:
    kind: str
    start: int
    end: int
    value: object
    members: list[JsoncMember] = field(default_factory=list)
    items: list[JsoncItem] = field(default_factory=list)


@dataclass(slots=True)
class JsoncMember:
    key: str
    key_start: int
    value: JsoncNode
    comma_start: int | None = None
    comma_end: int | None = None


@dataclass(slots=True)
class JsoncItem:
    value: JsoncNode
    comma_start: int | None = None
    comma_end: int | None = None


class _Parser:
    def __init__(self, text: str) -> None:
        self.text = text
        self.pos = 0

    def parse(self) -> JsoncNode:
        self._skip_trivia()
        node = self._value()
        self._skip_trivia()
        if self.pos != len(self.text):
            self._fail("unexpected content after the JSON value")
        return node

    def _value(self) -> JsoncNode:
        self._skip_trivia()
        if self.pos >= len(self.text):
            self._fail("expected a JSON value")
        char = self.text[self.pos]
        if char == "{":
            return self._object()
        if char == "[":
            return self._array()
        if char == '"':
            return self._string()
        for literal, value in (("true", True), ("false", False), ("null", None)):
            if self.text.startswith(literal, self.pos):
                start = self.pos
                self.pos += len(literal)
                return JsoncNode("literal", start, self.pos, value)
        match = re.match(r"-?(?:0|[1-9]\d*)(?:\.\d+)?(?:[eE][+-]?\d+)?", self.text[self.pos:])
        if match:
            start = self.pos
            self.pos += len(match.group(0))
            return JsoncNode("number", start, self.pos, json.loads(match.group(0)))
        self._fail("expected a JSON value")

    def _object(self) -> JsoncNode:
        start = self.pos
        self.pos += 1
        members: list[JsoncMember] = []
        self._skip_trivia()
        if self._consume("}"):
            return JsoncNode("object", start, self.pos, {}, members=members)
        while True:
            self._skip_trivia()
            key_node = self._string()
            if not isinstance(key_node.value, str):  # pragma: no cover
                self._fail("object key must be a string")
            self._skip_trivia()
            if not self._consume(":"):
                self._fail("expected ':' after object key")
            value = self._value()
            member = JsoncMember(key_node.value, key_node.start, value)
            members.append(member)
            self._skip_trivia()
            if self._consume(","):
                member.comma_start = self.pos - 1
                member.comma_end = self.pos
                self._skip_trivia()
                if self._consume("}"):
                    break
                continue
            if self._consume("}"):
                break
            self._fail("expected ',' or '}' after object member")
        data = {member.key: member.value.value for member in members}
        if len(data) != len(members):
            self._fail("duplicate object keys are not supported")
        return JsoncNode("object", start, self.pos, data, members=members)

    def _array(self) -> JsoncNode:
        start = self.pos
        self.pos += 1
        items: list[JsoncItem] = []
        self._skip_trivia()
        if self._consume("]"):
            return JsoncNode("array", start, self.pos, [], items=items)
        while True:
            item = JsoncItem(self._value())
            items.append(item)
            self._skip_trivia()
            if self._consume(","):
                item.comma_start = self.pos - 1
                item.comma_end = self.pos
                self._skip_trivia()
                if self._consume("]"):
                    break
                continue
            if self._consume("]"):
                break
            self._fail("expected ',' or ']' after array item")
        return JsoncNode("array", start, self.pos, [item.value.value for item in items], items=items)

    def _string(self) -> JsoncNode:
        if not self._consume('"'):
            self._fail("expected a JSON string")
        start = self.pos - 1
        escaped = False
        while self.pos < len(self.text):
            char = self.text[self.pos]
            self.pos += 1
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                raw = self.text[start:self.pos]
                try:
                    return JsoncNode("string", start, self.pos, json.loads(raw))
                except json.JSONDecodeError as error:  # pragma: no cover
                    self._fail(str(error))
        self._fail("unterminated JSON string")

    def _skip_trivia(self) -> None:
        while self.pos < len(self.text):
            if self.text[self.pos].isspace():
                self.pos += 1
                continue
            if self.text.startswith("//", self.pos):
                newline = self.text.find("\n", self.pos + 2)
                self.pos = len(self.text) if newline < 0 else newline + 1
                continue
            if self.text.startswith("/*", self.pos):
                end = self.text.find("*/", self.pos + 2)
                if end < 0:
                    self._fail("unterminated block comment")
                self.pos = end + 2
                continue
            return

    def _consume(self, value: str) -> bool:
        if self.text.startswith(value, self.pos):
            self.pos += len(value)
            return True
        return False

    def _fail(self, message: str) -> NoReturn:
        line = self.text.count("\n", 0, self.pos) + 1
        column = self.pos - self.text.rfind("\n", 0, self.pos)
        raise ValueError(f"invalid JSONC at line {line}, column {column}: {message}")


class JsoncDocument:
    """Mutable lossless JSONC document with targeted object/array operations."""

    def __init__(self, text: str) -> None:
        self.text = text
        self.root = _Parser(text).parse()

    @classmethod
    def from_bytes(cls, content: bytes) -> JsoncDocument:
        try:
            return cls(content.decode("utf-8"))
        except UnicodeDecodeError as error:
            raise ValueError(f"JSONC is not valid UTF-8: {error}") from error

    @property
    def value(self) -> object:
        return self.root.value

    def to_bytes(self) -> bytes:
        return self.text.encode("utf-8")

    def get(self, path: Sequence[str | int]) -> object:
        return self._node(path).value

    def has_member(self, path: Sequence[str | int], key: str) -> bool:
        return self._member(self._object(path), key) is not None

    def set_member(self, path: Sequence[str | int], key: str, value: object) -> None:
        parent = self._object(path)
        current = self._member(parent, key)
        if current is not None:
            if current.value.value == value:
                return
            self._replace(current.value.start, current.value.end, self._render(value))
            return
        close = parent.end - 1
        close_indent = self._line_indent(close)
        child_indent = self._child_indent(parent, close_indent)
        if parent.members:
            last = parent.members[-1]
            if last.comma_start is None:
                self._replace(last.value.end, last.value.end, ",")
                parent = self._object(path)
                close = parent.end - 1
        insert = self._trailing_whitespace_start(close)
        suffix = "" if insert < close else "\n" + close_indent
        entry = f'\n{child_indent}{json.dumps(key, ensure_ascii=False)}: {self._render(value)}'
        self._replace(insert, insert, entry + suffix)

    def remove_member(self, path: Sequence[str | int], key: str) -> bool:
        parent = self._object(path)
        index = next((i for i, member in enumerate(parent.members) if member.key == key), None)
        if index is None:
            return False
        member = parent.members[index]
        if member.comma_start is not None:
            start = self._leading_whitespace_start(member.key_start)
            end = member.comma_end
            assert end is not None
        elif index > 0 and parent.members[index - 1].comma_start is not None and not self._has_comment(
            parent.members[index - 1].comma_end or 0, member.key_start
        ):
            start = parent.members[index - 1].comma_start or member.key_start
            end = member.value.end
        else:
            start = self._leading_whitespace_start(member.key_start)
            end = member.value.end
        self._replace(start, end, "")
        return True

    def append_array(self, path: Sequence[str | int], value: object) -> None:
        array = self._array(path)
        close = array.end - 1
        close_indent = self._line_indent(close)
        child_indent = self._child_indent(array, close_indent)
        if array.items and array.items[-1].comma_start is None:
            self._replace(array.items[-1].value.end, array.items[-1].value.end, ",")
            array = self._array(path)
            close = array.end - 1
        insert = self._trailing_whitespace_start(close)
        suffix = "" if insert < close else "\n" + close_indent
        entry = f"\n{child_indent}{self._render(value)}{suffix}"
        self._replace(insert, insert, entry)

    def replace_array_item(self, path: Sequence[str | int], index: int, value: object) -> None:
        array = self._array(path)
        item = array.items[index]
        if item.value.value != value:
            self._replace(item.value.start, item.value.end, self._render(value))

    def remove_array_item(self, path: Sequence[str | int], index: int) -> None:
        """Remove one array element while retaining unrelated source bytes."""
        array = self._array(path)
        item = array.items[index]
        if item.comma_start is not None:
            start = self._leading_whitespace_start(item.value.start)
            end = item.comma_end
            assert end is not None
        elif index > 0 and array.items[index - 1].comma_start is not None and not self._has_comment(
            array.items[index - 1].comma_end or 0, item.value.start
        ):
            start = array.items[index - 1].comma_start or item.value.start
            end = item.value.end
        else:
            start = self._leading_whitespace_start(item.value.start)
            end = item.value.end
        self._replace(start, end, "")

    def _node(self, path: Sequence[str | int]) -> JsoncNode:
        node = self.root
        for segment in path:
            if isinstance(segment, str):
                member = self._member(self._object_node(node), segment)
                if member is None:
                    raise KeyError(segment)
                node = member.value
            else:
                node = self._array_node(node).items[segment].value
        return node

    def _object(self, path: Sequence[str | int]) -> JsoncNode:
        return self._object_node(self._node(path))

    def _array(self, path: Sequence[str | int]) -> JsoncNode:
        return self._array_node(self._node(path))

    @staticmethod
    def _object_node(node: JsoncNode) -> JsoncNode:
        if node.kind != "object":
            raise ValueError("expected a JSONC object")
        return node

    @staticmethod
    def _array_node(node: JsoncNode) -> JsoncNode:
        if node.kind != "array":
            raise ValueError("expected a JSONC array")
        return node

    @staticmethod
    def _member(parent: JsoncNode, key: str) -> JsoncMember | None:
        return next((member for member in parent.members if member.key == key), None)

    def _replace(self, start: int, end: int, replacement: str) -> None:
        self.text = self.text[:start] + replacement + self.text[end:]
        self.root = _Parser(self.text).parse()

    @staticmethod
    def _render(value: object) -> str:
        return json.dumps(value, ensure_ascii=False, separators=(",", ":"))

    def _line_indent(self, position: int) -> str:
        start = self.text.rfind("\n", 0, position) + 1
        return re.match(r"[ \t]*", self.text[start:position]).group(0)  # type: ignore[union-attr]

    def _child_indent(self, node: JsoncNode, fallback: str) -> str:
        if node.kind == "object" and node.members:
            return self._line_indent(node.members[0].key_start)
        if node.kind == "array" and node.items:
            return self._line_indent(node.items[0].value.start)
        return fallback + "  "

    def _leading_whitespace_start(self, position: int) -> int:
        while position > 0 and self.text[position - 1].isspace():
            position -= 1
        return position

    def _trailing_whitespace_start(self, position: int) -> int:
        while position > 0 and self.text[position - 1].isspace():
            position -= 1
        return position

    def _has_comment(self, start: int, end: int) -> bool:
        trivia = self.text[start:end]
        return "//" in trivia or "/*" in trivia
