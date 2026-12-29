"""Tests for brief.py: a member's brief, written with its front matter, the opening instruction, the task, the write
set and the return skill's instruction, and stopped by any path that does not resolve, the memory index's aside.

The ledger folder's config.json names the front matter keys (under `meta.`), a kind map and the return check's settings,
so the brief is written at the keys the capture reads. The brief-on-the-record cases are run through the ledger skill's
own capture, on a PreToolUse payload naming the brief, so the test shows what the record makes of the brief. Every
ledger folder and repository is a temporary folder, proved so before anything runs.

Run from the skill's folder:  python3 -m unittest discover -s tests
"""

import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
SCRIPTS = HERE.parent / 'skill' / 'scripts'
SCRIPT = SCRIPTS / 'brief.py'
FIXTURES = HERE / 'fixtures'
BRIEF_FIXTURES = FIXTURES / 'brief'
sys.path.insert(0, str(SCRIPTS))
import brief as briefs  # noqa: E402  The ledger and return skills, found as the scripts find them, wherever they sit.
LEDGER_SCRIPTS = briefs.common.ledger_scripts(variable=None)
CAPTURE = LEDGER_SCRIPTS / 'capture_claude_code.py'
INSTRUCTION = briefs.common.return_scripts().parent / 'references' / 'brief-instruction.md'
SESSION = '0e0e0e0e-1111-4222-8333-555555555555'
PERSONA = BRIEF_FIXTURES / 'personas' / 'builder' / 'builder.md'
SPEC = BRIEF_FIXTURES / 'spec.md'  # a stand-in specification for --source
PLACEHOLDERS = ('<absolute path>', '<validator>', '<kinds>', '<probability>', '<line>', '<version>', '<model>',
                '<effort>')
# A stand-in front-matter validator that, like the one the brief_frontmatter setting serves, fails a file whose front
# matter carries no `type`.
VALIDATOR = FIXTURES / 'validator.py'

sys.path.insert(0, str(LEDGER_SCRIPTS))
import capture_claude_code as capture  # noqa: E402


def clean_env():
    env = dict(os.environ)
    for name in ('SUBAGENT_LEDGER_DIR', 'SUBAGENT_LEDGER_SCRIPTS'):
        env.pop(name, None)
    return env


def instruction_block():
    lines = INSTRUCTION.read_text(encoding='utf-8').splitlines()
    start = lines.index('## The instruction')
    begin = next(i for i in range(start, len(lines)) if lines[i].startswith('```'))
    end = next(i for i in range(begin + 1, len(lines)) if lines[i].startswith('```'))
    return '\n'.join(lines[begin + 1:end])


class BriefTests(unittest.TestCase):

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.ledger = self.tmp / 'ledger'
        shutil.copytree(str(BRIEF_FIXTURES / 'ledger'), str(self.ledger))
        self.repo = self.tmp / 'repo'
        self.repo.mkdir()
        subprocess.run(['git', 'init', '-q', str(self.repo)], check=True)
        for path in (self.ledger, self.repo):
            # Where every write lands, proved before anything runs: inside this test's own temporary folder.
            self.assertTrue(str(path.resolve()).startswith(str(Path(tempfile.gettempdir()).resolve())))

    def tearDown(self):
        shutil.rmtree(str(self.tmp), ignore_errors=True)

    def task(self, name):
        text = (BRIEF_FIXTURES / name).read_text(encoding='utf-8').replace('@FIXTURES@', str(FIXTURES))
        path = self.tmp / name
        path.write_text(text, encoding='utf-8')
        return path

    def write(self, out=None, member='m1', attempt='1', persona='builder', persona_file=PERSONA, kind='build',
              task_id='2026-01-15-report-refresh', body='task-plain.md', write_set=('src/export.py', 'tests/'),
              repository=None, pending=None, ledger=None, session=None, env=None, sources=(), more=()):
        out = out or self.tmp / 'briefs' / ('%s-%s.md' % (member, attempt))
        arguments = ['--out', str(out), '--member', member, '--attempt', attempt, '--persona', persona,
                     '--persona-file', str(persona_file), '--kind', kind, '--task', task_id,
                     '--ledger', str(ledger or self.ledger)]
        if body is not None:
            arguments += ['--body', str(self.task(body))]
        for source in sources:
            arguments += ['--source', source]
        for path in write_set:
            arguments += ['--write-set', path]
        if write_set != ('none',):
            arguments += ['--repository', str(repository or self.repo)]
        if pending:
            arguments += ['--pending', str(BRIEF_FIXTURES / pending)]
        if session:
            arguments += ['--session', session]
        arguments += list(more)
        done = subprocess.run([sys.executable, str(SCRIPT)] + arguments, capture_output=True, text=True,
                              env=env or clean_env(), timeout=60)
        try:
            result = json.loads(done.stdout)
        except ValueError:
            self.fail('no JSON on stdout (exit %s): %s %s' % (done.returncode, done.stdout, done.stderr))
        return done.returncode, result, out

    def dispatch_record(self, prompt):
        payload = {'session_id': SESSION, 'hook_event_name': 'PreToolUse', 'tool_name': 'Agent',
                   'tool_use_id': 'toolu_brief_1', 'cwd': str(self.repo),
                   'tool_input': {'prompt': prompt, 'description': 'a member'}}
        done = subprocess.run([sys.executable, str(CAPTURE), 'PreToolUse', '--ledger', str(self.ledger)],
                              input=json.dumps(payload), capture_output=True, text=True, env=clean_env(), timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr)
        rows = [json.loads(line) for line in (self.ledger / ('%s.jsonl' % SESSION)).read_text(
            encoding='utf-8').splitlines() if line.strip()]
        found = [row for row in rows if row.get('record') == 'dispatch']
        self.assertEqual(len(found), 1, rows)
        return found[0]

    # -- What the brief holds -----------------------------------------------------------------------------------------

    def test_a_brief_carries_its_front_matter_at_the_ledger_s_keys(self):
        code, out, path = self.write()
        self.assertEqual(code, 0, out)
        text = path.read_text(encoding='utf-8')
        meta = capture.frontmatter(text)['meta']
        self.assertEqual(meta, {'persona': 'builder', 'kind': 'making', 'task': '2026-01-15-report-refresh',
                                'member': 'm1', 'attempt': '1'})
        self.assertEqual(out['brief'], str(path))

    def test_the_body_opens_with_the_persona_file_and_memory_index_by_absolute_path(self):
        code, out, path = self.write()
        self.assertEqual(code, 0, out)
        body = text_after_front_matter(path.read_text(encoding='utf-8'))
        first = body.split('\n\n')[0]
        self.assertTrue(first.startswith('Before your first act, read your persona\'s file'), first)
        self.assertIn('`%s`' % PERSONA, first)
        self.assertIn('`%s`' % (PERSONA.parent / 'index.md'), first)

    def test_the_task_then_the_write_set_then_the_instruction_word_for_word(self):
        code, out, path = self.write()
        self.assertEqual(code, 0, out)
        text = path.read_text(encoding='utf-8')
        self.assertIn('as the settled design in `%s/input-present.txt` says' % FIXTURES, text)
        self.assertEqual(capture.write_set_of(text), ['src/export.py', 'tests/'])
        filled = instruction_block().replace('<validator>', '`python3 /opt/checker/validate.py`').replace(
            '<kinds>', 'Markdown (`docs/*.md`, `notes/*.md`)')
        self.assertTrue(text.rstrip('\n').endswith(filled), text[-600:])
        self.assertLess(text.index('## Write set'), text.index('## What your work is checked for'))
        self.assertLess(text.index('settled design'), text.index('## Write set'))
        for placeholder in PLACEHOLDERS:
            self.assertNotIn(placeholder, text)

    def test_a_read_only_member_s_write_set_reads_none(self):
        code, out, path = self.write(write_set=('none',))
        self.assertEqual(code, 0, out)
        self.assertEqual(capture.write_set_of(path.read_text(encoding='utf-8')), ['none'])
        self.assertFalse(capture.is_writer(path.read_text(encoding='utf-8')))

    def test_below_the_line_the_body_says_so_with_the_probability_and_line(self):
        code, out, path = self.write(pending='pending-below-line.json')
        self.assertEqual(code, 0, out)
        text = path.read_text(encoding='utf-8')
        self.assertIn('No persona was found adequate for this part. You were the closest, at 0.1 against a line '
                      'of 0.5\n(definition version 0).', text)
        self.assertLess(text.index('No persona was found adequate'), text.index('## Write set'))
        self.assertEqual(out['below_line'], {'probability': 0.1, 'line': 0.5, 'line_version': 0})

    def test_an_adequate_part_carries_no_below_the_line_sentence(self):
        code, out, path = self.write()
        self.assertEqual(code, 0, out)
        self.assertNotIn('No persona was found adequate', path.read_text(encoding='utf-8'))
        self.assertIsNone(out['below_line'])

    def test_the_assigned_model_and_effort_are_stated_before_the_write_set(self):
        code, out, path = self.write(more=('--model', 'opus', '--effort', 'high'))
        self.assertEqual(code, 0, out)
        text = path.read_text(encoding='utf-8')
        self.assertIn('You run on opus at high effort, as the triage assigned them.', text)
        self.assertLess(text.index('You run on opus'), text.index('## Write set'))
        self.assertEqual(out['assigned'], {'model': 'opus', 'effort': 'high'})
        for placeholder in PLACEHOLDERS:
            self.assertNotIn(placeholder, text)

    def test_a_model_with_no_effort_or_an_effort_with_no_model_is_refused_and_nothing_written(self):
        for more in (('--model', 'opus'), ('--effort', 'high'), ('--model', 'opus', '--effort', ' ')):
            with self.subTest(more=more):
                code, out, path = self.write(out=self.tmp / 'briefs' / ('m-%d.md' % len(more[1])), more=more)
                self.assertEqual(code, 1, out)
                self.assertRegex(out.get('error', ''), 'give --model and --effort together|model is empty|'
                                 'effort is empty')
                self.assertFalse(path.exists())

    def test_control_with_neither_the_brief_states_no_assigned_settings(self):
        code, out, path = self.write()
        self.assertEqual(code, 0, out)
        self.assertNotIn('You run on', path.read_text(encoding='utf-8'))
        self.assertIsNone(out['assigned'])

    # -- The brief on the record --------------------------------------------------------------------------------------

    def test_the_brief_named_first_gives_the_record_its_member_and_attempt(self):
        code, out, path = self.write()
        self.assertEqual(code, 0, out)
        record = self.dispatch_record('Read %s and do what it says. Your persona file is %s.' % (path, PERSONA))
        self.assertEqual(record['member'], 'm1')
        self.assertEqual(record['attempt'], 1)
        self.assertEqual(record['persona-name'], 'builder')
        self.assertEqual(record['act_kind'], 'build')
        self.assertEqual(record['task'], '2026-01-15-report-refresh')

    def test_likeness_the_persona_file_named_before_the_brief_is_read_as_untriaged(self):
        code, out, path = self.write()
        self.assertEqual(code, 0, out)
        record = self.dispatch_record('Your persona file is %s. Read %s and do what it says.' % (PERSONA, path))
        self.assertEqual(record['member'], 'unrecorded (the first file the prompt names is not a brief: %s)'
                         % PERSONA)
        self.assertIn('kinds_read_from', record['harness_payload'])

    def test_empty_a_prompt_naming_no_file_records_member_unrecorded(self):
        record = self.dispatch_record('Add a dry-run flag to the export script.')
        self.assertEqual(record['member'], 'unrecorded (the prompt names no file)')

    # -- A path that does not resolve stops the brief ----------------------------------------------------------------

    def assert_stopped(self, code, out, path, words):
        self.assertEqual(code, 1, out)
        self.assertIn(words, out['error'])
        self.assertFalse(Path(path).exists())

    def test_v2_control_a_persona_file_that_does_not_resolve_stops_the_brief(self):
        missing = BRIEF_FIXTURES / 'personas' / 'ghost' / 'ghost.md'
        code, out, path = self.write(persona_file=missing)
        self.assert_stopped(code, out, path, str(missing))

    # -- The memory index, at the path the setting memory_index names (amendment 3) -----------------------------------

    def setting(self, **values):
        config = json.loads((self.ledger / 'config.json').read_text(encoding='utf-8'))
        config.update(values)
        (self.ledger / 'config.json').write_text(json.dumps(config), encoding='utf-8')

    def persona_folder(self, *memory):
        """A persona file in a folder of its own, beside the memory files named, each relative to the folder."""
        folder = self.tmp / 'personas' / 'scribe'
        folder.mkdir(parents=True)
        (folder / 'scribe.md').write_text('The scribe.\n', encoding='utf-8')
        for name in memory:
            (folder / name).parent.mkdir(parents=True, exist_ok=True)
            (folder / name).write_text('A memory file.\n', encoding='utf-8')
        return folder / 'scribe.md'

    def opening(self, path):
        return text_after_front_matter(path.read_text(encoding='utf-8')).split('\n\n')[0]

    def test_memory_index_unset_the_brief_names_index_md_in_the_persona_file_s_folder(self):
        persona = self.persona_folder('index.md', 'memory/standing-rules.md')
        code, out, path = self.write(persona='scribe', persona_file=persona)
        self.assertEqual(code, 0, out)
        self.assertEqual(out['memory_index'], str(persona.parent / 'index.md'))
        self.assertIn('`%s`' % (persona.parent / 'index.md'), self.opening(path))

    def test_memory_index_set_the_brief_names_the_file_at_that_path_and_not_index_md(self):
        self.setting(memory_index='memory/standing-rules.md')
        persona = self.persona_folder('index.md', 'memory/standing-rules.md')
        code, out, path = self.write(persona='scribe', persona_file=persona)
        self.assertEqual(code, 0, out)
        index = persona.parent / 'memory' / 'standing-rules.md'
        self.assertEqual(out['memory_index'], str(index))
        self.assertIn('`%s`' % index, self.opening(path))
        self.assertNotIn('`%s`' % (persona.parent / 'index.md'), self.opening(path))

    def test_memory_index_where_no_file_stands_the_brief_names_none_says_so_and_goes_out(self):
        self.setting(memory_index='memory/standing-rules.md')
        persona = self.persona_folder('index.md')
        code, out, path = self.write(persona='scribe', persona_file=persona)
        self.assertEqual(code, 0, out)
        self.assertIsNone(out['memory_index'])
        missing = persona.parent / 'memory' / 'standing-rules.md'
        self.assertEqual(out['no_memory_index'], str(missing))
        opening = self.opening(path)
        self.assertIn('`%s`' % persona, opening)
        self.assertIn('no memory index', opening.lower())
        self.assertIn(str(missing), opening)
        self.assertNotIn('`%s`' % (persona.parent / 'index.md'), opening)

    def test_memory_index_unset_and_no_index_md_the_brief_names_none_and_goes_out(self):
        orphan = BRIEF_FIXTURES / 'personas' / 'orphan' / 'orphan.md'
        code, out, path = self.write(persona='orphan', persona_file=orphan)
        self.assertEqual(code, 0, out)
        self.assertIsNone(out['memory_index'])
        self.assertIn('no memory index', self.opening(path).lower())

    def test_no_memory_index_and_no_part_naming_the_sentence_the_brief_cannot_run(self):
        """The sentence for no memory index has one home, the part 'No memory index' of references/brief-format.md.
        Where that part is missing, the installed reference is incomplete, as where 'The opening instruction' is
        missing: the writer cannot run, exits 2 with the reason and writes nothing. It holds no wording of its own to
        fall back on. The writer runs here in this process, with the reference it reads replaced by a copy that lacks
        only that part."""
        label = '**%s.**' % briefs.NO_INDEX_LABEL
        held = briefs.FORMAT.read_text(encoding='utf-8')
        self.assertEqual(held.count(label), 1, 'the reference holds the part once, so the copy lacks only it')
        lacking = self.tmp / 'brief-format.md'
        lacking.write_text(held.replace(label, '**Without an index.**'), encoding='utf-8')
        orphan = BRIEF_FIXTURES / 'personas' / 'orphan' / 'orphan.md'
        out = self.tmp / 'briefs' / 'm1-1.md'
        arguments = ['--out', str(out), '--member', 'm1', '--attempt', '1', '--persona', 'orphan',
                     '--persona-file', str(orphan), '--kind', 'build', '--task', '2026-01-15-report-refresh',
                     '--body', str(self.task('task-plain.md')), '--ledger', str(self.ledger),
                     '--write-set', 'none']
        env = clean_env()
        env.pop('CLAUDE_CODE_SESSION_ID', None)
        printed = io.StringIO()
        with mock.patch.object(briefs, 'FORMAT', lacking), mock.patch.dict(os.environ, env, clear=True), \
                contextlib.redirect_stdout(printed):
            code = briefs.main(arguments)
        result = json.loads(printed.getvalue())
        self.assertEqual(code, 2, result)
        self.assertIn(repr(briefs.NO_INDEX_LABEL), result['error'])
        self.assertIn(str(lacking), result['error'])
        self.assertFalse(out.exists())

    # -- What counts as a path the task names (dry run 21) ------------------------------------------------------------

    def body(self, text):
        path = self.tmp / 'body.md'
        path.write_text(text, encoding='utf-8')
        return path.name

    def test_a_pattern_of_paths_joined_by_bars_is_no_path(self):
        code, out, path = self.write_text_body(self.body(
            'Run `grep -rn -E "/nowhere-a/|/nowhere-b/|nowhere-c"` over the folders.\n'))
        self.assertEqual(code, 0, out)
        self.assertEqual(out['inputs'], [])
        present = FIXTURES / 'input-present.txt'
        code, out, path = self.write_text_body(self.body('Compare `%s|%s` by hand.\n' % (present, present)),
                                               member='m2')
        self.assertEqual(code, 0, out)
        self.assertEqual(out['inputs'], [str(present)])

    def test_a_path_in_quotation_marks_is_quoted_text_not_an_input(self):
        code, out, path = self.write_text_body(self.body(
            "Match any of '/nowhere-a/x', \"/nowhere-b/y\" and ‘/nowhere-c/z’ in the logs.\n"))
        self.assertEqual(code, 0, out)
        self.assertEqual(out['inputs'], [])

    def test_likeness_a_path_in_a_code_span_or_plain_text_is_still_an_input(self):
        present = FIXTURES / 'input-present.txt'
        code, out, path = self.write_text_body(self.body('Read `%s`, then %s again.\n' % (present, present)))
        self.assertEqual(code, 0, out)
        self.assertEqual(out['inputs'], [str(present)])
        code, out, path = self.write_text_body(self.body('Read %s/nowhere.txt first.\n' % FIXTURES), member='m2')
        self.assert_stopped(code, out, path, str(FIXTURES / 'nowhere.txt'))

    def write_text_body(self, name, member='m1'):
        """write(), with a body file already in the temporary folder."""
        out = self.tmp / 'briefs' / ('%s-1.md' % member)
        arguments = ['--out', str(out), '--member', member, '--attempt', '1', '--persona', 'builder',
                     '--persona-file', str(PERSONA), '--kind', 'build', '--task', 'a-task', '--body',
                     str(self.tmp / name), '--ledger', str(self.ledger), '--write-set', 'none']
        done = subprocess.run([sys.executable, str(SCRIPT)] + arguments, capture_output=True, text=True,
                              env=clean_env(), timeout=60)
        return done.returncode, json.loads(done.stdout), out

    # -- The member's pending file, read with or without --pending (dry run 20, P10) -------------------------------

    def pending_in_ledger(self, fixture, member='m1', attempt='1'):
        folder = self.ledger / '.pending' / SESSION
        folder.mkdir(parents=True, exist_ok=True)
        shutil.copy2(str(BRIEF_FIXTURES / fixture), str(folder / ('triage-%s-%s.json' % (member, attempt))))

    def test_without_pending_the_member_s_pending_file_is_found_by_the_session_and_another_persona_refused(self):
        self.pending_in_ledger('pending-other-persona.json')
        code, out, path = self.write(session=SESSION)
        self.assert_stopped(code, out, path, 'names the persona cataloguer')

    def test_without_pending_or_session_the_session_is_the_harness_s_and_another_persona_refused(self):
        self.pending_in_ledger('pending-other-persona.json')
        env = dict(clean_env(), CLAUDE_CODE_SESSION_ID=SESSION)
        code, out, path = self.write(env=env)
        self.assert_stopped(code, out, path, 'names the persona cataloguer')

    def test_likeness_without_pending_and_with_no_pending_file_for_the_member_the_brief_is_written(self):
        self.pending_in_ledger('pending-other-persona.json', member='m2')
        code, out, path = self.write(session=SESSION)
        self.assertEqual(code, 0, out)

    # -- A member sent with no persona, by override (dry run 18, 18.4) ---------------------------------------------

    def pending_data(self, data, member='m1'):
        folder = self.ledger / '.pending' / SESSION
        folder.mkdir(parents=True, exist_ok=True)
        (folder / ('triage-%s-1.json' % member)).write_text(json.dumps(data), encoding='utf-8')

    def no_persona(self, then=None):
        at = '2026-01-01T00:00:02.000Z'
        entries = [{'decision': 'no-persona', 'decision_persona': 'unrecorded (no d3-figure record)',
                    'reason': 'a read-only search', 'at': at}] + ([then] if then else [])
        return {'kind': {'value': 'build', 'stamped_at': at}, 'overrides': {'value': entries, 'stamped_at': at},
                'chosen_by': {'value': 'the dispatching agent', 'stamped_at': at}}

    def test_a_member_sent_with_no_persona_by_override_takes_no_brief_naming_a_persona(self):
        self.pending_data(self.no_persona())
        code, out, path = self.write(session=SESSION)
        self.assert_stopped(code, out, path, 'no persona')

    def test_control_the_model_and_level_a_no_persona_override_records_change_nothing_here(self):
        data = self.no_persona()
        data['overrides']['value'][0].update(model_passed='model-a1', level_passed='medium')
        self.pending_data(data)
        code, out, path = self.write(session=SESSION)
        self.assert_stopped(code, out, path, 'no persona')
        data['overrides']['value'].append({'decision': 'd3-figure', 'persona_chosen': 'builder', 'reason': 'r',
                                           'at': '2026-01-01T00:00:03.000Z'})
        data['triage_persona'] = {'value': 'builder', 'stamped_at': '2026-01-01T00:00:03.000Z'}
        self.pending_data(data)
        code, out, path = self.write(session=SESSION)
        self.assertEqual(code, 0, out)

    def test_likeness_a_persona_override_after_the_no_persona_one_takes_its_brief(self):
        data = self.no_persona(then={'decision': 'd3-figure', 'persona_chosen': 'builder', 'reason': 'r',
                                     'at': '2026-01-01T00:00:03.000Z'})
        data['triage_persona'] = {'value': 'builder', 'stamped_at': '2026-01-01T00:00:03.000Z'}
        self.pending_data(data)
        code, out, path = self.write(session=SESSION)
        self.assertEqual(code, 0, out)

    def test_likeness_a_failed_triage_with_no_persona_and_no_override_takes_the_parent_s_persona(self):
        self.pending_data({'kind': {'value': 'build', 'stamped_at': '2026-01-01T00:00:00.000Z'},
                           'triage_failure': {'value': 'persona decision: Jev failed', 'stamped_at':
                                              '2026-01-01T00:00:00.000Z'}})
        code, out, path = self.write(session=SESSION)
        self.assertEqual(code, 0, out)

    def test_an_input_that_does_not_resolve_stops_the_brief(self):
        code, out, path = self.write(body='task-missing-input.md')
        self.assert_stopped(code, out, path, str(FIXTURES / 'input-missing.txt'))

    def test_dry_run_17_h4_a_quoted_slash_command_is_no_missing_path(self):
        code, out, path = self.write(body='task-slash-command.md')
        self.assertEqual(code, 0, out)
        text = path.read_text(encoding='utf-8')
        self.assertIn('`/dry-run`', text)
        self.assertIn('`/subagent-triage`', text)
        self.assertEqual(out['inputs'], [str(FIXTURES / 'input-present.txt')])

    def test_dry_run_17_h4_likeness_a_missing_input_path_is_still_refused(self):
        code, out, path = self.write(body='task-missing-input.md')
        self.assertEqual(code, 1, out)
        self.assertIn('input-missing.txt', out['error'])
        self.assertFalse(path.exists())

    def test_a_repository_that_does_not_exist_stops_the_brief(self):
        code, out, path = self.write(repository=self.tmp / 'no-such-repo')
        self.assert_stopped(code, out, path, str(self.tmp / 'no-such-repo'))

    def test_a_write_set_file_to_be_created_need_not_exist(self):
        code, out, path = self.write(write_set=('src/new_module.py',))
        self.assertEqual(code, 0, out)

    # -- The task quoted from its source (--source) -------------------------------------------------------------------

    def test_a_named_section_is_quoted_whole_under_its_path_and_heading_before_the_body(self):
        code, out, path = self.write(sources=('%s#Part A: the code' % SPEC,))
        self.assertEqual(code, 0, out)
        text = path.read_text(encoding='utf-8')
        quoted = ('Quoted from `%s`, the section `Part A: the code`:\n\n'
                  '> ## Part A: the code\n>\n'
                  '> 1. `export.py` takes `--dry`: it prints each file it would write and writes none.\n>\n'
                  '> ```text\n> ## Not a heading: a line in a fenced block\n> ```\n>\n'
                  '> ### Tests\n>\n'
                  '> A run with `--dry` leaves the output folder as it was.\n\n' % SPEC)
        self.assertIn(quoted, text)
        self.assertNotIn('Part B', text)
        self.assertLess(text.index(quoted), text.index('as the settled design in'))
        self.assertEqual(out['sources'], [{'path': str(SPEC), 'section': 'Part A: the code', 'lines': 11}])
        self.assertEqual(capture.write_set_of(text), ['src/export.py', 'tests/'])

    def test_sources_are_quoted_in_the_order_given_and_need_no_body(self):
        code, out, path = self.write(body=None, sources=('%s#Part B: the prose' % SPEC, '%s#Scope' % SPEC))
        self.assertEqual(code, 0, out)
        text = path.read_text(encoding='utf-8')
        self.assertLess(text.index('> ## Part B: the prose'), text.index('> ## Scope'))
        self.assertNotIn('settled design', text)

    def test_a_source_file_that_does_not_exist_is_refused_writing_nothing(self):
        missing = BRIEF_FIXTURES / 'no-such-spec.md'
        code, out, path = self.write(sources=('%s#Scope' % missing,))
        self.assert_stopped(code, out, path, 'the source file %s does not exist' % missing)

    def test_a_section_the_source_does_not_hold_is_refused_writing_nothing(self):
        code, out, path = self.write(sources=('%s#Part C: the release' % SPEC,))
        self.assert_stopped(code, out, path, "holds no section headed 'Part C: the release'")

    def test_likeness_a_line_in_a_fenced_block_or_the_front_matter_is_no_section(self):
        for section in ('Not a heading: a line in a fenced block',
                        'A comment in the front matter, which is no heading.'):
            with self.subTest(section=section):
                code, out, path = self.write(sources=('%s#%s' % (SPEC, section),),
                                             out=self.tmp / 'briefs' / ('%d.md' % len(section)))
                self.assert_stopped(code, out, path, 'holds no section headed')

    def test_a_heading_that_stands_twice_is_refused_writing_nothing(self):
        code, out, path = self.write(sources=('%s#Notes' % SPEC,))
        self.assert_stopped(code, out, path, "holds 2 sections headed 'Notes'")

    def test_neither_body_nor_source_is_refused(self):
        code, out, path = self.write(body=None)
        self.assert_stopped(code, out, path, 'give --body, --source or both')

    # -- What the brief refuses ---------------------------------------------------------------------------------------

    def test_a_write_set_path_from_the_main_checkout_is_refused(self):
        code, out, path = self.write(write_set=(str(self.repo / 'src' / 'export.py'),))
        self.assert_stopped(code, out, path, 'relative to the repository')

    def test_a_write_set_path_leaving_the_repository_is_refused(self):
        code, out, path = self.write(write_set=('../elsewhere/export.py',))
        self.assert_stopped(code, out, path, 'leaves the repository')

    def test_a_task_holding_its_own_write_set_section_is_refused(self):
        code, out, path = self.write(body='task-with-write-set.md')
        self.assert_stopped(code, out, path, '## Write set')

    def test_an_unknown_kind_is_refused(self):
        code, out, path = self.write(kind='poetry')
        self.assert_stopped(code, out, path, 'poetry')

    def test_a_member_id_the_pending_file_name_would_change_is_refused(self):
        code, out, path = self.write(member='m/1', out=self.tmp / 'briefs' / 'odd.md')
        self.assert_stopped(code, out, path, 'm/1')

    def test_a_pending_file_naming_another_persona_is_refused(self):
        code, out, path = self.write(pending='pending-other-persona.json')
        self.assert_stopped(code, out, path, 'cataloguer')

    def test_an_existing_brief_is_never_overwritten(self):
        code, out, path = self.write()
        self.assertEqual(code, 0, out)
        before = path.read_text(encoding='utf-8')
        code, out, _ = self.write(out=path)
        self.assertEqual(code, 1, out)
        self.assertIn('already exists', out['error'])
        self.assertEqual(path.read_text(encoding='utf-8'), before)

    def test_settings_naming_no_validator_stop_the_brief(self):
        bare = self.tmp / 'bare-ledger'
        bare.mkdir()
        code, out, path = self.write(ledger=bare)
        self.assert_stopped(code, out, path, 'validator')

    # -- Fixed front-matter fields (config.json's brief_frontmatter) ---------------------------------------------------

    def settings(self, **extra):
        path = self.ledger / 'config.json'
        config = json.loads(path.read_text(encoding='utf-8'))
        config.update(extra)
        path.write_text(json.dumps(config), encoding='utf-8')

    def test_the_fixed_fields_come_first_and_the_capture_s_stand_as_before(self):
        self.settings(brief_frontmatter={'type': 'commission', 'meta.owner': 'lead', 'version': 2})
        code, out, path = self.write()
        self.assertEqual(code, 0, out)
        text = path.read_text(encoding='utf-8')
        self.assertTrue(text.startswith('---\ntype: commission\nmeta:\n  owner: lead\n'), text[:120])
        front = capture.frontmatter(text)
        self.assertEqual((front['type'], front['version']), ('commission', '2'))
        self.assertEqual(front['meta'], {'owner': 'lead', 'persona': 'builder', 'kind': 'making',
                                         'task': '2026-01-15-report-refresh', 'member': 'm1', 'attempt': '1'})
        self.assertEqual(out['front_matter']['type'], 'commission')

    def test_empty_no_setting_or_an_empty_one_writes_no_field_beyond_the_capture_s(self):
        code, out, path = self.write(out=self.tmp / 'briefs' / 'unset.md')
        self.assertEqual(code, 0, out)
        unset = path.read_text(encoding='utf-8')
        self.assertEqual(list(capture.frontmatter(unset)), ['meta'])
        self.settings(brief_frontmatter={})
        code, out, path = self.write(out=self.tmp / 'briefs' / 'empty.md')
        self.assertEqual(code, 0, out)
        self.assertEqual(path.read_text(encoding='utf-8'), unset)

    def test_likeness_a_setting_that_is_no_object_of_one_line_values_stops_the_brief(self):
        for given, word in (('type: commission', 'not an object'), ({'type': ['commission']}, 'string on one line'),
                            ({'type': True}, 'string on one line'), ({'type': 'two\nlines'}, 'string on one line'),
                            ({'': 'x'}, 'names no front matter field'), ({'a..b': 'x'}, 'names no front matter field')):
            with self.subTest(given=given):
                self.settings(brief_frontmatter=given)
                code, out, path = self.write()
                self.assert_stopped(code, out, path, word)

    def test_likeness_a_fixed_key_clashing_with_a_capture_key_stops_the_brief(self):
        for key in ('meta.member', 'meta', 'meta.persona.name'):
            with self.subTest(key=key):
                self.settings(brief_frontmatter={key: 'x'})
                code, out, path = self.write()
                self.assert_stopped(code, out, path, 'clashes')

    def test_with_the_setting_a_brief_passes_a_validator_requiring_type_and_without_it_fails(self):
        def validate(path):
            return subprocess.run([sys.executable, str(VALIDATOR), str(path)], capture_output=True,
                                  text=True, env=clean_env(), timeout=60)
        code, out, without = self.write(out=self.tmp / 'briefs' / 'without.md')
        self.assertEqual(code, 0, out)
        done = validate(without)
        self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
        self.assertIn("Missing required field: 'type'", done.stdout + done.stderr)
        self.settings(brief_frontmatter={'type': 'commission'})
        code, out, with_it = self.write(out=self.tmp / 'briefs' / 'with.md')
        self.assertEqual(code, 0, out)
        done = validate(with_it)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn('1 pass, 0 fail', done.stdout + done.stderr)


def text_after_front_matter(text):
    end = text.find('\n---', 3)
    return text[end + 4:].lstrip('\n')


class PartsByName(unittest.TestCase):
    """The brief writer finds each part of references/brief-format.md by its name, whether the reference numbers it or
    not and marks it as a bold label or a heading, so the reference can name its parts without numbers."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, str(self.tmp), True)

    def block(self, line, label):
        path = self.tmp / 'format.md'
        path.write_text('# The brief\n\nSome prose.\n\n%s\n\n```markdown\nThe part\'s words.\n```\n' % line,
                        encoding='utf-8')
        return briefs.fenced_block(path, label)

    def test_each_part_is_found_by_its_name_numbered_or_not_label_or_heading(self):
        for label, name in ((briefs.OPENING_LABEL, 'The opening instruction'), (briefs.BELOW_LABEL, 'Below the line')):
            for line in ('**1. %s.** As the reference numbers it today.' % name, '**%s.** Named alone.' % name,
                         '### %s' % name, '## 3. %s, where it applies' % name):
                with self.subTest(line=line):
                    self.assertEqual(self.block(line, label), "The part's words.")

    def test_likeness_a_part_of_another_name_or_a_line_of_prose_is_not_taken(self):
        for line in ('**1. The opening words.**', 'The opening instruction comes first, in prose.'):
            with self.subTest(line=line):
                with self.assertRaises(briefs.common.CannotRun):
                    self.block(line, briefs.OPENING_LABEL)


if __name__ == '__main__':
    unittest.main()
