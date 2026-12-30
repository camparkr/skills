"""The survey and handoff-cost blocks of a close holding no task, in its session-log entry.

A close whose `held-task-ids` is `[]` has no lifecycle, so the records its closing entry would carry go to this close's
session-log entry, at its end, after `**skills-fired:**` and its value, each a fenced `yaml` block under a bold label:

    **survey:**

    ```yaml
    <the input's survey-answers, by yaml.safe_dump>
    ```

    **handoff-cost:**

    ```yaml
    handoff-cost:
      <cost_block.composed's keys, in its order>
      run-times:
        - <one flow mapping per run-time row, as commit_paths.row_text writes it>
    ```

What this module gives:

    survey_lines(answers)          the survey block's lines; [] where the input carries none
    cost_lines(key_lines, rows)    the handoff-cost block's lines from composed()'s keys and the rows
    cost_blocks(text, session_id)  every handoff-cost mapping in this session's entries, newest first
    refresh_run_times(path, sid)   the newest such block's run-times: replaced by this session's
                                   rows; True where it wrote, False where they already stood

An entry is this session's where it carries `**Session:** <id> (`, the slot the efficiency check
reads. The block is found once under its label in the newest such entry: the fenced block after the
label is the anchor, its YAML replaced and the whole block parsed back, every other line of
the log unchanged. Nothing happens at import.
"""

import yaml

import close_common as common
from close_stamp import Refused

ENTRY_START = '<!-- agent:'
SURVEY_LABEL = '**survey:**'
COST_LABEL = '**handoff-cost:**'
FENCE_OPEN = '```yaml'
FENCE_CLOSE = '```'
RUN_TIMES = '  run-times:'


def slot(session_id):
    return f'**Session:** {session_id} ('


def survey_lines(answers):
    """The survey block, the answers verbatim by yaml.safe_dump; [] where there are none."""
    if not answers:
        return []
    dumped = yaml.safe_dump(answers, sort_keys=False, allow_unicode=True, width=100).rstrip('\n')
    return [SURVEY_LABEL, '', FENCE_OPEN] + dumped.split('\n') + [FENCE_CLOSE]


def row_text(row):
    """One run-time row as one flow mapping, as commit_paths.row_text writes it in a lifecycle."""
    return yaml.safe_dump(row, default_flow_style=True, sort_keys=False, allow_unicode=True,
                          width=1000000).strip()


def rows_lines(rows):
    if not rows:
        return [RUN_TIMES + ' []']
    return [RUN_TIMES] + ['    - ' + row_text(row) for row in rows]


def cost_lines(key_lines, rows):
    """The handoff-cost block: `composed`'s keys (each key's lines at indent 2), then run-times."""
    body = [line for _key, lines in key_lines for line in lines]
    return [COST_LABEL, '', FENCE_OPEN, 'handoff-cost:'] + body + rows_lines(rows) + [FENCE_CLOSE]


def entry_spans(lines):
    """[(start, end)] of each entry, from its `<!-- agent:` line to the next one, newest first."""
    starts = [i for i, line in enumerate(lines) if line.startswith(ENTRY_START)]
    bounds = starts + [len(lines)]
    return [(start, bounds[n + 1]) for n, start in enumerate(starts)]


def block_in(lines, start, end):
    """(open fence index, close fence index) of the handoff-cost block in lines[start:end], or None.
    A label found more than once is refused: the block is the one anchor."""
    labels = [i for i in range(start, end) if lines[i].strip() == COST_LABEL]
    if not labels:
        return None
    if len(labels) > 1:
        raise Refused(f'the session-log entry holds {len(labels)} {COST_LABEL} labels; it is found once')
    i = labels[0] + 1
    while i < end and not lines[i].strip():
        i += 1
    if i >= end or lines[i].strip() != FENCE_OPEN:
        raise Refused(f'the {COST_LABEL} label is not followed by a ```yaml block')
    close = next((j for j in range(i + 1, end) if lines[j].strip() == FENCE_CLOSE), None)
    if close is None:
        raise Refused(f'the {COST_LABEL} block is not closed')
    return i, close


def cost_blocks(text, session_id):
    """Every handoff-cost mapping in this session's entries, newest first; one that does not parse
    holds nothing a reader can use and is passed over."""
    lines = text.split('\n')
    found = []
    for start, end in entry_spans(lines):
        if not any(slot(session_id) in line for line in lines[start:end]):
            continue
        try:
            span = block_in(lines, start, end)
        except Refused:
            continue
        if span is None:
            continue
        try:
            parsed = yaml.safe_load('\n'.join(lines[span[0] + 1:span[1]]))
        except yaml.YAMLError:
            continue
        cost = parsed.get('handoff-cost') if isinstance(parsed, dict) else None
        if isinstance(cost, dict):
            found.append(cost)
    return found


def refresh_run_times(path, session_id):
    """The newest entry of this session's handoff-cost block, its run-times: replaced by this
    session's rows, proved by parsing. True where it wrote; False where they stood."""
    first = path.read_bytes()
    text = first.decode('utf-8')
    lines = text.split('\n')
    mine = [(s, e) for s, e in entry_spans(lines)
            if any(slot(session_id) in line for line in lines[s:e])]
    if not mine:
        raise Refused(f'{path} holds no entry of session {session_id}; session_log_entry.py writes it')
    start, end = mine[0]
    span = block_in(lines, start, end)
    if span is None:
        raise Refused(f'the newest entry of session {session_id} in {path} holds no {COST_LABEL} block')
    opened, closed = span
    inside = lines[opened + 1:closed]
    at = next((i for i, line in enumerate(inside) if line.startswith(RUN_TIMES)), None)
    if at is None:
        raise Refused(f'the {COST_LABEL} block holds no run-times: key')
    rows = common.session_rows(session_id)
    new_inside = inside[:at] + rows_lines(rows)
    if new_inside == inside:
        return False
    new_lines = lines[:opened + 1] + new_inside + lines[closed:]
    new_text = '\n'.join(new_lines)
    before = yaml.safe_load('\n'.join(inside))

    def check(_old, written):
        after_lines = written.split('\n')
        span_after = block_in(after_lines, start, start + (end - start) + len(new_inside) - len(inside))
        if span_after is None:
            raise Refused(f'{path}: the {COST_LABEL} block is gone after the write')
        parsed = yaml.safe_load('\n'.join(after_lines[span_after[0] + 1:span_after[1]]))
        wanted = dict(before['handoff-cost'], **{'run-times': rows})
        if parsed != {'handoff-cost': wanted}:
            raise Refused(f'{path}: the {COST_LABEL} block does not parse to its keys and this '
                          "session's rows")
        if after_lines[:opened + 1] != lines[:opened + 1] or after_lines[span_after[1]:] != lines[closed:]:
            raise Refused(f'{path}: a line outside the {COST_LABEL} block changed')

    common.save_checked(path, first, new_text, check)
    return True
