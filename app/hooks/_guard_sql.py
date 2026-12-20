# SPDX-License-Identifier: Apache-2.0
# Copyright 2024-2026 Lukasz Krzemien (biuro@softspark.eu)
# Source: https://github.com/softspark/ai-toolkit
"""Tell whether a psql command may change the database.

String values, quoted names and comments are taken out before the keywords are
looked up, so `WHERE action = 'DELETE'` is a read. SQL that cannot be seen here
counts as a change. Used by _guard_rules.py.
"""

from __future__ import annotations

import re

from _guard_args import option_values, short_values

VALUED = "dFhLopPRTUv"
LONG_VALUED = (
    "--dbname --field-separator --host --log-file --output --port --pset --record-separator --table-attr "
    "--username --set --variable --command --file"
)
# Left to right, so a quote inside a comment opens no string and the reverse.
QUOTED = re.compile(
    r"""(?P<body>\$(?P<tag>[A-Za-z_]\w*)?\$.*?\$(?(tag)(?P=tag))\$)
      | (?P<comment>--[^\n]*|/\*.*?\*/|(?:^|(?<=\n))[ \t]*\\(?:echo|timing|pset|x|set|encoding)\b[^\n]*)
      | (?<!\w)E'(?:[^'\\]|\\.|'')*'   # string with backslash escapes
      | '(?:[^']|'')*'                 # plain string
      | "(?:[^"]|"")*"                 # quoted name
    """, re.VERBOSE | re.DOTALL | re.IGNORECASE)
CHANGES = re.compile(
    r"\b(UPDATE|DELETE|INSERT|MERGE|INTO|ALTER|DROP|TRUNCATE|CREATE|GRANT|REVOKE|EXECUTE|PROGRAM)\b"
    r"|(?:^|;)\s*(DO|CALL|REINDEX|REFRESH|CLUSTER|VACUUM|COMMENT|REASSIGN|IMPORT|SECURITY)\b", re.IGNORECASE)
COPY_IN = re.compile(r"\bCOPY\b(?![^;]*\bTO\b)", re.IGNORECASE)
# psql commands that run a file, a query's result or a shell command.
META = re.compile(r"\\(i|ir|include|include_relative|gexec|!|copy\b(?![^\n]*\bto\b))", re.IGNORECASE)
# What the shell reader left unresolved; `$1` and `$body$` belong to SQL.
UNRESOLVED = re.compile(r"\$(\{|\(|[A-Za-z_][A-Za-z0-9_]*(?![A-Za-z0-9_$]))|`")


def _code_only(match: re.Match[str]) -> str:
    if match["body"]:
        # Dollar-quoted text is usually the body of a DO block, which runs.
        return match["body"]
    return " " if match["comment"] else " '' "


def changes_data(sql: str) -> bool:
    """True when the SQL holds a changing statement, or a part that is unknown."""
    code = QUOTED.sub(_code_only, sql)
    return any(pattern.search(code) for pattern in (CHANGES, COPY_IN, META, UNRESOLVED))


def psql_may_write(argv: list[str], stdin: str, stdin_known: bool) -> bool:
    """Judge every statement psql gets from -c, -f, -v and stdin."""
    files = short_values(argv, "f", VALUED + "c") + option_values(argv, LONG_VALUED, ("--file",))
    if any(name != "-" for name in files):
        # The file is on the machine psql runs on, or may change before it runs.
        return True
    statements = short_values(argv, "c", VALUED + "f") + option_values(argv, LONG_VALUED, ("--command",))
    variables = short_values(argv, "v", VALUED.replace("v", "cf"))
    variables += option_values(argv, LONG_VALUED, ("--set", "--variable"))
    if any(changes_data(value.partition("=")[2]) for value in variables):
        return True
    if any(changes_data(statement) for statement in statements):
        return True
    return (not statements or bool(files)) and (not stdin_known or changes_data(stdin))
