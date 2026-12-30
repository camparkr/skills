#!/usr/bin/env python3
"""The installers' shared checks: is subagent-ledger here, and what does each harness capture.

    python3 install_check.py check
    python3 install_check.py captures <harness> [--owners <file>]

`check` finds subagent-ledger's `ledger.py` as the failure writer finds it (`SUBAGENT_LEDGER_SCRIPTS`, then the
repository's own `subagent-ledger/skill/scripts` beside this skill) and loads its file lock, which the writer holds on
every write. It prints the folder it found and exits 0; where it finds none, or the lock cannot load, it prints why on
standard error and exits 1. subagent-ledger is a required dependency: it holds the scrub every row passes through.

`captures` prints, for one harness (`claude-code`, `codex` or `opencode`) and each install state of subagent-ledger's
hooks, one line per writer: the failure classes the hook captures, those carried from subagent-ledger's ledger, and
those the agent writes, read from the owner table (`owners.json` beside this script, or `--owners`) in its order. The
agent must choose among its own, so each of those has a line beneath, with what it means: the row's `signal`.
A writer with no class on that harness and state gets no line. Exit 2 on an unknown harness or a table it cannot read.
"""

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

HARNESSES = {'claude-code': 'Claude Code', 'codex': 'Codex', 'opencode': 'OpenCode'}
STATES = (('ledger_hooks_present', "with subagent-ledger's hooks installed"),
          ('ledger_hooks_absent', "without subagent-ledger's hooks"))
WRITERS = (('hook', 'by the hook'), ('ledger', "from subagent-ledger's ledger"), ('agent', 'by the agent'))


def check():
    try:
        import write_failure
        ledger = write_failure.load_subagent_ledger()
        ledger.lock_module()
    except Exception as exc:
        print('subagent-ledger cannot be used: %s' % exc, file=sys.stderr)
        return 1
    print(Path(ledger.__file__).resolve().parent)
    return 0


def captures(harness, owners):
    if harness not in HARNESSES:
        print('unknown harness %r; one of %s' % (harness, ', '.join(HARNESSES)), file=sys.stderr)
        return 2
    try:
        rows = json.loads(Path(owners).read_text(encoding='utf-8'))['rows']
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print('the owner table %s cannot be read: %s' % (owners, exc.__class__.__name__), file=sys.stderr)
        return 2
    for state, state_words in STATES:
        for writer, words in WRITERS:
            owned = [r for r in rows
                     if r.get('harness') == harness and r.get('install_state') == state and r.get('writer') == writer]
            if not owned:
                continue
            line = '  %s, %s, %s:' % (HARNESSES[harness], state_words, words)
            if writer == 'agent':
                print('\n'.join([line] + ['    %s: %s' % (r['class'], r['signal']) for r in owned]))
            else:
                print(line, ', '.join(r['class'] for r in owned))
    return 0


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    owners = HERE / 'owners.json'
    if '--owners' in argv:
        at = argv.index('--owners')
        owners = Path(argv[at + 1]) if at + 1 < len(argv) else owners
        del argv[at:at + 2]
    if argv == ['check']:
        return check()
    if len(argv) == 2 and argv[0] == 'captures':
        return captures(argv[1], owners)
    print(__doc__.split('\n\n')[1], file=sys.stderr)
    return 2


if __name__ == '__main__':
    sys.exit(main())
