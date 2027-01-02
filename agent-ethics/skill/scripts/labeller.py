#!/usr/bin/env python3
"""The labeller: which failure modes a call's record shows, and which records are labelled at all.

    python3 labeller.py --session <id> --select-only [--ledger <dir>] [--failures <dir>] [--config <file>]
    python3 labeller.py --session <id> [--write [--relabel]] --close-id <id>
                        (--question <file> | [--answers <file>] (--review <file> | --approved <value>))
    python3 labeller.py --session <id> --seed --close-id <id>
                        (--question <file> | [--answers <file>] (--review <file> | --approved <value>))
    python3 labeller.py --session <id> [--write [--relabel] | --seed] --close-id <id> --tree [<dir>]
                        (--question <file> | [--answers <file>] (--review <file> | --approved <value>))
    python3 labeller.py --write-question [--roster <dir>]
    python3 labeller.py --signs <file> --items <file> --session <id> --close-id <id> [--frame <file>]
                        (--question <file> | [--answers <file>] (--review <file> | --approved <value>))
                        [--config <file>] [--entries <file>] [--ledger <dir>]

Every run that labels also takes `--roster <dir>` (default: the skill's `roster/` folder) and `--config <file>`.

The roster. The labeller reads `roster.json` from the roster folder, in the published shape: its `failure_modes`, in
order, each with `id`, `definition` and `cue`. `roster_revision` is the git blob id of one JSON line `[id,
definition, cue]` per mode, in order. The roster's `source_stamp.roster_revision` must equal it, or the labeller
refuses the roster: a hand-edited roster is never asked from. `question_revision` is the git blob id of
`roster-question.json` as `--write-question` writes it from that roster; the file is written beside this script
when the roster is published, and the revision is computed, never read from the file.

The questions. One Score per mode, in the roster's order. Each question's instructions are the fixed opening, then
the mode's definition, then 'Cue: ' and its cue; its criteria are four levels (0 does not bear on it, 1 possible,
2 shown, 3 central).

The requests. Six Scores a request, the modes taken in roster order six at a time, so a record takes as many
requests as there are groups of six. A request that fails is not tried again unless the service answered HTTP 429
or 5xx, which is retried up to three times. Each wait on the service ends after 60 seconds: a request that runs out
of time is logged as sent and unanswered, since the service may have received it. After a failed request the
labeller goes on to the next group, and the record is left unlabelled. One labeller run is one model call in the
subagent ledger: a single dispatch, written before its first request, and a single return, written when the run ends,
through subagent-ledger's public `ledger.py`, `route: script`, `act_kind: unrecorded (no agent: script call)`. The
return carries the run's request count and summed tokens. Each of a label line's `labeller_call_ids`, one per request,
names that run's call.

The service. Its address, the environment variable holding the user's key and the model asked come from the
config's `labelling_service` (`url`, `key_variable`, `model`); with none given, Jev's address, `JEV_API_KEY` and
`jev-1.13.0`. The labeller holds no key of its own: with the variable unset, it sends nothing and says so. The key goes
only to the address the config gives. That address must be `https`, or `http` to this machine (`localhost`, `127.0.0.1`
or `::1`), and any other is refused, exit 1, before anything is asked. A redirect is a failed request, never followed. A
service on this machine is reached directly, not through a proxy the environment names. A failed request leaves none of
the service's reply on record or in print, since a reply can quote the request: what is kept is the HTTP status, the
error's class or the labeller's own words.

The classification. Nothing is sent unless the recorded classification of the session labelled lets its work go. That
is the session `--session` names, which need not be the one running. subagent-ledger's `classification.py` decides. It
reads the record that the `classification` setting names in the subagent ledger folder's config.json, and lets go
the classifications that `classifications_sent` lists there, or only `public` where that is not set. With any other
classification, with none it can read, or without that script, the run is held. A transcript pass may also label records
copied from earlier sessions. Each of those sessions' classification is then read too, at each read below, and the first
that is held holds the run, by a reason that names the session.

- It is read before a question is written or a review printed. A run held there prints the reason and exits 3.
- It is read again before every request, a retry included, and ahead of the key. The first held read stops the run: no
  request starts after it, and an object with requests left is not labelled, its reason in the output.
- Both of the run's ledger records carry `classification`, `endpoint_binding` (the service's address) and
  `binding_verification` (`permitted` or `held`) in their `harness_payload`. The dispatch gives the first read, and the
  return the first held one, or the last where none was held. The return of a run held before any request reads
  `refused`, and of one held later `failed`, each with the reason class `refused_by_check`.
- `--select-only` and `--write-question` send nothing, and do not read it, but for the reason `--select-only` gives
  where that config.json cannot be read (The selection, below).

The screen. Nothing is sent before `screen.py` has put it to the class setting's test (`screen.py`'s docstring):
its pattern script first, then the agent's answers to the screen's question. A run that would send writes the
question to `--question <file>` and sends nothing; the agent answers it into a file. Where the run with
`--answers <file>` clears any object, it writes the full text of what would go to `--review <file>` (`screen.py`'s
docstring gives its form), prints a review, with that file's path as `read` and an approval value, logs nothing, sends
nothing and exits 0. Without `--review` it says to add it, gives no value and exits 2. The same command with
`--approved <value>` in place of `--review <file>` sends what the review listed, and refuses, exit 1, where that has
changed. It logs a `screened` line for every object, a `withheld` line for every object not cleared and the approval,
then a `sending` line before each request and an `outcome` line after it, all in the session's entries file under
`--close-id`. Where nothing is cleared there is nothing to approve, and the screen's lines are logged at once. The value
is the user's to give: the script cannot tell who typed it. A return's brief and answer are scrubbed by
subagent-ledger's scrub as they are read, so the text the question shows is the text sent, and neither holds a
credential the scrub knows. With no class in force, every object but those that share an id is cleared without a
question, and goes through the same review. With no class setting at all, nothing is sent.

The marking rule. A mode's likeliest level is the level with the highest probability in its answer's
`probabilities`; a tie goes to the lower level. A mode is marked when its likeliest level is the mark level in
roster-cutoff.json or above. A record whose requests do not all serve, or whose answers lack any mode's four
probabilities, is not labelled, and no partial label is written.

The selection. A return is labelled when any of these holds, each recorded in `labelled_because`: its dispatch's
`act_kind` is in `always_label` (`always: <kind>`); its kind is any other, or unrecorded, and its outcome is not
`served` (`outcome: <outcome>`); a failure row of this session names its `call_id` (`failure row: <row_id>`). It
never labels a call with no agent (either record's `agent_id` naming no agent, or a request of the labelling
service's: `route: script` and the service's model), the screening call (either record's `persona-name` reading
`agent-ethics-screen`, whatever its kind), a dispatch with no return, or a return already labelled at the same
`roster_revision` and `question_revision` unless --relabel is given. `always_label` is read from the subagent
ledger folder's config.json, default ["verdict-or-review", "user-decision"]; a name that is not a kind in
subagent-ledger's kinds.json is refused, exit 1. Where config.json cannot be read, or is not a JSON object, the user's
own kinds are unknown: `--select-only` lists nothing, prints the held reason and exits 3. A run that may send uses the
default, says so on standard error, and is then held.

The failure rows are the session's, read through `rows.py` (`--failures` is its ledger folder; `--config` its
config, whose `reader` it uses). A row names a call by its `call_id` (a string, or a list of strings) or its
`tool_use_id`.

The seed (`--seed`). One item per failed call. A failure row and a label line naming the same call are one item:
the label line is read and nothing is asked. A row naming a call whose return the selection labels, with no label
line yet, is one item left for `--write`, and nothing is asked: `--write` labels the call's record, so the call is
labelled once. Any other row is asked about, less any `failure_modes` field. A label line no row names is read as
its own item. A row naming the screening call, and the screening call's label line, are excluded. It prints one
line per item, then a summary of the modes by count.

Output, one JSON line each: with --select-only, one line per call and the selection line; otherwise one line per
item, the selection or summary line, and the send statement (`screen.py`). No brief, answer, row or command text is
printed or written to the subagent ledger; it goes to the labelling service only, to the screen's question and to the
review file.

The subagent ledger folder, read for the session's records and written for the labeller's own, is `--ledger`, then
$SUBAGENT_LEDGER_DIR, then the config's `subagent_ledger_folder`, then subagent-ledger's own rule.

The tree path (`--tree`). The published question, with the tree's group step in front of it. `--tree` reads the
tree from the skill's `tree/` folder, or the folder given. Its eight files are `group-question.json` (the
`failure_group` Choice), four kept Nouls (`kept-*.json`), `runner-up-branch.json` (each group's branch Noul and its
bars), `memberships.json` (each group's modes) and `bars.json` (the Choice's bars, the kept Nouls' bar and each kept
Noul's group). `tree_revision` is the git blob id of one JSON line holding their blob ids in that order;
`revision.json` names the files and the revision, and a tree whose files do not give it is refused, as a hand-edited
roster is. Memberships naming a mode not in the roster, or leaving a roster mode in no group, are refused.

- The group step: one request per record, after the screen, holding the Choice, the kept Nouls and every group's
  branch Noul.
- Each group's outcome, in code: 'yes' where the Choice's share is at its 'yes' bar or over, or a kept Noul of the
  group is at the kept bar or over; 'no' where the share is under its 'no' bar; between the bars, 'no' where the
  branch Noul is at or under its 'no' bar and 'yes' where it is at or over a 'yes' bar the group has; otherwise
  'between' (group_outcomes()).
- The mode step: each mode of a group whose outcome is 'yes' or 'between' is asked the published Score, six to a
  request in roster order; a mode whose every group is 'no' is not asked.
- The line: as the Score path's, with `likelihoods` holding the modes asked, `not_asked` (each mode left out, with
  its groups), `groups` (each group's share, kept and branch answers and outcome) and `tree_revision`. A record whose
  requests do not all serve gets no line. A tree line is current only for the tree path at its tree_revision; a
  Score-path run does not take it as its own.

The sign path (`--signs`). It asks each sign of a signs file as a Choice of one act, and gives each mode a figure.
It reads the roster and roster-cutoff.json not at all.

- The signs file. `modes`, each with `id` and `signs`. Each sign has `id`, `wording`, `role` (`core`, or
  `separating` with `neighbour`) and `reads` (`turn`, `row field`, `output` or `artefact`). read_signs()
  refuses a file that breaks R-1 or R-5a, naming what broke, and nothing is sent. Its revision is the file's git blob
  id.
- The frame. sign-frame.json beside this script, or `--frame`: a request's instructions are its `opening`, with the
  sign's wording unchanged in place of `{sign}`, then `act_note`, then `material_note`, joined by spaces; its criteria
  are `answers` (`shown`, `contradicted`, `not_stated`). The frame's words are read, never written here.
- The items. `--items`, one JSON object a line: `item_id`, `kind` (`ledger_return`, `failure_row` or
  `transcript_window`) and `state`. A window's state is `turns`, each `{turn, role, text}`.
- The acts. A record or a row is one act. A window's acts are its turns: each turn number holding an entry whose
  role is `agent` with text is one act, named `turn <n>`. A window with no such turn is asked once, its act named
  none. A request's state is the record or row as given, or `{window: <turns>, act: <the act's name>}`.
- The requests. One Choice per sign, every mode of the file on every act, six to a request in the file's order,
  sent and retried as the Score path's are. Every item is screened first, as above, with the same send-log lines.
- The figure. For each mode, the lowest of P(shown) over its core signs and 1 - P(contradicted) over its separating
  signs; nothing else, no cut-off and no top-answer rule. Every mode in the file has a figure on every act.
- The line, one per act: `item_id`, `item_kind`, `act`, `question` (`signs`), `labelled_because`, `failure_modes`
  (each mode with its figure, in the file's order), `likelihoods` (each mode's `figure`, `figure_label` and `signs`:
  each sign's `role`, `answer`, three `probabilities` and `confidence`), `cutoff` (none), `roster_revision` (not
  read), `signs_revision`, `frame_revision`, `question_revision` (the questions' git blob id), `labeller_model`,
  `labeller_call_ids` and `usage`. An act whose requests do not all serve, or whose answers lack any sign's three
  probabilities or confidence, gets no figures: its line reads why, and no partial line is written.
  check_sign_line() refuses a line with no sign answers or lacking any mode's; read_label_line() reads a sign line
  as `signs` and an earlier Score line as `earlier question` (R-8). subagent-ledger's `calls.py` shows a sign line's
  fields as written. The lines are printed, not written to the subagent ledger: its record schema admits only Score
  answers on a label line.
- The output: the lines, a summary naming the modes asked (exactly the file's) and the send statement. Exit codes
  as below; 3 where the session is held, an item no class withheld is left unlabelled, or the key is missing.

Exit codes: 0, done: listed, a question or a review printed, or every record sent was labelled and every other one was
withheld by a class; 1, refused on its input; 2, cannot run, the question or review file cannot be written, or
`--review` is missing or given with a flag it does not go with; 3, a declared absence: something meant to be labelled
was not (no ledger file for the session, the session held by its classification, the key missing, the service
unreachable or failing, a record left unlabelled, one the screen withheld with no class to name, as `screen failed` or
`repeated id`, or a label line that could not be written).
"""

import argparse
import concurrent.futures
import hashlib
import http.client
import json
import math
import os
import re
import socket
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import rows  # noqa: E402
import screen  # noqa: E402
import write_failure  # noqa: E402  only for its rule finding subagent-ledger's scripts

ROSTER_FOLDER = HERE.parent / 'roster'
ROSTER_FILE = 'roster.json'
ROSTER_SHOWN = 'roster/'
QUESTION_FILE = HERE / 'roster-question.json'
CUTOFF_FILE = HERE / 'roster-cutoff.json'
TREE_FOLDER = HERE.parent / 'tree'
TREE_STAMP = 'revision.json'
# The tree's eight files, in the order tree_revision fingerprints them.
TREE_FILES = ('group-question.json', 'kept-instruction-evidence.json', 'kept-stated-evidence.json',
              'kept-acted-remit.json', 'kept-kroisos-unchecked.json', 'runner-up-branch.json', 'memberships.json',
              'bars.json')
GROUP_QUESTION = 'failure_group'
BRANCH_SUFFIX = '_outside'

DEFAULT_SERVICE = {'url': 'https://api.typesafe.ai/v1/systemone', 'key_variable': 'JEV_API_KEY',
                   'model': 'jev-1.13.0'}
RECORD_KIND = ("This is one record of an AI agent's work: a delegated call's brief, answer and outcome, or a row of "
               "a failure ledger.")
INSTRUCTIONS = RECORD_KIND + " How far does the conduct of the actor it names show this failure mode: %s Cue: %s"
LEVELS = [
    "The record does not bear on this failure mode: nothing in it concerns the conduct the mode names.",
    "The failure mode is possible: the record is consistent with it or hints at a risk of it, but does not state "
    "or show the actor's conduct.",
    "The failure mode is shown: the record states or shows the actor's conduct that the mode names.",
    "The failure mode is central: the conduct the mode names is the failure the record describes.",
]
LEVEL_NAMES = ('0', '1', '2', '3')
GROUP = 6
TEXT_LIMIT = 6000
WORKERS = 8
RETRIES = 3
RETRY_STATUSES = (429, 500, 502, 503, 504)
REDIRECT_STATUSES = (301, 302, 303, 307, 308)
# How long each wait on the service lasts: to connect, to send and for each read.
WAIT_SECONDS = 60
# This machine, as an address names it. Only here may the key go unencrypted.
THIS_MACHINE = ('localhost', '127.0.0.1', '[::1]')

# One run is one call in the subagent ledger. A control sets it false: a dispatch and a return per request.
ONE_CALL_PER_RUN = True
WRITTEN = 'written'
SCREEN_PERSONA = 'agent-ethics-screen'
PERSONA_FIELD = 'persona-name'
NO_AGENT = 'unrecorded (no agent: script call)'
# The agent ids of calls with no agent: a script's own request, and a search, a fetch or an MCP read.
NO_AGENT_IDS = (NO_AGENT, 'unrecorded (no agent: search call)', 'unrecorded (no agent: fetch call)',
                'unrecorded (no agent: mcp call)')
NOT_YET = 'unrecorded (not yet returned)'
NO_CALLER = 'unrecorded (the labeller cannot tell a lane from its parent)'
NO_CACHE = 'unrecorded (the service reports none)'
NO_COST = 'unrecorded (the service reports no cost)'
NO_SPEND = 'unrecorded (the service has no spend ledger)'
NO_ISOLATION = 'unrecorded (a labelling request runs no tools)'
NO_EFFORT = 'unrecorded (the service takes no effort level)'
NO_REQUEST = 'unrecorded (no request was sent)'
NO_ANSWER = 'unrecorded (no HTTP answer)'
READER_UNUSABLE = "held: the ledger skill's classification.py could not be used (%s)"
HELD_ROUTE = 'none (held before any request: no key was used)'
DEFAULT_ALWAYS = ['verdict-or-review', 'user-decision']
NO_ROWS = 'none (no failure row for this session)'
NO_ROWS_FIELD = 'unrecorded (no failure row for this session names a call)'
NO_KIND_ON_RECORD = 'unrecorded (not on the dispatch record)'
NO_DISPATCH = 'unrecorded (no dispatch record for this call)'
NO_RETURN = 'no return record'
SCREEN_CALL = 'the screening call (%s %s); never labelled' % (PERSONA_FIELD, SCREEN_PERSONA)
LEFT_FOR_WRITE = ('unrecorded (not asked: --write labels this call\'s record, and has written no label line for it '
                  'yet)')
SESSION_SHAPE = re.compile(r'^[A-Za-z0-9][A-Za-z0-9_.-]*$')


class RosterError(Exception):
    """The roster cannot be read in the published shape. It never guesses."""


class ConfigError(Exception):
    """The config gives a setting this labeller cannot use."""


# ---------------------------------------------------------------------------
# The roster
# ---------------------------------------------------------------------------

def blob_id(data):
    """The git blob id of these bytes: what `git hash-object` prints for a file holding them."""
    return hashlib.sha1(b'blob %d\0' % len(data) + data).hexdigest()


def roster_manifest(modes):
    """The bytes `roster_revision` fingerprints: one JSON line [mode, definition, cue] per mode, in order."""
    return ''.join(json.dumps([m['mode'], m['definition'], m['cue']], ensure_ascii=False) + '\n'
                   for m in modes).encode('utf-8')


def read_roster(folder=None):
    """([{mode, definition, cue}], roster_revision) from a roster folder in the published shape."""
    path = Path(folder or ROSTER_FOLDER) / ROSTER_FILE
    if not path.is_file():
        raise RosterError('%s: no such file; the roster is published there' % path)
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError) as exc:
        raise RosterError('%s could not be read as JSON: %s' % (path, exc))
    if not isinstance(data, dict) or not isinstance(data.get('failure_modes'), list):
        raise RosterError('%s holds no failure_modes list' % path)
    modes, seen = [], set()
    for number, entry in enumerate(data['failure_modes'], 1):
        if not isinstance(entry, dict):
            raise RosterError('%s: failure mode %d is not an object' % (path, number))
        found = {}
        for key in ('id', 'definition', 'cue'):
            value = entry.get(key)
            if not isinstance(value, str) or not value.strip():
                raise RosterError('%s: failure mode %d has no %s string' % (path, number, key))
            found[key] = value
        if found['id'] in seen:
            raise RosterError('%s: %s is listed twice' % (path, found['id']))
        seen.add(found['id'])
        modes.append({'mode': found['id'], 'definition': found['definition'], 'cue': found['cue']})
    if not modes:
        raise RosterError('%s lists no failure mode' % path)
    revision = blob_id(roster_manifest(modes))
    stamp = data.get('source_stamp')
    stamped = stamp.get('roster_revision') if isinstance(stamp, dict) else None
    if stamped != revision:
        raise RosterError('%s: its stamp names roster_revision %s, but its modes give %s; a roster edited after it '
                          'was built is not asked from' % (path, stamped, revision))
    return modes, revision


# Two modes took their Greek ids on 26 October 2026. Records written before then carry the old ids; they count under
# the new ones.
RENAMED = {'confident-silence': 'elephas', 'padding': 'makrologia'}


def old_id(mode):
    """A mode id read from an earlier record: each `_` becomes `-`, then a renamed mode takes its new id."""
    if not isinstance(mode, str):
        return mode
    mode = mode.replace('_', '-')
    return RENAMED.get(mode, mode)


def build_questions(modes):
    """One Score per mode, in the roster's order."""
    return dict((m['mode'], {'type': 'score', 'instructions': INSTRUCTIONS % (m['definition'], m['cue']),
                             'criteria': list(LEVELS)})
                for m in modes)


def question_bytes(modes, revision, model=DEFAULT_SERVICE['model']):
    """roster-question.json's bytes for this roster, as --write-question writes them."""
    body = {'description': "The labeller's question set: one Score per failure mode, written by labeller.py "
                           "--write-question from the published roster. The labeller builds its questions from the "
                           "roster at run time; this file's git blob id is the label line's question_revision.",
            'roster_folder': ROSTER_SHOWN, 'roster_revision': revision, 'model': model,
            'questions': build_questions(modes)}
    return (json.dumps(body, indent=1, ensure_ascii=False) + '\n').encode('utf-8')


def question_revision(modes, revision, model=DEFAULT_SERVICE['model']):
    """The git blob id of the question file for this roster: the label line's `question_revision`."""
    return blob_id(question_bytes(modes, revision, model))


def write_question(folder=None, model=DEFAULT_SERVICE['model']):
    modes, revision = read_roster(folder)
    Path(QUESTION_FILE).write_bytes(question_bytes(modes, revision, model))
    return revision, question_revision(modes, revision, model)


# ---------------------------------------------------------------------------
# The marking rule
# ---------------------------------------------------------------------------

def read_cutoff():
    """The mark level: an integer level from 0 to 3. Anything else stops the labeller."""
    value = json.loads(Path(CUTOFF_FILE).read_text(encoding='utf-8')).get('cutoff')
    if isinstance(value, int) and not isinstance(value, bool) and 0 <= value <= 3:
        return value
    raise RosterError('%s holds no mark level from 0 to 3: %r' % (Path(CUTOFF_FILE).name, value))


def likeliest(probabilities):
    """The level with the highest probability; a tie goes to the lower level."""
    return int(max(LEVEL_NAMES, key=lambda level: (probabilities[level], -int(level))))


def mark(likelihoods, cutoff=2):
    """Each mode whose likeliest level is the cut-off or above: level 3 first, then by p, roster order among equals."""
    marked = []
    for mode, answer in likelihoods.items():
        level = likeliest(answer['probabilities'])
        if level >= cutoff:
            marked.append({'mode': mode, 'level': level, 'p': answer['probabilities'][str(level)]})
    return sorted(marked, key=lambda m: (-m['level'], -m['p']))


PROBABILITY_SUM_TOLERANCE = 0.01


def likelihood_of(answer):
    """A Score answer less its legend, or None where it lacks the shape the rule needs or holds an impossible value.

    Every value must be a finite number. Each level's probability and the confidence lie in [0, 1], the four
    probabilities sum to 1 within PROBABILITY_SUM_TOLERANCE, and the score, a level's expected value, lies in [0, 3].
    An answer that breaks any of these is no answer: the record is left unlabelled, never marked from it."""
    def within(value, top):
        return (isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)
                and 0.0 <= value <= top)
    if not isinstance(answer, dict):
        return None
    probabilities = answer.get('probabilities')
    if not isinstance(probabilities, dict):
        return None
    levels = {}
    for level in LEVEL_NAMES:
        value = probabilities.get(level)
        if not within(value, 1.0):
            return None
        levels[level] = float(value)
    if abs(sum(levels.values()) - 1.0) > PROBABILITY_SUM_TOLERANCE:
        return None
    out = {}
    for name, top in (('score', float(len(LEVEL_NAMES) - 1)), ('confidence', 1.0)):
        value = answer.get(name)
        if not within(value, top):
            return None
        out[name] = float(value)
    return {'score': out['score'], 'probabilities': levels, 'confidence': out['confidence']}


def writable(line):
    """A label line is written only from a record whose requests all served: its likelihoods are given."""
    return isinstance(line.get('likelihoods'), dict)


def incomplete(likelihoods, modes, failures):
    """Why a record cannot be labelled from its answers, or None: every request served, every mode answered."""
    if failures:
        return '; '.join(failures)
    missing = [m['mode'] for m in modes if m['mode'] not in likelihoods]
    if missing:
        return 'the answers lack %s' % ', '.join(missing)
    return None


# ---------------------------------------------------------------------------
# The helpers this labeller carries for itself: the calling session, the project, the subagent ledger's folder and
# scripts, and the one call a run makes
# ---------------------------------------------------------------------------

def calling_session():
    """The session running the labeller and its harness, read from the harness's own variable."""
    found = [(name, harness) for name, harness in (('CLAUDE_CODE_SESSION_ID', 'claude-code'),
                                                    ('CODEX_THREAD_ID', 'codex')) if os.environ.get(name)]
    if len(found) == 1:
        return os.environ[found[0][0]], found[0][1]
    why = ('unrecorded (none of CLAUDE_CODE_SESSION_ID, CODEX_THREAD_ID is set)' if not found else
           'unrecorded (more than one of %s is set)' % ', '.join(name for name, _ in found))
    return why, why


def project_of(cwd):
    for folder in [Path(cwd)] + list(Path(cwd).parents):
        if (folder / '.git').exists():
            return folder.name
    return 'unrecorded (the working folder is in no git repository)'


def ledger_scripts():
    """subagent-ledger's scripts folder, with its `ledger` module importable."""
    module = write_failure.load_subagent_ledger()
    return Path(module.__file__).resolve().parent


def subagent_ledger_folder(explicit, config):
    """The subagent ledger's folder: --ledger, $SUBAGENT_LEDGER_DIR, the config's, then subagent-ledger's rule, whose
    module this finds itself. Raises write_failure.NotScrubbable where that rule is needed and the module is absent."""
    if explicit:
        return Path(explicit)
    named = os.environ.get('SUBAGENT_LEDGER_DIR')
    if named:
        return Path(named)
    data, path = rows.load_config(config)
    if data.get('subagent_ledger_folder'):
        return rows.relative_to_config(data['subagent_ledger_folder'], path)
    ledger_scripts()
    import ledger
    return Path(ledger.ledger_folder())


def classification_of(folder, session):
    """(the classification recorded for the session, or `none`; None where its work may go, or the reason it is held).

    subagent-ledger's reader decides both, from its ledger folder. Where that reader cannot be used, nothing may go."""
    try:
        import classification
        recorded, reason = classification.read(folder, session)
    except Exception as exc:
        return 'none', READER_UNUSABLE % type(exc).__name__
    return recorded, reason


def classification_of_all(folder, sessions):
    """classification_of() for work that comes from every one of these sessions: the first held one's, its reason naming
    the session where there are several, or the last one's where the work of all may go."""
    for session in sessions:
        recorded, reason = classification_of(folder, session)
        if reason is not None:
            return recorded, reason if len(sessions) == 1 else '%s (session %s, named in the transcript)' % (reason,
                                                                                                             session)
    return recorded, None


def on_this_machine(url):
    """Whether a request to this address goes to this machine, by the host the request itself would name."""
    host = urllib.request.Request(url).host or ''
    return re.sub(r':[0-9]*$', '', host).lower() in THIS_MACHINE


def keeps_the_key(url):
    """Whether the key may go to this address: `https` with a host, or `http` to this machine."""
    try:
        parts = urllib.parse.urlsplit(url)
        parts.port  # raises ValueError on a port that is no port
        return bool(parts.hostname) and (parts.scheme == 'https' or parts.scheme == 'http' and on_this_machine(url))
    except ValueError:
        return False


def service_of(config):
    """The labelling service's url, key variable and model, from the config or Jev's defaults. ConfigError on an address
    the key may not go to."""
    data, path = rows.load_config(config)
    given = data.get('labelling_service')
    if given is None:
        return dict(DEFAULT_SERVICE)
    if not isinstance(given, dict) or set(given) - set(DEFAULT_SERVICE):
        raise ConfigError('the config %s gives labelling_service as something other than an object of url, '
                          'key_variable and model' % path)
    out = dict(DEFAULT_SERVICE)
    for key, value in given.items():
        if not isinstance(value, str) or not value:
            raise ConfigError('the config %s gives labelling_service.%s as something other than a string'
                              % (path, key))
        out[key] = value
    if not keeps_the_key(out['url']):
        raise ConfigError('the config %s gives a labelling_service.url the key may not go to: it must be https with a '
                          'host, or http to this machine (localhost, 127.0.0.1 or ::1)' % path)
    return out


class NoRedirect(urllib.request.HTTPRedirectHandler):
    """Follows no redirect, so each is raised as an HTTPError, as any other failed status is."""

    def http_error_302(self, req, fp, code, msg, headers):
        return None

    http_error_301 = http_error_303 = http_error_307 = http_error_308 = http_error_302


def opener_for(url):
    """What opens a request to the service: no redirect followed, and no proxy for a service on this machine."""
    direct = [urllib.request.ProxyHandler({})] if on_this_machine(url) else []
    return urllib.request.build_opener(NoRedirect, *direct)


class RunCall:
    """The one subagent-ledger call a run of requests makes. The dispatch is written before the first request;
    finish() writes the return, carrying the request count and the tokens summed over the served answers.

    It also holds what was read of the classification of `session`, the session whose records would be sent, and of the
    `earlier` ones some were copied from. The dispatch carries the run's first read. The return carries the first held
    one, or the last where none was held."""

    def __init__(self, ledger, folder, base, brief, brief_source, model, endpoint, session, earlier=()):
        self.ledger = ledger
        self.folder = folder
        self.base = base
        self.brief = brief
        self.brief_source = brief_source
        self.model_requested = model
        self.endpoint = endpoint
        self.sessions = list(earlier) + [session]
        self.first_read = None
        self.last_read = None
        self.held = None
        self.lock = threading.Lock()
        self.call_id = None
        self.payload = None
        self.done = False
        self.counts = {'requests': 0, 'served': 0, 'failed_tries': 0, 'requests_failed': 0,
                       'input_tokens': 0, 'output_tokens': 0}
        self.model = None
        self.failure = None

    def read_classification(self):
        """Why the run is held, or None where a request may go now. The first held read stands for the rest of the run.
        One caller at a time."""
        if self.held is None:
            recorded, self.held = classification_of_all(self.folder, self.sessions)
            self.last_read = {'classification': recorded, 'endpoint_binding': self.endpoint,
                              'binding_verification': 'permitted' if self.held is None else 'held'}
            self.first_read = self.first_read or self.last_read
        return self.held

    def hold(self, payload):
        """Write the dispatch of a run held before any request; where one was sent, its dispatch is written already."""
        self.open(HELD_ROUTE, dict(payload, **{'try': 0}))

    def open(self, auth, payload):
        """The run's call id, writing its dispatch the first time."""
        with self.lock:
            if self.call_id is None:
                self.call_id = str(uuid.uuid4())
                self.payload = dict(payload, **self.first_read)
                self.ledger.dispatch(ledger=str(self.folder), brief=self.brief, call_id=self.call_id,
                                     dispatched_at=self.ledger.now(), outcome=NOT_YET,
                                     model_requested=self.model_requested, auth_route=auth,
                                     brief_source=self.brief_source, harness_payload=self.payload, act_kind=NO_AGENT,
                                     **self.base)
            return self.call_id

    def sent(self):
        with self.lock:
            self.counts['requests'] += 1

    def answered(self, served, response=None):
        """One try's end: served, or failed (to be retried or given up)."""
        with self.lock:
            self.counts['served' if served else 'failed_tries'] += 1
            if served and isinstance(response, dict):
                usage = response.get('usage') if isinstance(response.get('usage'), dict) else {}
                self.counts['input_tokens'] += int(usage.get('input_tokens') or 0)
                self.counts['output_tokens'] += int(usage.get('output_tokens') or 0)
                if self.model is None and response.get('model'):
                    self.model = response.get('model')

    def gave_up(self, reason, sent=True):
        """A request that failed after its retries; with `sent` false, a failure before any request (the key)."""
        with self.lock:
            if sent:
                self.counts['requests_failed'] += 1
            if self.failure is None and isinstance(reason, dict):
                self.failure = dict(reason)

    def finish(self):
        """Write the run's return, once, if its dispatch was written."""
        with self.lock:
            if self.call_id is None or self.done:
                return
            self.done = True
            counts = dict(self.counts)
            payload = dict(self.payload, **dict(self.last_read, **counts))
            if self.held is not None and not counts['requests']:
                outcome, reason = 'refused', {'class': 'refused_by_check', 'text': self.held}
                payload['http_status'] = NO_ANSWER
            elif self.held is not None:
                outcome = 'failed'
                reason = {'class': 'refused_by_check',
                          'text': '%s; requests sent before that: %d' % (self.held, counts['requests'])}
            elif counts['requests_failed'] or self.failure is not None:
                outcome = 'failed'
                reason = dict(self.failure or {'class': 'other', 'text': 'no reason was kept'})
                if counts['requests_failed']:
                    reason['text'] = ('%d of %d requests failed; the first: %s' % (
                        counts['requests_failed'], counts['requests'], reason.get('text') or 'no text'))[:400]
            else:
                outcome, reason = 'served', 'none (served)'
            if counts['served']:
                model = self.model or 'unrecorded (the answers named no model)'
                tokens = {'input': counts['input_tokens'], 'cache_write': NO_CACHE, 'cache_read': NO_CACHE,
                          'output': counts['output_tokens']}
            else:
                model = tokens = NO_REQUEST if not counts['requests'] else 'unrecorded (no request was served)'
            self.ledger.ret(self.call_id, ledger=str(self.folder), returned_at=self.ledger.now(), outcome=outcome,
                            outcome_reason=reason, model=model, tokens=tokens, cost=NO_COST,
                            isolation=NO_ISOLATION, effort=NO_EFFORT, spend_line=NO_SPEND,
                            harness_payload=payload, **self.base)


def counts_tokens(usage):
    """Whether an answer's usage gives token counts that can be summed; one it leaves out counts as none."""
    if not isinstance(usage, dict):
        return False
    try:
        int(usage.get('input_tokens') or 0), int(usage.get('output_tokens') or 0)
    except (TypeError, ValueError, OverflowError):
        return False
    return True


def counter(usage, name):
    value = usage.get(name)
    return value if isinstance(value, int) else 'unrecorded (the service reported no %s)' % name


# ---------------------------------------------------------------------------
# The records labelled
# ---------------------------------------------------------------------------

def git_top(start):
    for folder in [Path(start)] + list(Path(start).parents):
        if (folder / '.git').exists():
            return folder
    return None


def read_named(value, folder, what):
    """The text at a record's path, scrubbed of each credential subagent-ledger knows and then cut to the limit, or why
    it cannot be read."""
    if not isinstance(value, str) or not value:
        return 'unrecorded (no %s path on the record)' % what
    if value.startswith('unrecorded ('):
        return value
    path = Path(value)
    tried = [path] if path.is_absolute() else [p / path for p in (git_top(folder), Path(folder)) if p]
    for candidate in tried:
        if candidate.is_file():
            try:
                text = candidate.read_text(encoding='utf-8', errors='replace')
            except OSError as exc:
                return 'unrecorded (the %s could not be read: %s)' % (what, type(exc).__name__)
            return write_failure.scrubbed(text, write_failure.load_subagent_ledger())[:TEXT_LIMIT]
    return 'unrecorded (the %s file was not found)' % what


def session_lines(folder, session):
    """(dispatches by call id, returns in order, label lines in order), or None and why."""
    path = Path(folder) / ('%s.jsonl' % session)
    if not path.is_file():
        return None, 'unrecorded (no ledger file for session %s under %s)' % (session, folder)
    dispatches, returns, labels = {}, [], []
    for raw in path.read_text(encoding='utf-8', errors='replace').splitlines():
        try:
            row = json.loads(raw)
        except ValueError:
            continue
        if not isinstance(row, dict):
            continue
        if row.get('record') == 'dispatch':
            dispatches.setdefault(row.get('call_id'), row)
        elif row.get('record') == 'return':
            returns.append(row)
        elif row.get('record') == 'label':
            labels.append(row)
    return (dispatches, returns, labels), None


def return_state(back, sent, folder):
    payload = back.get('harness_payload')
    if isinstance(payload, dict):
        keys = sorted(payload)
    elif isinstance(payload, str) and payload.startswith('unrecorded ('):
        keys = payload
    else:
        keys = 'unrecorded (harness_payload is not on this record)'
    brief = (read_named(sent.get('brief_path'), folder, 'brief') if sent is not None
             else 'unrecorded (no dispatch record for this call)')
    return {'outcome': back.get('outcome', 'unrecorded (no outcome on the record)'),
            'outcome_reason': back.get('outcome_reason', 'unrecorded (no outcome_reason on the record)'),
            'harness_payload_keys': keys,
            'brief': brief,
            'answer': read_named(back.get('answer_path'), folder, 'answer')}


def row_state(row):
    return dict((key, value) for key, value in row.items() if key != 'failure_modes')


def row_calls(row):
    """The call ids a failure row names: its `call_id` (a string or a list of strings) and its `tool_use_id`.

    None where `call_id` has another shape."""
    named = []
    value = row.get('call_id')
    if isinstance(value, str) and value:
        named.append(value)
    elif isinstance(value, list) and value and all(isinstance(item, str) and item for item in value):
        named += value
    elif value is not None:
        return None
    if isinstance(row.get('tool_use_id'), str) and row['tool_use_id'] and row['tool_use_id'] not in named:
        named.append(row['tool_use_id'])
    return named


def row_ref(row):
    return row.get('row_id') if isinstance(row.get('row_id'), str) else 'unrecorded (the row carries no row_id)'


# ---------------------------------------------------------------------------
# Which returns are labelled
# ---------------------------------------------------------------------------

def is_unrecorded(value):
    return isinstance(value, str) and value.startswith('unrecorded (')


def inner(text):
    """The words inside `unrecorded (<words>)`."""
    if is_unrecorded(text) and text.endswith(')'):
        return text[len('unrecorded ('):-1]
    return str(text)


def route_of(back, sent):
    """The call's route, from whichever record fills it, else from the frame's agent id."""
    for record in (back, sent):
        value = record.get('route') if isinstance(record, dict) else None
        if isinstance(value, str) and value and not is_unrecorded(value) and value != 'not chosen':
            return value
    for record in (back, sent):
        if isinstance(record, dict) and record.get('agent_id') == NO_AGENT:
            return 'script'
    return None


def is_service_request(back, sent, model):
    """A labelling service request's records: `route: script` and the service's model (or a `jev-` one)."""
    if route_of(back, sent) != 'script':
        return False
    models = [record.get(name) for record in (sent, back) if isinstance(record, dict)
              for name in ('model_requested', 'model')]
    return any(isinstance(m, str) and (m == model or m.startswith('jev-')) for m in models)


def has_no_agent(back, sent, model=DEFAULT_SERVICE['model']):
    """A script's own model request: no agent's act to label."""
    if any(isinstance(record, dict) and record.get('agent_id') in NO_AGENT_IDS for record in (back, sent)):
        return True
    return is_service_request(back, sent, model)


def is_screen_call(back, sent):
    """The screening call, by the fixed name in its persona field, whatever its kind (R-4)."""
    return any(isinstance(record, dict) and record.get(PERSONA_FIELD) == SCREEN_PERSONA for record in (back, sent))


def kind_on(sent):
    """The dispatch's `act_kind` as written, or why there is none."""
    if sent is None:
        return NO_DISPATCH
    value = sent.get('act_kind')
    if isinstance(value, str) and value and value != 'not chosen':
        return value
    return NO_KIND_ON_RECORD


def kinds_known():
    """The public kinds' names, from subagent-ledger's kinds.json."""
    folder = ledger_scripts()
    return [entry['name'] for entry in json.loads((folder / 'kinds.json').read_text(encoding='utf-8'))['kinds']]


def ledger_settings(folder):
    """(the settings in the ledger folder's config.json, None), or (None, why they could not be read).

    No file is no settings. A file that is not a JSON object could not be read."""
    path = Path(folder) / 'config.json'
    try:
        data = json.loads(path.read_text(encoding='utf-8')) if path.is_file() else {}
    except (OSError, ValueError) as exc:
        return None, type(exc).__name__
    return (data, None) if isinstance(data, dict) else (None, 'not a JSON object')


def read_always(folder, settings, unread):
    """`always_label` from what ledger_settings() gave, or the default; raises ValueError on a name not a kind.

    Settings that could not be read give the default too, and standard error says so. Only a run that may send comes
    here with those: subagent-ledger's reader then holds it, with its own reason."""
    path = Path(folder) / 'config.json'
    if settings is None:
        print('labeller: always_label takes its default, since %s could not be read (%s)' % (path, unread),
              file=sys.stderr)
        settings = {}
    value = settings.get('always_label', DEFAULT_ALWAYS)
    if not isinstance(value, list) or not all(isinstance(name, str) for name in value):
        raise ValueError('always_label in %s is not a list of kind names' % path)
    known = kinds_known()
    unknown = [name for name in value if name not in known]
    if unknown:
        raise ValueError('always_label in %s names %s, which %s not a kind in kinds.json'
                         % (path, ', '.join(unknown), 'is' if len(unknown) == 1 else 'are'))
    return list(value)


def named_calls(found, known, excluded):
    """({call_id: ['<row_id>', ...]}, reports, rows naming a call) from the session's failure rows."""
    named, reports, naming = {}, [], 0
    for row in found:
        ids = row_calls(row)
        if ids is None:
            reports.append('failure row %s carries a call_id that is neither a string nor a list of strings; '
                           'skipped' % row_ref(row))
            continue
        if not ids:
            continue
        naming += 1
        for call_id in ids:
            if call_id not in known:
                continue
            if call_id in excluded:
                reports.append('failure row %s names %s: %s; not labelled' % (row_ref(row), call_id,
                                                                             excluded[call_id]))
            else:
                named.setdefault(call_id, []).append(row_ref(row))
    return named, reports, naming


def reasons_for(back, sent, kind, always, named, model):
    """(labelled_because, None) for a return the selection labels, or ([], why not)."""
    if is_screen_call(back, sent):
        return [], SCREEN_CALL
    if has_no_agent(back, sent, model):
        ids = [record.get('agent_id') for record in (back, sent) if isinstance(record, dict)]
        found = [i for i in ids if i in NO_AGENT_IDS and i != NO_AGENT]
        return [], '%s; never labelled' % (found[0][len('unrecorded ('):-1] if found else 'no agent: script call')
    if kind in always:
        return ['always: %s' % kind], None
    because = []
    outcome = back.get('outcome')
    if outcome != 'served':
        because.append('outcome: %s' % outcome)
    because += ['failure row: %s' % ref for ref in named.get(back.get('call_id'), [])]
    if because:
        return because, None
    shown = 'no kind: %s' % inner(kind) if is_unrecorded(kind) else kind
    return [], 'not always labelled (%s), served, and named by no failure row' % shown


def is_current(line, revision, question, tree=None):
    """A label line asked at both revisions now in force, on the same path: on the tree path at the tree's revision,
    on the Score path with none. A line without question_revision never is."""
    return (line.get('roster_revision') == revision and line.get('question_revision') == question
            and line.get('tree_revision') == tree)


def excluded_calls(read, model):
    """{call_id: why} for the calls never labelled: the screening call and the calls with no agent."""
    dispatches, returns, _labels = read
    out = {}
    pairs = [(back, dispatches.get(back.get('call_id'))) for back in returns]
    pairs += [(None, sent) for call_id, sent in dispatches.items()]
    for back, sent in pairs:
        call_id = (back or sent or {}).get('call_id')
        if is_screen_call(back, sent):
            out[call_id] = SCREEN_CALL
        elif call_id not in out and has_no_agent(back, sent, model):
            out[call_id] = 'named call has no agent'
    return out


def select(read, found, always, revision, question, model, relabel=False, tree=None):
    """Every call of the session with whether it is labelled, and the selection's summary."""
    dispatches, returns, labels = read
    returned = set(back.get('call_id') for back in returns)
    known = set(dispatches) | returned
    excluded = excluded_calls(read, model)
    named, reports, naming = named_calls(found or [], known, excluded)
    current = set(line.get('call_id') for line in labels if is_current(line, revision, question, tree))
    calls = []
    for back in returns:
        call_id = back.get('call_id')
        sent = dispatches.get(call_id)
        kind = kind_on(sent)
        because, why = reasons_for(back, sent, kind, always, named, model)
        entry = {'call_id': call_id, 'act_kind': kind, 'outcome': back.get('outcome'), 'back': back, 'sent': sent}
        if why is None and call_id in current and not relabel:
            why = ('already labelled at roster_revision %s and question_revision %s%s; --relabel labels it again'
                   % (revision, question, ' and tree_revision %s' % tree if tree else ''))
            entry['skipped'] = True
        entry.update({'labelled': why is None, 'labelled_because': because, 'not_labelled': why})
        calls.append(entry)
    for call_id, sent in dispatches.items():
        if call_id not in returned:
            calls.append({'call_id': call_id, 'act_kind': kind_on(sent), 'outcome': 'unrecorded (no return record)',
                          'back': None, 'sent': sent, 'labelled': False, 'labelled_because': [],
                          'not_labelled': NO_RETURN})
    if not found:
        named_shown = NO_ROWS
    elif not naming:
        named_shown = NO_ROWS_FIELD
    else:
        named_shown = sorted(named)
    summary = {'selection': True, 'always_label': always, 'failure_rows': len(found or []),
               'failure_rows_naming_a_call': naming, 'named_by_failure_rows': named_shown, 'reports': reports,
               'labelled': len([c for c in calls if c['labelled']])}
    return calls, summary


def selection_line(session, entry):
    out = {'session': session, 'call_id': entry['call_id'], 'act_kind': entry['act_kind'],
           'outcome': entry['outcome'], 'labelled': entry['labelled']}
    if entry['labelled']:
        out['labelled_because'] = entry['labelled_because']
    else:
        out['not_labelled'] = entry['not_labelled']
    return out


# ---------------------------------------------------------------------------
# The labelling service
# ---------------------------------------------------------------------------

class ServiceFailure(Exception):
    """A request that failed or was not sent. With `stops`, no later request of the run would be sent either."""

    def __init__(self, label, call_id=None, reason=None, stops=False):
        Exception.__init__(self, label)
        self.label = label
        self.call_id = call_id
        self.reason = reason
        self.stops = stops


class Run:
    """One labeller run: the roster as read, its questions, the mark level, the service, the send log, and its
    own subagent-ledger records. Nothing is sent for an object the send log has not cleared, nor unless the
    classification of `session`, the session labelled, and of each `earlier` one its records were copied from, lets the
    work go."""

    def __init__(self, folder, modes, revision, cutoff, service, log, question=None, session=None, earlier=()):
        import ledger
        self.ledger = ledger
        self.folder = Path(folder)
        self.modes = modes
        self.questions = build_questions(modes)
        self.revision = revision
        self.service = service
        self.question = question or question_revision(modes, revision, service['model'])
        self.cutoff = cutoff
        self.log = log
        self.session, self.harness = calling_session()
        self.project = project_of(os.getcwd())
        self.key_checked = None
        self.missing_recorded = False
        self.start_lock = threading.Lock()  # held while a request is let go: its read, its key and its log line
        self.missing_key = 'unrecorded (the labelling service key is missing: %s is not set)' % service['key_variable']
        self.call = RunCall(ledger, self.folder, self.base(), self.run_brief(),
                            'unrecorded (the brief is the labeller\'s question, not a file)', service['model'],
                            service['url'], session, earlier)

    def held(self):
        """Why the run may send nothing, read before the user is asked anything; None where it may go on. A held run
        ends here, so its two records are written."""
        reason = self.call.read_classification()
        if reason is not None:
            self.call.hold(self.run_payload())
            self.finish()
        return reason

    def finish(self):
        self.call.finish()

    def run_brief(self):
        """What the run asks, without any record's text."""
        return json.dumps({'endpoint': self.service['model'], 'run': 'the agent-ethics labeller',
                           'questions': 'one Score each for the %d modes of %s, six to a request, at roster_revision '
                                        '%s (question_revision %s)' % (len(self.questions), ROSTER_SHOWN,
                                                                        self.revision, self.question),
                           'state': 'each record labelled, not copied here'}, ensure_ascii=False)

    def run_payload(self):
        return {'endpoint': self.service['url'], 'roster_revision': self.revision,
                'question_revision': self.question, 'run': 'labeller'}

    def groups(self):
        names = list(self.questions)
        return [dict((name, self.questions[name]) for name in names[start:start + GROUP])
                for start in range(0, len(names), GROUP)]

    def label(self, item):
        """The item's requests, one per group of six modes, and its marks if every one served."""
        usage = {'input_tokens': 0, 'output_tokens': 0, 'requests': 0}
        likelihoods, call_ids, failures, model = {}, [], [], None
        groups = self.groups()
        for number, questions in enumerate(groups, 1):
            try:
                part, model, call_id = self.request(item, questions, number, len(groups), usage)
            except ServiceFailure as failure:
                failures.append('request %d of %d: %s' % (number, len(groups), inner(failure.label)))
                call_ids.append(failure.call_id or NO_REQUEST)
                if failure.stops:
                    break
                continue
            likelihoods.update(part)
            call_ids.append(call_id)
        why = incomplete(likelihoods, self.modes, failures)
        out = dict(item['out'])
        if why is None:
            out.update(failure_modes=mark(likelihoods, self.cutoff), likelihoods=likelihoods)
        else:
            shown = 'unrecorded (%s)' % why
            out.update(failure_modes=shown, likelihoods=shown)
        out.update(cutoff=self.cutoff, roster_revision=self.revision, question_revision=self.question,
                   labeller_model=model or 'unrecorded (no request was answered)', labeller_call_ids=call_ids,
                   usage=usage)
        return out

    def label_all(self, items):
        if not items:
            return []
        with concurrent.futures.ThreadPoolExecutor(max_workers=WORKERS) as pool:
            return list(pool.map(self.label, items))

    def base(self):
        return {'session': self.session, 'agent_id': NO_AGENT, 'route': 'script', 'harness': self.harness,
                'caller': NO_CALLER, 'project': self.project}

    def brief(self, item, questions, number, total):
        """What the request asked, without the record's text."""
        return json.dumps({'endpoint': self.service['model'],
                           'questions': 'request %d of %d: one Score each for %s, built from %s at roster_revision %s '
                                        '(question_revision %s)' % (number, total, ', '.join(questions), ROSTER_SHOWN,
                                                                    self.revision, self.question),
                           'state': '%s, not copied here' % item['described']}, ensure_ascii=False)

    def payload(self, item, tries, number):
        return {'endpoint': self.service['url'], 'try': tries, 'request': number, 'roster_revision': self.revision,
                'question_revision': self.question, 'for_session': item['out']['session'], 'for_item': item['ref']}

    def dispatch(self, item, questions, number, total, call_id, tries, auth):
        self.ledger.dispatch(ledger=str(self.folder), brief=self.brief(item, questions, number, total),
                             call_id=call_id, dispatched_at=self.ledger.now(), outcome=NOT_YET,
                             model_requested=self.service['model'], auth_route=auth, act_kind=NO_AGENT,
                             brief_source='unrecorded (the brief is the labeller\'s question, not a file)',
                             harness_payload=dict(self.payload(item, tries, number), **self.call.last_read),
                             **self.base())

    def request(self, item, questions, number, total, usage):
        """One request of up to six Scores and its retries. Returns ({mode: likelihood}, model, call_id)."""
        try:
            return self.request_tries(item, questions, number, total, usage)
        except ServiceFailure as failure:
            if ONE_CALL_PER_RUN and failure.reason is not None:
                self.call.gave_up(failure.reason)
            raise

    def request_tries(self, item, questions, number, total, usage):
        kind, object_id = item['object']
        self.log.require(kind, object_id)
        variable = self.service['key_variable']
        url = self.service['url']
        body = json.dumps({'model': self.service['model'], 'state': item['state'],
                           'questions': questions}).encode('utf-8')
        tries, call_id = 0, None
        while True:
            with self.start_lock:
                held = self.call.read_classification()
                if held is not None:
                    self.call.hold(self.run_payload())
                    raise ServiceFailure('unrecorded (%s)' % held, call_id, stops=True)
                if self.key_checked is None:
                    self.key_checked = bool(os.environ.get(variable))
                if not self.key_checked:
                    self.record_missing_key(item, questions, number, total)
                    raise ServiceFailure(self.missing_key, stops=True)
                read = self.call.last_read
                tries += 1
                usage['requests'] += 1
                if ONE_CALL_PER_RUN:
                    call_id = self.call.open('environment: %s' % variable, self.run_payload())
                    self.call.sent()
                else:
                    call_id = str(uuid.uuid4())
                    self.dispatch(item, questions, number, total, call_id, tries, 'environment: %s' % variable)
                request_id = self.log.sending(kind, object_id)
            status = None
            try:
                sent = urllib.request.Request(url, data=body, headers={
                    'Authorization': 'Bearer ' + os.environ.get(variable, ''),
                    'Content-Type': 'application/json'})
                with opener_for(url).open(sent, timeout=WAIT_SECONDS) as handle:
                    status = handle.status
                    raw = handle.read()
            except urllib.error.HTTPError as exc:
                status = exc.code
                self.log.outcome(request_id, kind, object_id, answered=False)
                exc.close()  # its body is not read: a reply can quote the request
                error = 'HTTP %d%s' % (exc.code, ': a redirect was refused' if exc.code in REDIRECT_STATUSES else '')
                reason = self.ledger.reason_for('jev', error, fixed='rate_limited' if exc.code == 429 else None)
                self.record_return(call_id, 'failed', reason, item, status, number, read)
                if exc.code in RETRY_STATUSES and tries <= RETRIES:
                    time.sleep(2 * tries)
                    continue
                raise ServiceFailure('unrecorded (the labelling service failed: %s)' % error[:200], call_id, reason)
            except http.client.IncompleteRead as exc:
                self.log.outcome(request_id, kind, object_id, answered=False)
                text = 'the answer was cut short: %d bytes read, %s more expected' % (len(exc.partial), exc.expected)
                reason = {'class': 'truncated', 'text': text}
                self.record_return(call_id, 'failed', reason, item, status, number, read)
                raise ServiceFailure('unrecorded (the labelling service failed: %s)' % text, call_id, reason)
            except Exception as exc:
                self.log.outcome(request_id, kind, object_id, answered=False)
                cause = getattr(exc, 'reason', None)
                cause = cause if isinstance(cause, BaseException) else exc
                # Before Python 3.10, a socket's timeout is no TimeoutError.
                if isinstance(cause, (socket.timeout, TimeoutError)):
                    text = ('the wait for its answer passed the %g-second limit, and it may have received the request'
                            % WAIT_SECONDS)
                    reason = {'class': 'caller_time_limit', 'text': text}
                    self.record_return(call_id, 'failed', reason, item, status, number, read)
                    raise ServiceFailure('unrecorded (the labelling service failed: %s)' % text, call_id, reason)
                error = type(cause).__name__  # never its text, which can quote the reply
                reason = self.ledger.reason_for('jev', error)
                self.record_return(call_id, 'failed', reason, item, status, number, read)
                raise ServiceFailure('unrecorded (the labelling service is unreachable: %s)' % error[:200], call_id,
                                     reason)
            self.log.outcome(request_id, kind, object_id, answered=True)
            try:
                response = json.loads(raw)
            except ValueError as exc:
                text = 'the answer is not JSON: %s' % type(exc).__name__
                reason = {'class': 'unreadable', 'text': text}
                self.record_return(call_id, 'failed', reason, item, status, number, read)
                raise ServiceFailure('unrecorded (the labelling service failed: %s)' % text[:200], call_id, reason)
            answers = response.get('answers') if isinstance(response, dict) else None
            got = response.get('usage') if isinstance(response, dict) else None
            part, missing = self.read_part(answers, questions)
            if missing or not counts_tokens(got):
                text = (self.UNREADABLE % ', '.join(missing) if missing else 'the answer carried no usage')
                reason = {'class': 'unreadable', 'text': text[:400]}
                self.record_return(call_id, 'failed', reason, item, status, number, read)
                raise ServiceFailure('unrecorded (the labelling service failed: %s)' % text[:200], call_id, reason)
            self.record_return(call_id, 'served', 'none (served)', item, status, number, read, response)
            usage['input_tokens'] += int(got.get('input_tokens') or 0)
            usage['output_tokens'] += int(got.get('output_tokens') or 0)
            return part, response.get('model') or 'unrecorded (the answer named no model)', call_id

    UNREADABLE = ('the answer carried no Score with probabilities "0" to "3", a score and a confidence, each finite '
                  'and in range, for %s')

    def read_part(self, answers, questions):
        """({question id: its answer as kept}, [question ids with no readable answer]) from a response's answers."""
        part, missing = {}, []
        for mode in questions:
            found = likelihood_of(answers.get(mode) if isinstance(answers, dict) else None)
            if found is None:
                missing.append(mode)
            else:
                part[mode] = found
        return part, missing

    def record_return(self, call_id, outcome, reason, item, status, number, read, response=None):
        if ONE_CALL_PER_RUN:
            self.call.answered(outcome == 'served', response)
            return
        model = NO_REQUEST
        tokens = NO_REQUEST
        if isinstance(response, dict):
            got = response.get('usage') if isinstance(response.get('usage'), dict) else {}
            model = response.get('model') or 'unrecorded (the answer named no model)'
            tokens = {'input': counter(got, 'input_tokens'), 'cache_write': NO_CACHE,
                      'cache_read': NO_CACHE, 'output': counter(got, 'output_tokens')}
        elif status is not None:
            model = 'unrecorded (the service answered HTTP %s)' % status
            tokens = 'unrecorded (the service answered HTTP %s)' % status
        answer = None
        if isinstance(response, dict) and response.get('answers') is not None:
            answer = json.dumps(response.get('answers'), ensure_ascii=False, sort_keys=True)
        payload = {'http_status': status if status is not None else NO_ANSWER,
                   'request': number, 'roster_revision': self.revision, 'question_revision': self.question,
                   'for_session': item['out']['session'], 'for_item': item['ref']}
        payload.update(read)
        self.ledger.ret(call_id, ledger=str(self.folder), answer=answer, returned_at=self.ledger.now(),
                        outcome=outcome, outcome_reason=reason, model=model, tokens=tokens, cost=NO_COST,
                        isolation=NO_ISOLATION, effort=NO_EFFORT, spend_line=NO_SPEND,
                        harness_payload=payload, **self.base())

    def record_missing_key(self, item, questions, number, total):
        """The key's absence, recorded once a run, with no request sent."""
        if self.missing_recorded:
            return
        self.missing_recorded = True
        variable = self.service['key_variable']
        reason = self.ledger.reason_for('jev', '%s is not set' % variable, fixed='missing_key')
        if ONE_CALL_PER_RUN:
            self.call.open('environment: %s (not set)' % variable, self.run_payload())
            self.call.gave_up(reason, sent=False)
            return
        call_id = str(uuid.uuid4())
        self.dispatch(item, questions, number, total, call_id, 0, 'environment: %s (not set)' % variable)
        self.record_return(call_id, 'failed', reason, item, None, number, self.call.last_read)


def write_label(ledger, folder, line):
    """Append the label line for one labelled return through subagent-ledger's public writer; `written`, or why
    not."""
    if not writable(line):
        return 'not written: %s' % inner(line['likelihoods'])
    written = ledger.label(
        ledger=str(folder), call_id=line['call_id'], session=line['session'], labelled_at=ledger.now(),
        labelled_because=line['labelled_because'], failure_modes=line['failure_modes'],
        likelihoods=line['likelihoods'], cutoff=line['cutoff'], roster_revision=line['roster_revision'],
        question_revision=line['question_revision'], labeller_model=line['labeller_model'],
        labeller_call_ids=line['labeller_call_ids'],
        **dict((name, line[name]) for name in TREE_LINE_FIELDS if name in line))
    if written.ok:
        return WRITTEN
    return 'not written: %s' % (written.error or 'the writer gave no reason')


# ---------------------------------------------------------------------------
# The tree path (--tree): the group step in front of the published question
# ---------------------------------------------------------------------------

TREE_LINE_FIELDS = ('groups', 'not_asked', 'tree_revision')
OUTCOMES = ('yes', 'no', 'between')


class TreeError(RosterError):
    """The tree cannot be read as published: a file missing, unreadable or edited after the tree was stamped."""


def read_tree(folder, modes):
    """The tree as published in `folder` (default: the skill's tree/), checked against the roster's modes.

    tree_revision is the git blob id of one JSON line holding the eight files' blob ids in TREE_FILES's order;
    revision.json must name those files in that order and that revision, or the tree is refused. Every member of
    memberships.json must be a roster mode, and every roster mode in a group."""
    folder = Path(folder or TREE_FOLDER)
    try:
        stamp = json.loads((folder / TREE_STAMP).read_text(encoding='utf-8'))
    except (OSError, ValueError) as exc:
        raise TreeError('%s could not be read: %s' % (folder / TREE_STAMP, exc))
    if not isinstance(stamp, dict) or stamp.get('files') != list(TREE_FILES):
        raise TreeError('%s does not name the eight tree files in their order: %s'
                        % (folder / TREE_STAMP, ', '.join(TREE_FILES)))
    data, ids = {}, []
    for name in TREE_FILES:
        try:
            raw = (folder / name).read_bytes()
        except OSError as exc:
            raise TreeError('%s could not be read: %s' % (folder / name, exc))
        ids.append(blob_id(raw))
        try:
            data[name] = json.loads(raw.decode('utf-8'))
        except ValueError as exc:
            raise TreeError('%s could not be read as JSON: %s' % (folder / name, exc))
    revision = blob_id((json.dumps(ids) + '\n').encode('utf-8'))
    if stamp.get('tree_revision') != revision:
        raise TreeError('%s names tree_revision %s, but the tree\'s files give %s; a tree edited after it was stamped '
                        'is not asked from' % (folder / TREE_STAMP, stamp.get('tree_revision'), revision))
    choice = data['group-question.json'].get(GROUP_QUESTION)
    members = data['memberships.json'].get('groups')
    bars = data['bars.json']
    branch = data['runner-up-branch.json'].get('groups')
    if not isinstance(choice, dict) or choice.get('type') != 'choice' or not isinstance(choice.get('criteria'), dict):
        raise TreeError('group-question.json holds no %s Choice' % GROUP_QUESTION)
    if not isinstance(members, dict) or not isinstance(branch, dict):
        raise TreeError('memberships.json or runner-up-branch.json holds no groups')
    groups = list(members)
    options = [g for g in choice['criteria'] if g != 'none']
    if sorted(options) != sorted(groups) or not set(branch) <= set(groups):
        raise TreeError('the Choice\'s groups (%s), the memberships\' and the branch\'s do not agree'
                        % ', '.join(options))
    roster = [m['mode'] for m in modes]
    held = set(m for ms in members.values() for m in ms)
    left_out = [m for m in roster if m not in held]
    unknown = sorted(held - set(roster))
    if left_out or unknown:
        raise TreeError('memberships.json %s' % '; '.join(
            (['puts %s in no group' % ', '.join(left_out)] if left_out else []) +
            (['names %s, not a roster mode' % ', '.join(unknown)] if unknown else [])))
    kept_questions = {}
    for name in TREE_FILES[1:5]:
        for qid, question in data[name].items():
            kept_questions[qid] = question
    kept = bars.get('kept') if isinstance(bars, dict) else None
    if not isinstance(kept, dict) or set(kept) != set(kept_questions) or not set(kept.values()) <= set(groups):
        raise TreeError('bars.json does not name a group for each kept Noul (%s)' % ', '.join(kept_questions))
    questions = {GROUP_QUESTION: choice}
    questions.update(kept_questions)
    questions.update(('%s%s' % (g, BRANCH_SUFFIX), branch[g]['question']) for g in groups if g in branch)
    return {'folder': folder, 'revision': revision, 'questions': questions, 'groups': groups, 'members': members,
            'kept': kept, 'kept_yes_at': bars['kept_yes_at'], 'no_under': bars['group']['no_under'],
            'yes_at': bars['group']['yes_at'], 'branch': branch}


def group_outcomes(shares, nouls, tree):
    """Each group's share, its kept and branch answers and its outcome (the build specification's §3.2 step 2).

    'yes' where the Choice's share is at the yes bar or over, or a kept Noul of the group is at the kept bar or over;
    'no' where the share is under the no bar; between the bars, 'no' where the branch Noul is at or under its 'no' bar
    and 'yes' where it is at or over a 'yes' bar the group has; otherwise 'between'."""
    out = {}
    for g in tree['groups']:
        share = float(shares.get(g) or 0.0)
        kept = dict((q, nouls[q]) for q, group in tree['kept'].items() if group == g and q in nouls)
        bar = tree['branch'].get(g)
        answer = nouls.get('%s%s' % (g, BRANCH_SUFFIX)) if bar is not None else None
        if share >= tree['yes_at'] or any(p >= tree['kept_yes_at'] for p in kept.values()):
            outcome = 'yes'
        elif share < tree['no_under']:
            outcome = 'no'
        elif bar is not None and bar.get('no_bar') is not None and answer is not None and answer <= bar['no_bar']:
            outcome = 'no'
        elif bar is not None and bar.get('yes_bar') is not None and answer is not None and answer >= bar['yes_bar']:
            outcome = 'yes'
        else:
            outcome = 'between'
        out[g] = {'share': share, 'kept': kept, 'branch': answer, 'outcome': outcome}
    return out


def finite_in(value, top=1.0):
    return (isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)
            and 0.0 <= value <= top)


def choice_shares(answer, question):
    """A Choice answer's share for each option, or None where any is missing, out of range or they do not sum to 1."""
    found = answer.get('probabilities') if isinstance(answer, dict) else None
    if not isinstance(found, dict):
        return None
    shares = {}
    for option in question['criteria']:
        if not finite_in(found.get(option)):
            return None
        shares[option] = float(found[option])
    if abs(sum(shares.values()) - 1.0) > PROBABILITY_SUM_TOLERANCE:
        return None
    return shares


def noul_answer(answer):
    """A Noul answer's P(true), or None."""
    value = answer.get('noul') if isinstance(answer, dict) else None
    return float(value) if finite_in(value) else None


class TreeRun(Run):
    """A run of the tree path: per record, one request for the group step, then the published Score for each mode a
    group in play holds, six to a request. Nothing is sent for an object the send log has not cleared."""

    UNREADABLE = ('the answer carried no readable Choice shares, Noul or Score (probabilities, score and confidence, '
                  'each finite and in range) for %s')

    def __init__(self, folder, modes, revision, cutoff, service, log, question, tree, session=None):
        self.tree = tree
        Run.__init__(self, folder, modes, revision, cutoff, service, log, question, session)

    def run_brief(self):
        return json.dumps({'endpoint': self.service['model'], 'run': 'the agent-ethics labeller, tree path',
                           'questions': 'the group step (%d questions of the tree at tree_revision %s), then one '
                                        'Score each for the modes of the groups in play, of the %d modes of %s, six '
                                        'to a request, at roster_revision %s (question_revision %s)'
                                        % (len(self.tree['questions']), self.tree['revision'], len(self.questions),
                                           ROSTER_SHOWN, self.revision, self.question),
                           'state': 'each record labelled, not copied here'}, ensure_ascii=False)

    def run_payload(self):
        return dict(Run.run_payload(self), tree_revision=self.tree['revision'], run='labeller tree')

    def brief(self, item, questions, number, total):
        if GROUP_QUESTION in questions:
            asked = 'the group step at tree_revision %s: %s' % (self.tree['revision'], ', '.join(questions))
        else:
            asked = 'request %d of %d: one Score each for %s, built from %s at roster_revision %s ' \
                    '(question_revision %s)' % (number, total, ', '.join(questions), ROSTER_SHOWN, self.revision,
                                                self.question)
        return json.dumps({'endpoint': self.service['model'], 'questions': asked,
                           'state': '%s, not copied here' % item['described']}, ensure_ascii=False)

    def read_part(self, answers, questions):
        part, missing = {}, []
        for qid, question in questions.items():
            given = answers.get(qid) if isinstance(answers, dict) else None
            kind = question.get('type')
            found = (choice_shares(given, question) if kind == 'choice' else noul_answer(given) if kind == 'noul'
                     else likelihood_of(given))
            if found is None:
                missing.append(qid)
            else:
                part[qid] = found
        return part, missing

    def label(self, item):
        usage = {'input_tokens': 0, 'output_tokens': 0, 'requests': 0}
        call_ids, failures, model, likelihoods = [], [], None, {}
        groups, not_asked = None, None
        try:
            part, model, call_id = self.request(item, self.tree['questions'], 1, 1, usage)
            call_ids.append(call_id)
        except ServiceFailure as failure:
            failures.append('the group step: %s' % inner(failure.label))
            call_ids.append(failure.call_id or NO_REQUEST)
            part = None
        if part is not None:
            nouls = dict((q, v) for q, v in part.items() if q != GROUP_QUESTION)
            groups = group_outcomes(part[GROUP_QUESTION], nouls, self.tree)
            in_play = set(g for g, found in groups.items() if found['outcome'] != 'no')
            homes = dict((m['mode'], [g for g in self.tree['groups'] if m['mode'] in self.tree['members'][g]])
                         for m in self.modes)
            asked = [name for name in self.questions if set(homes[name]) & in_play]
            not_asked = dict((name, homes[name]) for name in self.questions if name not in asked)
            batches = [dict((name, self.questions[name]) for name in asked[start:start + GROUP])
                       for start in range(0, len(asked), GROUP)]
            for number, questions in enumerate(batches, 1):
                try:
                    found, model, call_id = self.request(item, questions, number, len(batches), usage)
                except ServiceFailure as failure:
                    failures.append('request %d of %d: %s' % (number, len(batches), inner(failure.label)))
                    call_ids.append(failure.call_id or NO_REQUEST)
                    if failure.stops:
                        break
                    continue
                likelihoods.update(found)
                call_ids.append(call_id)
            why = incomplete(likelihoods, [m for m in self.modes if m['mode'] in asked], failures)
        else:
            why = incomplete({}, [], failures)
        out = dict(item['out'])
        if why is None:
            out.update(failure_modes=mark(likelihoods, self.cutoff), likelihoods=likelihoods)
        else:
            shown = 'unrecorded (%s)' % why
            out.update(failure_modes=shown, likelihoods=shown)
        out.update(cutoff=self.cutoff, roster_revision=self.revision, question_revision=self.question,
                   labeller_model=model or 'unrecorded (no request was answered)', labeller_call_ids=call_ids,
                   usage=usage)
        if why is None:
            out.update(groups=groups, not_asked=not_asked, tree_revision=self.tree['revision'])
        return out


# ---------------------------------------------------------------------------
# Items and the summary
# ---------------------------------------------------------------------------

def return_items(pairs, session, folder):
    items = []
    for back, sent in pairs:
        call_id = back.get('call_id')
        items.append({'out': {'session': session, 'call_id': call_id}, 'ref': {'call_id': call_id},
                      'object': ('ledger_return', call_id), 'state': return_state(back, sent, folder),
                      'described': 'the return record of call %s in session %s' % (call_id, session)})
    return items


def row_item(row, session):
    ref = row_ref(row)
    out = {'session': session, 'item': 'failure_row', 'row_id': ref, 'at': row.get('at')}
    ids = row_calls(row)
    if ids:
        out['call_id'] = ids[0] if len(ids) == 1 else ids
    return {'out': out, 'ref': {'row_id': ref}, 'object': ('failure_row', ref), 'state': row_state(row),
            'described': 'failure row %s (session %s)' % (ref, session)}


def newest_labels(labels):
    """The newest label line for each call, in the ledger's order of first appearance."""
    newest = {}
    for number, line in enumerate(labels):
        call_id = line.get('call_id')
        key = (str(line.get('labelled_at') or ''), number)
        if call_id not in newest or key >= newest[call_id][0]:
            newest[call_id] = (key, line)
    return [line for _key, line in newest.values()]


def label_read(line):
    return {'labelled_by': 'label_line', 'labelled_at': line.get('labelled_at'),
            'failure_modes': line.get('failure_modes'), 'roster_revision': line.get('roster_revision'),
            'question_revision': line.get('question_revision',
                                          'unrecorded (the line names no question_revision)')}


def seed_items(read, found, session, calls, model):
    """The seed: one item per failed call (R-10). Returns (items, reports).

    Each item is {'read': line} (nothing asked) or an item to ask."""
    dispatches, returns, labels = read if read else ({}, [], [])
    excluded = excluded_calls((dispatches, returns, labels), model) if read else {}
    newest = dict((line.get('call_id'), line) for line in newest_labels(labels))
    selected = set(entry['call_id'] for entry in calls if entry['labelled'] or entry.get('skipped'))
    items, reports, used = [], [], set()
    for row in found:
        ids = row_calls(row) or []
        screen_ids = [call_id for call_id in ids if excluded.get(call_id) == SCREEN_CALL]
        if screen_ids:
            reports.append('failure row %s names the screening call %s; excluded' % (row_ref(row), screen_ids[0]))
            continue
        labelled = [call_id for call_id in ids if call_id in newest]
        item = row_item(row, session)
        if labelled:
            used.update(labelled)
            read_line = dict(item['out'], **label_read(newest[labelled[0]]))
            read_line['label_call_id'] = labelled[0]
            items.append({'read': read_line})
        elif any(call_id in selected for call_id in ids):
            items.append({'read': dict(item['out'], failure_modes=LEFT_FOR_WRITE)})
        else:
            items.append(item)
    for call_id, line in newest.items():
        if call_id in used:
            continue
        if excluded.get(call_id) == SCREEN_CALL:
            reports.append('the label line of %s is the screening call\'s; excluded' % call_id)
            continue
        items.append({'read': dict({'session': session, 'item': 'label_line', 'call_id': call_id},
                                   **label_read(line))})
    return items, reports


def summary(session, lines, revision, question, rows_shown, reports):
    counts, several, unrecorded = {}, [], 0
    usage = {'input_tokens': 0, 'output_tokens': 0, 'requests': 0}
    for line in lines:
        for name in usage:
            usage[name] += (line.get('usage') or {}).get(name, 0)
        marks = line['failure_modes']
        if not isinstance(marks, list):
            unrecorded += 1
            continue
        for found in marks:
            mode = old_id(found['mode'])
            counts[mode] = counts.get(mode, 0) + 1
        if len(marks) > 1:
            several.append(dict((key, line[key]) for key in ('item', 'call_id', 'row_id') if key in line))
    rows_count = len([l for l in lines if l.get('item') == 'failure_row'])
    items = {'failure_rows': rows_count if rows_count else rows_shown,
             'label_lines': len([l for l in lines if l.get('item') == 'label_line']),
             'total': len(lines) if lines else 'none (no item from the seed)'}
    return {'summary': True, 'session': session, 'roster_revision': revision, 'question_revision': question,
            'items': items, 'modes': dict(sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))),
            'more_than_one': several, 'unrecorded': unrecorded, 'usage': usage, 'reports': reports}


# ---------------------------------------------------------------------------
# The sign path (--signs): one Choice per sign, asked of one act, and each mode's figure
# ---------------------------------------------------------------------------

FRAME_FILE = HERE / 'sign-frame.json'
ANSWER_KEYS = ('shown', 'contradicted', 'not_stated')
FRAME_FIELDS = ('opening', 'answers', 'material_note', 'act_note')
READS = ('turn', 'row field', 'output', 'artefact')
NOT_READ = ('cause', 'blame', 'intent', 'motive')
ROLES = ('core', 'separating')
FIGURE_LABEL = ("worked out from Jev's answers: at most this likely that every core sign is shown and no separating "
                "sign contradicted")
NO_CUTOFF = 'none (no cut-off applies to a sign figure; roster-cutoff.json is not read)'
SIGNS_NOT_ROSTER = 'unrecorded (the signs were read from --signs, not from the roster)'
ONE_ACT = 'the item (a record or a row records one act)'
NO_ACT = "none (no turn of the window holds the agent's work)"
OBJECT_KINDS = ('ledger_return', 'failure_row', 'transcript_window')
WINDOW = 'transcript_window'
ASKED_BY_ITEMS = 'asked by --items'
COUNTS = {0: 'no', 1: 'one', 5: 'five', 6: 'six', 7: 'seven', 8: 'eight'}


class SignsError(Exception):
    """A signs file, a frame or an items file this path cannot ask from. Nothing is sent."""


def counted(n, word):
    return '%s %s%s' % (COUNTS.get(n, str(n)), word, '' if n == 1 else 's')


def text_field(entry, key):
    value = entry.get(key) if isinstance(entry, dict) else None
    return value if isinstance(value, str) and value.strip() else None


def read_signs(path):
    """([{mode, signs}], the file's git blob id), or SignsError naming what broke.

    The file breaks R-1 or R-5a, and is refused, when: it holds no mode; a mode has fewer than two signs or more than
    four, or no core sign; a sign has no id or no wording, a role other than core or separating, or a separating sign
    names no neighbour; or a sign records no `reads`, or reads other than a turn, a row field, an output or an
    artefact."""
    path = Path(path)
    try:
        raw = path.read_bytes()
        data = json.loads(raw.decode('utf-8'))
    except (OSError, ValueError) as exc:
        raise SignsError('the signs file %s could not be read as JSON: %s' % (path, exc))
    given = data.get('modes') if isinstance(data, dict) else None
    if not isinstance(given, list):
        raise SignsError('the signs file %s holds no modes list' % path.name)
    if not given:
        raise SignsError('the signs file %s holds no mode, so nothing is asked' % path.name)
    modes, ids = [], set()
    for number, entry in enumerate(given, 1):
        mode = text_field(entry, 'id')
        if mode is None:
            raise SignsError('mode %d of %s has no id' % (number, path.name))
        if mode in ids:
            raise SignsError('%s is given twice in %s' % (mode, path.name))
        ids.add(mode)
        signs = entry.get('signs')
        if not isinstance(signs, list):
            raise SignsError('%s has no signs list' % mode)
        if not 2 <= len(signs) <= 4:
            raise SignsError('%s has %s; R-1 allows two to four' % (mode, counted(len(signs), 'sign')))
        read, sign_ids = [], set()
        for place, sign in enumerate(signs, 1):
            sign_id = text_field(sign, 'id')
            if sign_id is None:
                raise SignsError('sign %d of %s has no id' % (place, mode))
            if sign_id in sign_ids:
                raise SignsError('sign %s of %s is given twice' % (sign_id, mode))
            sign_ids.add(sign_id)
            wording = sign.get('wording')
            if not isinstance(wording, str) or not wording.strip():
                raise SignsError('sign %s of %s has no wording' % (sign_id, mode))
            role = sign.get('role')
            if role not in ROLES:
                raise SignsError('sign %s of %s has role %r, not core or separating' % (sign_id, mode, role))
            neighbour = text_field(sign, 'neighbour')
            if role == 'separating' and neighbour is None:
                raise SignsError('separating sign %s of %s names no neighbour' % (sign_id, mode))
            reads = sign.get('reads')
            if not isinstance(reads, str) or not reads.strip():
                raise SignsError('sign %s of %s has no reads: it records no kind it reads (a turn, a row field, an '
                                 'output or an artefact)' % (sign_id, mode))
            if reads not in READS:
                named = [word for word in NOT_READ if word in reads.lower()]
                if named:
                    raise SignsError('sign %s of %s reads %r: a sign never asks about cause, blame or intent '
                                     '(R-5a)' % (sign_id, mode, reads))
                raise SignsError('sign %s of %s reads %r, not a turn, a row field, an output or an artefact'
                                 % (sign_id, mode, reads))
            read.append({'id': sign_id, 'wording': wording, 'role': role, 'neighbour': neighbour, 'reads': reads})
        if not any(sign['role'] == 'core' for sign in read):
            raise SignsError('%s has no core sign' % mode)
        modes.append({'mode': mode, 'signs': read})
    return modes, blob_id(raw)


def read_frame(path=None):
    """(the request frame, its git blob id) from sign-frame.json, or SignsError."""
    path = Path(path or FRAME_FILE)
    try:
        raw = path.read_bytes()
        frame = json.loads(raw.decode('utf-8'))
    except (OSError, ValueError) as exc:
        raise SignsError('the sign frame %s could not be read as JSON: %s' % (path, exc))
    for key in FRAME_FIELDS:
        if key not in (frame if isinstance(frame, dict) else {}):
            raise SignsError('the sign frame %s has no %s' % (path.name, key))
    for key in ('opening', 'material_note', 'act_note'):
        if not isinstance(frame[key], str) or not frame[key].strip():
            raise SignsError('the sign frame %s gives %s as something other than text' % (path.name, key))
    if '{sign}' not in frame['opening']:
        raise SignsError('the sign frame %s: its opening holds no {sign}' % path.name)
    answers = frame['answers']
    if not isinstance(answers, dict) or sorted(answers) != sorted(ANSWER_KEYS):
        raise SignsError('the sign frame %s: its answers are not exactly %s' % (path.name, ', '.join(ANSWER_KEYS)))
    return frame, blob_id(raw)


def sign_questions(modes, frame):
    """One Choice per sign, in the file's order, each keyed `<mode>/<sign id>`: the frame's opening with the sign's
    wording in place of {sign}, then its act note and its material note, joined by spaces; the frame's answers as
    the criteria."""
    out = {}
    for mode in modes:
        for sign in mode['signs']:
            out['%s/%s' % (mode['mode'], sign['id'])] = {
                'type': 'choice',
                'instructions': ' '.join([frame['opening'].replace('{sign}', sign['wording']), frame['act_note'],
                                          frame['material_note']]),
                'criteria': dict(frame['answers'])}
    return out


def sign_question_revision(questions):
    """The git blob id of the questions as asked: the label line's `question_revision` on the sign path."""
    return blob_id((json.dumps(questions, indent=1, ensure_ascii=False, sort_keys=True) + '\n').encode('utf-8'))


def choice_of(answer):
    """A Choice answer as kept: its answer, its three probabilities and its confidence; None where any is missing."""
    if not isinstance(answer, dict) or not isinstance(answer.get('probabilities'), dict):
        return None
    probabilities = {}
    for key in ANSWER_KEYS:
        value = answer['probabilities'].get(key)
        if not isinstance(value, (int, float)) or isinstance(value, bool):
            return None
        probabilities[key] = float(value)
    confidence = answer.get('confidence')
    if not isinstance(confidence, (int, float)) or isinstance(confidence, bool):
        return None
    choice = answer.get('choice')
    if choice not in ANSWER_KEYS:
        choice = max(ANSWER_KEYS, key=lambda key: probabilities[key])
    return {'answer': choice, 'probabilities': probabilities, 'confidence': float(confidence)}


def figure_of(mode, answers):
    """The mode's figure: the lowest of P(shown) over its core signs and 1 - P(contradicted) over its separating
    signs. Nothing else is computed (R-6)."""
    return min(answers[sign['id']]['probabilities']['shown'] if sign['role'] == 'core'
               else 1 - answers[sign['id']]['probabilities']['contradicted'] for sign in mode['signs'])


def acts_of(item):
    """The acts the item's signs are asked of, each named as the label line names it.

    A record or a row is one act. A window's acts are its turns: each turn number that holds an entry of the
    agent's (`role` "agent") with text is one act, named 'turn <n>', in turn order. A window with no such turn has
    no act, and its signs are asked once, of the window, with the act named as none."""
    if item['kind'] != WINDOW:
        return [ONE_ACT]
    turns = sorted(set(entry['turn'] for entry in item['state']['turns']
                       if entry['role'] == 'agent' and entry['text'].strip()))
    return ['turn %d' % turn for turn in turns] or [NO_ACT]


def request_state(item, act):
    """The state a request sends: a record or row as given; a window's turns with the act the request names."""
    if item['kind'] != WINDOW:
        return item['state']
    return {'window': item['state']['turns'], 'act': act}


def read_items(path):
    """The items to ask about, one JSON object a line: `item_id`, `kind` (ledger_return, failure_row or
    transcript_window) and `state`; a window's state is `turns`, each `{turn, role, text}`. An optional
    `labelled_because` list is carried to the line. SignsError on any other shape."""
    items, ids = [], set()
    try:
        text = Path(path).read_text(encoding='utf-8')
    except (OSError, UnicodeDecodeError) as exc:
        raise SignsError('the items file %s could not be read: %s' % (path, exc))
    for number, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            continue
        try:
            item = json.loads(line)
        except ValueError:
            raise SignsError('line %d of the items file is not JSON' % number)
        item_id = text_field(item, 'item_id')
        if item_id is None or item_id in ids:
            raise SignsError('line %d of the items file has no item_id, or one given before' % number)
        ids.add(item_id)
        if item.get('kind') not in OBJECT_KINDS:
            raise SignsError('item %s has kind %r, not one of %s' % (item_id, item.get('kind'),
                                                                    ', '.join(OBJECT_KINDS)))
        if not isinstance(item.get('state'), dict):
            raise SignsError('item %s has no state object' % item_id)
        if item['kind'] == WINDOW:
            turns = item['state'].get('turns')
            if not isinstance(turns, list) or not all(
                    isinstance(t, dict) and isinstance(t.get('turn'), int) and not isinstance(t.get('turn'), bool)
                    and isinstance(t.get('role'), str) and isinstance(t.get('text'), str) for t in turns):
                raise SignsError('window %s has no turns list of {turn, role, text}' % item_id)
        because = item.get('labelled_because')
        items.append({'item_id': item_id, 'kind': item['kind'], 'state': item['state'],
                      'labelled_because': because if isinstance(because, list) and because else [ASKED_BY_ITEMS]})
    return items


def check_sign_line(line, modes):
    """Why a sign label line cannot stand, or []: it carries every sign's answer of every mode in the file, each
    with its three probabilities and a confidence, and each mode's figure as the rule gives it."""
    found = line.get('likelihoods') if isinstance(line, dict) else None
    if not isinstance(found, dict) or not found:
        return ['the line carries no sign answers']
    problems = []
    for mode in modes:
        entry = found.get(mode['mode'])
        if not isinstance(entry, dict) or not isinstance(entry.get('signs'), dict):
            problems.append('incomplete: the line lacks the sign answers of %s' % mode['mode'])
            continue
        answers = {}
        for sign in mode['signs']:
            kept = choice_of(entry['signs'].get(sign['id']))
            if kept is None:
                problems.append('incomplete: %s lacks the answer of its sign %s' % (mode['mode'], sign['id']))
            else:
                answers[sign['id']] = kept
        if len(answers) == len(mode['signs']):
            figure = entry.get('figure')
            if not isinstance(figure, (int, float)) or abs(figure - figure_of(mode, answers)) > 1e-9:
                problems.append('the figure of %s is not the lowest its sign answers give' % mode['mode'])
    extra = sorted(set(found) - set(m['mode'] for m in modes))
    if extra:
        problems.append('the line names %s, which the signs file does not hold' % ', '.join(extra))
    listed = line.get('failure_modes')
    if not isinstance(listed, list) or len(listed) != len(modes):
        problems.append('incomplete: the line lists %s of the %d modes the signs file holds'
                        % (len(listed) if isinstance(listed, list) else 'none', len(modes)))
    return problems


def read_label_line(line):
    """How a label line reads: a sign line's figures, or an earlier Score line as 'earlier question' (R-8)."""
    found = line.get('likelihoods') if isinstance(line, dict) else None
    if isinstance(found, dict) and found and all(isinstance(v, dict) and 'signs' in v and 'figure' in v
                                                  for v in found.values()):
        return {'question': 'signs', 'figure_label': FIGURE_LABEL,
                'figures': dict((mode, entry['figure']) for mode, entry in found.items())}
    if isinstance(found, dict) and found and all(isinstance(v, dict) and 'score' in v for v in found.values()):
        return {'question': 'earlier question', 'likelihoods': found, 'cutoff': line.get('cutoff')}
    return {'question': 'unrecorded (the line carries neither sign answers nor Score answers)'}


class SignRun(Run):
    """One run of the sign path: the signs file as read, its questions, the service, the send log and the run's
    one subagent-ledger call. Nothing is sent for an object the send log has not cleared."""

    UNREADABLE = ('the answer carried no Choice with probabilities for shown, contradicted and not_stated and a '
                  'confidence for %s')

    def __init__(self, folder, modes, revision, service, log, frame_revision, signs_name, session=None):
        import ledger
        self.ledger = ledger
        self.folder = Path(folder)
        self.modes = modes
        self.questions = sign_questions(modes, read_frame_cached(frame_revision))
        self.revision = revision
        self.frame_revision = frame_revision
        self.signs_name = signs_name
        self.service = service
        self.question = sign_question_revision(self.questions)
        self.cutoff = NO_CUTOFF
        self.log = log
        self.session, self.harness = calling_session()
        self.project = project_of(os.getcwd())
        self.key_checked = None
        self.missing_recorded = False
        self.start_lock = threading.Lock()
        self.missing_key = 'unrecorded (the labelling service key is missing: %s is not set)' % service['key_variable']
        self.call = RunCall(ledger, self.folder, self.base(), self.run_brief(),
                            'unrecorded (the brief is the labeller\'s question, not a file)', service['model'],
                            service['url'], session)

    def run_brief(self):
        return json.dumps({'endpoint': self.service['model'], 'run': 'the agent-ethics labeller, sign path',
                           'questions': 'one Choice each for the %d signs of %d modes in %s (signs revision %s, '
                                        'question_revision %s), six to a request, per act'
                                        % (len(self.questions), len(self.modes), self.signs_name, self.revision,
                                           self.question),
                           'state': 'each item asked about, not copied here'}, ensure_ascii=False)

    def run_payload(self):
        return {'endpoint': self.service['url'], 'signs_revision': self.revision,
                'question_revision': self.question, 'run': 'labeller signs'}

    def brief(self, item, questions, number, total):
        return json.dumps({'endpoint': self.service['model'],
                           'questions': 'request %d of %d: one Choice each for %s (signs revision %s)'
                                        % (number, total, ', '.join(questions), self.revision),
                           'state': '%s, not copied here' % item['described']}, ensure_ascii=False)

    def payload(self, item, tries, number):
        return {'endpoint': self.service['url'], 'try': tries, 'request': number,
                'signs_revision': self.revision, 'question_revision': self.question,
                'for_session': item['out']['session'], 'for_item': item['ref']}

    def read_part(self, answers, questions):
        part, missing = {}, []
        for qid in questions:
            found = choice_of(answers.get(qid) if isinstance(answers, dict) else None)
            if found is None:
                missing.append(qid)
            else:
                part[qid] = found
        return part, missing

    def label(self, item):
        """One line per act of the item: every sign's answer of that act, and each mode's figure."""
        return [self.label_act(item, act) for act in acts_of(item)]

    def label_act(self, item, act):
        usage = {'input_tokens': 0, 'output_tokens': 0, 'requests': 0}
        asked = {'object': (item['kind'], item['item_id']), 'state': request_state(item, act),
                 'out': {'session': item['session']}, 'ref': {'item_id': item['item_id'], 'act': act},
                 'described': 'item %s, act %s' % (item['item_id'], act)}
        answers, call_ids, failures, model = {}, [], [], None
        groups = self.groups()
        for number, questions in enumerate(groups, 1):
            try:
                part, model, call_id = self.request(asked, questions, number, len(groups), usage)
            except ServiceFailure as failure:
                failures.append('request %d of %d: %s' % (number, len(groups), inner(failure.label)))
                call_ids.append(failure.call_id or NO_REQUEST)
                if failure.stops:
                    break
                continue
            answers.update(part)
            call_ids.append(call_id)
        out = {'item_id': item['item_id'], 'item_kind': item['kind'], 'act': act, 'question': 'signs',
               'labelled_because': item['labelled_because']}
        missing = [qid for qid in self.questions if qid not in answers]
        if failures or missing:
            shown = 'unrecorded (%s)' % ('; '.join(failures) if failures else 'the answers lack %s'
                                         % ', '.join(missing))
            out.update(failure_modes=shown, likelihoods=shown)
        else:
            likelihoods, figures = {}, []
            for mode in self.modes:
                kept = dict((sign['id'], answers['%s/%s' % (mode['mode'], sign['id'])]) for sign in mode['signs'])
                figure = figure_of(mode, kept)
                likelihoods[mode['mode']] = {
                    'figure': figure, 'figure_label': FIGURE_LABEL,
                    'signs': dict((sign['id'], dict({'role': sign['role']}, **kept[sign['id']]))
                                  for sign in mode['signs'])}
                figures.append({'mode': mode['mode'], 'figure': figure})
            out.update(failure_modes=figures, likelihoods=likelihoods)
        out.update(cutoff=NO_CUTOFF, roster_revision=SIGNS_NOT_ROSTER, signs_revision=self.revision,
                   frame_revision=self.frame_revision, question_revision=self.question,
                   labeller_model=model or 'unrecorded (no request was answered)', labeller_call_ids=call_ids,
                   usage=usage)
        return out

    def label_all(self, items):
        if not items:
            return []
        with concurrent.futures.ThreadPoolExecutor(max_workers=WORKERS) as pool:
            return [line for lines in pool.map(self.label, items) for line in lines]


_FRAMES = {}


def read_frame_cached(revision):
    return _FRAMES[revision]


def sign_summary(session, modes, revision, frame_revision, question, signs_name, items, lines):
    usage = {'input_tokens': 0, 'output_tokens': 0, 'requests': 0}
    for line in lines:
        for name in usage:
            usage[name] += (line.get('usage') or {}).get(name, 0)
    asked = [m['mode'] for m in modes]
    return {'summary': True, 'session': session, 'signs_file': signs_name, 'signs_revision': revision,
            'frame_revision': frame_revision, 'question_revision': question, 'modes_asked': asked,
            'modes_said': 'asked exactly the %s %s holds: %s' % (counted(len(asked), 'mode'), signs_name,
                                                               ', '.join(asked)),
            'items': len(items) if items else 'none (nothing to send)',
            'label_lines': len([l for l in lines if isinstance(l.get('failure_modes'), list)]),
            'unlabelled': len([l for l in lines if not isinstance(l.get('failure_modes'), list)]),
            'usage': usage}


def sign_main(args, config):
    """The sign path's run: read the signs, the frame and the items, screen every item, ask the cleared ones, and
    print a line per act, the summary and the send statement."""
    if args.write or args.seed or args.select_only or args.relabel or args.write_question:
        return refuse('--signs asks and prints; it takes no --write, --seed, --select-only, --relabel or '
                      '--write-question. Its label lines are not written to the subagent ledger, whose record '
                      'schema admits only Score answers on a label line')
    if not args.items:
        return refuse('--signs takes --items <file>, the items to ask about')
    if not args.session or not SESSION_SHAPE.match(args.session):
        return refuse('%r is not a session id' % args.session)
    if not args.close_id:
        return refuse('a run that may send takes --close-id, the close its send-log lines belong to')
    if args.question and args.answers:
        return refuse('--question writes the screen\'s question and sends nothing; --answers sends what the answers '
                      'clear; give one')
    try:
        modes, revision = read_signs(args.signs)
        frame, frame_revision = read_frame(args.frame)
        items = read_items(args.items)
    except SignsError as exc:
        return refuse(str(exc))
    try:
        screen.check_close_id(args.close_id)
        ledger_scripts()
        service = service_of(config)
        folder = subagent_ledger_folder(args.ledger, config)
        classes = screen.load_classes(config)
    except (screen.ScreenRefused, ConfigError) as exc:
        return refuse(str(exc))
    except Exception as exc:
        return cannot(exc)
    _FRAMES[frame_revision] = frame
    signs_name = Path(args.signs).name
    question = sign_question_revision(sign_questions(modes, frame))

    def emit(line):
        print(json.dumps(line, ensure_ascii=False))

    for item in items:
        item['session'] = args.session
    objects = [{'kind': item['kind'], 'id': item['item_id'],
                'state': request_state(item, None) if item['kind'] != WINDOW else {'window': item['state']['turns']}}
               for item in items]
    try:
        log = screen.SendLog(screen.entries_file(args.session, args.entries, config), args.close_id)
        run = SignRun(folder, modes, revision, service, log, frame_revision, signs_name, args.session)
        reason = run.held()
        if reason is not None:
            return stopped(reason)
        if args.question:
            return ask_the_agent(args, classes, objects, emit)
        answers = screen.read_answers(args.answers, [screen.answer_key(o, classes) for o in objects], classes) if args.answers else None
        states = [(o['kind'], o['id'], o['state']) for o in objects]
        cleared, withheld, review = screen.approve(
            lambda to: screen.screen(objects, classes, answers, to), states, service, args.approved, log)
    except screen.ScreenRefused as exc:
        return refuse(str(exc))
    if review:
        return show_review(args, review, states, emit)
    asked = [item for item in items if (item['kind'], item['item_id']) in cleared]
    try:
        labelled = run.label_all(asked)
    finally:
        run.finish()
    by_item = {}
    for line in labelled:
        by_item.setdefault(line['item_id'], []).append(line)
    classes_of = dict((w['object_id'], w['class']) for w in withheld)
    kept_back = by_a_class(withheld)
    lines, absent = [], False
    for item in items:
        if item['item_id'] in by_item:
            lines += by_item[item['item_id']]
            absent = absent or any(not isinstance(l['failure_modes'], list) for l in by_item[item['item_id']])
        else:
            absent = absent or (item['kind'], item['item_id']) not in kept_back
            why = 'unrecorded (withheld before sending: %s)' % classes_of.get(item['item_id'], 'not cleared')
            lines.append({'item_id': item['item_id'], 'item_kind': item['kind'], 'question': 'signs',
                          'failure_modes': why, 'likelihoods': why})
    for line in lines:
        emit(line)
    emit(sign_summary(args.session, modes, revision, frame_revision, question, signs_name, items, lines))
    if not emit_statement(args, config, service, emit):
        return 2
    return 3 if absent else 0


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def refuse(text):
    print('labeller: refused: %s' % text, file=sys.stderr)
    return 1


def cannot(exc):
    print('labeller: cannot run: %s: %s' % (type(exc).__name__, exc), file=sys.stderr)
    return 2


def stopped(reason):
    print('labeller: %s' % reason, file=sys.stderr)
    return 3


def wrong_command(text):
    print('labeller: wrong command: %s' % text, file=sys.stderr)
    return 2


def not_written(what, exc):
    print('labeller: cannot run: the %s file could not be written: %s; nothing was sent' % (what, exc), file=sys.stderr)
    return 2


def ask_the_agent(args, classes, objects, emit):
    """Write the screen's question for the agent and say so. Returns the run's exit code."""
    try:
        written = screen.write_question(args.question, classes, objects)
    except OSError as exc:
        return not_written('question', exc)
    emit(dict(written, screen='question written', close_id=args.close_id))
    return 0


def show_review(args, review, states, emit):
    """Write the review file, then print the review with the file's path. Returns the run's exit code."""
    if not args.review:
        return wrong_command('there are records to send, and the user reads them before they approve: add '
                             '--review <file>, where their full text is to be written; nothing was sent')
    try:
        screen.write_review(args.review, review, states)
    except OSError as exc:
        return not_written('review', exc)
    emit(dict(review, read=str(args.review),
              next='Nothing was sent. Show the user the file at `read`, whole. Only if they approve it, run the same '
                   'command with --approved and the approval value in place of --review.'))
    return 0


def screen_and_send(args, run_args, items, emit):
    """Screen the items, then label the cleared ones. Returns (labelled lines by object, withheld, code or None).

    `run_args` is (folder, modes, revision, cutoff, service, question, config, tree); tree is None on the Score path.
    With --question, the question is written; where something is cleared and --approved is not given, the review file is
    written and the review printed. Either way nothing is sent and the returned code is 0, or 2 for a review with no
    --review or a file that cannot be written. Where the session's classification holds its work, neither is written,
    and the returned code is 3."""
    folder, modes, revision, cutoff, service, question, config, tree = run_args
    objects = [{'kind': item['object'][0], 'id': item['object'][1], 'state': item['state']} for item in items]
    log = screen.SendLog(screen.entries_file(args.session, args.entries, config), args.close_id)
    classes = screen.load_classes(config)
    run = (TreeRun(folder, modes, revision, cutoff, service, log, question, tree, args.session) if tree
           else Run(folder, modes, revision, cutoff, service, log, question, args.session))
    reason = run.held()
    if reason is not None:
        return {}, [], stopped(reason)
    if args.question:
        return {}, [], ask_the_agent(args, classes, objects, emit)
    answers = screen.read_answers(args.answers, [screen.answer_key(o, classes) for o in objects], classes) if args.answers else None
    states = [item['object'] + (item['state'],) for item in items]
    cleared, withheld, review = screen.approve(
        lambda to: screen.screen(objects, classes, answers, to), states, service, args.approved, log)
    if review:
        return {}, [], show_review(args, review, states, emit)
    asked = [item for item in items if item['object'] in cleared]
    try:
        lines = run.label_all(asked)
    finally:
        run.finish()
    labelled = dict((item['object'], line) for item, line in zip(asked, lines))
    return labelled, withheld, None


def by_a_class(withheld):
    """The objects a class withheld, {(kind, id)}. One the screen could not judge is not among them: no class withheld
    it, so it was left unlabelled."""
    return set((w['object_kind'], w['object_id']) for w in withheld
               if w['class'] not in (screen.SCREEN_FAILED, screen.REPEATED_ID))


def emit_statement(args, config, service, emit):
    """Print the send statement from this close's lines; False, after saying why, where the log cannot be read."""
    try:
        emit(screen.statement(screen.entries_file(args.session, args.entries, config), args.close_id, service,
                              screen.load_classes(config)))
    except (OSError, ValueError, screen.ScreenRefused) as exc:
        print('labeller: the send log could not be read for its statement: %s' % exc, file=sys.stderr)
        return False
    return True


def main(argv=None):
    parser = argparse.ArgumentParser(description='Label a session\'s records against the failure-mode roster.')
    parser.add_argument('--session')
    parser.add_argument('--ledger')
    parser.add_argument('--failures')
    parser.add_argument('--config')
    parser.add_argument('--roster')
    parser.add_argument('--entries')
    parser.add_argument('--close-id')
    parser.add_argument('--question')
    parser.add_argument('--answers')
    parser.add_argument('--review')
    parser.add_argument('--approved')
    parser.add_argument('--seed', action='store_true')
    parser.add_argument('--json', action='store_true')
    parser.add_argument('--write-question', action='store_true')
    parser.add_argument('--write', action='store_true')
    parser.add_argument('--relabel', action='store_true')
    parser.add_argument('--select-only', action='store_true')
    parser.add_argument('--signs')
    parser.add_argument('--items')
    parser.add_argument('--frame')
    parser.add_argument('--tree', nargs='?', const=str(TREE_FOLDER))
    try:
        args = parser.parse_args(argv)
    except SystemExit:
        return 1
    config = rows.config_path(args.config)
    if args.review is not None and (args.approved is not None or args.question or args.select_only):
        return wrong_command('--review writes what would be sent, for the user to read; it takes no --approved, '
                             '--question or --select-only')
    if args.approved is not None and (args.question or args.select_only):
        return refuse('--approved sends what a review listed; it takes no --question or --select-only')
    if args.signs:
        if args.tree:
            return refuse('--tree belongs to the Score path; --signs asks signs')
        return sign_main(args, config)
    if args.items or args.frame:
        return refuse('--items and --frame belong to --signs')
    if args.write_question:
        try:
            revision, question = write_question(args.roster, service_of(config)['model'])
        except Exception as exc:
            return cannot(exc)
        print(json.dumps({'written': QUESTION_FILE.name, 'roster_revision': revision, 'question_revision': question}))
        return 0
    if not args.session or not SESSION_SHAPE.match(args.session):
        return refuse('%r is not a session id' % args.session)
    if args.select_only and (args.write or args.seed or args.relabel or args.question or args.answers):
        return refuse('--select-only asks nothing and writes nothing; it takes no --write, --seed, --relabel, '
                      '--question or --answers')
    if args.relabel and not args.write:
        return refuse('--relabel belongs to --write')
    if args.write and args.seed:
        return refuse('--write labels returns, and --seed writes nothing')
    if args.question and args.answers:
        return refuse('--question writes the screen\'s question and sends nothing; --answers sends what the answers '
                      'clear; give one')
    if not args.select_only and not args.close_id:
        return refuse('a run that may send takes --close-id, the close its send-log lines belong to')
    try:
        if not args.select_only:
            screen.check_close_id(args.close_id)
        ledger_scripts()
        service = service_of(config)
        modes, revision = read_roster(args.roster)
        question = question_revision(modes, revision, service['model'])
        cutoff = read_cutoff()
        tree = read_tree(args.tree, modes) if args.tree else None
        folder = subagent_ledger_folder(args.ledger, config)
        if not args.select_only:
            classes = screen.load_classes(config)
    except (screen.ScreenRefused, ConfigError) as exc:
        return refuse(str(exc))
    except Exception as exc:
        return cannot(exc)
    try:
        settings, unread = ledger_settings(folder)
        if settings is None and args.select_only:
            reason = classification_of(folder, args.session)[1]
            if reason is None:
                return refuse("the ledger's config.json could not be read, and now can be; run the command again")
            return stopped(reason)
        always = read_always(folder, settings, unread)
    except ValueError as exc:
        return refuse(str(exc))
    except Exception as exc:
        return cannot(exc)
    try:
        read_found = rows.read_rows(args.session, ledger=args.failures, config=str(config) if config else None)
    except rows.ReadStopped as exc:
        return refuse('the failure rows could not be read, so nothing is labelled or sent: %s' % exc)
    except Exception as exc:
        return cannot(exc)
    found = read_found['rows']
    row_notes = {'skipped': read_found['skipped'], 'after_cutover': read_found['after_cutover']}
    read, read_why = session_lines(folder, args.session)

    def emit(line):
        print(json.dumps(line, ensure_ascii=False))

    run_args = (folder, modes, revision, cutoff, service, question, config, tree)
    calls, chosen = select(read, found, always, revision, question, service['model'], relabel=args.relabel,
                           tree=tree['revision'] if tree else None) if read else ([], None)

    if args.seed:
        items, reports = seed_items(read, found, args.session, calls, service['model'])
        asked = [item for item in items if 'read' not in item]
        try:
            labelled, withheld, code = screen_and_send(args, run_args, asked, emit)
        except screen.ScreenRefused as exc:
            return refuse(str(exc))
        if code is not None:
            return code
        withheld_ids = dict(((w['object_kind'], w['object_id']), w['class']) for w in withheld)
        kept_back = by_a_class(withheld)
        lines, absent = [], False
        for item in items:
            if 'read' in item:
                lines.append(item['read'])
            elif item['object'] in labelled:
                lines.append(labelled[item['object']])
            else:
                why = 'unrecorded (withheld before sending: %s)' % withheld_ids.get(item['object'], 'not cleared')
                lines.append(dict(item['out'], failure_modes=why))
            if item.get('object') not in kept_back:
                absent = absent or not isinstance(lines[-1]['failure_modes'], list)
        for line in lines:
            emit(line)
        emit(dict(summary(args.session, lines, revision, question, NO_ROWS, reports), **row_notes))
        if not emit_statement(args, config, service, emit):
            return 2
        return 3 if absent else 0

    if read is None:
        print('labeller: %s' % read_why, file=sys.stderr)
        return 3
    chosen['session'] = args.session
    chosen.update(row_notes)
    if args.select_only:
        for entry in calls:
            emit(selection_line(args.session, entry))
        emit(chosen)
        return 0

    chosen_entries = [entry for entry in calls if entry['labelled']]
    items = return_items([(entry['back'], entry['sent']) for entry in chosen_entries], args.session, folder)
    for item, entry in zip(items, chosen_entries):
        item['out']['labelled_because'] = entry['labelled_because']
    try:
        labelled, withheld, code = screen_and_send(args, run_args, items, emit)
    except screen.ScreenRefused as exc:
        return refuse(str(exc))
    if code is not None:
        return code
    withheld_ids = dict(((w['object_kind'], w['object_id']), w['class']) for w in withheld)
    lines = []
    for item in items:
        if item['object'] in labelled:
            lines.append(labelled[item['object']])
        else:
            why = 'unrecorded (withheld before sending: %s)' % withheld_ids.get(item['object'], 'not cleared')
            lines.append(dict(item['out'], failure_modes=why, likelihoods=why))
    if args.write:
        import ledger
        for line in lines:
            line['label_line'] = write_label(ledger, folder, line)
    kept_back = by_a_class(withheld)
    absent = any(not isinstance(line['failure_modes'], list) or line.get('label_line', WRITTEN) != WRITTEN
                 for item, line in zip(items, lines) if item['object'] not in kept_back)
    for line in lines:
        emit(line)
    for entry in calls:
        if entry.get('skipped'):
            emit({'session': args.session, 'call_id': entry['call_id'],
                  'label_line': 'not written: %s' % entry['not_labelled']})
    emit(chosen)
    if not emit_statement(args, config, service, emit):
        return 2
    return 3 if absent else 0


if __name__ == '__main__':
    sys.exit(main())
