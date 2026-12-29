# SPDX-License-Identifier: Apache-2.0
# Copyright 2024-2026 Lukasz Krzemien (biuro@softspark.eu)
# Source: https://github.com/softspark/ai-toolkit
"""Tell options from operands, and name the files a command touches.

Works on the argument list of one command. Used by _guard_commands.py.
"""

from __future__ import annotations

import os
import re

WRITERS = frozenset("rm unlink shred truncate touch tee ed ex vi vim nano emacs patch".split())
COPIERS = frozenset("cp mv install ln rsync scp".split())
REMOVERS = frozenset("rm unlink shred mv chmod chown".split())
# Short options that name a file to write, and the others that take a value.
DOWNLOADERS = {"curl": ("ocD", "AbCdeEFhHKmPQrtTuUwxXyYz"), "wget": ("Ooa", "eiBtTwQPUlARDIX"), "sort": ("o", "ktST")}
CHANGERS = WRITERS | COPIERS | REMOVERS | frozenset(DOWNLOADERS) | {"sed", "gsed", "perl", "dd"}
OUTPUT_OPTIONS = ("--output", "--output-document", "--output-file", "--append-output", "--cookie-jar", "--dump-header")

# Programs that use a path without showing what the file contains. The ssh tools
# sign in with a key; make passes the path on to its targets.
NAME_ONLY = frozenset(
    "ls stat test [ [[ du file tree echo printf which type realpath readlink dirname basename mkdir rmdir "
    "chmod chown find ssh ssh-add ssh-copy-id make gmake".split())
SEARCHERS = frozenset("grep egrep fgrep zgrep rg ag ack ugrep".split())
WALKERS = frozenset("rg ag ack tar zip 7z cp mv rsync scp docker podman".split())
KEY_USERS = frozenset("scp sftp rsync ansible ansible-playbook".split())
KEY_OPTIONS = ("-i", "--private-key", "--key-file")
MAX_PATH_LENGTH = 4096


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


# -- xargs -------------------------------------------------------------------

XARGS_VALUED = "InPLsdEaJRS"
XARGS_LONG_VALUED = frozenset("--max-args --max-procs --max-chars --delimiter --arg-file --process-slot-var".split())
XARGS_QUOTED = r"""'[^'\n]*'|"[^"\n]*")+|['"]"""
XARGS_WORD = re.compile(r"""(?:[^ \t\n'"]|""" + XARGS_QUOTED)
XARGS_LINE = re.compile(r"""(?:[^\n'"]|""" + XARGS_QUOTED)


def xargs_words(text: str, by_line: bool = False) -> list[str] | None:
    """Split text like xargs, which removes quotes; None when it would stop or a backslash is in it.

    With `-I` it splits at line ends only and drops the blanks in front.
    """
    if "\\" in text:
        return None
    words: list[str] = []
    for match in (XARGS_LINE if by_line else XARGS_WORD).finditer(text):
        word = match.group().lstrip(" \t")
        if word in ("'", '"'):
            return None
        if word:
            words.append(re.sub(r"""'([^']*)'|"([^"]*)\"""", r"\1\2", word))
    return words


def xargs_options(argv: list[str]) -> tuple[int, str, bool]:
    """Where the command of xargs starts, the text it replaces, and whether it splits its input at blanks."""
    index, replaced, is_plain = 1, "", True
    while index < len(argv):
        word = argv[index]
        if word == "--":
            return index + 1, replaced, is_plain
        if not word.startswith("-") or word == "-":
            break
        index += 1
        if word.startswith("--"):
            name, separator, value = word.partition("=")
            if name == "--replace":
                replaced = value or "{}"
            is_plain = is_plain and name not in ("--null", "--delimiter", "--arg-file")
            index += name in XARGS_LONG_VALUED and not separator
            continue
        for place, letter in enumerate(word[1:], 2):
            is_plain = is_plain and letter not in "0daJ"
            value = word[place:]
            if letter in XARGS_VALUED:
                if not value:
                    value = "".join(argv[index:index + 1])
                    index += 1
            elif letter not in "iel":
                continue
            if letter in "IiJ":
                replaced = value or "{}"
            break
    return index, replaced, is_plain


# -- files -------------------------------------------------------------------

def _downloaded_files(program: str, argv: list[str]) -> list[str]:
    """Files curl, wget or sort writes."""
    wanted, valued = DOWNLOADERS[program]
    targets = option_values(argv, "", OUTPUT_OPTIONS) + short_values(argv, wanted, valued)
    remote_name = any(re.fullmatch(r"-[a-zA-Z]*O[a-zA-Z]*|--remote-name(-all)?", word) for word in argv[1:])
    if remote_name if program == "curl" else program == "wget" and not targets:
        targets += [os.path.basename(word.partition("?")[0]) for word in positionals(argv) if "/" in word]
    return targets


def written_files(program: str, argv: list[str]) -> list[str]:
    """Files the command creates, changes or deletes."""
    words = positionals(argv)
    in_place = any(re.match(r"-[a-zA-Z]*i|--in-place", word) for word in argv[1:])
    if program in WRITERS or (program in ("sed", "gsed", "perl") and in_place):
        return words
    if program in COPIERS and words:
        folders = option_values(argv, "-t --target-directory", ("-t", "--target-directory"))
        sources = words if folders else words[:-1]
        targets = folders or words[-1:]
        targets = targets + [os.path.join(targets[0], os.path.basename(word)) for word in sources]
        return targets + (sources if program == "mv" else [])
    if program == "dd":
        return [word[3:] for word in words if word.startswith("of=")]
    return _downloaded_files(program, argv) if program in DOWNLOADERS else []


def removed_files(program: str, argv: list[str]) -> list[str]:
    """Files and directories the command takes away or makes unusable."""
    words = positionals(argv)
    if program == "git":
        return positionals(argv[1:]) if argv[1:2] in (["rm"], ["mv"]) else []
    return words if program in REMOVERS else []


def read_files(program: str, argv: list[str]) -> tuple[list[str], bool]:
    """Files whose content the command may show, and whether it walks directories.

    Any program that is given a path may read it, so only the ones known not to
    are left out.
    """
    if program in NAME_ONLY or (program == "ssh-keygen" and any(re.match(r"-[a-zA-Z]*l", word) for word in argv)):
        return [], False
    words = argv[1:]
    walks = program in WALKERS
    if program in SEARCHERS:
        walks = walks or any(re.match(r"-[a-zA-Z]*[rR]|--(dereference-)?recursive", word) for word in words)
        operands = positionals(argv)
        if not any(re.match(r"-[a-zA-Z]*[ef]|--regexp|--file", word) for word in words) and operands:
            # The pattern is text, not a file.
            words.remove(operands.pop(0))
        if walks and not operands:
            words.append(".")
    if program in KEY_USERS:
        words = [word for before, word in zip(argv, words) if before not in KEY_OPTIONS]
    if program in COPIERS:
        folders = option_values(argv, "-t --target-directory", ("-t", "--target-directory"))
        destination = folders[-1:] or positionals(argv)[1:][-1:]
        # `host:path` is on another machine.
        words = [word for word in words if word not in destination and not re.match(r"[^/~]+:", word)]
    if program == "tar" and not any(re.match(r"-?[a-zA-Z]*[cru]|--(create|append|update)", word) for word in words[:1]):
        # Unpacking writes; only an archive that is named itself is read.
        walks = False
    found: list[str] = []
    for word in words:
        if len(word) > MAX_PATH_LENGTH or "\n" in word:
            continue
        # `--file=path`, `if=path`, `-d @path`, `path:/mount` and `-f/path`
        found += [word, *(part for part in re.split(r"[=@:]", word) if part and part != word)]
        if word.startswith("-") and "/" in word:
            found.append(word[word.index("/"):])
    return found, walks
