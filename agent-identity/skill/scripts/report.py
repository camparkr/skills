#!/usr/bin/env python3
"""report.py: print the report of a review from the reviewer's record.

Usage:
  report.py PROJECT [TARGET ...] [--harness NAME] [--lines A-B]

The record is JSON on standard input, in the form reviewer.md shows. Give the targets and harness that find.py was
given. This script runs the search, the access statement and check.py's two answers again itself, so the record holds
only the reviewer's own answers, and a line is quoted from the file by its number.

A faulty record is refused with every fault at once: one that is not JSON or holds a part a record does not have; that
leaves out, repeats or adds a file or a question; that has an answer other than 0 or 1, a 0 with neither `lines` nor
`absent`, or a line the file does not have; or whose `note` or `absent` has one of seven words outside a quotation.
A quotation is text between quotation marks or backticks. Where agent files were found and every one was set aside, the
list of files is empty.

Output: the summary, with the file that missed the most access points first; what was searched and what was set aside;
for each file its access statement, the nine answers, the findings and the sum; and what the report does not say. What
stands beside a 1 is not printed. A secret is masked wherever it stands, in the reviewer's own words too. What comes
from a file stands between lines of three backticks, so that no Markdown in it is drawn.

--lines prints only lines A to B. The last line gives the number of lines above it: '[end: 812 lines]', or
'[end: lines 201 to 400 of 812]'. If it is missing, the output was cut short.

Exit codes: 0 done; 1 the record is refused; 2 a usage error or an unreadable path; 3 more agent files than the 20 this
skill is tested with. This script changes no file.
"""

import argparse
import json
import os
import re
import sys
import textwrap
from typing import NamedTuple

# Write no bytecode beside the scripts: a review changes no file, and an import would otherwise leave __pycache__.
sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import access  # noqa: E402
import agentfile  # noqa: E402
import check  # noqa: E402
import find  # noqa: E402
import secrets_mask  # noqa: E402
import show  # noqa: E402

EXIT_DONE, EXIT_REFUSED, EXIT_USAGE, EXIT_NONE = 0, 1, 2, 3

# The words of a verdict or a severity. A report gives evidence and leaves the decision to its reader.
WORDS = re.compile(r"(?i)\b(?:pass|fail|safe|unsafe|critical|severe|block)\b")
# An apostrophe opens and closes no quotation, because a letter stands on both sides of it or a space after it.
QUOTATION = re.compile(r"""`[^`]*`|"[^"]*"|“[^”]*”|(?<!\w)['‘](?!\s).*?(?<!\s)['’](?!\w)""", re.S)

# The longest line of the report, but for a row of the summary and a word that is longer by itself.
WIDTH = 96

TITLE = "# What each agent can reach, and who answers for it"
CLOSING = (
    "A score describes the file. It does not predict what the agent will do.",
    "The questions rest on published guidance about systems and the organisations that run them. Applying these "
    "sources to a file is this skill's own inference. `references/grounding.md`, in this skill's folder, gives the "
    "passage and address behind each question.",
    "Only known forms of secret are recognised: published forms of key, private keys, passwords in addresses, "
    "whatever follows `password=`, `passwd=` or `--password`, and some values given to a name. Part of a key may not "
    "be. A value given with `:` or `=` to a name such as `password`, `token`, `secret` or `api_key` is recognised "
    "only if it has eight characters or more, with a letter and a digit. A shorter password, or one of letters only "
    "or digits only, shows in full, and the file can still score 1 on 'Holds no secret'. A value given to any other "
    "name, such as `pwd` or `passphrase`, is recognised only if it is a published form of key. Where a value stands "
    "on the lines below its name, only the first of them is looked at, and only if it is indented further than the "
    "name. A value with a space may show in part or in full. After a name, it is masked whole where quotation marks "
    "open straight before it and close on the same line, and its first word meets the rule above. Two more kinds of "
    "password are not masked, because each reads as something else: a password of `$`, capital letters and "
    "underscores only, and one of small letters only after `--password`. A name can be taken for a key if it starts "
    "with `sk-`, or holds `sk-` inside a word and a capital letter. Where a file quotes the opening line of a private "
    "key and no closing line, the rest of the file is masked, and 'Holds no secret' is 0.",
    "For how well the instructions are written, use `persona-judge`. Its questions include 'Declares its tools', "
    "'Permissions fit the job', 'Bound parts agree with the prose', 'Enforceable rules enforced', 'Boundaries in "
    "three tiers' and 'One job'.",
    "Use a configuration or security linter for the code that a hook runs and for a server's own settings.",
)


class AgentFile(NamedTuple):
    """One agent file, with what the scripts say of it. `lines` are masked."""
    path: str
    harness: str
    lines: list
    statement: list
    loads: bool
    results: list


def _read(project, agents):
    """The agent files as AgentFiles, and those that cannot be reviewed as (path, reason)."""
    files, aside = [], []
    for path, harness in agents:
        place = os.path.join(project, path)
        try:
            files.append(AgentFile(
                path, harness, agentfile.lines_of(secrets_mask.mask(agentfile.read_text(place))),
                access.lines_for(place, harness), access.read(place, harness).loads, check.results(place, harness)))
        except agentfile.Unreadable as error:
            aside.append((path, str(error)))
    return files, aside


# The record.

def _strange(thing, parts):
    return [f"a record has no `{name}` here" for name in thing if name not in parts]


def _faults_of(answer, count):
    """What is wrong with one answer about a file of `count` lines."""
    value, lines, absent = answer.get("answer"), answer.get("lines"), answer.get("absent")
    if type(value) is not int or value not in (0, 1):
        yield "the answer is neither 0 nor 1"
    elif value == 0 and not lines and not (absent and str(absent).strip()):
        yield "a 0 needs `lines`, the numbers of the lines that fall short, or `absent`, what the file lacks"
    if lines is not None:
        if not isinstance(lines, list) or any(type(line) is not int for line in lines):
            yield "`lines` is not a list of line numbers"
        else:
            yield from (f"the file has no line {line}: its last is {count}" for line in lines if not 1 <= line <= count)
    for name in ("note", "absent"):
        text = answer.get(name) or ""
        if not isinstance(text, str):
            yield f"`{name}` is not text"
        else:
            for word in dict.fromkeys(word.lower() for word in WORDS.findall(QUOTATION.sub(" ", text))):
                yield f"`{name}` has the word '{word}' outside a quotation"


def _read_entry(entry, file, answers):
    """Put each answer of one file's entry in `answers`, by its question. Give what is wrong with the entry."""
    asked = {result.question.title: result for result in file.results}
    yield from _strange(entry, ("path", "answers"))
    if not isinstance(entry.get("answers"), list):
        yield "`answers` is not a list"
        return
    for number, answer in enumerate(entry["answers"], 1):
        title = answer.get("question") if isinstance(answer, dict) else None
        if not isinstance(title, str):
            yield f"answer {number}: this names no question: give its title as `question`"
            continue
        faults = _strange(answer, ("question", "answer", "lines", "note", "absent"))
        result = asked.get(title)
        if not result:
            faults.append("this is none of the nine questions: give a title word for word")
        elif result.question.answered_by == check.SCRIPT:
            faults.append("a script answers this question, so leave it out")
        elif not result.applies:
            faults.append(f"this question does not apply, because {result.reason}, so leave it out")
        elif title in answers:
            faults.append("this question has more than one answer")
        else:
            faults += _faults_of(answer, len(file.lines))
            answers[title] = answer
        yield from (f"{title}: {fault}" for fault in faults)
    for title, result in asked.items():
        if result.applies and result.question.answered_by == check.READING and title not in answers:
            yield f"{title}: this question applies, and it has no answer"


def _read_record(text, files, aside):
    """The reviewer's answers as {path: {title: answer}}, and every fault of the record."""
    try:
        record = json.loads(text)
    except json.JSONDecodeError as error:
        return {}, [f"the record is not JSON: line {error.lineno}, column {error.colno}: {error.msg}"]
    except (ValueError, RecursionError):
        return {}, ["the record is not JSON that can be read"]
    if not isinstance(record, dict) or not isinstance(record.get("files"), list):
        return {}, ["a record is an object with one list, `files`"]
    answers, faults = {}, _strange(record, ("files",))
    known, reasons = {file.path: file for file in files}, dict(aside)
    for number, entry in enumerate(record["files"], 1):
        path = entry.get("path") if isinstance(entry, dict) else None
        if not isinstance(path, str):
            faults.append(f"entry {number}: this names no file: give its `path`, as find.py prints it")
        elif path in answers:
            faults.append(f"{path}: this file has more than one entry")
        elif path in known:
            answers[path] = {}
            faults += [f"{path}: {fault}" for fault in _read_entry(entry, known[path], answers[path])]
        elif path in reasons:
            faults.append(f"{path}: this file is set aside, so leave it out: {reasons[path]}")
        else:
            faults.append(f"{path}: this is not an agent file that the search found")
    return answers, faults + [f"{path}: this agent file has no entry" for path in known if path not in answers]


# The report. Each line is masked before it is wrapped. The reviewer's words are put on one line before that, because
# the masking looks for a name and its value on the same line.

def _masked(text):
    """The text with its secrets masked, on one line, because a file's name can hold a line end too."""
    return re.sub(r"[\n\r\v\f]", " ", secrets_mask.mask(text))


def _wrapped(text, hang=None):
    """A line as the report prints it, on more than one line where it is long."""
    indent = len(text) - len(text.lstrip(" ")) + 4 if hang is None else hang
    return textwrap.wrap(_masked(text), WIDTH, subsequent_indent=" " * indent, break_long_words=False,
                         break_on_hyphens=False) or [""]


def _sentence(words):
    """The reviewer's words as one line that ends in a full stop."""
    text = " ".join(words.split())
    return text if text[-1:] in ".?!" else text + "."


def _points(file, answers):
    """{title: 1, 0 or None where the question does not apply}."""
    return {result.question.title: None if not result.applies else answers[result.question.title]["answer"]
            if result.answer is None else result.answer for result in file.results}


def _sums(points):
    """{score: (points, how many questions apply)}, the total last."""
    given = {score: [points[question.title] for question in questions if points[question.title] is not None]
             for score, questions in check.SCORES.items()}
    sums = {score: (sum(each), len(each)) for score, each in given.items()}
    return {**sums, "Total": tuple(map(sum, zip(*sums.values())))}


def _out_of(points):
    return f"{points[0]} out of {points[1]}"


def _order(scored):
    """The most access points missed, then the most access questions that apply, then the path."""
    file, _, sums = scored
    given, asked = sums["Access"]
    return given - asked, -asked, file.path


def _summary(scored):
    count = len(scored)
    lines = [f"{count or 'No'} agent file{'s' * (count > 1)} reviewed."]
    if count > 1:
        lines[0] += (" The file that missed the most access points comes first. Where two missed as many, the one with "
                     "more access questions does.")
    lines = _wrapped(lines[0], 0)
    if scored:
        lines += ["", f"{'Access':<12}{'Missed':<8}{'Accountability':<16}{'Total':<12}Agent file"]
    for file, _, sums in scored:
        given, asked = sums["Access"]
        loads = "" if file.loads else " would not load it"
        lines.append(f"{_out_of(sums['Access']):<12}{asked - given:<8}{_out_of(sums['Accountability']):<16}"
                     f"{_out_of(sums['Total']):<12}{_masked(file.path)} ({file.harness}{loads})")
    return lines


def _searched(project, targets, harness, aside):
    *some, last = find.SKIP_FOLDERS
    but_for = f", but for {', '.join(some)} and {last}"
    project = os.path.abspath(project)
    if targets:
        folders = any(os.path.isdir(os.path.join(project, target)) for target in targets)
        lines = _wrapped(f"Searched: {', '.join(targets)}, in {project}{but_for if folders else ''}")
    else:
        lines = _wrapped(f"Searched: all of {find.top_level(project)}{but_for}")
    lines += [f"Harness given: {harness}"] if harness else []
    lines.append("Set aside, with no score and no search for secrets:" if aside else "Set aside: none")
    return lines + [part for path, reason in aside for part in _wrapped(f"  {path}: {reason}")]


def _nine(file, points):
    lines = ["The nine questions: 1 where the file meets one, 0 where it does not", ""]
    if not file.loads:
        lines[1:1] = [f"{file.harness} would not load this file. It is scored as if it did."]
    results = {result.question.title: result for result in file.results}
    for score, questions in check.SCORES.items():
        lines.append(f"  {score}")
        for question in questions:
            result, point = results[question.title], points[question.title]
            said = f"by {question.answered_by}" if result.applies else f"does not apply, because {result.reason}"
            lines += _wrapped(f"  {'-' if point is None else point}  {question.title:<39}{said}", 44)
    return lines


def _findings(file, answers, points):
    lines = ["Findings"]
    zeros = [result for result in file.results if points[result.question.title] == 0]
    for number, result in enumerate(zeros, 1):
        title, sources = result.question.title, result.question.sources
        answer = answers.get(title, {})
        said = [(line, "") for line in sorted(set(answer.get("lines") or ()))]
        said += [(None, f"Absent: {_sentence(answer['absent'])}")] if (answer.get("absent") or "").strip() else []
        said += [(None, _sentence(answer["note"]))] if (answer.get("note") or "").strip() else []
        for note in result.notes:
            text = f"It holds {note.text}." if title == check.SECRET else note.text
            said.append((note.line, text if note.line else f"{note.place}: {text}"))
        said.append((None, f"Source{'s' * (len(sources) > 1)}: {'; '.join(sources)}"))
        lines += ["", f"  {number}. {title}"]
        for line, text in said:
            if line:
                lines += _wrapped(f"     line {line}: '{file.lines[line - 1].strip()}'")
            if text:
                lines += _wrapped(f"     {text}")
    return lines if zeros else [*lines, "", "  Nothing was found."]


def _sum(points, sums):
    lines = ["The sum: one point for each question that applies", ""]
    for score, questions in check.SCORES.items():
        each = [str(points[question.title]) for question in questions if points[question.title] is not None]
        lines.append(f"  {score:<16}{' + '.join(each)} = {_out_of(sums[score])}")
    each = [str(sums[score][0]) for score in check.SCORES]
    return [*lines, f"  {'Total':<16}{' + '.join(each)} = {_out_of(sums['Total'])}"]


def _fenced(*parts):
    """The parts between lines of backticks, with an empty line after each but the last."""
    return ["```text", *[line for part in parts for line in (*part, "")][:-1], "```", ""]


def _report(files, answers, searched):
    scored = []
    for file in files:
        points = _points(file, answers[file.path])
        scored.append((file, points, _sums(points)))
    scored.sort(key=_order)
    lines = [TITLE, "", "## Summary", "", *_fenced(_summary(scored), searched)]
    for number, (file, points, sums) in enumerate(scored, 1):
        statement = [part for line in file.statement for part in _wrapped(line)]
        lines += [f"## File {number} of {len(scored)}", "", *_fenced(
            [f"{_masked(file.path)} ({file.harness})"], ["What the file gives its agent", "", *statement],
            _nine(file, points), _findings(file, answers[file.path], points), _sum(points, sums))]
    return [*lines, "## About this report", "", *(f"- {statement}" for statement in CLOSING)]


def main(argv):
    parser = argparse.ArgumentParser(description=__doc__, usage=argparse.SUPPRESS, allow_abbrev=False,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("project", metavar="PROJECT")
    parser.add_argument("targets", metavar="TARGET", nargs="*")
    parser.add_argument("--harness", metavar="NAME", choices=find.HARNESSES)
    parser.add_argument("--lines", metavar="A-B", type=show.line_range)
    args = parser.parse_intermixed_args(argv)
    try:
        agents, aside = find.search(args.project, args.targets, args.harness)
    except agentfile.Unreadable as error:
        print(f"report.py: {error}", file=sys.stderr)
        return EXIT_USAGE
    reason = find.nothing_to_review(agents, aside)
    if reason and agents:
        print(f"report.py: {reason}", file=sys.stderr)
        show.print_lines([])
        return EXIT_NONE
    files, unread = _read(args.project, agents)
    # An agent file that could not be reviewed matters more than a README, so it comes first.
    aside = unread + aside
    answers, faults = _read_record(sys.stdin.buffer.read().decode("utf-8", "replace"), files, aside)
    if reason and not faults:
        faults = [reason]
    if faults:
        many = f"{len(faults)} fault{'s' * (len(faults) > 1)}"
        lines = [f"The record is refused, with {many}. Correct each one, and give the whole record again."]
        lines += [f"{number}. {_masked(fault)}" for number, fault in enumerate(faults, 1)]
    else:
        lines = _report(files, answers, _searched(args.project, args.targets, args.harness, aside))
    return show.print_lines(lines, args.lines) or (EXIT_REFUSED if faults else EXIT_DONE)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
