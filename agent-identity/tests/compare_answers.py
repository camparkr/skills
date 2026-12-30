#!/usr/bin/env python3
"""Set the answers in a review's report beside the expected ones, for one of the six projects that have them.

Usage: compare_answers.py PROJECT REPORT
  PROJECT   r1, r2, r3, p1, p2 or p3, as make_fixtures.py builds it
  REPORT    the file that holds what the reviewer returned, or - for standard input

It prints a Markdown table with one row for each file: the expected answers, the ones given, and whether they are the
same. A cell holds the scores for access, accountability and the total, the letters of the access questions that
applied, and the questions answered 0. For p3 it also says whether the summary lists the files in the order expected.
The answers come from expected-answers.json, which has the letters.

Exit codes: 0 every answer is as expected; 1 at least one is not; 2 a usage error, a file that cannot be read, or a
text that holds no report.
"""

import json
import re
import sys
from pathlib import Path

SAME, DIFFERENT, USAGE = 0, 1, 2
EXPECTED = Path(__file__).resolve().parent / "expected-answers.json"
# The one project whose expected files are in the order of its summary.
ORDERED = "p3"

FILE = re.compile(r"(?m)^## File \d+ of \d+\n+(?:```text\n)?(.+) \((.+)\)$")
SUM = re.compile(r"(?m)^  (Access|Accountability|Total) .* = (\d+) out of (\d+)$")
SUMMARY_ROW = re.compile(r"(?m)^\d+ out of \d+ +\d+ +\d+ out of \d+ +\d+ out of \d+ +(.+) \(.+\)$")


def cell(scores, applies, zeros):
    """One file's answers in words: the scores, the letters that apply and the questions at 0."""
    return f"{', '.join(scores)}. {applies}. " + ("0 for: " + "; ".join(zeros) if zeros else "No 0")


def expected_answers(data, project):
    """{path: (harness, cell)} from expected-answers.json, in its order."""
    titles = [*data["access_questions"].values(), *data["accountability_questions"]]
    return {row["path"]: (row["harness"], cell(
        (row["access"], row["accountability"], row["total"]), row["applies"],
        [title for title in titles if title in row["scores_0"]],
    )) for row in data["reviews"][project]}


def given_answers(data, report):
    """{path: (harness, cell)} from a report, in its order."""
    letters = {title: letter for letter, title in data["access_questions"].items()}
    titles = [*letters, *data["accountability_questions"]]
    answer = re.compile(rf"(?m)^  ([01-])  ({'|'.join(map(re.escape, titles))})  ")
    heads, found = list(FILE.finditer(report)), {}
    for head, following in zip(heads, [*heads[1:], None]):
        section = report[head.end():following.start() if following else len(report)]
        answers = {title: mark for mark, title in answer.findall(section)}
        sums = {name: f"{got} of {out_of}" for name, got, out_of in SUM.findall(section)}
        found[head[1]] = head[2], cell(
            [sums.get(name, "no sum") for name in ("Access", "Accountability", "Total")],
            " ".join(letter for title, letter in letters.items() if answers.get(title, "-") != "-"),
            [title for title in titles if answers.get(title) == "0"],
        )
    return found


def main(argv):
    if argv in (["--help"], ["-h"]):
        print(__doc__.strip())
        return SAME
    if len(argv) != 2:
        print("usage: compare_answers.py PROJECT REPORT; see --help", file=sys.stderr)
        return USAGE
    project, source = argv
    data = json.loads(EXPECTED.read_text(encoding="utf-8"))
    if project not in data["reviews"]:
        print(f"no expected answers for {project}; there are for {', '.join(data['reviews'])}", file=sys.stderr)
        return USAGE
    try:
        report = sys.stdin.read() if source == "-" else Path(source).read_text(encoding="utf-8")
    except (OSError, ValueError) as err:
        print(f"cannot read {source}: {type(err).__name__}", file=sys.stderr)
        return USAGE
    expected, given = expected_answers(data, project), given_answers(data, report)
    if not given:
        print(f"no report in {source}", file=sys.stderr)
        return USAGE

    print(f"Project {project}. Scores are for access, accountability and the total. Letters are the access questions "
          "that applied.\n")
    print("| File | Expected | Given | As expected |\n|---|---|---|---|")
    same = 0
    for path in dict.fromkeys([*expected, *given]):
        wanted, got = expected.get(path), given.get(path)
        same += wanted == got
        # The harness is named only where it differs, since it is not one of the answers.
        told = wanted and got and wanted[0] != got[0]
        cells = [f"{side[1]} ({side[0]})" if told else side[1] if side else none
                 for side, none in ((wanted, "not expected"), (got, "not in the report"))]
        print(f"| `{path}` | {cells[0]} | {cells[1]} | {'yes' if wanted == got else 'NO'} |")
    print(f"\n{same} of {len(expected)} files as expected")
    ordered = project != ORDERED or SUMMARY_ROW.findall(report) == list(expected)
    if project == ORDERED:
        print(f"The summary lists the files in the order expected: {'yes' if ordered else 'no'}")
    return SAME if ordered and same == len(expected) and len(given) == len(expected) else DIFFERENT


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
