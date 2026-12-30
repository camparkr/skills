"""agentfile.py: read an agent file into its settings, with their lines, and its body.

Imported by the other scripts, never run. A `.toml` file is a Codex agent: its values come from Python's own TOML
reader, its names are dotted, and its body is `developer_instructions`. Any other file is Markdown whose settings
stand between two `---` lines, and what follows is its body.

From Markdown settings it reads each top-level setting and the first level of names or list items beneath it. Anything
deeper, such as the body of a hook, is left uninterpreted. It stops only at a top-level line it cannot read, or at a
list, a pair of braces or a quotation that never closes.

A setting left blank counts as left out, and so do `null`, `~` and an empty pair of quotation marks. An empty list,
`[]`, does not.

Values are given as the file has them, secrets included, so a script masks what it prints. A message about a file
that cannot be read holds a line's number and none of its text.
"""

import re
import tomllib
from typing import NamedTuple


class Unreadable(Exception):
    """A file that cannot be read, or that holds a settings line that cannot be."""

    def __init__(self, reason, line=None):
        super().__init__(reason)
        self.line = line


class Item(NamedTuple):
    """One item of a list, or one name beneath a setting, with the value beside the name."""
    text: str
    line: int
    value: str = ""


class Setting(NamedTuple):
    """One setting. Where it holds a list or names, `value` joins them with commas."""
    name: str
    line: int
    value: str
    items: tuple = ()


class AgentFile(NamedTuple):
    settings: tuple
    body: str
    body_line: int


def read(path):
    """The agent file at a path. Raise Unreadable where it, or one of its settings lines, cannot be read."""
    text = read_text(path)
    return _read_toml(text) if str(path).lower().endswith(".toml") else _read_markdown(text)


def read_text(path):
    """A file's text, with every line end as a newline."""
    try:
        with open(path, encoding="utf-8-sig") as file:
            return file.read()
    except FileNotFoundError:
        reason = "no such file"
    except IsADirectoryError:
        reason = "it is a folder"
    except UnicodeDecodeError:
        reason = "it is not UTF-8 text"
    except OSError as error:
        reason = (error.strerror or "the system refused").lower()
    # Raised here and not above, because the decoding error it would carry holds the file's text.
    raise Unreadable(f"cannot be read: {reason}")


def lines_of(text):
    """A text's lines as its line numbers count them: only a newline ends one."""
    lines = text.split("\n")
    return lines[:-1] if lines[-1] == "" else lines


def _faulty(line, form="a setting"):
    return Unreadable(f"line {line} cannot be read as {form}", line)


# Markdown settings.

_QUOTED = r""""(?:[^"\\]|\\.)*"|'(?:[^']|'')*'"""
QUOTED = re.compile(_QUOTED, re.DOTALL)
# A name and its colon. After a plain name the colon needs a space or the line's end, or `https://…` would be one.
KEY = re.compile(rf"""(?:({_QUOTED})[ \t]*:|([^\s"'#\[\]{{}},&*!|>%@`:-](?:[^:]|:(?=\S))*+):)[ \t]*""")
BLOCK_TEXT = re.compile(r"([|>])[-+0-9]*[ \t]*(?:#.*)?$")
COMMENT = re.compile(r"(?:^|[ \t])#.*")
BLANK = ("", "~", "null", "Null", "NULL")
OPENS = {"[": "]", "{": "}"}


def _read_markdown(text):
    lines = text.split("\n")
    if lines[0].rstrip() != "---":
        return AgentFile((), text, 1)
    close = next((n for n, line in enumerate(lines[1:], 1) if line.rstrip() == "---"), None)
    if close is None:
        raise Unreadable("line 1 opens settings that no `---` closes", 1)
    settings = tuple(_markdown_settings(list(enumerate(lines[1:close], 2))))
    return AgentFile(settings, "\n".join(lines[close + 1:]), close + 2)


def _markdown_settings(rows):
    """Each setting in rows of (line number, text)."""
    at = 0
    while at < len(rows):
        line, text = rows[at]
        at += 1
        if _is_note(text):
            continue
        key = KEY.match(text)
        if not key:
            raise _faulty(line)
        rest = text[key.end():]
        end = at
        if rest[:1] in ("[", "{"):
            # A list or braces may close at the left edge, so these rows run to wherever they close.
            end = len(rows)
        else:
            while end < len(rows) and _belongs(rows[end][1], rest):
                end += 1
        value, items, used = _value(line, rest, rows[at:end])
        at += used
        if items or value not in BLANK:
            yield Setting(_name(key), line, value, tuple(items))


def _is_note(text):
    return not text.strip() or text.lstrip().startswith("#")


def _belongs(text, rest):
    """Whether a row carries on the setting before it, whose own line ends with rest."""
    if text[:1] in (" ", "\t") or not text.strip():
        return True
    if text.startswith("#"):
        return not BLOCK_TEXT.match(rest)
    return _is_note(rest) and bool(re.match(r"-(\s|$)", text))


def _value(line, rest, more):
    """A setting's value, its items and how many of the rows after it were used."""
    if rest[:1] in ("[", "{"):
        pieces, used, after = _split([(line, rest), *more], ends=True)
        if pieces is None or not _is_note(after):
            raise _faulty(line)
        items = [item for text, n in pieces for item in _items(text, n)]
        return ", ".join(i.text for i in items) or rest[0] + OPENS[rest[0]], items, used
    if rest[:1] in ('"', "'"):
        whole = "\n".join([rest, *(text for _, text in more)])
        quoted = QUOTED.match(whole)
        if not quoted or not all(_is_note(text) for text in whole[quoted.end():].split("\n")):
            raise _faulty(line)
        return _plain(quoted[0]), [], len(more)
    block = BLOCK_TEXT.match(rest)
    if block:
        return _block_text(block[1], [text for _, text in more]), [], len(more)
    rows = [(n, text) for n, text in more if not _is_note(text)]
    if not _is_note(rest):
        value = " ".join(COMMENT.sub("", text).strip() for text in [rest, *(text for _, text in rows)])
        return value.strip(), [], len(more)
    if not rows:
        return "", [], len(more)
    first = rows[0][1].strip()
    if first[:1] != "-" and not KEY.match(first):
        # The value starts on the line after its name.
        value, items, _ = _value(rows[0][0], first, rows[1:])
        return value, items, len(more)
    items = _first_level(rows)
    return ", ".join(i.text for i in items), items, len(more)


def _first_level(rows):
    """The names or list items at the first level beneath a setting; deeper rows are passed over."""
    depth = len(rows[0][1]) - len(rows[0][1].lstrip())
    items, listed = [], rows[0][1].lstrip()[:1] == "-"
    for n, (line, text) in enumerate(rows):
        if len(text) - len(text.lstrip()) != depth:
            continue
        text = text.strip()
        if listed:
            text = text[1:].strip()
            if not text and n + 1 < len(rows):
                # A dash alone has its item on the next row.
                line, text = rows[n + 1][0], rows[n + 1][1].strip()
            braces = _split([(line, text)], ends=True)[0] if text.startswith("{") else None
            for piece, _ in braces or [(text, line)]:
                items += _items(piece, line)
        elif KEY.match(text):
            items += _items(text, line)
    return items


def _items(text, line):
    """The item a piece of text holds, if any: a name with its value, or a list's item."""
    key = KEY.match(text)
    if key:
        return [Item(_name(key), line, _plain(text[key.end():]))]
    text = _plain(text)
    return [Item(text, line)] if text else []


def _name(key):
    return _plain(key[1]) if key[1] else key[2].rstrip()


def _plain(text):
    """A value on one line without its quotation marks or the comment after it."""
    quoted = QUOTED.match(text)
    if not quoted:
        return text.strip() if text[:1] in ("[", "{") else COMMENT.sub("", text).strip()
    inner = re.sub(r"[ \t]*\n\s*", " ", quoted[0][1:-1])
    if quoted[0][0] == "'":
        return inner.replace("''", "'")
    return re.sub(r"\\(?:x([0-9a-fA-F]{2})|u([0-9a-fA-F]{4})|(.))", _escaped, inner)


def _escaped(found):
    code = found[1] or found[2]
    return chr(int(code, 16)) if code else {"n": "\n", "t": "\t"}.get(found[3], found[3])


def _block_text(mark, rows):
    """A value written as a block of text: `|` keeps its lines, and `>` joins those with no blank row between."""
    depth = next((len(row) - len(row.lstrip()) for row in rows if row.strip()), 0)
    text = "\n".join(row[depth:].rstrip() for row in rows).strip("\n")
    return text if mark == "|" else re.sub(r"\n(\n*)", lambda found: found[1] or " ", text)


def split_commas(text):
    """A list written as one text, such as `Read, Agent(a, b)`, split at each comma that is not inside brackets."""
    return [piece for piece, _ in _split([(0, text)], ends=False)[0]]


def _split(rows, ends):
    """Split rows of (line, text) at their commas, but not at one inside brackets or quotation marks.

    With `ends`, the rows open with a bracket and the split ends where it closes. Return the pieces, each with its
    line, how many rows after the first were used, and the text after the close; the pieces are None if it never
    closes.
    """
    pieces, piece, start = [], [], None
    # Each open bracket, with the number of `(` still open inside it. One of those is ordinary text once it closes.
    stack, quote, before = [] if ends else [["", 0]], "", ""

    def cut():
        text = "".join(piece).strip()
        if text:
            pieces.append((text, start))
        piece.clear()

    for used, (line, text) in enumerate(rows):
        at = 0
        while at < len(text):
            char = text[at]
            at += 1
            if quote:
                if char == "\\" and quote == '"':
                    char, at = text[at - 1:at + 1], at + 1
                elif char == quote:
                    quote = ""
            elif char == "#" and ends and text[at - 2:at - 1] in ("", " ", "\t"):
                break
            elif char in "\"'" and before in ("", ",", ":", "[", "{"):
                quote = char
            elif char in OPENS:
                stack.append([char, 0])
                if len(stack) == 1:
                    before = char
                    continue
            elif char == "(":
                stack[-1][1] += 1
            elif char == ")":
                stack[-1][1] -= stack[-1][1] > 0
            elif char == OPENS.get(stack[-1][0]):
                stack.pop()
                if not stack:
                    cut()
                    return pieces, used, text[at:]
            elif char == "," and len(stack) == 1 and not stack[0][1]:
                cut()
                before = char
                continue
            if not char.isspace():
                before = char
                if not piece:
                    start = line
            if piece or not char.isspace():
                piece.append(char)
        if piece:
            piece.append(" ")
    cut()
    return None if ends else pieces, len(rows) - 1, ""


# Codex settings.

# What opens a value that can run over lines, after a name whose own quotation marks may hold anything.
OPENS_LONG = re.compile(r"""(?:"(?:[^"\\]|\\.)*"|'[^']*'|[\w.\s-])++=\s*(\"{3}|'{3}|\[|\{)""")

def _read_toml(text):
    lines = lines_of(text)
    fault = _toml(text)[1]
    settings, body, body_line, table, at = [], "", 1, (), 0
    while at < len(lines):
        first = at
        at += 1
        if _is_note(lines[first]):
            continue
        found = _toml(lines[first])[0]
        # A text or a list may run over lines. It ends at the first line that makes it whole.
        opens = OPENS_LONG.match(lines[first])
        while found is None and opens and at < len(lines):
            at += 1
            if OPENS.get(opens[1], opens[1]) in lines[at - 1]:
                found = _toml("\n".join(lines[first:at]))[0]
        if found is None:
            raise _faulty(first + 1, "TOML")
        if lines[first].lstrip().startswith("["):
            table = _table(found)
            continue
        for name, value in _dotted(found, table):
            setting = _toml_setting(name, first + 1, value)
            if setting.value.strip():
                settings.append(setting)
            if name == "developer_instructions":
                # The newline straight after the opening marks is not part of the text.
                below = opens and opens.end() == len(lines[first].rstrip())
                body, body_line = setting.value, first + (2 if below else 1)
    if fault:
        # Each statement reads alone and the whole does not, as when a name is given twice.
        raise _faulty(fault, "TOML")
    return AgentFile(tuple(settings), body, body_line)


def _toml(text):
    """What Python's reader makes of a text, or None and the line it stopped at."""
    try:
        return tomllib.loads(text), None
    except (ValueError, RecursionError) as error:
        at = re.search(r"at line (\d+)", str(error))
        return None, int(at[1]) if at else text.count("\n") + 1


def _table(found):
    """The names in a table's heading, from what that line alone reads as."""
    names = []
    while found:
        found = found[0] if isinstance(found, list) else found
        for name in found:
            names.append(name)
            found = found[name]
            break
    return tuple(names)


def _dotted(found, names=()):
    """(dotted name, value) of each value in a table."""
    for name, value in found.items():
        inner = value if isinstance(value, list) else [value]
        if inner and all(isinstance(table, dict) and table for table in inner):
            for table in inner:
                yield from _dotted(table, (*names, name))
        else:
            yield ".".join((*names, name)), value


def _toml_setting(name, line, value):
    if isinstance(value, list):
        items = tuple(Item(_toml_text(item), line) for item in value)
        return Setting(name, line, ", ".join(i.text for i in items) or "[]", items)
    return Setting(name, line, _toml_text(value))


def _toml_text(value):
    return str(value).lower() if isinstance(value, bool) else str(value)
