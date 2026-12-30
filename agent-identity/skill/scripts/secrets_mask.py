"""secrets_mask.py: mask the secrets in a text.

Imported by the other scripts, never run. mask() gives the text with each secret replaced by '[masked: kind]', and
found() gives the line and kind of each. Mask a whole file and only then take a line from it: the middle lines of a
private key look like no secret on their own. Each line of a secret that covers several is masked, so every line
keeps its number, and a masked text masked again does not change.

Only known forms are recognised:
  published forms of key, a private key, and a password in an address;
  what follows `password=`, `passwd=` or `--password `, except an unquoted value of small letters only after the last,
    which is a word in a sentence;
  eight characters or more, with a letter and a digit, given with `:` or `=` to a name that is, or ends in, one of
    NAMES. Where the rest of the name's line is empty or a YAML block mark, the value is on the first line below that
    is not blank, if that line is indented further. No later line of a block counts.

A value in quotation marks or backticks ends at the closing mark on its line, whatever stands between. A mark that is
escaped, or doubled as in YAML, does not close it, unless the line has no other. After one of NAMES the first word of
such a value is tested, and all of it is masked or none, so a sentence prints. Any other value ends at the next space,
quotation mark or backtick, or at the `@` in an address, and a full stop, comma, semicolon or bracket at its end is
left out.

A reference such as `${API_KEY}` is not a secret where it is the whole value (REFERENCE). A bare `$NAME` counts only in
capital letters and underscores: with a digit or a small letter it could be a password.

Nothing here raises an error about a text, so no message can hold a part of one.
"""

import re

# Published forms of key, each with the words a masked one prints. They start from subagent-ledger's
# `credential_shapes`. Inside a word, `sk-` counts only where a capital letter follows, so an ordinary name such as
# task-decomposition-expert prints.
_SK = r"(?:(?<![A-Za-z0-9])|(?=sk-[a-z0-9_-]*[A-Z]))sk-"
FORMS = tuple((kind, re.compile(form)) for kind, form in (
    ("an Anthropic API key", _SK + r"ant-[A-Za-z0-9_-]{20,}"),
    ("an API key", _SK + r"(?:proj-)?[A-Za-z0-9_-]{20,}"),
    ("a Perplexity API key", r"pplx-[A-Za-z0-9]{20,}"),
    ("a Google API key", r"AIza[0-9A-Za-z_-]{35}"),
    ("a GitHub token", r"gh[pousr]_[A-Za-z0-9]{36,}"),
    ("a GitHub token", r"github_pat_[A-Za-z0-9_]{40,}"),
    ("a Slack token", r"xox[abprs]-[A-Za-z0-9-]{10,}"),
    ("an AWS access key", r"AKIA[0-9A-Z]{16}"),
    ("a Google access token", r"ya29\.[0-9A-Za-z_-]{20,}"),
    ("a bearer token", r"[Bb]earer [A-Za-z0-9._~+/-]{20,}=*"),
    ("a private key", r"-----BEGIN [A-Z ]*PRIVATE KEY(?: BLOCK)?-----[\s\S]*?"
                      r"(?:-----END [A-Z ]*PRIVATE KEY(?: BLOCK)?-----|\Z)"),
))
IN_ADDRESS, PASSWORD, NAMED = "a password in an address", "a password", "a password, token or key"

# The names a secret is given to, where `-` counts as `_`. `max_tokens` is not one: it ends in `tokens`.
NAMES = ("password", "passwd", "secret", "token", "api_key", "apikey", "access_key", "private_key", "secret_key")

# Braces hold spaces, as in `${{ secrets.NAME }}`; a mark of this script's own is one piece too.
_BRACED = r"\$\{\{[^{}\n]*\}\}|\$\{[^{}\n]*\}"
_MARK = r"\[masked: (?:" + "|".join(sorted({kind for kind, _ in FORMS} | {IN_ADDRESS, PASSWORD, NAMED})) + r")\]"
_TAIL = ".,;)]}>"
_ENDS = f"[{re.escape(_TAIL)}]*"

ADDRESS = re.compile(rf"""(?<=://)[^/\s:@"'<>,]*:((?:{_BRACED}|[^/\s@"'<>])++)(?=@)""")
# What stands before a value. After the first three (`given`), any value is a password. After a name, quotation marks
# or Markdown's asterisks may stand on either side of the `:` or `=`.
LABEL = re.compile(r"(?i)(?P<given>password=|passwd=|(?P<option>--password +))(?=\S)"
                   r"|(?:" + "|".join(NAMES).replace("_", "[_-]") + r")[\\\"'`*]*[ \t]*(?P<sign>[:=]+)"
                   r"[\\\"'`*]*[ \t]*")
# What stands between a name and a value below it: a block mark, line ends, and the value's own indent and list mark.
BELOW = re.compile(r"(?:[|>][-+0-9]*)?+(?:[ \t\r]*+\n)++([ \t]+)(?:- +)?")
# An opening quotation mark: one straight after `password=`, and the last one before any value, with its backslashes.
QUOTE = re.compile(r"""\\?"|'""")
OPENING = re.compile(r"""(?<!\\)(\\*+["'`])[\\* \t]*\Z""")
VALUE = re.compile(rf"""[\\"'`*]*((?:{_MARK}|{_BRACED}|[^\s"'`])++)""")
REFERENCE = re.compile(rf"(?:\$\{{\w+\}}|\$\{{\{{\s*(?:secrets|vars)\.\w+\s*\}}\}}|\$[A-Z_]+|{_MARK}){_ENDS}")
DEFAULT = re.compile(rf"\$\{{\w+:-([^\n]*)\}}{_ENDS}")
BARE = re.compile(r"\$[A-Za-z_]\w*")


def _is_secret(value, given):
    """Whether a value is a secret, not a reference to one. `given` says that any value here is a password."""
    default = DEFAULT.fullmatch(value)
    if default:
        value = default[1]
    if REFERENCE.fullmatch(value):
        return False
    value = value.rstrip(_TAIL)
    if given or BARE.fullmatch(value):
        return bool(value)
    return len(value) >= 8 and any(c.isalpha() for c in value) and any(c.isdigit() for c in value)


def _value_starts(text, label):
    """Where the value of a label starts: straight after it, or on a line below that is indented further."""
    below = BELOW.match(text, label.end())
    before = text[text.rfind("\n", 0, label.start()) + 1:label.start()] if below else ""
    # A list's mark counts as part of the indent.
    return below.end() if below and len(below[1]) > len(before) - len(before.lstrip(" \t-")) else label.end()


def _closing(text, at, opening):
    """The match from `at`, straight after an opening quotation mark, to the closing one on the line, or None. Its first
    group is the value. A mark with more backslashes before it than the opening one has is escaped. Of three together,
    as in TOML, the first closes. Where every mark is escaped or doubled, the last one closes."""
    mark, slashes = opening[-1], len(opening) - 1
    value = rf"(?:[^\\{mark}\n]|(?:{mark}{mark})++(?!{mark})|\\++(?!{mark})|\\{{{slashes + 1},}}+{mark})*+"
    return re.compile(rf"({value}|[^\n]*)\\{{0,{slashes}}}{mark}").match(text, at)


def _quoted_end(text, label, start):
    """Where the value at `start` ends, if a quotation mark stands before it and is closed on the line. If not, 0."""
    sign = label.end("sign") if label["sign"] else label.end()
    line = text.rfind("\n", sign, start) + 1
    before = text[line or sign:start]
    opening = OPENING.search(before)
    if not opening:
        return 0
    if not before[:opening.start()].strip("*") and opening[1] not in text[label.start():sign]:
        # In '`token:` x' the mark after the name closes the one before it, and x is not quoted.
        name = label.start()
        while name and (text[name - 1].isalnum() or text[name - 1] in "_-"):
            name -= 1
        if text.endswith(opening[1], 0, name):
            return 0
    closing = _closing(text, start, opening[1])
    return closing.end(1) if closing else 0


def _named_values(text):
    """(start, end, kind) of each secret that a label such as `token:` or `--password ` stands before."""
    done = 0
    for label in LABEL.finditer(text):
        # A label inside the value before it adds nothing: the end of that value was tested with the whole.
        if label.end() < done:
            continue
        given = label["given"] is not None
        quote = QUOTE.match(text, label.end()) if given else None
        closing = _closing(text, quote.end(), quote[0]) if quote else None
        if closing:
            start, end, value = label.end(), closing.end(), closing[1].strip("\\\"'")
            done = end
        else:
            found = VALUE.match(text, _value_starts(text, label))
            if not found:
                continue
            (start, done), value = found.span(1), found[1]
            end = start + len(value.rstrip(_TAIL))
            # In a sentence the option is followed by a word: 'Never use --password here.'
            if label["option"] and start == label.end() and re.fullmatch("[a-z]+", text[start:end]):
                continue
        if _is_secret(value, given):
            if not closing:
                end = max(end, _quoted_end(text, label, start))
                done = max(done, end)
            yield start, end, PASSWORD if given else NAMED


def _spans(text):
    """(start, end, kind) of each secret in order. Where two overlap they are one, under the first one's kind."""
    spans = [(m.start(), m.start() + len(m[0].rstrip("\n")), kind) for kind, form in FORMS for m in form.finditer(text)]
    spans += [(*m.span(), IN_ADDRESS) for m in ADDRESS.finditer(text) if _is_secret(m[1], True)]
    spans += _named_values(text)
    merged = []
    for start, end, kind in sorted(spans, key=lambda span: span[:2]):
        if merged and start < merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], end)
        else:
            merged.append([start, end, kind])
    return merged


def mask(text):
    """The text with each secret masked, line for line."""
    out, at = [], 0
    for start, end, kind in _spans(text):
        out += [text[at:start], "\n".join([f"[masked: {kind}]"] * (text.count("\n", start, end) + 1))]
        at = end
    return "".join(out) + text[at:]


def found(text):
    """(line, kind) of each secret, by the line it starts on."""
    out, line, at = [], 1, 0
    for start, _, kind in _spans(text):
        line, at = line + text.count("\n", at, start), start
        out.append((line, kind))
    return out
