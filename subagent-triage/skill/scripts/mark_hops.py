#!/usr/bin/env python3
"""Mark each hop of a plan cited or not cited, which closes the plan.

    python3 mark_hops.py --plan <plan file> --session <id> [--ledger <folder>] [--transcript <parent transcript>]

Run at the close, once the team's work is done. It reads the plan file, the session's ledger file and the parent's
transcript (--transcript, or else the transcript path the plan's dispatch records carry), and writes only the plan
file: each hop's `cited` and, where cited, its `citation`, and `closed_at`. A plan already closed is refused.

The team's dispatches are read as team_report.py reads them (common.sort_dispatches()): the session's subagent
dispatch records written at or after the plan's `written_at`, and the planner's own whose record names the plan's
request, whenever it was written; a resumption left out, each matched to a plan entry by member and attempt.

**Hops.** A hop is cited when the parent's first output after the hop's return names the hop's output path or its
call id, or carries a run of at least 20 consecutive words of the hop's returned text, word for word. Where the hop's
member ran in a parallel group, the output read is the first after the group's last return. An output is a reply
(an assistant text block), a file the parent writes (Write, Edit, MultiEdit or NotebookEdit, its path and new text),
or the prompt of its next dispatch (Agent or Task). Reading a file is not an output, so reading the hop's output
alone is no citation. The output paths are the lines of the returned text's output section, read by the return
skill's output_section.py; the returned text is the ledger's copy of the return's answer. A word is a run of letters,
digits and underscores, with any inner apostrophe; a path or call id is named where it stands alone, not inside a
longer name. The hop's member's return is that of its last attempt that returned; a hop with none is not cited. The
report gives each hop the output it was judged by, so a miss of the 20-word value can be seen.

**The planner's hop** (kind `plan`, from the plan request to the parent) has its own rule; the members' hops keep the
rule above. His return is the last return of his dispatches whose records name the plan's request. His hop is cited
where the first dispatch after his return whose record names any plan request (the `plan_request` copied from the
part's pending triage file) names his, or where the parent's first output after his return names his plan file or one
of his briefs by path. A dispatch whose record names no plan request, such as a pipeline stage's, the Checking
Subagent's or a delegation sent as one part, is passed over, as are the planner's own, a member's own and a
resumption. His paths are the plan file's path as given and each member's brief as the plan records it, which plan.py
--main records in the main checkout; each is matched as given and with its links resolved. Naming his output or his
call id is no citation of his hop. A hop with no return is not cited. Its report gives the output read and the
dispatch read.

Output: one JSON object, {"plan_file", "plan_request", "closed_at", "transcript", "hops"}, each hop cited or not, with
its citation or the reason, and the output read. Exit codes: 0 closed; 1 refused (a plan unreadable or already closed,
or no transcript); 2 cannot run (the ledger or return skill not found). --help prints this text and exits 0; an argument
it cannot read exits 1.
"""

import json
import os
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import common  # noqa: E402

WORD = re.compile(r"\w+(?:['’]\w+)*")
RUN = 20
FILE_TOOLS = {'Write': ('file_path', 'content'), 'Edit': ('file_path', 'new_string'),
              'MultiEdit': ('file_path', None), 'NotebookEdit': ('notebook_path', 'new_source')}
DISPATCH_TOOLS = ('Agent', 'Task')
SHOWN = 300


class Refused(Exception):
    pass


# ---------------------------------------------------------------------------
# Reading the ledger's copy and the transcript
# ---------------------------------------------------------------------------

def answer_text(folder, session, returned):
    """The return's answer, from the ledger's copy, or None."""
    import ledger
    fingerprint = returned.get('answer_fingerprint') if isinstance(returned, dict) else None
    sha = fingerprint.get('sha256') if isinstance(fingerprint, dict) else None
    if not isinstance(sha, str):
        return None
    path = Path(ledger._copy_dir(folder, session)) / ('%s.md' % sha[:16])
    try:
        return path.read_text(encoding='utf-8')
    except (OSError, UnicodeDecodeError):
        return None


def outputs(path):
    """The parent's outputs in order: [{at, kind, tool, text}] from its own assistant rows."""
    import ledger
    import transcripts
    out = []
    for row in transcripts.rows_of(path):
        if row.get('type') != 'assistant' or row.get('isSidechain'):
            continue
        moment = ledger.parse_time(row.get('timestamp'))
        message = row.get('message') if isinstance(row.get('message'), dict) else {}
        content = message.get('content')
        for block in content if isinstance(content, list) else []:
            if not isinstance(block, dict):
                continue
            if block.get('type') == 'text' and isinstance(block.get('text'), str):
                out.append({'at': moment, 'kind': 'reply', 'tool': None, 'text': block['text']})
                continue
            if block.get('type') != 'tool_use':
                continue
            tool, given = block.get('name'), block.get('input') if isinstance(block.get('input'), dict) else {}
            if tool in FILE_TOOLS:
                path_key, text_key = FILE_TOOLS[tool]
                parts = [given.get(path_key), given.get(text_key) if text_key else None]
                parts += [edit.get('new_string') for edit in given.get('edits') or [] if isinstance(edit, dict)]
                out.append({'at': moment, 'kind': 'file', 'tool': tool,
                            'text': '\n'.join(p for p in parts if isinstance(p, str))})
            elif tool in DISPATCH_TOOLS:
                prompt = given.get('prompt')
                out.append({'at': moment, 'kind': 'dispatch prompt', 'tool': tool,
                            'text': prompt if isinstance(prompt, str) else ''})
    return out

# ---------------------------------------------------------------------------
# The citation rule
# ---------------------------------------------------------------------------

def names(text, needle):
    """Whether `needle` stands alone in `text`, not inside a longer name."""
    if not needle:
        return False
    return re.search(r'(?<![\w.-])%s(?![\w-]|\.\w)' % re.escape(needle), text) is not None


def quoted_run(answer, text):
    """The first run of RUN consecutive words of `answer` that `text` carries word for word, or None."""
    source = WORD.findall(answer or '')
    if len(source) < RUN:
        return None
    runs = set(tuple(source[i:i + RUN]) for i in range(len(source) - RUN + 1))
    words = WORD.findall(text or '')
    for i in range(len(words) - RUN + 1):
        if tuple(words[i:i + RUN]) in runs:
            return ' '.join(words[i:i + RUN])
    return None


def citation(output, call_id, answer, output_section):
    """The citation the output makes of the hop, or None."""
    claims = []
    if answer:
        section = output_section.parse(answer)
        claims = section.claims if section.state == output_section.CLAIMS else []
    for path in claims:
        if names(output['text'], path):
            return 'path %s' % path
    if isinstance(call_id, str) and names(output['text'], call_id):
        return 'call id %s' % call_id
    run = quoted_run(answer, output['text'])
    if run:
        return '%d words quoted: "%s"' % (RUN, run)
    return None


def shown(output):
    if output is None:
        return None
    text = output['text']
    return {'kind': output['kind'], 'tool': output['tool'], 'at': output['at'].isoformat() if output['at'] else None,
            'text': text if len(text) <= SHOWN else text[:SHOWN - 3] + '...'}


def his_paths(plan, plan_path):
    """The planner's paths, read against the main checkout: the plan file's and each member's brief, each as given
    and with its links resolved."""
    given = [str(plan_path)] + [entry.get('brief') for entry in plan.get('members') or [] if isinstance(entry, dict)]
    out = []
    for path in given:
        if not common.text(path):
            continue
        for form in (os.path.abspath(path), os.path.realpath(path)):
            if form not in out:
                out.append(form)
    return out


def first_named_dispatch(rows, moment):
    """The parent's first subagent dispatch after `moment` whose record names a plan request, or None. The
    planner's own, a member's own and a resumption are passed over, as is every dispatch naming no plan request."""
    import ledger
    found = []
    for index, row in enumerate(rows):
        if row.get('record') != 'dispatch' or row.get('route') != 'subagent' or row.get('caller', 'parent') != 'parent':
            continue
        if common.planner_request(row) is not None or str(row.get('member', '')).startswith(common.PLANNER_MARK):
            continue
        continues = row.get('continues_call_id')
        if isinstance(continues, str) and not continues.startswith('unrecorded ('):
            continue
        sent = ledger.parse_time(row.get('dispatched_at'))
        if sent is None or sent <= moment or common.named_request(row) is None:
            continue
        found.append((sent, index, row))
    return min(found, key=lambda item: (item[0], item[1]))[2] if found else None


def mark_plan_hop(hop, plan, plan_path, planner, returns, rows, said):
    """The planner's hop's report, by the planner's rule."""
    import ledger
    request = hop.get('from')
    entry = {'from': request, 'to': hop.get('to'), 'kind': hop.get('kind'), 'cited': False, 'citation': None,
             'output': None, 'dispatch': None, 'reason': None}
    moments = [ledger.parse_time(returns[c['call_id']].get('returned_at')) for c in planner
               if c.get('call_id') in returns]
    moments = [m for m in moments if m is not None]
    if not planner or not moments:
        entry['reason'] = 'no return on the record for the planner\'s dispatch naming plan request %s' % request \
            if planner else 'no dispatch of the planner naming plan request %s is on the record' % request
        return entry
    moment = max(moments)
    output = next((o for o in said if o['at'] is not None and o['at'] > moment), None)
    sent = first_named_dispatch(rows, moment)
    entry['output'] = shown(output)
    if sent is not None:
        entry['dispatch'] = dict(common.summary(sent), plan_request=common.named_request(sent))
    if sent is not None and common.named_request(sent) == request:
        entry.update(cited=True, citation='dispatch %s, the first after his return naming a plan request, names his, '
                                          '%s' % (sent.get('call_id'), request))
        return entry
    named = next((path for path in his_paths(plan, plan_path) if output is not None and names(output['text'], path)),
                 None)
    if named:
        entry.update(cited=True, citation='path %s' % named)
        return entry
    first = 'the first dispatch after his return naming a plan request names %s (%s)' % (
        common.named_request(sent), sent.get('call_id')) if sent is not None else \
        'no dispatch after his return names a plan request'
    then = 'the parent wrote no output after his return' if output is None else \
        'the parent\'s first output after it names neither his plan file nor any of his briefs'
    entry['reason'] = '%s, and %s' % (first, then)
    return entry


def mark_hops(plan, planned, returns, said, folder, session, output_section, plan_path=None, planner=(), rows=()):
    """The hops' report; marks each hop in `plan`. The planner's hop is marked by mark_plan_hop(), from `planner`,
    his dispatches' summaries, and `rows`, the session's records."""
    import ledger
    groups = [group for group in plan.get('parallel') or [] if isinstance(group, list)]

    def last_return(member):
        attempts = sorted((attempt for (m, attempt) in planned if m == member), reverse=True)
        for attempt in attempts:
            row = planned[(member, attempt)]
            if row.get('call_id') in returns:
                return row, returns[row['call_id']]
        return None, None

    report = []
    for hop in plan.get('hops') or []:
        if hop.get('kind') == common.PLAN_HOP:
            entry = mark_plan_hop(hop, plan, plan_path, planner, returns, rows, said)
            hop['cited'] = entry['cited']
            if entry['cited']:
                hop['citation'] = entry['citation']
            else:
                hop.pop('citation', None)
            report.append(entry)
            continue
        member = hop.get('from')
        entry = {'from': member, 'to': hop.get('to'), 'kind': hop.get('kind'), 'cited': False, 'citation': None,
                 'output': None, 'reason': None}
        sent, returned = last_return(member)
        if returned is None:
            entry['reason'] = 'no return on the record for member %s' % member
        else:
            group = next((g for g in groups if member in g), [member])
            moments = [ledger.parse_time(r.get('returned_at')) for r in (last_return(m)[1] for m in group)
                       if r is not None]
            moments = [m for m in moments if m is not None]
            moment = max(moments) if moments else None
            output = next((o for o in said if o['at'] is not None and o['at'] > moment), None) \
                if moment is not None else None
            entry['output'] = shown(output)
            if moment is None:
                entry['reason'] = 'the return\'s time cannot be read'
            elif output is None:
                entry['reason'] = 'the parent wrote no output after the return'
            else:
                found = citation(output, sent.get('call_id'), answer_text(folder, session, returned), output_section)
                if found:
                    entry.update(cited=True, citation=found)
                else:
                    entry['reason'] = 'the parent\'s first output after the return names neither the output path ' \
                                      'nor the call id, and quotes no %d words of the returned text' % RUN
        hop['cited'] = entry['cited']
        if entry['cited']:
            hop['citation'] = entry['citation']
        else:
            hop.pop('citation', None)
        report.append(entry)
    return report

def transcript_of(rows):
    for row in rows:
        payload = row.get('harness_payload') if isinstance(row.get('harness_payload'), dict) else {}
        path = payload.get('transcript_path')
        if isinstance(path, str) and path:
            return path
    return None

def close(args):
    common.ledger_scripts()
    common.return_scripts()
    import ledger
    import output_section
    path = Path(args.plan)
    try:
        plan = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError) as exc:
        raise Refused('the plan could not be read: %s' % exc)
    if not common.is_plan(plan):
        raise Refused('%s is not a plan file' % path)
    if plan.get('closed_at'):
        raise Refused('the plan was already closed at %s' % plan['closed_at'])
    folder = ledger.ledger_folder(args.ledger)
    rows = common.ledger_rows(folder, args.session)
    sorted_out, returns, parents = common.sort_dispatches(plan, rows)
    planned = sorted_out['planned']
    transcript = args.transcript or transcript_of(list(planned.values()) + parents)
    if not transcript:
        raise Refused('no transcript is named, and no dispatch record of the plan carries the parent\'s: name it with '
                      '--transcript')
    try:
        said = outputs(transcript)
    except OSError as exc:
        raise Refused('the parent\'s transcript could not be read: %s' % exc)
    hops = mark_hops(plan, planned, returns, said, folder, args.session, output_section, plan_path=path,
                     planner=sorted_out['planner'], rows=rows)
    plan['closed_at'] = common.stamp()
    common.write_json(path, plan)
    return {'plan_file': str(path), 'plan_request': plan.get('plan_request'), 'closed_at': plan['closed_at'],
            'transcript': transcript, 'hops': hops}


def main(argv=None):
    parser = common.parser(__doc__)
    parser.add_argument('--plan', required=True)
    parser.add_argument('--session', required=True)
    parser.add_argument('--ledger')
    parser.add_argument('--transcript')
    args, code = common.read_arguments(parser, sys.argv[1:] if argv is None else argv)
    if args is None:
        return code
    try:
        report = close(args)
    except Refused as exc:
        return common.fail(1, str(exc))
    except common.CannotRun as exc:
        return common.fail(2, str(exc))
    print(json.dumps(report, indent=1, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    sys.exit(main())
