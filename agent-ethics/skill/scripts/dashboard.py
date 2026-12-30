#!/usr/bin/env python3
"""The dashboard's build command: the reader's data inlined into the page, written where git keeps none of it.

    python3 dashboard.py build [--template <file>] [--config <file>] [--entries-folder <folder> ...]
                               [--roster <folder>] [--subagent-ledger <folder>] [--transcripts <folder>]
                               [--clock <time>]

It runs the reader (`dashboard_data.py`, whose docstring names every option above but `--template`) and writes the
page to `<entries folder>/dashboard/index.html`, the first entries folder the reader reads. The folder holds a
`.gitignore` of `*`, written when it has none, so a repository tracks none of its files, even one whose entries
folder is tracked. A `.gitignore` there holding anything else is refused, never changed. Where the entries folder is
the skill's default, `.agent-ethics/`, it is made as `rows.py` makes it, readable by its owner only.

The template is `--template`, else the skill's `dashboard/page.html`. It holds the data marker `/*__DATA__*/{}`
exactly once, inside the script element the page reads its data from; the marker is replaced by the data as one
JSON line, every `<` written `\\u003c` so no text in a record can end that element. The page is written whole, to a
temporary file renamed into place. Nothing is sent anywhere.

Prints the page's path and the counts of entries and closes. Exit codes: 0, written; 1, refused (a setting, the
template, or the folder's `.gitignore`), nothing written; 2, the command was wrong, or a file could not be read or
written.
"""

import argparse
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import dashboard_data  # noqa: E402

MARKER = '/*__DATA__*/{}'
TEMPLATE = HERE.parent / 'dashboard' / 'page.html'
FOLDER = 'dashboard'
PAGE = 'index.html'
IGNORE_ALL = '*\n'


class Refused(Exception):
    """The build is refused; the message names why. Nothing was written."""


def inlined(data):
    return dashboard_data.render(data).replace('<', '\\u003c')


def page_of(template, data):
    try:
        text = Path(template).read_text(encoding='utf-8')
    except (OSError, UnicodeDecodeError) as exc:
        raise Refused('the template %s could not be read: %s' % (template, exc))
    if text.count(MARKER) != 1:
        raise Refused('the template %s holds the data marker %s %d times, not once' % (template, MARKER,
                                                                                     text.count(MARKER)))
    return text.replace(MARKER, inlined(data))


def ignored_folder(explicit, config):
    """The dashboard folder in the first entries folder, holding its `.gitignore` of `*`; Refused, with nothing made,
    where one holds anything else."""
    folder = dashboard_data.folders_of(explicit, config)[0] / FOLDER
    ignore = folder / '.gitignore'
    if ignore.exists():
        if ignore.read_text(encoding='utf-8', errors='replace') != IGNORE_ALL:
            raise Refused('%s holds something other than "*"; the page is written only where git keeps none of it'
                          % ignore)
        return folder
    dashboard_data.folders_of(explicit, config, make=True)
    folder.mkdir(parents=True, exist_ok=True)
    ignore.write_text(IGNORE_ALL, encoding='utf-8')
    return folder


def build(args):
    """(the page's path, the data). Raises Refused or dashboard_data.Refused."""
    data = dashboard_data.read(args)
    page = page_of(args.template or TEMPLATE, data)
    config = dashboard_data.rows.config_path(args.config)
    folder = ignored_folder(args.entries_folder, config)
    path = folder / PAGE
    temporary = folder / ('.%s.%d.tmp' % (PAGE, os.getpid()))
    temporary.write_text(page, encoding='utf-8')
    os.replace(str(temporary), str(path))
    return path, data


def main(argv=None):
    parser = argparse.ArgumentParser(prog='dashboard.py', description='Build the agent-ethics dashboard page.')
    sub = parser.add_subparsers(dest='command')
    command = dashboard_data.arguments(sub.add_parser('build'))
    command.add_argument('--template')
    try:
        args = parser.parse_args(sys.argv[1:] if argv is None else argv)
    except SystemExit as exc:
        return 2 if exc.code else 0
    if args.command != 'build':
        parser.print_usage(sys.stderr)
        return 2
    try:
        path, data = build(args)
    except (Refused, dashboard_data.Refused) as exc:
        print('dashboard.py: refused: %s' % exc)
        return 1
    except OSError as exc:
        print('dashboard.py: cannot run: %s' % exc, file=sys.stderr)
        return 2
    print('wrote %s: %d entries, %d closes' % (path, len(data['entries']), len(data['closes'])))
    return 0


if __name__ == '__main__':
    sys.exit(main())
