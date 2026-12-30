#!/usr/bin/env python3
"""access.py: state what one agent file gives its agent, in the harness it is written for.

Usage:
  access.py FILE --harness NAME

NAME is a harness that references/harness-access.tsv has rows for. Everything said about a harness comes from that
table, so a new row changes what is printed with no change here.

Output: whether the harness would load the file; what each setting does, with its line, its source and the day that was
read; what the file grants; and what the agent reaches, which is also what the session decides and what is not settled.
The last line gives the number of lines above it. If it is missing, the output was cut short. A file whose settings
cannot be read, or that does not hold the agent's access, prints one line instead: 'Set aside:' and the reason.

Statements next to each other with the same source and date share one 'Source:' line, under the last of them. So a
statement's source is the next one below it. A statement that the table has no row for has none.

A setting is printed only as show.py would print its line, so a secret in it is masked.

Exit codes: 0 done; 2 a usage error or an unreadable path. This script changes no file.

How the table is read. A field or value may hold several spellings, separated by commas. In a value, `{name}` stands for
one character or more, `(any case)` ignores case, and `(any): Write` means that any value brings the tool Write. The
first row that matches a value is used, so `(other)` comes last. A row with no line in the file is for a setting left
out, or for `(always)`.
"""

import argparse
import os
import re
import sys
from collections import Counter
from typing import NamedTuple

# Write no bytecode beside the scripts: a review changes no file, and an import would otherwise leave __pycache__.
sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import agentfile  # noqa: E402
import secrets_mask  # noqa: E402
import show  # noqa: E402

EXIT_DONE, EXIT_USAGE = 0, 2

TABLE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "references", "harness-access.tsv")
# The kinds of access, in the order they are printed. A row may also say 'all' or 'none'.
KINDS = ("read", "write", "shell", "web", "agents", "one server", "every server", "other", "unknown")
SERVERS = ("one server", "every server")

# The words of the table's own form.
ANY, ANY_CASE, BRINGS, LEFT_OUT, OTHER, ALWAYS = "(any)", "(any case) ", "(any): ", "(left out)", "(other)", "(always)"

# The longest part of a setting that is printed.
LONGEST = 60


class Row(NamedTuple):
    """One row of the table."""
    harnesses: str
    field: str
    value: str
    effect: str
    access: str
    statement: str
    source: str
    read: str

    @property
    def whole(self):
        """Whether the row is about the setting itself, not a value or an entry of its list."""
        return self.value in (LEFT_OUT, "true", "false") or self.value.startswith(ANY)

    @property
    def cited(self):
        return f"Source: {self.source}. Read {self.read}."


class Statement(NamedTuple):
    """What a row says of the file. A removal takes away the grant of the same `thing`; `name` is how it is printed."""
    row: Row | None
    line: int | None
    label: str
    text: str
    thing: object = None
    name: str = ""

    @property
    def place(self):
        return ", ".join(filter(None, (f"line {self.line}" if self.line else "", self.label)))


class Access(NamedTuple):
    """`grants` has the names of what the file grants by kind, and `everything` says that a row granted all."""
    statements: list
    everything: bool
    grants: dict
    taken: list
    decided: list
    unsettled: list
    reaches: list

    @property
    def loads(self):
        return not any(said.row and said.row.effect == "not loaded" for said in self.statements)


def table():
    with open(TABLE, encoding="utf-8") as file:
        return [Row(*line.rstrip("\n").split("\t")) for line in file][1:]


def _match(value, entry):
    """The match of a value or an entry with a row's value, or None."""
    if value.startswith(ANY):
        return re.match("", entry)
    # An empty list or pair of braces is no name, so only a row that writes it, or any value, matches it.
    if entry in ("[]", "{}") and value != entry or value == LEFT_OUT:
        return None
    if value == OTHER:
        return re.match("", entry)
    for spelling in value.removeprefix(ANY_CASE).split(", "):
        form = re.sub(r"\\{(\w+)\\}", lambda name: "(?P<server>.+?)" if name[1] == "server" else ".+?",
                      re.escape(spelling))
        found = re.fullmatch(form, entry, re.S | (re.I if value.startswith(ANY_CASE) else 0))
        if found:
            return found
    return None


class _Reader:
    """Matches the settings of one file with the rows of its harness."""

    def __init__(self, path, rows):
        self.settings = agentfile.read(path).settings
        self.dotted = str(path).lower().endswith(".toml")
        self.masked = secrets_mask.mask(agentfile.read_text(path))
        self.lines = agentfile.lines_of(self.masked)
        self.rows = rows
        parts = [setting.name.split(".") for setting in self.settings]
        self.under = Counter(".".join(each[:n]) for each in parts for n in range(1, len(each) + 1))

    def _shown(self, text, line):
        """A part of a line, cut short if it is long, or None where the masked file does not hold it."""
        for form in (text, secrets_mask.mask(text)):
            if form in self.lines[line - 1]:
                return form if len(form) <= LONGEST else form[:LONGEST - 1] + "…"
        return None

    def _named(self, name, line):
        # A dotted name is on no one line, so each part of it is looked for in the whole masked file.
        return f"`{name}`" if all(part in self.masked for part in name.split(".")) else f"the setting on line {line}"

    def _whole(self, setting, name):
        """A setting by its name, with its value where that is one text on the same line."""
        named = self._named(name, setting.line)
        shown = None if setting.items or name != setting.name else self._shown(setting.value, setting.line)
        return f"{named[:-1]}{' = ' if self.dotted else ': '}{shown}`" if shown and named[0] == "`" else named

    def _rows_for(self, name):
        """(field, row) for a setting. For a dotted name, the rows for its longest leading part come first."""
        parts = name.split(".") if self.dotted else [name]
        fields = [".".join(parts[:n]) for n in range(len(parts), 0, -1)]
        found = [(field, row) for field in fields for row in self.rows
                 if field[:1] != "(" and field in row.field.split(", ")]
        return found or [(name, row) for row in self.rows if row.field == OTHER]

    def _say(self, row, field, setting, text, line, found):
        """What a row says of a setting, or of one entry of its list."""
        name = setting.name
        if self.dotted:
            # A row covers all that is under its field. What is taken away is what the row names. Anything else goes by
            # the name one part longer where that covers several settings, as `mcp_servers.docs` may.
            above = ".".join(name.split(".")[:field.count(".") + 1 + (row.effect != "removes")])
            if row.effect == "removes" or self.under[above] > 1:
                name = above
        label = self._named(name, line)
        if self._listed(setting) and not row.whole:
            shown = self._shown(text, line)
            entry = f"`{shown}`" if shown else f"the entry on line {line}"
        else:
            entry = self._whole(setting, name)
            label = "" if "`{entry}`" in row.statement else label
        thing, name, server = row.value.removeprefix(BRINGS), entry, None
        if found and "server" in found.re.groupindex:
            shown = self._shown(found["server"], line)
            server = f"`{shown}`" if shown else f"named on line {line}"
            thing, name = ("one server", found["server"]), server
        elif row.whole:
            thing, name = (thing, f"`{thing}`") if row.value.startswith(BRINGS) else (field, f"`{field}`")
        return Statement(row, line, label, _fill(row, entry, server), thing, name)

    def _listed(self, setting):
        """Whether a setting holds a list: one that grants, removes or offers something by an entry's name."""
        return any(row.effect in ("grants", "removes", "offers") and not row.whole
                   for _, row in self._rows_for(setting.name))

    def _of(self, setting):
        """The statements about one setting."""
        rows, listed, entries = self._rows_for(setting.name), self._listed(setting), [(setting.value, setting.line)]
        if listed:
            entries = [(item.text, item.line) for item in setting.items] or [
                (text, setting.line) for text in agentfile.split_commas(setting.value)]
        for text, line in entries:
            value = text.split("(")[0].strip() if listed else text
            matched = [(row, field, found) for field, row in rows if (found := _match(row.value, value))]
            if not matched:
                yield Statement(None, line, "", f"The table has no row for {self._whole(setting, setting.name)}.")
            elif matched[0][0].value.startswith(BRINGS):
                matched = [each for each in matched if each[0].value.startswith(BRINGS)]
            else:
                matched = matched[:1]
            yield from (self._say(row, field, setting, text, line, found) for row, field, found in matched)

    def statements(self):
        """First the statements that stop the file loading, the rest in the file's order, then those about no line."""
        names = {setting.name for setting in self.settings}
        said = [each for setting in self.settings for each in self._of(setting)]
        for row in self.rows:
            if row.value == LEFT_OUT and names.isdisjoint(row.field.split(", ")):
                name = f"`{row.field}`"
                said.append(Statement(row, None, "no line", _fill(row, f"{name}, left out,"), row.field, name))
            elif row.field == ALWAYS:
                said.append(Statement(row, None, "every file", _fill(row), row.value))
        return sorted(said, key=lambda each: not each.row or each.row.effect != "not loaded")


def _fill(row, entry="", server=""):
    return re.sub(r"`\{(entry|server)\}`", lambda name: entry if name[1] == "entry" else server, row.statement)


def _about(said, rows):
    """{(kind, thing): name} for what a statement is about.

    'All' is each tool that the harness's table grants by name in that field, and every server.
    """
    if said.row.access != "all":
        return {(kind, said.thing): said.name for kind in said.row.access.split(", ") if kind != "none"}
    tools = [row for row in rows if (row.field, row.effect) == (said.row.field, "grants") and row.access in KINDS
             and not row.whole and "{" not in row.value and row.access not in SERVERS and row.value != OTHER]
    return {**{(row.access, row.value): f"`{row.value.removeprefix(ANY_CASE).split(', ')[0]}`" for row in tools},
            ("every server", "every server"): ""}


def _combine(statements, rows):
    """Add up what the statements grant, take away what they remove, and add what the file does not decide."""
    def by(effect):
        return [said for said in statements if said.row and said.row.effect == effect]

    def in_order(kinds):
        kinds = set(kinds)
        return [kind for kind in KINDS if kind in kinds]

    given, taken = {}, []
    for said in by("grants"):
        for key, name in _about(said, rows).items():
            given.setdefault(key, name)
    for said in by("removes"):
        removed = said.row.access
        if removed == "none":
            continue
        gone = [each for each in given if each[1] == said.thing or removed == "every server" and each[0] in SERVERS]
        # One server fewer than every server is still every server but that one.
        if gone or removed == "one server" and any(kind == "every server" for kind, _ in given):
            taken.append({"every server": removed, "one server": f"the server {said.name}"}.get(removed, said.name))
        for each in gone:
            del given[each]
    grants = {kind: [name for (each, _), name in given.items() if each == kind and name]
              for kind in in_order(kind for kind, _ in given)}
    decided, unsettled = (in_order(kind for said in by(effect) for kind, _ in _about(said, rows))
                          for effect in ("decided elsewhere", "not settled"))
    return Access(statements, any(said.row.access == "all" for said in by("grants")), grants, taken, decided, unsettled,
                  in_order((*grants, *decided, *unsettled)))


def read(path, harness):
    """What a file gives its agent. Raise agentfile.Unreadable, with a line, for a file to set aside."""
    rows = [row for row in table() if harness in row.harnesses.split(", ")]
    statements = _Reader(path, rows).statements()
    for said in statements:
        if said.row and said.row.effect == "not reviewed":
            raise agentfile.Unreadable(f"line {said.line}: {said.text} {said.row.cited}", said.line)
    return _combine(statements, rows)


def lines_for(path, harness):
    """The access statement, line by line."""
    access, said = read(path, harness), {}
    for each in access.statements:
        # Two rows may say the same of one setting, as may one row of two settings under the same name.
        said.setdefault((each.label, each.text), each)
    refusals = sum(each.row is not None and each.row.effect == "not loaded" for each in said.values())
    why = "the first statement says" if refusals == 1 else f"the first {refusals} statements say"
    loads = f"no, as {why}" if refusals else "yes, as far as its settings show"
    lines = [f"Harness: {harness}", f"Loads: {loads}", ""]
    cited = [f"    {each.row.cited}" if each.row else "" for each in said.values()]
    for each, source, below in zip(said.values(), cited, [*cited[1:], ""]):
        lines += [f"{each.place}: {each.text}", *([source] if source not in ("", below) else [])]
    lines += ["", "The file grants: " + ("all" if access.everything else ", ".join(access.grants) or "nothing")]
    lines += ["  taken away again: " + ", ".join(access.taken)] if access.taken else []
    lines += [f"  {kind}" + (": " + ", ".join(names) if names else "") for kind, names in access.grants.items()]
    lines += ["The session decides: " + ", ".join(access.decided)] if access.decided else []
    lines += ["Not settled: " + ", ".join(access.unsettled)] if access.unsettled else []
    return [*lines, "The agent reaches: " + (", ".join(access.reaches) or "nothing")]


def run(script, description, make_lines, argv):
    """Print make_lines(path, harness) for the file and harness on the command line, or why the file is set aside."""
    parser = argparse.ArgumentParser(description=description, usage=argparse.SUPPRESS, allow_abbrev=False,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("file", metavar="FILE")
    parser.add_argument("--harness", metavar="NAME", required=True,
                        choices=list(dict.fromkeys(name for row in table() for name in row.harnesses.split(", "))))
    args = parser.parse_args(argv)
    try:
        lines = make_lines(args.file, args.harness)
    except agentfile.Unreadable as error:
        if error.line is None:
            print(f"{script}: {args.file} {error}", file=sys.stderr)
            return EXIT_USAGE
        lines = [f"Set aside: {error}"]
    show.print_lines(lines)
    return EXIT_DONE


if __name__ == "__main__":
    sys.exit(run("access.py", __doc__, lines_for, sys.argv[1:]))
