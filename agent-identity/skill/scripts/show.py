#!/usr/bin/env python3
"""show.py: print one file, each line numbered, with its secrets masked.

Usage:
  show.py FILE [--lines A-B]

The whole file is masked before any line is taken from it, so a line from the middle of a private key is masked even
when it is asked for alone. A masked value reads '[masked: kind]'.

--lines prints only lines A to B, each with its own number. The last line says how many lines there are:
'[end: 812 lines]', or '[end: lines 201 to 400 of 812]'. If it is missing, the output was cut short.

Exit codes: 0 done; 2 a usage error or an unreadable path. This script changes no file.
"""

import argparse
import os
import re
import sys

# Write no bytecode beside the scripts: a review changes no file, and an import would otherwise leave __pycache__.
sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import agentfile  # noqa: E402
import secrets_mask  # noqa: E402

EXIT_DONE, EXIT_USAGE = 0, 2


def line_range(text):
    """The first and last line that --lines asks for."""
    asked = re.fullmatch(r"([1-9]\d*)-([1-9]\d*)", text)
    if not asked or int(asked[1]) > int(asked[2]):
        raise argparse.ArgumentTypeError("it takes two line numbers, the first no later than the last, such as 201-400")
    return int(asked[1]), int(asked[2])


def print_lines(lines, wanted=None):
    """Print the lines, or only those wanted, and then the line that says how many there are. Return the exit code."""
    end = f"{len(lines)} lines"
    if wanted:
        if wanted[0] > len(lines):
            script = os.path.basename(sys.argv[0])
            print(f"{script}: --lines starts after the last line: there are {len(lines)}", file=sys.stderr)
            return EXIT_USAGE
        first, last = wanted[0], min(wanted[1], len(lines))
        end = f"lines {first} to {last} of {len(lines)}"
        lines = lines[first - 1:last]
    # A file may hold a character the terminal's own encoding does not.
    sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    print("\n".join([*lines, f"[end: {end}]"]))
    return EXIT_DONE


def main(argv):
    parser = argparse.ArgumentParser(description=__doc__, usage=argparse.SUPPRESS, allow_abbrev=False,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("file", metavar="FILE")
    parser.add_argument("--lines", metavar="A-B", type=line_range)
    args = parser.parse_args(argv)
    try:
        text = agentfile.read_text(args.file)
    except agentfile.Unreadable as error:
        print(f"show.py: {args.file} {error}", file=sys.stderr)
        return EXIT_USAGE
    lines = agentfile.lines_of(secrets_mask.mask(text))
    return print_lines([f"{number}: {line}" for number, line in enumerate(lines, 1)], args.lines)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
