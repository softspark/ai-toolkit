# SPDX-License-Identifier: Apache-2.0
# Copyright 2024-2026 Lukasz Krzemien (biuro@softspark.eu)
# Source: https://github.com/softspark/ai-toolkit
"""Tell options from operands, and name the files a command touches.

Works on the argument list of one command. Used by _guard_commands.py.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass

from _guard_state import UNSURE

WRITERS = frozenset("rm unlink shred truncate touch tee ed ex vi vim nano emacs patch".split())
COPIERS = frozenset("cp mv install ln rsync scp".split())
REMOVERS = frozenset("rm unlink shred mv chmod chown".split())
# Short options that name a file to write, and the others that take a value.
DOWNLOADERS = {"curl": ("ocD", "AbCdeEFhHKmPQrtTuUwxXyYz"), "wget": ("Ooa", "eiBtTwQPUlARDIX"), "sort": ("o", "ktST")}
CHANGERS = WRITERS | COPIERS | REMOVERS | frozenset(DOWNLOADERS) | {"sed", "gsed", "perl", "dd"}
OUTPUT_OPTIONS = ("--output", "--output-document", "--output-file", "--append-output", "--cookie-jar", "--dump-header")
# With more possible targets than this, a copy also counts as a write to any file, here and in each of them.
MAX_TARGETS = 32

# Programs that use a path without showing what the file contains. The ssh tools
# sign in with a key; make passes the path on to its targets.
NAME_ONLY = frozenset(
    "ls stat test [ [[ du file tree echo printf which type realpath readlink dirname basename mkdir rmdir "
    "chmod chown find ssh ssh-add ssh-copy-id make gmake".split())
GREPS = frozenset("grep egrep fgrep zgrep".split())
SEARCHERS = GREPS | frozenset("rg ag ack ugrep ug".split())
TARS = frozenset("tar bsdtar gtar".split())
WALKERS = TARS | frozenset("rg ag ack ugrep ug zip 7z cp mv rsync scp docker podman".split())
# rsync is not among them: its `-i` lists the changes and takes no value.
KEY_USERS = frozenset("scp sftp ansible ansible-playbook".split())
KEY_OPTIONS = ("-i", "--private-key", "--key-file")
# Search options. A letter or a long option that is not listed may take the next word as its value.
GREP_PLAIN_LETTERS = "rRnlLiEFHhwxscovqIaPz"
GREP_VALUED = ("regexp", "file", "after-context", "before-context", "context", "max-count", "label", "binary-files",
               "devices", "directories", "include", "exclude", "exclude-from", "exclude-dir", "include-dir",
               "group-separator")
RG_PLAIN_LETTERS = "abcFHhiIlLnNoPpqsSuUvVwxz."
RG_PLAIN = frozenset(
    "hidden no-ignore no-ignore-vcs files files-with-matches files-without-match fixed-strings follow ignore-case "
    "smart-case case-sensitive invert-match json line-number no-line-number heading no-heading with-filename "
    "no-filename only-matching word-regexp line-regexp multiline pcre2 count quiet text unrestricted no-config "
    "no-messages column vimgrep stats trim null pretty".split())
RECURSIVE = ("recursive", "dereference-recursive")
PATTERN_OPTIONS = ("regexp", "file", "match")
# tar modes that read the files named on the line.
TAR_PACKING = ("create", "append", "update", "catenate", "concatenate", "diff", "compare")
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


# -- searches with a name filter ----------------------------------------------

# Letters without a value in GNU, BSD and busybox grep alike.
SEARCH_LETTERS = "rRnlLiEFHhwxscovqI"
NAME_FILTERS = ("--include", "--exclude", "--exclude-dir")
MAX_SEARCH_ENTRIES = 5000
# Text the shell passes on as it stands: no expansion, no escape, no word that zsh changes.
WRITTEN_OUT = r"""(?:[A-Za-z0-9_./@%+,:=-]|'[^'\n]*'|"(?:[^"\\$`!\n]|\\[^"\\$`!\n])*")"""
SEARCH_START = re.compile(r"[ \t]*(grep|egrep|fgrep)(?=[ \t])")
# A pattern without quotes may stand in an attached filter only: it expands to more filters.
SEARCH_WORD = re.compile(
    rf"[ \t]+(?:(?P<word>(?!=)(?:--(?:include|exclude|exclude-dir)=(?:{WRITTEN_OUT}|[*?])*|{WRITTEN_OUT}+))"
    r"|2>/dev/null|2>&1)(?=[ \t\n|;&]|$)")
SEARCH_END = re.compile(r"[ \t]*(?:$|[\n;|]|&&)")


@dataclass(frozen=True)
class Search:
    """A `grep` with a name filter: its words, the paths it searches and the filters given as a word."""

    words: list[str]
    paths: list[str]
    filters: list[str]


def filtered_search(text: str) -> Search | None:
    """The search that starts the line; None unless there is only one way to read every word of it."""
    start = SEARCH_START.match(text)
    # With this variable set, grep takes every word behind the pattern for a path.
    if not start or "POSIXLY_CORRECT" in text or "POSIXLY_CORRECT" in os.environ:
        return None
    position = start.end()
    raw: list[str] = []
    while found := SEARCH_WORD.match(text, position):
        position = found.end()
        raw += [found["word"]] if found["word"] else []
    words = [re.sub(r"""'([^']*)'|"([^"]*)\"""", r"\1\2", word) for word in raw]
    operands: list[str] = []
    filters: list[str] = []
    attached = 0
    pairs = iter(zip(raw, words))
    for _, word in pairs:
        if word in NAME_FILTERS:
            quoted, value = next(pairs, ("", ""))
            if quoted[:1] not in ("'", '"') or value.startswith("-"):
                return None
            filters.append(value)
        elif word.startswith("--") and word.partition("=")[0] in NAME_FILTERS:
            attached += 1
        elif not word.startswith("-"):
            operands.append(word)
        elif not re.fullmatch(f"-[{SEARCH_LETTERS}]+", word):
            return None
    if not SEARCH_END.match(text, position) or not operands or not (filters or attached):
        return None
    return Search([start[1], *words], operands[1:] or ["."], filters)


def searched_entries(search: Search, cwd: str) -> list[str] | None:
    """Everything below the searched paths; None when that is too much or not certain, as with a symlink."""
    # The shell may have set POSIXLY_CORRECT where the hook does not see it. Then a filter behind the
    # pattern is a path as well, and so is an option, if a file has that name.
    pending = [*search.paths, *(name for name in search.filters if os.path.lexists(os.path.join(cwd, name)))]
    if any(name.startswith("~") or ".." in name.split("/") for name in pending):
        return None
    try:
        if any(name.startswith("-") for name in os.listdir(cwd)):
            return None
    except OSError:
        return None
    for name in pending:
        parts = name.removeprefix(cwd.rstrip("/") + "/").split("/")
        if any(os.path.islink(os.path.join(cwd, "/".join(parts[:count]) or "/")) for count in range(1, len(parts) + 1)):
            return None
    pending = [os.path.join(cwd, name) for name in pending]
    entries = list(pending)
    try:
        while pending:
            path = pending.pop()
            if not os.path.isdir(path):
                os.lstat(path)
                continue
            with os.scandir(path) as listing:
                for entry in listing:
                    entries.append(entry.path)
                    if entry.is_symlink() or len(entries) > MAX_SEARCH_ENTRIES:
                        return None
                    if entry.is_dir(follow_symlinks=False):
                        pending.append(entry.path)
    except OSError:
        return None
    return entries


# -- files -------------------------------------------------------------------

def _downloaded_files(program: str, argv: list[str]) -> list[str]:
    """Files curl, wget or sort writes."""
    wanted, valued = DOWNLOADERS[program]
    targets = option_values(argv, "", OUTPUT_OPTIONS) + short_values(argv, wanted, valued)
    remote_name = any(re.fullmatch(r"-[a-zA-Z]*O[a-zA-Z]*|--remote-name(-all)?", word) for word in argv[1:])
    if remote_name if program == "curl" else program == "wget" and not targets:
        targets += [os.path.basename(word.partition("?")[0]) for word in positionals(argv) if "/" in word]
    return targets


def _may_be_option(word: str) -> bool:
    """True for an option, and for a word the shell may turn into options, several words or none."""
    if not word or word.startswith("-") and word != "-":
        return True
    # A list in braces: a comma or `..` between the first `{` and the last `}`.
    listed = word[word.find("{") + 1:word.rfind("}")] if "{" in word else ""
    # An expansion in front counts unless written text behind it names a directory or a host: `$DIR/x`, `$BOX:x`.
    written = word[max(word.rfind(end) for end in "})`") + 1:]
    return "," in listed or ".." in listed or word[0] in "$`" and not ("/" in written or ":" in written)


def _last_operands(argv: list[str]) -> list[str]:
    """The words that may be the last operand, where a copy goes.

    Options may stand behind the paths, and the guard does not know which of them take a value. A word
    behind a plain word is an operand for certain; a word behind an option may be its value. So this
    goes back from the end to the first word that is an operand for certain. A word the shell may
    still change is a possible target as it is written, and the search goes on in front of it.
    """
    found: list[str] = []
    for index in range(len(argv) - 1, 0, -1):
        word = argv[index]
        if word.startswith("-") and word != "-":
            continue
        found.append(word)
        if not _may_be_option(word) and not _may_be_option(argv[index - 1]):
            break
    return found


def _grouped_targets(argv: list[str]) -> list[str]:
    """Values of `-t` in a group of letters (`-at dir`) and of a short form of `--target-directory`."""
    found: list[str] = []
    words = _before_end(argv[1:])
    for word, following in zip(words, [*words[1:], ""]):
        name, attached, value = word.partition("=")
        if word.startswith("--"):
            if len(name) > 2 and "--target-directory".startswith(name):
                found.append(value if attached else following)
        elif grouped := re.match(r"-[a-zA-Z]*?t(.*)", word):
            found.append(grouped[1] or following)
    return found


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
        # `-tmp` behind an option may be the value of that option, as in `cp new file -S -tmp`.
        is_value = any(_may_be_option(before) and re.match(r"-t.", word) for before, word in zip(argv[1:], argv[2:]))
        # `-t` is `--times` in rsync, which has no option for the target. What it named before still counts.
        if program == "rsync":
            targets = targets + _last_operands(argv)
        elif not folders or is_value:
            targets = targets + _last_operands(argv) + _grouped_targets(argv)
        targets = list(dict.fromkeys(targets))
        # Past the limit only the first target, the one that counted before options could stand behind
        # the paths, is joined with every name. Any file in each of the others and here stands for the rest.
        joined = targets if len(targets) <= MAX_TARGETS else targets[:1]
        unsure = [os.path.join(target, UNSURE) for target in targets[len(joined):]] + [UNSURE] * (joined != targets)
        targets = targets + [os.path.join(target, os.path.basename(word)) for target in joined for word in words]
        return targets + unsure + (sources if program == "mv" else [])
    if program == "dd":
        return [word[3:] for word in words if word.startswith("of=")]
    return _downloaded_files(program, argv) if program in DOWNLOADERS else []


def removed_files(program: str, argv: list[str]) -> list[str]:
    """Files and directories the command takes away or makes unusable."""
    words = positionals(argv)
    if program == "git":
        return positionals(argv[1:]) if argv[1:2] in (["rm"], ["mv"]) else []
    return words if program in REMOVERS else []


def _shortens(name: str, options: tuple[str, ...]) -> bool:
    """True when the name is one of the long options or a short form of one, as in `--reg` for `--regexp`."""
    return bool(name) and any(option.startswith(name) for option in options)


def _before_end(words: list[str]) -> list[str]:
    """The words in front of `--`, where the options stand."""
    return words[:words.index("--")] if "--" in words else words


def _takes_next(program: str, option: str) -> bool:
    """Whether a search option may take the next word as its value. False only where that is known."""
    if option.startswith("--"):
        name, attached, _ = option[2:].partition("=")
        if attached:
            return False
        return _shortens(name, GREP_VALUED) if program in GREPS else not (program == "rg" and name in RG_PLAIN)
    plain = GREP_PLAIN_LETTERS if program in GREPS else RG_PLAIN_LETTERS if program == "rg" else ""
    return not (option[-1] in plain or option[-1].isdigit())


def _searched(program: str, argv: list[str], walks: bool) -> tuple[list[str], bool]:
    """The words of a search that may be paths, and whether it walks directories.

    A walking search without a path reads the current directory. A path counts as given only when a
    word is left after the pattern and after every option that may take the next word as its value.
    """
    words = argv[1:]
    options = [word for word in _before_end(words) if word.startswith("-") and word != "-"]
    longs = [word[2:].partition("=")[0] for word in options if word.startswith("--")]
    walks = (walks or any(re.match(r"-[a-zA-Z]*[rR]|--(dereference-)?recursive", word) for word in words)
             or any(_shortens(name, RECURSIVE) for name in longs) or any(word.endswith("recurse") for word in words))
    operands = positionals(argv)
    spare = len(operands) - sum(
        1 for option, value in zip(_before_end(words), words[1:])
        if option in options and not value.startswith("-") and _takes_next(program, option))
    if not any(re.match(r"-[a-zA-Z]*[ef]|--regexp|--file", word) for word in words) and operands:
        # The pattern is text, not a file. After a short form such as `--reg=x` it is a path.
        pattern = operands.pop(0)
        if program != "ug" and not any(_shortens(name, PATTERN_OPTIONS) for name in longs):
            words.remove(pattern)
    plain = GREP_PLAIN_LETTERS if program in GREPS else RG_PLAIN_LETTERS
    in_option = program in GREPS | {"rg"} and (
        any(re.match(f"-[{plain}]*[ef]", word) for word in options if not word.startswith("--"))
        or any(name in ("file", "files") or len(name) > 2 and "regexp".startswith(name) for name in longs))
    # zgrep is a script that passes its words on in its own order; when it walks, it walks here.
    if walks and (program == "zgrep" or not operands or spare < (1 if in_option else 2)):
        words.append(".")
    return words, walks


def _unpacks(words: list[str]) -> bool:
    """True when tar certainly unpacks or lists: it has that mode and none that reads files."""
    options = _before_end(words)
    letters = "".join(found[1] for word in options if (found := re.match(r"-([a-zA-Z]+)", word)))
    letters += "".join(word for word in words[:1] if re.fullmatch(r"[a-zA-Z]+", word))
    longs = [word[2:].partition("=")[0] for word in options if word.startswith("--")]
    packs = bool(set(letters) & set("cruAd")) or any(_shortens(name, TAR_PACKING) for name in longs)
    return not packs and (bool(set(letters) & set("xt")) or any(name in ("extract", "get", "list") for name in longs))


def linked_files(program: str, argv: list[str]) -> list[str]:
    """What the links that `ln` makes may point to: a relative target counts from the directory of the link."""
    if program != "ln":
        return []
    words = positionals(argv)
    folders = option_values(argv, "-t --target-directory", ("-t", "--target-directory")) or words[1:][-1:]
    places = {""} | set(folders) | {os.path.dirname(folder) for folder in folders}
    return [word if word.startswith("~") else os.path.join(place, word) for place in sorted(places) for word in words]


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
        words, walks = _searched(program, argv, walks)
    if program in KEY_USERS:
        words = [word for before, word in zip(argv, words) if before not in KEY_OPTIONS]
    if program in COPIERS:
        folders = option_values(argv, "-t --target-directory", ("-t", "--target-directory"))
        destination = folders[-1:] or positionals(argv)[1:][-1:]
        if program == "rsync":
            # rsync has no option that names the target: it is the last word, unless the option in
            # front may take that word as its value. The same name earlier in the line is a source.
            is_target = words[-1:] == destination and not any(
                word.startswith("-") and "=" not in word for word in words[-2:-1])
            local = words[:-1] if is_target else words
        else:
            local = [word for word in words if word not in destination]
        # `host:path` is on another machine.
        words = [word for word in local if not re.match(r"[^/~]+:", word)]
    if (program in TARS and not any(re.match(r"-?[a-zA-Z]*[cru]|--(create|append|update)", word) for word in words[:1])
            and _unpacks(words)):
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
