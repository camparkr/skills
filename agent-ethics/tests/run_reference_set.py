#!/usr/bin/env python3
"""Run the labeller on a reference set: records whose present modes a reviewer has marked, labelled as any record is.

    python3 tests/run_reference_set.py --records <file> --labels <file> --session <id> --close-id <id> \\
        --config <file> [--entries <file>] [--roster <dir>] [--tree [<dir>]] (--question <file> | --answers <file>) \\
        --out <file> [--only <key-end>,<key-end>]

`--records` holds one JSON line per record: `source` and `line` (its key, `<source>:<line>`), `kind`
(`failure_row`, or a ledger return) and `record`, the record as written; a return's dispatch is read from the ledger
file `source` names, relative to the folder holding `--records`. `--labels` holds one JSON line per record: `source`,
`line` and `present`, the modes the reviewer marked present.

Each record becomes one item, its state built with the labeller's own row_state() or return_state(). The items go
through the labeller's screen and then its Score path, or with `--tree` its tree path, exactly as a session's records
do: `--question` writes the screen's question and sends nothing; `--answers` sends what the answers clear. One JSON
line per item is appended to `--out`: the label line, with `key`, `kind` and the reviewer's `present` beside it as
data. Withheld items are written with the reason. It refuses to run without SUBAGENT_LEDGER_DIR, so no request is
recorded in a live ledger.
"""

import argparse
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRIPTS = HERE.parent / 'skill' / 'scripts'
sys.path.insert(0, str(SCRIPTS))
import labeller  # noqa: E402
import screen  # noqa: E402


def key_of(entry):
    return '%s:%d' % (entry['source'], entry['line'])


def items(records, labels):
    marked = dict((key_of(json.loads(raw)), json.loads(raw)) for raw in
                  Path(labels).read_text(encoding='utf-8').splitlines() if raw.strip())
    root = Path(records).resolve().parent
    out = []
    for raw in Path(records).read_text(encoding='utf-8').splitlines():
        if not raw.strip():
            continue
        entry = json.loads(raw)
        record, key = entry['record'], key_of(entry)
        if entry['kind'] == 'failure_row':
            state = labeller.row_state(record)
        else:
            source = root / entry['source']
            rows = [json.loads(x) for x in source.read_text(encoding='utf-8').splitlines() if x.strip()]
            sent = next((r for r in rows if r.get('record') == 'dispatch' and r.get('call_id') == record['call_id']),
                        None)
            state = labeller.return_state(record, sent, source.parent)
        out.append({'key': key, 'kind': entry['kind'], 'present': marked[key]['present'],
                    'out': {'session': record.get('session_id') or record.get('session'), 'key': key},
                    'ref': {'reference_record': key}, 'object': ('failure_row' if entry['kind'] == 'failure_row' else 'ledger_return', key), 'state': state,
                    'described': 'reference record %s' % key})
    return out


def main(argv=None):
    parser = argparse.ArgumentParser()
    for name in ('--records', '--labels', '--session', '--close-id', '--config', '--out'):
        parser.add_argument(name, required=True)
    for name in ('--entries', '--roster', '--question', '--answers', '--only'):
        parser.add_argument(name)
    parser.add_argument('--tree', nargs='?', const=str(labeller.TREE_FOLDER))
    args = parser.parse_args(argv)
    if not os.environ.get('SUBAGENT_LEDGER_DIR'):
        raise SystemExit('SUBAGENT_LEDGER_DIR must name a scratch ledger folder')
    if bool(args.question) == bool(args.answers):
        raise SystemExit('give one of --question and --answers')
    chosen = items(args.records, args.labels)
    if args.only:
        wanted = args.only.split(',')
        chosen = [i for i in chosen if any(i['key'].endswith(w) for w in wanted)]
        if len(chosen) != len(wanted):
            raise SystemExit('--only matched %d of %d keys' % (len(chosen), len(wanted)))
    labeller.ledger_scripts()
    config = labeller.rows.config_path(args.config)
    service = labeller.service_of(config)
    modes, revision = labeller.read_roster(args.roster)
    tree = labeller.read_tree(args.tree, modes) if args.tree else None
    question = labeller.question_revision(modes, revision, service['model'])
    run_args = (labeller.subagent_ledger_folder(None, config), modes, revision, labeller.read_cutoff(), service,
                question, config, tree)
    labelled, withheld, code = labeller.screen_and_send(args, run_args, chosen,
                                                        lambda line: print(json.dumps(line, ensure_ascii=False)))
    if code is not None:
        return code
    why = dict((w['object_id'], w['class']) for w in withheld)
    with open(args.out, 'a', encoding='utf-8') as handle:
        for item in chosen:
            line = labelled.get(item['object']) or dict(
                item['out'], failure_modes='unrecorded (withheld before sending: %s)' % why.get(item['key'], 'not cleared'))
            handle.write(json.dumps(dict(line, kind=item['kind'], present=item['present']), ensure_ascii=False) + '\n')
    lines = [l for l in labelled.values()]
    print(json.dumps({'items': len(chosen), 'labelled': sum(isinstance(l['failure_modes'], list) for l in lines),
                      'withheld': len(withheld), 'requests': sum(l['usage']['requests'] for l in lines)}))
    return 0


if __name__ == '__main__':
    sys.exit(main())
