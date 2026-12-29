"""Tests for decide.py: the act, form, persona, harness, model and effort decisions for one part, asked of a stand-in
for Jev, with every request recorded through the ledger's writer and the pending triage file written; and for
override.py, which records an override in that file. A part of a planned delegation takes its piece's unaided effort
from the file planner.py writes; a stage of a ratified pipeline takes the figure the pipeline fixes, asking no act,
form or figure decision; and an independence condition keeps a harness or model off the list and never passes it.

The stand-in answers from marks in the fixtures, never from the live service:
- the act Choice reads `build` at 0.8 when the part carries MARK-BUILD, `setting-right` when it carries
  MARK-SETTING-RIGHT, `verdict-or-review` when it carries MARK-REVIEW and `two-or-more` when it carries MARK-TWO;
- each act Noul gives 0.9 for the build test on a MARK-BUILD part and for the setting-right test on a
  MARK-SETTING-RIGHT part, and 0.05 otherwise;
- the form Choice reads `code` at 0.9 for MARK-CODE, `model` at 0.9 for MARK-SKILL, `both` at 0.9 for MARK-HOOK,
  `model` at 0.4 (below the line) for MARK-UNSURE, and `none` at 0.9 otherwise;
- the persona Choice gives most weight to a persona whose goal carries MARK-ADEQUATE;
- the adequacy Noul gives 0.9 when the persona's goal carries MARK-ADEQUATE, and 0.1 otherwise;
- the harness and model Choices read the option whose text carries MARK-PICK, else the first; on a MARK-OFFLIST part
  they answer `rogue`, a label the question never offered;
- the effort Choice reads `medium` at 0.6 where it is offered, else the first level offered;
- the keep-or-send Noul gives 0.2 for `send` when the part carries MARK-KEEP, and 0.8 otherwise;
- the act Choice reads `user-decision` when the part carries MARK-USER.

The fixtures name no real persona, group or path. The pending file is checked against the ledger's
pending.schema.json where SUBAGENT_LEDGER_PENDING_SCHEMA names it or it sits beside ledger.py; otherwise that one check
is skipped.

Run from the skill's folder:  python3 -m unittest discover -s tests
"""

import datetime
import http.server
import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
import unittest.mock
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRIPT = HERE.parent / 'skill' / 'scripts' / 'decide.py'
OVERRIDE = HERE.parent / 'skill' / 'scripts' / 'override.py'
PLANNER = HERE.parent / 'skill' / 'scripts' / 'planner.py'
FIXTURES = HERE / 'fixtures'
sys.path.insert(0, str(HERE.parent / 'skill' / 'scripts'))
import decide  # noqa: E402  The ledger skill, found as the scripts find it, wherever it sits.
LEDGER_SCRIPTS = decide.ledger_scripts(variable=None)
SESSION = '0e0e0e0e-1111-4222-8333-555555555555'
KINDS = ['verdict-or-review', 'deliberation', 'build', 'inquiry', 'archiving', 'transfer', 'conversion',
         'user-decision', 'setting-right']
RECORD_FIELDS = {'question', 'definition_version', 'subject', 'quote', 'answer', 'uncertainty_basis',
                 'decision_point_classification', 'exact_evidence', 'lane', 'delegated_authority', 'evidence_state',
                 'decided_by', 'final_disposition', 'classification', 'endpoint_binding', 'binding_verification'}
LEVELS = ['low', 'medium', 'high', 'xhigh', 'max']
STAGE = 'unrecorded (no task id was given)'
STAGE_TREE = FIXTURES / 'stage'
KEYS = ['--rows-key', 'rows', '--name-key', 'name', '--group-key', 'group', '--file-key', 'file',
        '--goal-key', 'meta.declaration.goal', '--does-key', 'meta.declaration.does',
        '--ratified-key', 'meta.declaration-ratified', '--user', 'the-user']


def script_env(url):
    """The environment a script runs in under these tests: the stand-in's address and the key it takes."""
    env = dict(os.environ, JEV_API_KEY='stand-in-key', SUBAGENT_TRIAGE_JEV_URL=url, SUBAGENT_TRIAGE_RETRY_WAIT='0')
    env.pop('SUBAGENT_LEDGER_SCRIPTS', None)
    return env


def classify(ledger, session=SESSION, settings=None):
    """Write the ledger folder's config.json: `settings`, and a classification setting naming a record, beside the
    folder, that classifies `session` public an hour before the run. Without it a run's requests would be held."""
    record = Path(ledger).parent / 'classification.jsonl'
    at = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(hours=1)
    record.write_text(json.dumps({'session': session, 'classification': 'public',
                                  'at': at.isoformat(timespec='seconds')}) + '\n', encoding='utf-8')
    (Path(ledger) / 'config.json').write_text(json.dumps(dict(settings or {}, classification=str(record))),
                                              encoding='utf-8')


class StandIn:
    """A stand-in for Jev on a local port. `fail` names question types answered with HTTP 500; `fail_effort` fails the
    effort Choice alone. Each request is kept in `seen` with the time it arrived in `arrived`."""

    def __init__(self):
        self.fail = set()
        self.fail_qids = set()
        self.fail_effort = False
        self.served = 'jev-1.13.0'
        self.seen = []
        self.arrived = []
        owner = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
                owner.seen.append(body)
                owner.arrived.append(datetime.datetime.now(datetime.timezone.utc))
                (qid, question), = body['questions'].items()
                effort = qid == 'effort'
                if question['type'] in owner.fail or qid in owner.fail_qids or (effort and owner.fail_effort):
                    self.send_response(500)
                    self.end_headers()
                    self.wfile.write(b'stand-in told to fail')
                    return
                state = body['state']
                part = state.get('part', '')
                criteria = question.get('criteria', {})

                def spread(best, weight):
                    rest = (1.0 - weight) / max(len(criteria) - 1, 1)
                    return dict((label, weight if label == best else rest) for label in criteria)

                if qid == 'send':
                    answer = {'type': 'noul', 'noul': 0.2 if 'MARK-KEEP' in part else 0.8}
                elif effort:
                    best = 'medium' if 'medium' in criteria else list(criteria)[0]
                    probs = spread(best, 0.6)
                    answer = {'type': 'choice', 'choice': best, 'confidence': 0.6, 'probabilities': probs}
                elif qid == 'kind':
                    best = 'none'
                    for mark, label in (('MARK-TWO', 'two-or-more'), ('MARK-USER', 'user-decision'),
                                        ('MARK-SETTING-RIGHT', 'setting-right'),
                                        ('MARK-REVIEW', 'verdict-or-review'), ('MARK-BUILD', 'build')):
                        if mark in part and label in criteria:
                            best = label
                            break
                    probs = spread(best, 0.8)
                    answer = {'type': 'choice', 'choice': best, 'confidence': 0.9, 'probabilities': probs}
                elif qid == 'form':
                    best, weight = 'none', 0.9
                    for mark, label, at in (('MARK-CODE', 'code', 0.9), ('MARK-SKILL', 'model', 0.9),
                                            ('MARK-HOOK', 'both', 0.9), ('MARK-UNSURE', 'model', 0.4)):
                        if mark in part:
                            best, weight = label, at
                            break
                    probs = spread(best, weight)
                    answer = {'type': 'choice', 'choice': best, 'confidence': weight, 'probabilities': probs}
                elif qid in ('harness', 'model'):
                    picked = [label for label, text in criteria.items() if 'MARK-PICK' in text]
                    best = picked[0] if picked else list(criteria)[0]
                    probs = spread(best, 0.7)
                    if 'MARK-OFFLIST' in part:
                        best = 'rogue'
                        probs = dict(probs, rogue=0.9)
                    answer = {'type': 'choice', 'choice': best, 'confidence': 0.7, 'probabilities': probs}
                elif question['type'] == 'choice':
                    weights = dict((label, 7.0 if 'MARK-ADEQUATE' in text else 1.0)
                                   for label, text in criteria.items())
                    total = sum(weights.values())
                    probs = dict((label, weight / total) for label, weight in weights.items())
                    answer = {'type': 'choice', 'choice': max(probs, key=probs.get), 'confidence': 0.9,
                              'probabilities': probs}
                elif 'goal' in state:
                    answer = {'type': 'noul', 'noul': 0.9 if 'MARK-ADEQUATE' in state['goal'] else 0.1}
                else:
                    test = question['criteria']['true']
                    build = 'change what a program' in test and 'MARK-BUILD' in part
                    setting_right = 'governing text' in test and 'MARK-SETTING-RIGHT' in part
                    answer = {'type': 'noul', 'noul': 0.9 if build or setting_right else 0.05}
                out = json.dumps({'model': owner.served, 'answers': {qid: answer},
                                  'usage': {'input_tokens': 100, 'output_tokens': 10}}).encode()
                self.send_response(200)
                self.send_header('Content-Type', 'application/json')
                self.send_header('Content-Length', str(len(out)))
                self.end_headers()
                self.wfile.write(out)

        self.server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        self.url = 'http://127.0.0.1:%d/v1/systemone' % self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def stop(self):
        self.server.shutdown()
        self.server.server_close()


def pending_schema():
    named = os.environ.get('SUBAGENT_LEDGER_PENDING_SCHEMA')
    path = Path(named) if named else LEDGER_SCRIPTS / 'pending.schema.json'
    return json.loads(path.read_text(encoding='utf-8')) if path.is_file() else None


def when(text):
    return datetime.datetime.strptime(text.replace('Z', '+0000'), '%Y-%m-%dT%H:%M:%S.%f%z')


class DecideTests(unittest.TestCase):

    def setUp(self):
        self.jev = StandIn()
        self.tmp = Path(tempfile.mkdtemp())
        self.ledger = self.tmp / 'ledger'
        self.ledger.mkdir()
        classify(self.ledger)

    def tearDown(self):
        self.jev.stop()

    def run_script(self, arguments, script=SCRIPT):
        done = subprocess.run([sys.executable, str(script)] + arguments, capture_output=True, text=True,
                              env=script_env(self.jev.url), timeout=120)
        try:
            out = json.loads(done.stdout)
        except ValueError:
            self.fail('no JSON on stdout (exit %s): %s %s' % (done.returncode, done.stdout, done.stderr))
        return done.returncode, out

    def run_override(self, arguments):
        return self.run_script(arguments, script=OVERRIDE)

    def run_decide(self, roster, part='part-build.md', member='m1', attempt='1', unaided='medium', extra=()):
        delegation = part if os.path.isabs(str(part)) else FIXTURES / part
        given = ['--effort-unaided', unaided] if unaided is not None else []
        return self.run_script(['--delegation', str(delegation), '--roster', str(FIXTURES / roster),
                                '--ledger', str(self.ledger), '--session', SESSION, '--member', member,
                                '--attempt', attempt] + given + KEYS + list(extra))

    def pending_path(self, member='m1', attempt='1'):
        return self.ledger / '.pending' / SESSION / ('triage-%s-%s.json' % (member, attempt))

    def effort_state(self):
        found = [body['state'] for body in self.jev.seen if list(body['questions']) == ['effort']]
        self.assertEqual(len(found), 1)
        return found[0]

    def records(self):
        path = self.ledger / ('%s.jsonl' % SESSION)
        return [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines() if line.strip()]

    def pending(self, member='m1', attempt='1'):
        path = self.ledger / '.pending' / SESSION / ('triage-%s-%s.json' % (member, attempt))
        self.assertTrue(path.is_file(), 'no pending file at %s' % path)
        return json.loads(path.read_text(encoding='utf-8'))

    def check_records(self, out):
        for record in out['decision_records']:
            self.assertLessEqual(set(record) - {'disposed_by', 'override', 'home'}, RECORD_FIELDS)
            for name in ('question', 'definition_version', 'subject', 'answer', 'uncertainty_basis',
                         'decision_point_classification', 'lane', 'evidence_state', 'decided_by',
                         'final_disposition'):
                self.assertIn(name, record)
            self.assertEqual(record['final_disposition'], 'pending')
            self.assertEqual('delegated_authority' in record, record['lane'] == 'delivered')

    def check_schema(self, data):
        schema = pending_schema()
        if schema is None:
            return
        sys.path.insert(0, str(LEDGER_SCRIPTS))
        import ledger
        self.assertEqual(ledger.validate(data, schema, ref='#/$defs/triage'), [])

    # -- decided_by names the model Jev served, beside the definition's engine (the step-2 review) -----------------

    def test_decided_by_names_the_model_jev_served_beside_the_definition_s_engine(self):
        self.jev.served = 'jev-1.13.0-served-here'
        code, out = self.run_decide('roster-two.yaml')
        self.assertEqual(code, 0, out)
        found = dict((record['question'], record['decided_by']) for record in out['decision_records'])
        for question in ('d1-act', 'd3-figure', 'd4-effort'):
            with self.subTest(question=question):
                self.assertTrue(found[question].startswith('Jev at jev-1.13.0'), found[question])
                self.assertIn('served by jev-1.13.0-served-here', found[question])
        self.assertEqual(self.pending()['decision_records']['value'], out['decision_records'])

    def test_likeness_a_decision_that_asked_jev_nothing_names_no_served_model(self):
        code, out = self.run_decide('roster-two.yaml')
        self.assertEqual(code, 0, out)
        harness = [r for r in out['decision_records'] if r['question'] == 'd6-harness'][0]
        self.assertTrue(harness['decided_by'].startswith('Jev at jev-1.13.0'), harness['decided_by'])
        self.assertIn('no request was answered', harness['decided_by'])

    def test_a_build_part_goes_to_the_adequate_persona(self):
        code, out = self.run_decide('roster-two.yaml')
        self.assertEqual(code, 0, out)
        self.assertEqual(sorted(out['act']['nouls']), sorted(KINDS))
        self.assertEqual(out['act']['nouls']['build'], 0.9)
        self.assertIsNone(out['act']['lines'])
        self.assertEqual(sorted(out['act']['choice']['probabilities']), sorted(KINDS + ['none', 'two-or-more']))
        self.assertEqual(out['act']['kind'], 'build')
        self.assertEqual(out['persona']['eligible'], ['cataloguer', 'builder'])
        self.assertEqual(sorted(out['persona']['choice']['probabilities']), ['builder', 'cataloguer'])
        self.assertEqual(out['persona']['persona'], 'builder')
        self.assertEqual(out['persona']['adequacy'], 0.9)
        self.assertFalse(out['persona']['below_line'])
        self.check_records(out)
        # Fifteen requests: nine Nouls, the act Choice, the form Choice, the persona Choice, the adequacy Noul, the
        # effort Choice and the keep-or-send Noul. With no reachable list, the harness and the model are the parent's,
        # and Jev is not asked.
        self.assertEqual(len(out['jev_calls']), 15)
        records = self.records()
        self.assertEqual(len(self.jev.seen), 15)
        ids = [call['call_id'] for call in out['jev_calls']]
        for call_id in ids:
            pair = [r for r in records if r.get('call_id') == call_id]
            self.assertEqual(len(pair), 2, call_id)
        text = (self.ledger / ('%s.jsonl' % SESSION)).read_text(encoding='utf-8')
        self.assertNotIn('export script', text)
        data = self.pending()
        self.assertEqual(data['kind']['value'], 'build')
        self.assertEqual(data['triage_persona']['value'], 'builder')
        self.assertEqual(data['chosen_by']['value'], 'the planning skill')
        self.assertNotIn('below_line', data)
        self.assertEqual([r['question'] for r in data['decision_records']['value']],
                         ['d1-act', 'd5-form', 'd3-figure', 'd6-harness', 'd7-model', 'd4-effort', 'd8-keep'])
        for value in data.values():
            self.assertRegex(value['stamped_at'], r'^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d')
        self.check_schema(data)

    def test_an_empty_roster_gives_none_adequate_never_a_pick(self):
        code, out = self.run_decide('roster-empty.yaml')
        self.assertEqual(code, 0, out)
        self.assertEqual(out['act']['kind'], 'build')
        self.assertEqual(out['persona']['eligible'], [])
        self.assertIsNone(out['persona']['persona'])
        self.assertTrue(out['persona']['answer'].startswith('none adequate'))
        self.assertEqual(len(out['jev_calls']), 12)
        record, = [r for r in out['decision_records'] if r['question'] == 'd3-figure']
        self.assertEqual(record['lane'], 'reasoned')
        self.check_records(out)
        data = self.pending()
        self.assertNotIn('triage_persona', data)
        self.check_schema(data)

    def test_a_likeness_gives_below_line(self):
        code, out = self.run_decide('roster-likeness.yaml')
        self.assertEqual(code, 0, out)
        self.assertEqual(out['persona']['eligible'], ['cataloguer'])
        excluded = out['persona']['excluded']
        self.assertEqual(sorted(excluded), ['drafter', 'ghost', 'the-user'])
        self.assertEqual(out['persona']['persona'], 'cataloguer')
        self.assertEqual(out['persona']['adequacy'], 0.1)
        self.assertTrue(out['persona']['below_line'])
        record, = [r for r in out['decision_records'] if r['question'] == 'd3-figure']
        self.assertEqual(record['lane'], 'reasoned')
        self.assertIn('below the line', record['answer'])
        self.check_records(out)
        data = self.pending()
        self.assertEqual(data['below_line']['value'], {'probability': 0.1, 'line': 0.5, 'line_version': 0})
        self.check_schema(data)

    def test_a_failed_request_is_recorded_and_the_pending_file_still_written(self):
        self.jev.fail.add('choice')
        code, out = self.run_decide('roster-two.yaml', member='m2')
        self.assertEqual(code, 3, out)
        self.assertTrue(out['act']['answer'].startswith('unrecorded ('))
        self.assertIsNone(out['act']['kind'])
        self.assertIsNone(out['persona'])
        failed = [r for r in self.records() if r.get('outcome') == 'failed']
        # The act Choice and the effort Choice: each a first try and three retries on HTTP 500.
        self.assertEqual(len(failed), 8)
        data = self.pending(member='m2')
        self.assertIn('triage_failure', data)
        self.assertNotIn('kind', data)
        self.check_schema(data)

    def test_the_user_and_unknown_files_are_never_eligible(self):
        code, out = self.run_decide('roster-likeness.yaml', member='m3')
        self.assertNotIn('the-user', out['persona']['eligible'])
        self.assertNotIn('ghost', out['persona']['eligible'])

    # -- The effort decision -----------------------------------------------------------------------------------------

    def d4(self, out):
        found = [r for r in out['decision_records'] if r['question'] == 'd4-effort']
        self.assertEqual(len(found), 1)
        return found[0]

    def test_the_unaided_stamp_precedes_the_effort_record(self):
        code, out = self.run_decide('roster-two.yaml', unaided='high')
        self.assertEqual(code, 0, out)
        self.assertEqual(out['effort']['level'], 'medium')
        self.assertEqual(sorted(out['effort']['choice']['probabilities']), sorted(LEVELS))
        record = self.d4(out)
        self.assertEqual(record['answer'], 'medium')
        self.assertEqual(record['lane'], 'reasoned')
        self.check_records(out)
        data = self.pending()
        self.assertEqual(data['effort_unaided']['value'], 'high')
        unaided = when(data['effort_unaided']['stamped_at'])
        # Before the effort request reached Jev, before the ledger recorded its dispatch, and before the record.
        effort_call = [c for c in out['jev_calls'] if c['item'] == 'd4-effort choice']
        self.assertEqual(len(effort_call), 1)
        asked = [list(body['questions'])[0] for body in self.jev.seen]
        self.assertLess(unaided, self.jev.arrived[asked.index('effort')])
        dispatch = [r for r in self.records() if r.get('call_id') == effort_call[0]['call_id']
                    and r.get('dispatched_at')][0]
        self.assertLess(unaided, when(dispatch['dispatched_at']))
        self.assertLess(unaided, when(data['decision_records']['stamped_at']))
        self.assertEqual([r for r in data['decision_records']['value'] if r['question'] == 'd4-effort'][-1]['answer'],
                         'medium')
        self.check_schema(data)

    def test_a_failed_effort_request_gives_unrecorded_and_keeps_the_unaided_level(self):
        self.jev.fail_effort = True
        code, out = self.run_decide('roster-two.yaml', member='m4', unaided='low')
        self.assertEqual(code, 3, out)
        self.assertEqual(out['persona']['persona'], 'builder')
        self.assertIsNone(out['effort']['level'])
        self.assertRegex(out['effort']['answer'], r'^unrecorded \(.+\)$')
        self.assertEqual(out['effort']['pass'], 'low')
        self.assertIn('unaided level is passed', out['effort']['route'])
        self.assertEqual(self.d4(out)['answer'], out['effort']['answer'])
        data = self.pending(member='m4')
        self.assertEqual(data['effort_unaided']['value'], 'low')
        self.assertIn('effort decision', data['triage_failure']['value'])
        self.assertEqual([r for r in data['decision_records']['value'] if r['question'] == 'd4-effort'][-1]['answer'],
                         out['effort']['answer'])
        self.check_schema(data)

    def test_the_effort_facts_count_named_inputs_and_the_write_set(self):
        text = (FIXTURES / 'part-inputs.md').read_text(encoding='utf-8').replace('@FIXTURES@', str(FIXTURES))
        delegation = self.tmp / 'part-inputs.md'
        delegation.write_text(text, encoding='utf-8')
        code, out = self.run_decide('roster-two.yaml', part=str(delegation), member='m5')
        self.assertEqual(code, 0, out)
        state = self.effort_state()
        self.assertEqual(state['kind'], 'build')
        self.assertEqual(state['persona'], 'builder')
        self.assertEqual(state['stage'], STAGE)
        self.assertEqual(state['words'], 19)
        self.assertEqual(state['input_files_resolving'], 1)
        self.assertEqual(state['input_bytes'], (FIXTURES / 'input-present.txt').stat().st_size)
        self.assertEqual(state['write_set_paths'], 2)
        self.assertIn('MARK-BUILD', state['part'])
        facts = dict((k, v) for k, v in state.items() if k != 'part')
        exact = dict(self.d4(out)['exact_evidence'])
        self.assertEqual(exact.pop('levels_offered'), LEVELS)
        self.assertEqual(exact, facts)

    def test_no_kind_and_no_persona_are_given_as_none(self):
        code, out = self.run_decide('roster-two.yaml', part='part-plain.md', member='m6')
        self.assertEqual(code, 0, out)
        self.assertIsNone(out['act']['kind'])
        state = self.effort_state()
        self.assertEqual(state['kind'], 'none')
        self.assertEqual(state['persona'], 'none')
        self.assertEqual(state['input_files_resolving'], 0)
        self.assertEqual(state['input_bytes'], 0)
        self.assertEqual(state['write_set_paths'], 'none')
        self.assertEqual(out['effort']['level'], 'medium')

    # U5 gap: a part the act decision reads as none is never dispatched, so a pending file for it was listed at the
    # ledger's close as never dispatched. No pending file is written for such a part, and the output says so. The
    # likeness is a part whose act request failed: its kind is also unset, but its pending file is still written,
    # holding the failure (test_a_failed_request_is_recorded_and_the_pending_file_still_written).

    def test_a_part_that_reads_as_none_writes_no_pending_file_and_the_output_says_so(self):
        code, out = self.run_decide('roster-two.yaml', part='part-plain.md', member='m6n')
        self.assertEqual(code, 0, out)
        self.assertTrue(out['act']['answer'].startswith('none ('), out['act']['answer'])
        self.assertFalse(self.pending_path(member='m6n').exists(), 'a part read as none leaves no pending file')
        self.assertFalse((self.ledger / '.pending' / SESSION).exists()
                         and list((self.ledger / '.pending' / SESSION).glob('triage-*.json')))
        self.assertIsNone(out['pending_file'])
        self.assertIn('none', out['no_pending_file'])
        self.assertEqual([r['question'] for r in out['decision_records']],
                         ['d1-act', 'd6-harness', 'd7-model', 'd4-effort'])

    def test_likeness_a_part_read_as_one_kind_still_writes_its_pending_file(self):
        code, out = self.run_decide('roster-two.yaml', member='m6k')
        self.assertEqual(code, 0, out)
        self.assertEqual(out['pending_file'], str(self.pending_path(member='m6k')))
        self.assertNotIn('no_pending_file', out)
        self.pending(member='m6k')

    # -- The stage read joins the facts -------------------------------------------------------------------------------

    def persona_state(self):
        found = [body['state'] for body in self.jev.seen
                 if list(body['questions'].values())[0]['type'] == 'choice'
                 and sorted(list(body['questions'].values())[0]['criteria']) == ['builder', 'cataloguer']]
        self.assertEqual(len(found), 1)
        return found[0]

    def test_the_stage_read_replaces_the_placeholder_in_the_effort_and_persona_facts(self):
        stage = ['--task', 'beta', '--build-root', str(STAGE_TREE / 'build-specs'),
                 '--ratified-root', str(STAGE_TREE / 'specs'), '--task-key', 'meta.task_id',
                 '--status-key', 'meta.status']
        code, out = self.run_decide('roster-two.yaml', member='m9', extra=stage)
        self.assertEqual(code, 0, out)
        self.assertEqual(out['stage']['stage'], 'ratified specification')
        self.assertEqual(self.effort_state()['stage'], 'ratified specification')
        self.assertEqual(self.d4(out)['exact_evidence']['stage'], 'ratified specification')
        self.assertEqual(self.persona_state()['stage'], 'ratified specification')
        d3 = [r for r in out['decision_records'] if r['question'] == 'd3-figure'][0]
        self.assertEqual(d3['exact_evidence']['stage'], 'ratified specification')
        data = self.pending(member='m9')
        self.assertEqual(data['persona_facts']['value']['stage'], 'ratified specification')
        self.check_schema(data)

    def test_a_task_with_no_specification_gives_the_stage_read_s_unrecorded_value(self):
        stage = ['--task', 'zeta', '--ratified-root', str(STAGE_TREE / 'specs'), '--task-key', 'meta.task_id',
                 '--status-key', 'meta.status']
        code, out = self.run_decide('roster-two.yaml', member='m10', extra=stage)
        self.assertEqual(code, 0, out)
        self.assertEqual(self.effort_state()['stage'], 'unrecorded (no specification found for zeta)')
        self.assertEqual(self.persona_state()['stage'], 'unrecorded (no specification found for zeta)')

    # -- The override ------------------------------------------------------------------------------------------------

    def override(self, path, level='high', reason='the part reconciles three schemas'):
        return self.run_override(['--pending', str(path), '--decision', 'd4-effort', '--level', level,
                                '--reason', reason])

    def test_override_appends_one_entry(self):
        code, out = self.run_decide('roster-two.yaml', member='m7')
        self.assertEqual(code, 0, out)
        path = self.pending_path(member='m7')
        before = json.loads(path.read_text(encoding='utf-8'))
        self.assertNotIn('overrides', before)
        code, out = self.override(path)
        self.assertEqual(code, 0, out)
        data = json.loads(path.read_text(encoding='utf-8'))
        entries = data['overrides']['value']
        self.assertEqual(len(entries), 1)
        entry = entries[0]
        self.assertEqual(entry['decision'], 'd4-effort')
        self.assertEqual(entry['decision_level'], 'medium')
        self.assertEqual(entry['level_passed'], 'high')
        self.assertEqual(entry['reason'], 'the part reconciles three schemas')
        self.assertRegex(entry['at'], r'^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d')
        self.assertEqual(out['override'], entry)
        for key in before:
            self.assertEqual(data[key], before[key], key)
        self.check_schema(data)
        code, out = self.override(path, level='low', reason='second thoughts')
        self.assertEqual(code, 0, out)
        data = json.loads(path.read_text(encoding='utf-8'))
        self.assertEqual([e['level_passed'] for e in data['overrides']['value']], ['high', 'low'])

    def test_override_refuses_a_file_with_no_effort_record_and_an_unknown_level(self):
        path = self.tmp / 'triage-no-d4.json'
        records = {'value': [{'question': 'd1-act', 'answer': 'build'}], 'stamped_at': '2026-10-29T00:00:00.000Z'}
        path.write_text(json.dumps({'decision_records': records}), encoding='utf-8')
        code, out = self.override(path)
        self.assertEqual(code, 1, out)
        self.assertIn('no d4-effort record', out['error'])
        self.assertNotIn('overrides', json.loads(path.read_text(encoding='utf-8')))
        code, out = self.run_decide('roster-two.yaml', member='m8')
        self.assertEqual(code, 0, out)
        good = self.pending_path(member='m8')
        code, out = self.override(good, level='extreme')
        self.assertEqual(code, 1, out)
        self.assertIn('unknown level', out['error'])
        self.assertNotIn('overrides', json.loads(good.read_text(encoding='utf-8')))


    # -- The no-persona override (ruled 30 October 2026) ---------------------------------------------------------------

    def override_no_persona(self, *where, reason='a search across the repository: it takes no persona'):
        return self.run_override(['--decision', 'no-persona'] + list(where) + ['--reason', reason])

    def test_a_dispatch_with_no_persona_and_no_triage_gets_a_pending_file_holding_its_override(self):
        path = self.pending_path(member='m21', attempt='2')
        self.assertFalse(path.exists())
        code, out = self.override_no_persona('--ledger', str(self.ledger), '--session', SESSION, '--member', 'm21',
                                             '--attempt', '2')
        self.assertEqual(code, 0, out)
        self.assertEqual(out['pending_file'], str(path))
        data = json.loads(path.read_text(encoding='utf-8'))
        entry, = data['overrides']['value']
        self.assertEqual(entry['decision'], 'no-persona')
        self.assertEqual(entry['reason'], 'a search across the repository: it takes no persona')
        self.assertRegex(entry['at'], r'^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d')
        self.assertEqual(entry['decision_persona'], 'unrecorded (the pending file holds no d3-figure record)')
        self.assertEqual(out['override'], entry)
        self.assertEqual(data['chosen_by']['value'], 'the dispatching agent')
        self.assertNotIn('triage_persona', data)
        self.check_schema(data)

    def test_a_no_persona_override_on_a_triaged_file_names_the_decision_s_persona_and_clears_it(self):
        code, out = self.run_decide('roster-two.yaml', member='m22')
        self.assertEqual(code, 0, out)
        path = self.pending_path(member='m22')
        before = json.loads(path.read_text(encoding='utf-8'))
        self.assertEqual(before['triage_persona']['value'], 'builder')
        code, out = self.override_no_persona('--pending', str(path))
        self.assertEqual(code, 0, out)
        data = json.loads(path.read_text(encoding='utf-8'))
        entry = data['overrides']['value'][-1]
        self.assertEqual(entry['decision'], 'no-persona')
        self.assertEqual(entry['decision_persona'], 'builder')
        # No persona goes out, so none is named; the decision's own record is left as it was.
        self.assertNotIn('triage_persona', data)
        self.assertEqual(data['chosen_by']['value'], 'the dispatching agent')
        for key in before:
            if key not in ('triage_persona', 'chosen_by', 'kept_or_sent', 'kept_or_sent_by'):
                self.assertEqual(data[key], before[key], key)
        self.check_schema(data)

    def test_likeness_a_no_persona_override_with_no_reason_or_no_file_is_refused(self):
        code, out = self.override_no_persona('--ledger', str(self.ledger), '--session', SESSION, '--member', 'm23',
                                             reason='  ')
        self.assertEqual(code, 1, out)
        self.assertIn('reason', out['error'])
        self.assertFalse(self.pending_path(member='m23').exists())
        # A named pending file must exist: a wrong path is never created.
        missing = self.tmp / 'triage-m24-1.json'
        code, out = self.override_no_persona('--pending', str(missing))
        self.assertEqual(code, 1, out)
        self.assertFalse(missing.exists())
        # With neither the file nor the member's ledger, session and id, there is nowhere to write it.
        code, out = self.override_no_persona()
        self.assertEqual(code, 1, out)
        self.assertIn('--pending', out['error'])

    # -- The persona override ----------------------------------------------------------------------------------------

    def override_persona(self, path, persona='cataloguer', parent='lead', reason='the part is a catalogue entry'):
        return self.run_override(['--pending', str(path), '--decision', 'd3-figure', '--persona', persona,
                                '--parent-persona', parent, '--reason', reason])

    def test_a_persona_override_records_its_six_values_from_the_file_s_own_record(self):
        code, out = self.run_decide('roster-two.yaml', member='m11')
        self.assertEqual(code, 0, out)
        path = self.pending_path(member='m11')
        before = json.loads(path.read_text(encoding='utf-8'))
        code, out = self.override_persona(path)
        self.assertEqual(code, 0, out)
        data = json.loads(path.read_text(encoding='utf-8'))
        entry = data['overrides']['value'][-1]
        self.assertEqual(entry['decision'], 'd3-figure')
        self.assertEqual(entry['decision_persona'], 'builder')
        self.assertEqual(entry['adequacy_probability'], 0.9)
        # The parent's figure is the parent's own persona (ruled 30 October 2026), not the persona it would
        # have chosen: it is recorded as given, need not be on the roster, and stands apart from the persona chosen.
        self.assertEqual(entry['parent_persona'], 'lead')
        d3, = [r for r in data['decision_records']['value'] if r['question'] == 'd3-figure']
        roster = d3['exact_evidence']['eligible'] + list(d3['exact_evidence']['excluded'])
        self.assertNotIn(entry['parent_persona'], roster)
        self.assertNotEqual(entry['parent_persona'], entry['persona_chosen'])
        self.assertEqual(entry['persona_chosen'], 'cataloguer')
        self.assertEqual(entry['reason'], 'the part is a catalogue entry')
        self.assertRegex(entry['at'], r'^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d')
        self.assertEqual(out['override'], entry)
        # The persona chosen and who chose it change with the override; the decision's own record does not.
        self.assertEqual(data['triage_persona']['value'], 'cataloguer')
        self.assertEqual(data['chosen_by']['value'], 'the dispatching agent')
        for key in before:
            if key not in ('triage_persona', 'chosen_by'):
                self.assertEqual(data[key], before[key], key)
        self.check_schema(data)

    def test_a_below_line_persona_is_named_without_its_mark(self):
        code, out = self.run_decide('roster-likeness.yaml', member='m12')
        self.assertEqual(code, 0, out)
        code, out = self.override_persona(self.pending_path(member='m12'), persona='drafter')
        self.assertEqual(code, 0, out)
        self.assertEqual(out['override']['decision_persona'], 'cataloguer')
        self.assertEqual(out['override']['adequacy_probability'], 0.1)

    def test_likeness_an_override_with_no_reason_is_refused(self):
        code, out = self.run_decide('roster-two.yaml', member='m13')
        self.assertEqual(code, 0, out)
        path = self.pending_path(member='m13')
        before = path.read_text(encoding='utf-8')
        code, out = self.override_persona(path, reason='  ')
        self.assertEqual(code, 1, out)
        self.assertIn('reason', out['error'])
        self.assertEqual(path.read_text(encoding='utf-8'), before)

    def test_likeness_an_override_with_no_decision_probability_is_refused(self):
        path = self.tmp / 'triage-no-probability.json'
        record = {'question': 'd3-figure', 'answer': 'unrecorded (Jev failed: HTTP 500)',
                  'uncertainty_basis': {'choice': None, 'line': 0.5, 'line_version': 0},
                  'exact_evidence': {'eligible': ['cataloguer', 'builder'], 'excluded': {}}}
        path.write_text(json.dumps({'decision_records': {'value': [record], 'stamped_at': '2026-10-29T00:00:00.000Z'}}),
                        encoding='utf-8')
        code, out = self.override_persona(path)
        self.assertEqual(code, 1, out)
        self.assertIn('no adequacy probability', out['error'])
        self.assertNotIn('overrides', json.loads(path.read_text(encoding='utf-8')))

    def test_an_unknown_persona_is_refused_never_matched(self):
        code, out = self.run_decide('roster-two.yaml', member='m14')
        self.assertEqual(code, 0, out)
        path = self.pending_path(member='m14')
        code, out = self.override_persona(path, persona='catalog')
        self.assertEqual(code, 1, out)
        self.assertIn('unknown persona', out['error'])
        self.assertNotIn('overrides', json.loads(path.read_text(encoding='utf-8')))

    def test_the_decision_s_own_persona_is_no_override(self):
        code, out = self.run_decide('roster-two.yaml', member='m15')
        self.assertEqual(code, 0, out)
        code, out = self.override_persona(self.pending_path(member='m15'), persona='builder')
        self.assertEqual(code, 1, out)
        self.assertIn('the decision\'s own persona', out['error'])

    def test_a_persona_override_needs_the_parent_s_persona_and_a_persona_record(self):
        code, out = self.run_decide('roster-two.yaml', member='m16')
        self.assertEqual(code, 0, out)
        code, out = self.override_persona(self.pending_path(member='m16'), parent='')
        self.assertEqual(code, 1, out)
        path = self.tmp / 'triage-no-d3.json'
        records = {'value': [{'question': 'd1-act', 'answer': 'build'}], 'stamped_at': '2026-10-29T00:00:00.000Z'}
        path.write_text(json.dumps({'decision_records': records}), encoding='utf-8')
        code, out = self.override_persona(path)
        self.assertEqual(code, 1, out)
        self.assertIn('no d3-figure record', out['error'])

    def test_an_override_of_the_act_decision_is_refused(self):
        code, out = self.run_decide('roster-two.yaml', member='m17')
        self.assertEqual(code, 0, out)
        code, out = self.run_override(['--pending', str(self.pending_path(member='m17')), '--decision',
                                     'd1-act', '--level', 'high', '--reason', 'r'])
        self.assertEqual(code, 1, out)
        self.assertIn('d3-figure', out['error'])
        self.assertIn('d1-act', out['error'])

    # -- The figure rests on the work, never on the sender ---------------------------------------------------------

    def persona_request(self):
        found = [body for body in self.jev.seen if list(body['questions']) == ['persona']]
        self.assertEqual(len(found), 1)
        return found[0]

    def test_the_same_part_from_two_senders_gets_the_same_choice_and_no_sender_fact(self):
        code, first = self.run_decide('roster-two.yaml', member='m40', extra=['--parent-persona', 'cataloguer'])
        self.assertEqual(code, 0, first)
        sent_first = self.persona_request()
        self.jev.seen.clear()
        code, second = self.run_decide('roster-two.yaml', member='m41', extra=['--parent-persona', 'builder'])
        self.assertEqual(code, 0, second)
        sent_second = self.persona_request()
        # The request to Jev is the same whoever sent the part, and so is the choice.
        self.assertEqual(sent_first, sent_second)
        self.assertEqual(first['persona']['persona'], second['persona']['persona'])
        self.assertEqual(sorted(sent_first['state']), ['kind', 'part', 'stage'])
        for out in (first, second):
            d3, = [r for r in out['decision_records'] if r['question'] == 'd3-figure']
            for key in ('dispatching_persona', 'dispatching_group', 'kind_paired_group', 'sender'):
                self.assertNotIn(key, d3['exact_evidence'])
        # The sender is recorded as who sent the work, and on nothing a decision reads.
        self.assertEqual(self.pending(member='m40')['sender']['value'], 'cataloguer')
        self.assertEqual(self.pending(member='m41')['sender']['value'], 'builder')
        for member in ('m40', 'm41'):
            data = self.pending(member=member)
            self.assertNotIn('kind_paired_grouping', data)
            for key in ('dispatching_persona', 'dispatching_group', 'kind_paired_group'):
                self.assertNotIn(key, data['persona_facts']['value'])
            self.check_schema(data)

    def test_the_choice_weighs_declared_goal_and_acts_and_names_no_group(self):
        code, out = self.run_decide('roster-two.yaml', member='m42')
        self.assertEqual(code, 0, out)
        question = self.persona_request()['questions']['persona']
        for text in [question['instructions']] + list(question['criteria'].values()):
            for word in ('dispatching', 'kind_paired', 'weigh both', 'workshop', 'library'):
                self.assertNotIn(word, text)
        self.assertIn('Builds what a settled design specifies', question['criteria']['builder'])
        self.assertIn('Writes code and its tests to a settled design', question['criteria']['builder'])
        adequacy = [body for body in self.jev.seen if list(body['questions']) == ['adequate']]
        self.assertEqual(len(adequacy), 1)
        self.assertNotIn('group', adequacy[0]['state'])
        self.assertNotIn('--kind-groups', SCRIPT.read_text(encoding='utf-8'))

    def test_a_part_sent_by_the_persona_that_best_fits_it_goes_to_that_persona(self):
        code, out = self.run_decide('roster-two.yaml', member='m43', extra=['--parent-persona', 'builder'])
        self.assertEqual(code, 0, out)
        self.assertIn('builder', out['persona']['eligible'])
        self.assertEqual(out['persona']['persona'], 'builder')

    def test_the_definition_s_instructions_carry_no_sender_and_no_paired_group(self):
        d3 = json.loads((SCRIPT.parent.parent / 'decisions' / 'd3-figure.json').read_text(encoding='utf-8'))
        text = json.dumps(d3['composition'])
        for word in ('dispatching', 'kind_paired', 'weigh both', '{group}'):
            self.assertNotIn(word, text)
        facts = ' '.join(d3['exact_facts']['facts_for_the_choice'])
        self.assertNotIn('dispatching', facts)
        self.assertNotIn('paired', facts)

    def test_empty_a_part_meeting_no_test_goes_back_as_a_finding_with_no_kind_or_persona(self):
        code, out = self.run_decide('roster-two.yaml', part='part-plain.md', member='m44')
        self.assertEqual(code, 0, out)
        self.assertIsNone(out['act']['kind'])
        self.assertIsNone(out['persona'])
        self.assertIsNone(out['pending_file'])
        self.assertFalse([body for body in self.jev.seen if list(body['questions']) == ['persona']])

    def test_a_part_meeting_two_tests_is_split_with_no_persona_and_no_pending_file(self):
        code, out = self.run_decide('roster-two.yaml', part='part-two-kinds.md', member='m45')
        self.assertEqual(code, 0, out)
        self.assertTrue(out['act']['split'])
        self.assertIsNone(out['act']['kind'])
        self.assertTrue(out['act']['answer'].startswith('split ('), out['act']['answer'])
        self.assertIsNone(out['persona'])
        self.assertIsNone(out['pending_file'])
        self.assertIn('split', out['no_pending_file'])
        kind_choice, = [body for body in self.jev.seen if list(body['questions']) == ['kind']]
        self.assertIn('two-or-more', kind_choice['questions']['kind']['criteria'])
        d1, = [r for r in out['decision_records'] if r['question'] == 'd1-act']
        self.assertIn('split', d1['answer'])

    # -- The calling-to-account rule: the work's own record, never the sender --------------------------------------

    def work_record(self, persona, call_id='toolu_work_1'):
        sys.path.insert(0, str(LEDGER_SCRIPTS))
        import ledger
        # The ledger writes persona-name only where its settings turn the field on.
        classify(self.ledger, settings={'fields': 'all'})
        written = ledger.dispatch(ledger=str(self.ledger), brief='The work called to account.', session=SESSION,
                                  call_id=call_id, agent_id='unrecorded (not yet returned)',
                                  dispatched_at='2026-01-15T00:00:00.000Z', route='subagent',
                                  harness='claude-code', caller='parent', **{'persona-name': persona})
        self.assertTrue(written.ok, written)
        return call_id

    def test_a_review_part_excludes_the_group_of_the_persona_that_did_the_work(self):
        call = self.work_record('builder')
        code, out = self.run_decide('roster-three.yaml', part='part-review.md', member='m46',
                                    extra=['--work-call', call, '--parent-persona', 'cataloguer'])
        self.assertEqual(code, 0, out)
        self.assertEqual(out['act']['kind'], 'verdict-or-review')
        self.assertEqual(sorted(out['persona']['eligible']), ['cataloguer', 'reviewer'])
        for name in ('builder', 'reasoner'):
            self.assertIn('performed the work called to account', out['persona']['excluded'][name])
        chosen = out['persona']['persona']
        self.jev.seen.clear()
        # The same part sent by a persona of the workshop: the same candidates and the same choice.
        code, again = self.run_decide('roster-three.yaml', part='part-review.md', member='m47',
                                      extra=['--work-call', call, '--parent-persona', 'reasoner'])
        self.assertEqual(code, 0, again)
        self.assertEqual(again['persona']['eligible'], out['persona']['eligible'])
        self.assertEqual(again['persona']['persona'], chosen)

    def test_empty_a_review_part_whose_work_names_no_performer_goes_back_as_a_finding(self):
        code, out = self.run_decide('roster-three.yaml', part='part-review.md', member='m48',
                                    extra=['--parent-persona', 'builder'])
        self.assertEqual(code, 0, out)
        self.assertIsNone(out['persona']['persona'])
        self.assertIn('called to account', out['persona']['answer'])
        self.assertFalse([body for body in self.jev.seen if list(body['questions']) == ['persona']])
        code, out = self.run_decide('roster-three.yaml', part='part-review.md', member='m49',
                                    extra=['--work-call', 'toolu_no_such_call'])
        self.assertEqual(code, 0, out)
        self.assertIsNone(out['persona']['persona'])
        self.assertIn('toolu_no_such_call', out['persona']['answer'])

    # -- The form decides the builder of a part that makes a capability -------------------------------------------

    FORMS = ['--forms', str(FIXTURES / 'forms.json')]

    def d(self, out, question):
        found = [r for r in out['decision_records'] if r['question'] == question]
        self.assertEqual(len(found), 1, [r['question'] for r in out['decision_records']])
        return found[0]

    def test_a_parser_is_code_and_goes_to_the_code_builder_the_map_names(self):
        code, out = self.run_decide('roster-three.yaml', part='part-parser.md', member='m50', extra=self.FORMS)
        self.assertEqual(code, 0, out)
        self.assertEqual(out['form']['form'], 'code')
        self.assertFalse(out['form']['below_line'])
        self.assertEqual(out['persona']['persona'], 'builder')
        self.assertEqual(self.d(out, 'd5-form')['answer'], 'code')
        # The map names the builder exactly: no persona Choice is asked.
        self.assertFalse([body for body in self.jev.seen if list(body['questions']) == ['persona']])
        data = self.pending(member='m50')
        self.assertEqual(data['triage_persona']['value'], 'builder')
        self.assertIn('d5-form', [r['question'] for r in data['decision_records']['value']])
        self.check_schema(data)

    def test_a_skill_is_model_and_goes_to_the_model_builder(self):
        code, out = self.run_decide('roster-three.yaml', part='part-skill.md', member='m51', extra=self.FORMS)
        self.assertEqual(code, 0, out)
        self.assertEqual(out['form']['form'], 'model')
        self.assertEqual(out['persona']['persona'], 'reasoner')

    def test_a_hook_and_its_prompt_make_both_and_the_part_is_split(self):
        code, out = self.run_decide('roster-three.yaml', part='part-hook.md', member='m52', extra=self.FORMS)
        self.assertEqual(code, 0, out)
        self.assertTrue(out['form']['split'])
        self.assertIsNone(out['persona'])
        self.assertIsNone(out['pending_file'])
        self.assertIn('split', out['no_pending_file'])

    def test_below_its_line_the_form_goes_to_the_model_builder_marked(self):
        code, out = self.run_decide('roster-three.yaml', part='part-unsure.md', member='m53', extra=self.FORMS)
        self.assertEqual(code, 0, out)
        self.assertTrue(out['form']['below_line'])
        self.assertEqual(out['form']['form'], 'model')
        self.assertEqual(out['persona']['persona'], 'reasoner')
        record = self.d(out, 'd5-form')
        self.assertIn('below the line', record['answer'])
        self.assertEqual(record['uncertainty_basis']['probability'], 0.4)
        self.assertEqual(record['uncertainty_basis']['line'], 0.5)
        self.assertEqual(record['uncertainty_basis']['line_version'], 0)
        self.assertEqual(record['lane'], 'reasoned')

    def test_empty_a_build_part_making_no_capability_takes_no_form(self):
        code, out = self.run_decide('roster-three.yaml', member='m54', extra=self.FORMS)
        self.assertEqual(code, 0, out)
        self.assertIsNone(out['form']['form'])
        self.assertTrue(self.d(out, 'd5-form')['answer'].startswith('none ('))
        # Its persona is chosen by the persona Choice over every eligible persona, as any other part's is.
        request = self.persona_request()
        self.assertEqual(sorted(request['questions']['persona']['criteria']),
                         ['builder', 'cataloguer', 'reasoner', 'reviewer'])

    def test_likeness_a_map_with_no_builder_for_the_form_is_a_finding(self):
        for member, extra in (('m55', ['--forms', str(FIXTURES / 'forms-no-code.json')]), ('m56', [])):
            code, out = self.run_decide('roster-three.yaml', part='part-parser.md', member=member, extra=extra)
            self.assertEqual(code, 0, out)
            self.assertIsNone(out['persona']['persona'])
            self.assertTrue(out['persona']['answer'].startswith('none adequate ('), out['persona']['answer'])
            self.assertIn('code', out['persona']['answer'])

    def test_a_part_that_is_not_making_takes_no_form_question(self):
        code, out = self.run_decide('roster-three.yaml', part='part-setting-right.md', member='m57', extra=self.FORMS)
        self.assertEqual(code, 0, out)
        self.assertIsNone(out['form'])
        self.assertFalse([body for body in self.jev.seen if list(body['questions']) == ['form']])

    # -- The model and the harness, from the reachable list -------------------------------------------------------

    def reachable(self, name):
        return ['--reachable', str(FIXTURES / name), '--parent-harness', 'harness-p', '--parent-model', 'model-p']

    def test_empty_settings_listing_nothing_assign_the_parent_s_own_saying_why(self):
        code, out = self.run_decide('roster-two.yaml', member='m60',
                                    extra=['--parent-harness', 'harness-p', '--parent-model', 'model-p'])
        self.assertEqual(code, 0, out)
        self.assertEqual(out['harness']['pass'], 'harness-p')
        self.assertEqual(out['model']['pass'], 'model-p')
        for question in ('d6-harness', 'd7-model'):
            record = self.d(out, question)
            self.assertIn('the settings list', json.dumps(record['uncertainty_basis']))
        self.assertFalse([body for body in self.jev.seen if list(body['questions']) in (['harness'], ['model'])])
        data = self.pending(member='m60')
        self.assertEqual(data['harness_assigned']['value'], 'harness-p')
        self.check_schema(data)

    def test_the_harness_then_its_model_are_chosen_from_the_list_and_d4_over_its_levels(self):
        code, out = self.run_decide('roster-two.yaml', member='m61', extra=self.reachable('reachable-two.json'))
        self.assertEqual(code, 0, out)
        harness_q, = [b for b in self.jev.seen if list(b['questions']) == ['harness']]
        self.assertEqual(sorted(harness_q['questions']['harness']['criteria']), ['harness-a', 'harness-b'])
        self.assertEqual(out['harness']['pass'], 'harness-b')
        model_q, = [b for b in self.jev.seen if list(b['questions']) == ['model']]
        self.assertEqual(sorted(model_q['questions']['model']['criteria']), ['model-b1', 'model-b2'])
        self.assertEqual(out['model']['pass'], 'model-b2')
        effort_q, = [b for b in self.jev.seen if list(b['questions']) == ['effort']]
        self.assertEqual(list(effort_q['questions']['effort']['criteria']), ['medium', 'max'])
        self.assertEqual(effort_q['state']['harness'], 'harness-b')
        self.assertEqual(effort_q['state']['model'], 'model-b2')
        # The order: the figure, then the harness and the model, then the effort.
        order = [list(b['questions'])[0] for b in self.jev.seen]
        self.assertLess(order.index('persona'), order.index('harness'))
        self.assertLess(order.index('harness'), order.index('model'))
        self.assertLess(order.index('model'), order.index('effort'))
        self.assertEqual(self.pending(member='m61')['harness_assigned']['value'], 'harness-b')
        self.assertEqual(self.d(out, 'd4-effort')['exact_evidence']['levels_offered'], ['medium', 'max'])

    def test_one_listed_harness_and_model_are_assigned_without_asking(self):
        code, out = self.run_decide('roster-two.yaml', member='m62', extra=self.reachable('reachable-one.json'))
        self.assertEqual(code, 0, out)
        self.assertEqual((out['harness']['pass'], out['model']['pass']), ('harness-only', 'model-only'))
        self.assertFalse([body for body in self.jev.seen if list(body['questions']) in (['harness'], ['model'])])
        effort_q, = [b for b in self.jev.seen if list(b['questions']) == ['effort']]
        self.assertEqual(list(effort_q['questions']['effort']['criteria']), ['low', 'high'])

    # -- Where the reachable list is found ---------------------------------------------------------------------------

    NO_LIST = 'no reachable list: the model was not chosen, and your own is passed'
    OWN = ['--parent-harness', 'harness-p', '--parent-model', 'model-p']

    def set_list(self, name, held=None):
        """config.json's `reachable` naming a list by a path read against the ledger folder: `held`, or a copy of the
        fixture `name`."""
        text = (FIXTURES / name).read_text(encoding='utf-8') if held is None else held
        (self.ledger / 'lists').mkdir(exist_ok=True)
        (self.ledger / 'lists' / name).write_text(text, encoding='utf-8')
        classify(self.ledger, settings={'reachable': 'lists/%s' % name})

    def test_the_list_is_the_option_s_else_the_setting_s_and_the_option_wins(self):
        option = ['--reachable', str(FIXTURES / 'reachable-two.json')]
        for case, setting, extra, model in (('option', None, option, 'model-b2'),
                                            ('setting', 'reachable-one.json', [], 'model-only'),
                                            ('both', 'reachable-one.json', option, 'model-b2')):
            with self.subTest(case=case):
                classify(self.ledger)
                if setting:
                    self.set_list(setting)
                code, out = self.run_decide('roster-two.yaml', member='list-%s' % case, extra=self.OWN + extra)
                self.assertEqual(code, 0, out)
                self.assertEqual(out['model']['pass'], model)
                self.assertEqual(self.d(out, 'd7-model')['answer'], model)
                self.assertNotIn('warning', out)

    def test_empty_no_list_and_no_config_passes_the_parent_s_model_with_the_warning(self):
        (self.ledger / 'config.json').unlink()
        code, out = self.run_decide('roster-two.yaml', member='list-none', extra=self.OWN)
        # With no config.json no classification is set either, so each request is held and the exit is 3.
        self.assertEqual(code, 3, out)
        self.assertEqual(out['model']['pass'], 'model-p')
        self.assertEqual(out['warning'], self.NO_LIST)

    def test_empty_a_config_naming_no_list_gives_the_warning(self):
        code, out = self.run_decide('roster-two.yaml', member='list-unset', extra=self.OWN)
        self.assertEqual(code, 0, out)
        self.assertEqual(out['model']['pass'], 'model-p')
        self.assertEqual(out['warning'], self.NO_LIST)

    def break_config(self, case):
        """Make config.json one that stands and cannot be read: a broken link, a folder, text or a list."""
        path = self.ledger / 'config.json'
        if path.is_dir():
            path.rmdir()
        elif path.is_symlink() or path.exists():
            path.unlink()
        if case == 'broken link':
            path.symlink_to(self.ledger / 'nowhere.json')
        elif case == 'folder':
            path.mkdir()
        else:
            path.write_text('{not json' if case == 'not JSON' else '["reachable"]', encoding='utf-8')

    def test_a_config_that_stands_and_cannot_be_read_is_named_by_the_warning(self):
        for number, case in enumerate(('broken link', 'folder', 'not JSON', 'a list')):
            with self.subTest(case=case):
                self.break_config(case)
                code, out = self.run_decide('roster-two.yaml', member='config-%d' % number, extra=self.OWN)
                self.assertEqual(code, 3, out)
                self.assertEqual(out['model']['pass'], 'model-p')
                self.assertIn('config.json could not be read', out['warning'])
                self.assertTrue(out['warning'].startswith('no reachable list, since '), out['warning'])
                self.assertTrue(out['warning'].endswith(': the model was not chosen, and your own is passed'))

    def test_a_list_the_setting_names_and_that_cannot_be_read_stops_the_script(self):
        for case, held, setting in (('missing', None, 'lists/missing.json'), ('no list', '{"harnesses": "none"}', None),
                                    ('not a path', None, 7)):
            with self.subTest(case=case):
                if held is not None:
                    self.set_list('held.json', held)
                else:
                    classify(self.ledger, settings={'reachable': setting})
                code, out = self.run_decide('roster-two.yaml', member='list-bad', extra=self.OWN)
                self.assertEqual(code, 2, out)
                self.assertIn('reachable list', out['error'])
                self.assertFalse(self.pending_path(member='list-bad').exists())

    # -- The model and the effort of a dispatch with no persona --------------------------------------------------------

    def no_persona(self, *extra, member='np'):
        return self.run_override(['--decision', 'no-persona', '--ledger', str(self.ledger), '--session', SESSION,
                                  '--member', member, '--reason', 'a read-only search'] + list(extra))

    def test_a_dispatch_with_no_persona_records_a_listed_model_and_a_level_it_is_offered(self):
        self.set_list('reachable-two.json')
        for number, (given, held) in enumerate((
                (['--model', 'model-a1', '--level', 'medium'], {'model_passed': 'model-a1', 'level_passed': 'medium'}),
                (['--model', 'model-a2'], {'model_passed': 'model-a2'}),
                (['--level', 'medium'], {'level_passed': 'medium'}))):
            with self.subTest(given=given):
                member = 'np%d' % number
                code, out = self.no_persona(*given, '--parent-harness', 'harness-a', member=member)
                self.assertEqual(code, 0, out)
                entry, = self.pending(member=member)['overrides']['value']
                self.assertEqual(entry, out['override'])
                self.assertEqual(dict((k, v) for k, v in entry.items() if k.endswith('_passed')), held)
                self.check_schema(self.pending(member=member))

    def test_a_dispatch_with_no_persona_finds_the_list_by_the_option_and_from_a_named_pending_file(self):
        code, out = self.no_persona()
        self.assertEqual(code, 0, out)
        named = ['--decision', 'no-persona', '--pending', str(self.pending_path(member='np')), '--reason', 'r',
                 '--model', 'model-only', '--parent-harness', 'harness-only']
        code, out = self.run_override(named + ['--reachable', str(FIXTURES / 'reachable-one.json')])
        self.assertEqual((code, out.get('override', {}).get('model_passed')), (0, 'model-only'), out)
        self.set_list('reachable-one.json')
        code, out = self.run_override(named)
        self.assertEqual((code, out.get('override', {}).get('model_passed')), (0, 'model-only'), out)

    def test_a_dispatch_with_no_persona_takes_the_calling_session_s_harness_not_the_list_s_first(self):
        self.set_list('own-second.json', json.dumps({'harnesses': [
            {'name': 'harness-a', 'models': [{'name': 'model-a1', 'levels': ['low']}]},
            {'name': 'claude-code', 'models': [{'name': 'model-own', 'levels': ['high']}]}]}))
        with unittest.mock.patch.dict(os.environ, {'CLAUDE_CODE_SESSION_ID': SESSION}):
            os.environ.pop('CODEX_THREAD_ID', None)
            code, out = self.no_persona('--model', 'model-own', '--level', 'high')
            self.assertEqual(code, 0, out)
            self.assertEqual((out['override']['model_passed'], out['override']['level_passed']), ('model-own', 'high'))
            self.assert_no_persona_refused(['--model', 'model-a1'], ['model-a1', 'claude-code: model-own'])
            self.assert_no_persona_refused(['--level', 'low'], ['low', 'claude-code'])

    def test_control_a_dispatch_with_no_persona_and_neither_value_records_neither_and_reads_no_list(self):
        classify(self.ledger, settings={'reachable': 'lists/missing.json'})
        code, out = self.no_persona()
        self.assertEqual(code, 0, out)
        entry, = self.pending(member='np')['overrides']['value']
        self.assertEqual([key for key in entry if key.endswith('_passed')], [])
        self.assertEqual((entry['decision'], entry['reason']), ('no-persona', 'a read-only search'))

    def assert_no_persona_refused(self, given, words, member='np', code=1):
        path = self.pending_path(member=member)
        before = path.read_bytes()
        found, out = self.no_persona(*given, member=member)
        self.assertEqual(found, code, out)
        for text in words:
            self.assertIn(text, out['error'])
        self.assertEqual(path.read_bytes(), before)

    def test_a_dispatch_with_no_persona_is_refused_a_value_its_list_does_not_offer(self):
        self.assertEqual(self.no_persona()[0], 0)
        self.set_list('reachable-two.json')
        own = ['--parent-harness', 'harness-a']
        for given, words in ((['--model', 'model-x'], ['model-x', 'model-a1, model-a2']),
                             (['--model', 'model-b1'], ['model-b1', 'harness-a']),
                             (['--model', 'model-a2', '--level', 'medium'], ['medium', 'model-a2', 'low, high']),
                             (['--level', 'max'], ['max', 'harness-a']),
                             (['--level', 'huge'], ['unknown level'])):
            with self.subTest(given=given):
                self.assert_no_persona_refused(given + own, words)
        self.assert_no_persona_refused(['--model', 'model-a1', '--parent-harness', 'harness-x'], ['harness-x'])

    def test_a_dispatch_with_no_persona_is_refused_either_value_where_no_list_is_found(self):
        self.assertEqual(self.no_persona()[0], 0)
        for given in (['--model', 'model-a1'], ['--level', 'low']):
            with self.subTest(given=given):
                self.assert_no_persona_refused(given + ['--parent-harness', 'harness-a'], ['no reachable list'])
        self.break_config('not JSON')
        self.assert_no_persona_refused(['--model', 'model-a1'], ['config.json could not be read'])
        classify(self.ledger, settings={'reachable': 'lists/missing.json'})
        self.assert_no_persona_refused(['--model', 'model-a1'], ['missing.json'], code=2)

    def test_a_dispatch_with_no_persona_is_refused_a_value_the_triage_assigned(self):
        self.set_list('reachable-two.json')
        code, out = self.run_decide('roster-two.yaml', member='np', extra=self.OWN)
        self.assertEqual(code, 0, out)
        for given, override in ((['--model', 'model-a1'], '--decision d7-model'),
                                (['--level', 'low'], '--decision d4-effort')):
            with self.subTest(given=given):
                self.assert_no_persona_refused(given + ['--parent-harness', 'harness-a'], [override])

    def test_an_effort_override_of_a_dispatch_with_no_persona_says_how_its_level_is_recorded(self):
        self.assertEqual(self.no_persona()[0], 0)
        code, out = self.run_override(['--pending', str(self.pending_path(member='np')), '--decision', 'd4-effort',
                                       '--level', 'low', '--reason', 'r'])
        self.assertEqual(code, 1, out)
        self.assertIn('no d4-effort record', out['error'])
        self.assertIn('--decision no-persona', out['error'])

    def test_likeness_an_answer_off_the_list_is_never_assigned(self):
        code, out = self.run_decide('roster-two.yaml', part='part-offlist.md', member='m63',
                                    extra=self.reachable('reachable-two.json'))
        self.assertEqual(code, 3, out)
        self.assertNotEqual(out['harness']['pass'], 'rogue')
        self.assertNotEqual(out['model']['pass'], 'rogue')
        self.assertEqual(out['harness']['pass'], 'harness-p')
        self.assertTrue(self.d(out, 'd6-harness')['answer'].startswith('unrecorded ('))
        self.assertEqual(self.pending(member='m63')['harness_assigned']['value'], 'harness-p')

    def test_empty_a_failed_decision_passes_the_parent_s_own_saying_why(self):
        self.jev.fail_qids.update(('harness', 'model'))
        code, out = self.run_decide('roster-two.yaml', member='m64', extra=self.reachable('reachable-two.json'))
        self.assertEqual(code, 3, out)
        self.assertEqual(out['harness']['pass'], 'harness-p')
        self.assertEqual(out['model']['pass'], 'model-p')
        self.assertIn('the parent', out['harness']['route'])
        data = self.pending(member='m64')
        self.assertIn('harness decision', data['triage_failure']['value'])

    def override_value(self, member, decision, option, value, reason='the work needs a longer context'):
        return self.run_override(['--pending', str(self.pending_path(member=member)), '--decision',
                                decision, option, value, '--reason', reason])

    def test_an_override_records_both_values_its_reason_and_time(self):
        code, out = self.run_decide('roster-two.yaml', member='m65', extra=self.reachable('reachable-two.json'))
        self.assertEqual(code, 0, out)
        code, out = self.override_value('m65', 'd6-harness', '--harness', 'harness-a')
        self.assertEqual(code, 0, out)
        entry = out['override']
        self.assertEqual((entry['decision'], entry['decision_harness'], entry['harness_passed']),
                         ('d6-harness', 'harness-b', 'harness-a'))
        self.assertEqual(entry['reason'], 'the work needs a longer context')
        self.assertRegex(entry['at'], r'^\d{4}-\d\d-\d\dT')
        code, out = self.override_value('m65', 'd7-model', '--model', 'model-b1')
        self.assertEqual(code, 0, out)
        entry = out['override']
        self.assertEqual((entry['decision_model'], entry['model_passed']), ('model-b2', 'model-b1'))
        data = self.pending(member='m65')
        self.assertEqual(data['harness_assigned']['value'], 'harness-a')
        self.assertEqual([o['decision'] for o in data['overrides']['value']], ['d6-harness', 'd7-model'])
        self.check_schema(data)

    def test_likeness_an_override_off_the_list_or_with_no_reason_is_refused(self):
        code, out = self.run_decide('roster-two.yaml', member='m66', extra=self.reachable('reachable-two.json'))
        self.assertEqual(code, 0, out)
        before = self.pending_path(member='m66').read_text(encoding='utf-8')
        for decision, option, value, reason in (('d6-harness', '--harness', 'harness-z', 'r'),
                                                ('d7-model', '--model', 'model-a1', 'r'),
                                                ('d6-harness', '--harness', 'harness-a', '  '),
                                                ('d4-effort', '--level', 'low', 'r')):
            code, out = self.override_value('m66', decision, option, value, reason=reason)
            self.assertEqual(code, 1, (decision, value, out))
        self.assertEqual(self.pending_path(member='m66').read_text(encoding='utf-8'), before)

    # -- The values assigned reach the pending file ---------------------------------------------------------------

    def test_the_pending_file_carries_the_harness_assigned_the_sender_and_every_decision_record(self):
        code, out = self.run_decide('roster-three.yaml', part='part-parser.md', member='m67',
                                    extra=self.FORMS + self.reachable('reachable-two.json')
                                    + ['--parent-persona', 'cataloguer'])
        self.assertEqual(code, 0, out)
        data = self.pending(member='m67')
        self.assertEqual(data['harness_assigned']['value'], out['harness']['pass'])
        self.assertEqual(data['sender']['value'], 'cataloguer')
        self.assertEqual([r['question'] for r in data['decision_records']['value']],
                         ['d1-act', 'd5-form', 'd3-figure', 'd6-harness', 'd7-model', 'd4-effort', 'd8-keep'])
        model = [r for r in data['decision_records']['value'] if r['question'] == 'd7-model'][0]
        self.assertEqual(model['answer'], out['model']['pass'])
        self.check_records(out)
        self.check_schema(data)

    def test_with_no_sender_given_the_sender_reads_unrecorded_with_its_reason(self):
        code, out = self.run_decide('roster-two.yaml', member='m68')
        self.assertEqual(code, 0, out)
        self.assertRegex(self.pending(member='m68')['sender']['value'], r'^unrecorded \(.+\)$')

    # -- The ninth kind: setting a governing text right ------------------------------------------------------------

    def test_a_part_setting_a_governing_text_right_reads_as_the_ninth_kind(self):
        code, out = self.run_decide('roster-two.yaml', part='part-setting-right.md', member='m70')
        self.assertEqual(code, 0, out)
        self.assertIn('setting-right', out['act']['nouls'])
        self.assertEqual(out['act']['nouls']['setting-right'], 0.9)
        self.assertEqual(out['act']['kind'], 'setting-right')
        self.assertEqual(self.pending(member='m70')['kind']['value'], 'setting-right')
        self.check_schema(self.pending(member='m70'))

    def test_likeness_a_skill_s_prose_still_reads_as_build(self):
        code, out = self.run_decide('roster-three.yaml', part='part-skill.md', member='m71', extra=self.FORMS)
        self.assertEqual(code, 0, out)
        self.assertEqual(out['act']['kind'], 'build')
        self.assertLess(out['act']['nouls']['setting-right'], 0.5)

    def test_the_act_decision_names_nine_kinds_and_the_kinds_file_tests_each(self):
        d1 = json.loads((SCRIPT.parent.parent / 'decisions' / 'd1-act.json').read_text(encoding='utf-8'))
        self.assertEqual(d1['kinds']['names'], KINDS)
        self.assertEqual(sorted(d1['composition']['nouls']['lines']), sorted(KINDS))
        kinds = json.loads((LEDGER_SCRIPTS / 'kinds.json').read_text(encoding='utf-8'))['kinds']
        self.assertEqual(sorted(k['name'] for k in kinds), sorted(KINDS))

    # -- The act decision's definition says what decide.py does with the Nouls --------------------------------------

    def test_the_definition_says_the_nouls_are_asked_while_no_line_is_set_and_none_is_applied(self):
        code, out = self.run_decide('roster-two.yaml', member='m80')
        self.assertEqual(code, 0, out)
        nouls_asked = [b for b in self.jev.seen
                       if [q['type'] for q in b['questions'].values()] == ['noul'] and
                       list(b['questions'])[0].startswith('kind_')]
        self.assertEqual(len(nouls_asked), len(KINDS), 'decide.py asks one Noul per kind')
        d1 = json.loads((SCRIPT.parent.parent / 'decisions' / 'd1-act.json').read_text(encoding='utf-8'))
        nouls = d1['composition']['nouls']
        self.assertTrue(all(line is None for line in nouls['lines'].values()), 'no line is set yet')
        self.assertIs(nouls['ask_before_lines_set'], True, 'the definition says the Nouls are not asked')
        self.assertIs(out['act']['line_applied'], False)
        self.assertNotIn('not asked', d1['basis'])
        self.assertIn('calibration', d1['basis'])

    # -- After a model override, an effort override is checked against the passed model's levels -------------------

    def test_the_model_record_gives_the_levels_each_listed_model_is_offered(self):
        code, out = self.run_decide('roster-two.yaml', member='m81', extra=self.reachable('reachable-two.json'))
        self.assertEqual(code, 0, out)
        self.assertEqual(self.d(out, 'd7-model')['exact_evidence']['levels_offered'],
                         {'model-b1': ['low', 'high'], 'model-b2': ['medium', 'max']})

    def test_after_a_model_override_the_effort_override_is_checked_against_the_model_passed(self):
        code, out = self.run_decide('roster-two.yaml', member='m82', extra=self.reachable('reachable-two.json'))
        self.assertEqual(code, 0, out)
        self.assertEqual(out['model']['pass'], 'model-b2')  # offered medium and max on harness-b
        code, out = self.override_value('m82', 'd7-model', '--model', 'model-b1')  # offered low and high there
        self.assertEqual(code, 0, out)
        before = self.pending_path(member='m82').read_text(encoding='utf-8')
        code, out = self.override_value('m82', 'd4-effort', '--level', 'max')
        self.assertEqual(code, 1, ('max is offered model-b2, not model-b1, the model passed', out))
        self.assertEqual(self.pending_path(member='m82').read_text(encoding='utf-8'), before)
        code, out = self.override_value('m82', 'd4-effort', '--level', 'low')
        self.assertEqual(code, 0, ('low is offered model-b1, the model passed', out))
        self.assertEqual((out['override']['decision_level'], out['override']['level_passed']), ('medium', 'low'))
        self.check_schema(self.pending(member='m82'))

    def test_empty_with_no_model_override_the_decision_s_own_model_s_levels_still_decide(self):
        code, out = self.run_decide('roster-two.yaml', member='m83', extra=self.reachable('reachable-two.json'))
        self.assertEqual(code, 0, out)
        code, out = self.override_value('m83', 'd4-effort', '--level', 'low')
        self.assertEqual(code, 1, ('low is not offered model-b2, the model assigned', out))
        code, out = self.override_value('m83', 'd4-effort', '--level', 'max')
        self.assertEqual(code, 0, out)


    # -- A part of a planned delegation: its piece's unaided effort, from the file planner.py writes ----------------

    def plan_efforts(self, *pieces):
        # Each piece's kind beside its effort; a history folder holding no plan, so the planner runs.
        code, out = self.run_script(['--ledger', str(self.ledger), '--session', SESSION,
                                     '--history', str(self.ledger.parent / 'plans')]
                                    + [x for piece in pieces for x in ('--effort', piece, '--kind',
                                                                       '%s=build' % piece.partition('=')[0])],
                                    script=PLANNER)
        self.assertEqual(code, 0, out)
        return out

    def test_a_split_part_takes_its_piece_s_unaided_effort_with_the_planner_s_stamp(self):
        planned = self.plan_efforts('p1=high', 'p2=low')
        code, out = self.run_decide('roster-two.yaml', member='m90', unaided=None,
                                    extra=['--plan-request', planned['plan_request'], '--piece', 'p2'])
        self.assertEqual(code, 0, out)
        self.assertEqual(out['effort_unaided'], planned['effort_unaided']['p2'])
        self.assertEqual(out['effort_unaided_from'], {'plan_request': planned['plan_request'], 'piece': 'p2',
                                                      'effort_file': planned['effort_file']})
        self.assertEqual(out['effort']['unaided'], 'low')
        data = self.pending(member='m90')
        self.assertEqual(data['effort_unaided'], planned['effort_unaided']['p2'])
        # The planner's stamp precedes every request and the decision records' own.
        first = when(data['effort_unaided']['stamped_at'])
        self.assertTrue(all(first < arrived for arrived in self.jev.arrived))
        self.assertLess(first, when(data['decision_records']['stamped_at']))
        self.check_schema(data)
        # The file is read, never taken: it is still there for the next part.
        self.assertTrue(Path(planned['effort_file']).is_file())

    def test_likeness_the_unaided_level_given_both_ways_neither_way_or_not_found_is_refused(self):
        planned = self.plan_efforts('p1=high')
        cases = {
            'both': ('medium', ['--plan-request', planned['plan_request'], '--piece', 'p1']),
            'neither': (None, []),
            'a request with no piece': (None, ['--plan-request', planned['plan_request']]),
            'a piece the file does not hold': (None, ['--plan-request', planned['plan_request'], '--piece', 'p9']),
            'a plan request with no file': (None, ['--plan-request', 'plan-000000000000', '--piece', 'p1']),
        }
        for name, (unaided, extra) in cases.items():
            with self.subTest(case=name):
                code, out = self.run_decide('roster-two.yaml', member='m91', unaided=unaided, extra=extra)
                self.assertEqual(code, 1, out)
                self.assertIn('error', out)
                self.assertFalse(self.pending_path(member='m91').exists())
        self.assertEqual(self.jev.seen, [])

    # -- A stage of a ratified pipeline: its figure fixed, no figure decision asked ---------------------------------

    PIPELINE = ['--fixed-figure', 'builder', '--fixed-by', '/build']

    def test_a_fixed_figure_is_recorded_as_fixed_by_its_pipeline_and_no_figure_decision_is_asked(self):
        code, out = self.run_decide('roster-two.yaml', member='m92', extra=self.PIPELINE)
        self.assertEqual(code, 0, out)
        asked = [list(body['questions'])[0] for body in self.jev.seen]
        self.assertEqual(asked, ['effort'])  # no act Noul or Choice, no form, no persona Choice, no adequacy Noul
        self.assertIsNone(out['act'])
        self.assertIsNone(out['form'])
        self.assertEqual([r['question'] for r in out['decision_records']],
                         ['d3-figure', 'd6-harness', 'd7-model', 'd4-effort', 'd8-keep'])
        record = self.d(out, 'd3-figure')
        self.assertEqual(record['answer'], 'builder')
        self.assertEqual(record['uncertainty_basis']['fixed_by'], '/build')
        self.assertEqual(record['uncertainty_basis']['adequacy'], 'not asked (the pipeline /build fixes the figure)')
        self.assertEqual(record['lane'], 'delivered')
        self.assertEqual(record['definition_version'], 3)
        self.assertEqual(record['exact_evidence']['fixed_by'], '/build')
        self.check_records(out)
        data = self.pending(member='m92')
        self.assertNotIn('kind', data)  # a pipeline's stage carries no kind of act
        self.assertEqual(data['triage_persona']['value'], 'builder')
        self.assertEqual(data['chosen_by']['value'], 'fixed by the pipeline /build')
        self.assertEqual(data['persona_facts']['value']['fixed_by'], '/build')
        self.check_schema(data)

    def test_likeness_a_fixed_figure_cannot_be_overridden_as_if_chosen(self):
        code, out = self.run_decide('roster-two.yaml', member='m93', extra=self.PIPELINE)
        self.assertEqual(code, 0, out)
        before = self.pending_path(member='m93').read_text(encoding='utf-8')
        code, out = self.run_override(['--pending', str(self.pending_path(member='m93')), '--decision', 'd3-figure',
                                       '--persona', 'cataloguer', '--parent-persona', 'lead', '--reason', 'r'])
        self.assertEqual(code, 1, out)
        self.assertEqual(self.pending_path(member='m93').read_text(encoding='utf-8'), before)

    def test_likeness_a_fixed_figure_off_the_roster_or_without_its_pipeline_is_refused(self):
        for name, extra in (('off the roster', ['--fixed-figure', 'stranger', '--fixed-by', '/build']),
                            ('no pipeline', ['--fixed-figure', 'builder']),
                            ('no figure', ['--fixed-by', '/build'])):
            with self.subTest(case=name):
                code, out = self.run_decide('roster-two.yaml', member='m94', extra=extra)
                self.assertEqual(code, 1, out)
                self.assertFalse(self.pending_path(member='m94').exists())
        self.assertEqual(self.jev.seen, [])

    # -- The independence condition: a harness or model the part must not run on ---------------------------------

    def test_an_excluded_model_is_never_offered_or_assigned(self):
        # Unbarred, the stand-in picks harness-b and model-b2; the condition bars model-b2.
        code, out = self.run_decide('roster-two.yaml', member='m95', extra=self.PIPELINE + self.reachable(
            'reachable-two.json') + ['--exclude-model', 'model-b2'])
        self.assertEqual(code, 0, out)
        self.assertEqual(out['harness']['pass'], 'harness-b')
        self.assertNotEqual(out['model']['pass'], 'model-b2')
        self.assertEqual(out['model']['pass'], 'model-b1')
        self.assertFalse([b for b in self.jev.seen if list(b['questions']) == ['model']])  # one model left
        self.assertEqual(self.d(out, 'd7-model')['exact_evidence']['excluded_by_independence'], ['model-b2'])
        self.assertEqual(self.d(out, 'd7-model')['exact_evidence']['reachable'], ['model-b1'])
        code, refused = self.override_value('m95', 'd7-model', '--model', 'model-b2')
        self.assertEqual(code, 1, ('an override may pass only what the list leaves', refused))

    def test_an_excluded_harness_and_a_harness_whose_models_are_all_excluded_are_left_off(self):
        for name, extra, left in (
                ('the harness', ['--exclude-harness', 'harness-b'], 'harness-a'),
                ('its models', ['--exclude-model', 'model-b1', '--exclude-model', 'model-b2'], 'harness-a')):
            with self.subTest(case=name):
                self.jev.seen.clear()
                code, out = self.run_decide('roster-two.yaml', member='m96', extra=self.reachable(
                    'reachable-two.json') + extra)
                self.assertEqual(code, 0, out)
                self.assertEqual(out['harness']['pass'], left)
                self.assertEqual(out['harness']['reachable'], [left])
                self.assertFalse([b for b in self.jev.seen if list(b['questions']) == ['harness']])

    def test_likeness_a_failed_request_never_passes_the_parent_s_own_where_the_condition_excludes_it(self):
        self.jev.fail_qids.add('harness')
        code, out = self.run_decide('roster-two.yaml', member='m97', extra=self.reachable(
            'reachable-two.json') + ['--exclude-harness', 'harness-p'])
        self.assertEqual(code, 3, out)
        self.assertNotEqual(out['harness']['pass'], 'harness-p')
        self.assertTrue(out['harness']['pass'].startswith('unrecorded ('), out['harness'])
        self.assertIn('independence condition', out['harness']['pass'])
        record = self.d(out, 'd6-harness')
        self.assertEqual(record['lane'], 'reasoned')
        self.assertEqual(record['definition_version'], 1)
        data = self.pending(member='m97')
        self.assertTrue(data['harness_assigned']['value'].startswith('unrecorded ('))
        self.check_schema(data)
        code, out = self.override_value('m97', 'd6-harness', '--harness', 'harness-p')
        self.assertEqual(code, 1, out)
        code, out = self.override_value('m97', 'd6-harness', '--harness', 'harness-a')
        self.assertEqual(code, 0, out)

    def test_likeness_a_condition_that_leaves_nothing_to_assign_is_refused_before_anything_is_asked(self):
        for name, extra in (
                ('no list, the parent\'s model barred', ['--parent-harness', 'harness-p', '--parent-model', 'model-p',
                                                         '--exclude-model', 'model-p']),
                ('every listed harness barred', self.reachable('reachable-two.json')
                 + ['--exclude-harness', 'harness-a', '--exclude-harness', 'harness-b'])):
            with self.subTest(case=name):
                code, out = self.run_decide('roster-two.yaml', member='m98', extra=extra)
                self.assertEqual(code, 1, out)
                self.assertFalse(self.pending_path(member='m98').exists())
        self.assertEqual(self.jev.seen, [])


if __name__ == '__main__':
    unittest.main()
