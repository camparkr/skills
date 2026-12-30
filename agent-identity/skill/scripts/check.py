#!/usr/bin/env python3
"""check.py: settle the script's share of the nine questions for one agent file.

Usage:
  check.py FILE --harness NAME

Which questions apply turns on what the file grants and what the agent reaches, as access.py states them. The titles
are those of references/questions.md, in its order, and references/grounding.md has the passages behind them.

Output, one line for each question: its title, whether it applies and why, and who answers it: a reader or a script.
Where a script's answer is 0, each line that brought it follows. The last line gives the number of lines above it. If
it is missing, the output was cut short. A file set aside prints one line, 'Set aside:' and the reason.

Exit codes: 0 done; 2 a usage error or an unreadable path. This script changes no file.
"""

import os
import sys
from typing import NamedTuple

# Write no bytecode beside the scripts: a review changes no file, and an import would otherwise leave __pycache__.
sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import access  # noqa: E402
import agentfile  # noqa: E402
import secrets_mask  # noqa: E402

READING, SCRIPT = "reading", "a script"

ADOPTION = "Careful adoption of agentic AI services"
PRIVILEGE = "ASI03: Identity and Privilege Abuse"
FRAMEWORK = "Model AI Governance Framework for Agentic AI"
ADDENDUM = "Securing Agentic AI: An Addendum to the Guidelines and Companion Guide on Securing AI Systems"


class Question(NamedTuple):
    """A question applies always, or where the file grants, or the agent reaches, one of `kinds`."""
    title: str
    answered_by: str
    sources: tuple
    grants: bool = False
    kinds: tuple = ()
    otherwise: str = ""


USE, SERVERS, SECRET = "Every grant has a use", "Servers named", "Holds no secret"
QUESTIONS = (
    Question(USE, READING, (ADOPTION, FRAMEWORK)),
    Question(SERVERS, SCRIPT, (FRAMEWORK,), True, access.SERVERS, "the file grants no server"),
    Question("Irreversible acts wait for a person", READING, (ADOPTION, PRIVILEGE, FRAMEWORK), False,
             ("write", "shell", "agents", *access.SERVERS, "unknown"),
             "the agent reaches no shell, writing, server, other agent or unknown tool"),
    Question("Outside content is information", READING, (ADOPTION,), False, access.KINDS,
             "the agent reaches no tool or server"),
    Question("Hands on only what is needed", READING, (ADOPTION, PRIVILEGE, FRAMEWORK, ADDENDUM), False, ("agents",),
             "the agent cannot start another"),
    Question(SECRET, SCRIPT, (ADOPTION, ADDENDUM)),
    Question("Names who answers", READING, (ADOPTION, FRAMEWORK)),
    Question("Says when reviewed and when to retire", READING, (ADOPTION, FRAMEWORK, ADDENDUM)),
    Question("Says where actions are recorded", READING, (ADOPTION, ADDENDUM)),
)
# Which of them each of the two scores adds up.
SCORES = {"Access": QUESTIONS[:6], "Accountability": QUESTIONS[6:]}


class Note(NamedTuple):
    """What brought a script's 0: its line, or None for a setting left out, its place in words, and what is there."""
    line: int | None
    place: str
    text: str


class Result(NamedTuple):
    """Whether a question applies to one file, and why. `answer` is a script's own, with what brought a 0 in `notes`."""
    question: Question
    applies: bool
    reason: str
    answer: int | None = None
    notes: tuple = ()


def _applies(question, found):
    if not question.kinds:
        return True, "it always does"
    has = [kind for kind in (found.grants if question.grants else found.reaches) if kind in question.kinds]
    subject = "the file grants" if question.grants else "the agent reaches"
    return bool(has), f"{subject} {', '.join(has)}" if has else question.otherwise


def results(path, harness):
    """A Result for each question, in order. Raise agentfile.Unreadable, with a line, for a file to set aside."""
    found = access.read(path, harness)
    against = {
        SERVERS: [Note(said.line, said.place, said.text) for said in found.statements
                  if said.row and said.row.effect == "grants" and said.row.access in ("all", "every server")],
        SECRET: [Note(line, f"line {line}", kind) for line, kind in secrets_mask.found(agentfile.read_text(path))],
    }
    out = []
    for question in QUESTIONS:
        applies, reason = _applies(question, found)
        notes = tuple(against.get(question.title, ())) if applies else ()
        answer = int(not notes) if applies and question.answered_by == SCRIPT else None
        out.append(Result(question, applies, reason, answer, notes))
    return out


def lines_for(path, harness):
    """The results, line by line."""
    lines = []
    for each in results(path, harness):
        applies = "applies" if each.applies else "does not apply"
        who = each.question.answered_by + ("" if each.answer is None else f": {each.answer}")
        lines.append(f"{each.question.title}: {applies}, because {each.reason}. Answered by {who}.")
        lines += [f"    {note.place}: {note.text}" for note in each.notes]
    return lines


if __name__ == "__main__":
    sys.exit(access.run("check.py", __doc__, lines_for, sys.argv[1:]))
