#!/usr/bin/env python3
"""Read each script's command line, so every script of the return and triage skills exits alike.

It is a library, with no command line, and the rule's one home: the triage skill's scripts read their command lines
through it too, by the triage's common.py, which prints the triage's error object where this module names an exit
of 1.

--help prints the usage and the script's docstring, which names each of its exit codes, and the script exits 0. An
argument the script cannot read is named on standard error, under the usage, and the script exits 1. A script that
takes no argument reads its command line here too, so --help and a stray argument meet the same rule. Standard
library only.
"""

import argparse


def parser(doc, **options):
    """An argument parser whose --help prints the docstring `doc`."""
    return argparse.ArgumentParser(description=doc, formatter_class=argparse.RawDescriptionHelpFormatter, **options)


def read(made, argv):
    """(the arguments, None); or (None, the exit code) where the parser `made` stopped: 0 after --help, 1 for an
    argument it cannot read."""
    try:
        return made.parse_args(argv), None
    except SystemExit as exc:
        return None, 0 if exc.code == 0 else 1
