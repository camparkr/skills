"""Tests for the installers, `setup.sh` and `setup.ps1`, and the checks they share, `skill/scripts/install_check.py`.

`setup.sh` runs from a scratch copy of the repository: this skill's folder with a stand-in SKILL.md, and, unless a case
leaves it out, a copy of subagent-ledger's scripts beside it, as the repository holds them. HOME is a scratch folder
holding each harness's folder, or OpenCode's alone, so nothing is written outside the scratch tree. The cases check
that the installer states the install order and stops, changing nothing, when subagent-ledger cannot be found; links
the skill into each harness (and OpenCode's plugin) and writes no settings file; prints the hook entries for the user
to add; prints, per harness and install state, which failures the hook captures, which come from subagent-ledger's
ledger and which the agent writes, exactly as `owners.json` holds them, each class the agent writes with its meaning
beside it; and is safe to run twice, as a dry run and to uninstall.

No PowerShell runs here, so `setup.ps1` is read, not run: it must use the same shared checks, name the same hook
events and write no settings file. A Windows run is a release check.

Run: python3 -m unittest tests.test_setup -v   (from the agent-ethics folder)
"""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
from ledger_scripts import LEDGER_SCRIPTS  # noqa: E402

ROOT = HERE.parent
SETUP = ROOT / 'setup.sh'
SETUP_PS1 = ROOT / 'setup.ps1'
SCRIPTS = ROOT / 'skill' / 'scripts'
OWNERS = json.loads((SCRIPTS / 'owners.json').read_text(encoding='utf-8'))
EVENTS = ['SessionStart', 'PostToolUse', 'PostToolUseFailure', 'SubagentStop']
HARNESS_NAMES = {'claude-code': 'Claude Code', 'codex': 'Codex', 'opencode': 'OpenCode'}
WRITER_WORDS = {'hook': 'by the hook', 'ledger': "from subagent-ledger's ledger", 'agent': 'by the agent'}
STATE_WORDS = {'ledger_hooks_present': "with subagent-ledger's hooks installed",
               'ledger_hooks_absent': "without subagent-ledger's hooks"}


def owners_list(harness, state):
    """{writer: [(class, signal), ...]} for one harness and install state, in owners.json's order."""
    out = {}
    for row in OWNERS['rows']:
        if row['harness'] == harness and row['install_state'] == state:
            out.setdefault(row['writer'], []).append((row['class'], row['signal']))
    return out


def lines_beneath(out, heading):
    """The lines indented under the one line that reads as the heading, each stripped."""
    lines = out.splitlines()
    (at,) = [n for n, line in enumerate(lines) if line.strip() == heading]
    indent = len(lines[at]) - len(lines[at].lstrip())
    found = []
    for line in lines[at + 1:]:
        if len(line) - len(line.lstrip()) <= indent:
            break
        found.append(line.strip())
    return found


class World(unittest.TestCase):

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix='agent-ethics-setup-')).resolve()
        self.addCleanup(shutil.rmtree, str(self.tmp), True)
        self.repo = self.tmp / 'repo'
        skill = self.repo / 'agent-ethics' / 'skill'
        shutil.copytree(str(SCRIPTS), str(skill / 'scripts'), ignore=shutil.ignore_patterns('__pycache__'))
        (skill / 'SKILL.md').write_text('---\nname: agent-ethics\ndescription: stand-in for the test\n---\n',
                                        encoding='utf-8')
        if SETUP.is_file():
            shutil.copy(str(SETUP), str(self.repo / 'agent-ethics' / 'setup.sh'))
        shutil.copytree(str(LEDGER_SCRIPTS), str(self.repo / 'subagent-ledger' / 'skill' / 'scripts'),
                        ignore=shutil.ignore_patterns('__pycache__'))
        self.skill = skill.resolve()
        self.home = self.tmp / 'home'
        for folder in ('.claude', '.codex', '.config/opencode'):
            (self.home / folder).mkdir(parents=True)
        (self.home / '.claude' / 'settings.json').write_text('{"hooks": {}}', encoding='utf-8')

    def setup(self, *args, env=None):
        given = dict(os.environ, HOME=str(self.home), TMPDIR=str(self.tmp))
        for name in ('SUBAGENT_LEDGER_SCRIPTS', 'CODEX_HOME', 'XDG_CONFIG_HOME', 'AGENT_ETHICS_SCRIPTS'):
            given.pop(name, None)
        given.update(env or {})
        done = subprocess.run(['bash', str(self.repo / 'agent-ethics' / 'setup.sh')] + list(args), env=given,
                              capture_output=True, text=True)
        return done.returncode, done.stdout, done.stderr

    def home_tree(self):
        """Every path under the scratch HOME, with what it is: a link and its target, a file and its text."""
        tree = {}
        for path in sorted(self.home.rglob('*')):
            if path.is_symlink():
                tree[str(path.relative_to(self.home))] = 'link -> %s' % os.readlink(str(path))
            elif path.is_file():
                tree[str(path.relative_to(self.home))] = path.read_text(encoding='utf-8')
            else:
                tree[str(path.relative_to(self.home))] = 'folder'
        return tree


class DependencyTest(World):

    def test_without_subagent_ledger_it_stops_names_the_install_order_and_changes_nothing(self):
        shutil.rmtree(str(self.repo / 'subagent-ledger'))
        before = self.home_tree()
        code, out, err = self.setup()
        self.assertEqual(code, 1, out + err)
        self.assertIn('Install subagent-ledger first', err)
        self.assertIn('Nothing was changed', err)
        self.assertEqual(self.home_tree(), before)

    def test_subagent_ledger_named_by_its_variable_is_found(self):
        moved = self.tmp / 'elsewhere' / 'scripts'
        shutil.move(str(self.repo / 'subagent-ledger' / 'skill' / 'scripts'), str(moved))
        code, out, err = self.setup(env={'SUBAGENT_LEDGER_SCRIPTS': str(moved)})
        self.assertEqual(code, 0, out + err)
        self.assertIn('export SUBAGENT_LEDGER_SCRIPTS="%s"' % moved, out)

    def test_a_warning_python_prints_is_shown_and_stays_out_of_the_ledgers_path(self):
        code, out, err = self.setup(env={'PYTHONWARNINGS': 'no-such-action'})
        self.assertEqual(code, 0, out + err)
        ledger = (self.repo / 'subagent-ledger' / 'skill' / 'scripts').resolve()
        self.assertIn("subagent-ledger's scripts: %s\n" % ledger, out)
        self.assertNotIn('export SUBAGENT_LEDGER_SCRIPTS', out, 'the ledger is beside the skill')
        self.assertNotIn('no-such-action', out)
        self.assertIn('no-such-action', err)

    def test_the_checks_own_error_is_shown_once(self):
        shutil.rmtree(str(self.repo / 'subagent-ledger'))
        code, out, err = self.setup()
        self.assertEqual(code, 1, out + err)
        self.assertEqual(err.count('subagent-ledger cannot be used: '), 1, err)

    def test_the_install_order_is_stated_on_every_run(self):
        code, out, err = self.setup('--dry-run')
        self.assertEqual(code, 0, out + err)
        self.assertIn("Install order: subagent-ledger first (its own setup.sh), then this skill.", out)


class InstallTest(World):

    def test_it_links_the_skill_and_the_plugin_and_writes_no_settings_file(self):
        code, out, err = self.setup()
        self.assertEqual(code, 0, out + err)
        tree = self.home_tree()
        self.assertEqual(tree['.claude/skills/agent-ethics'], 'link -> %s' % self.skill)
        self.assertEqual(tree['.codex/skills/agent-ethics'], 'link -> %s' % self.skill)
        self.assertEqual(tree['.config/opencode/skills/agent-ethics'], 'link -> %s' % self.skill)
        self.assertEqual(tree['.config/opencode/plugins/agent-ethics.js'],
                         'link -> %s' % (self.skill / 'scripts' / 'opencode-plugin' / 'agent-ethics.js'))
        files = dict((k, v) for k, v in tree.items() if v not in ('folder',) and not v.startswith('link -> '))
        self.assertEqual(files, {'.claude/settings.json': '{"hooks": {}}'})

    def test_it_prints_the_claude_code_hook_entries_for_the_user_to_add(self):
        code, out, err = self.setup()
        block = out[out.index('{', out.index('Claude Code: add these')):]
        entries = json.JSONDecoder().raw_decode(block)[0]
        self.assertEqual(list(entries), EVENTS)
        capture = str(self.skill / 'scripts' / 'capture_claude_code.py')
        for event in EVENTS:
            (entry,) = entries[event]
            if event in ('PostToolUse', 'PostToolUseFailure'):
                self.assertEqual(entry['matcher'], '*')
            else:
                self.assertNotIn('matcher', entry)
            self.assertEqual(entry['hooks'], [{'type': 'command', 'command': 'python3 "%s" %s' % (capture, event)}])

    def test_it_prints_what_opencode_needs_in_its_environment(self):
        code, out, err = self.setup()
        self.assertIn('export AGENT_ETHICS_SCRIPTS="%s"' % (self.skill / 'scripts'), out)

    def test_only_the_named_harness_is_installed(self):
        code, out, err = self.setup('--harness', 'opencode')
        self.assertEqual(code, 0, out + err)
        tree = self.home_tree()
        self.assertIn('.config/opencode/plugins/agent-ethics.js', tree)
        self.assertNotIn('.claude/skills/agent-ethics', tree)
        self.assertNotIn('Claude Code: add these', out)


class CaptureListTest(World):

    def test_the_capture_list_per_harness_and_install_state_is_owners_json(self):
        code, out, err = self.setup()
        self.assertEqual(code, 0, out + err)
        for harness, name in HARNESS_NAMES.items():
            for state, state_words in STATE_WORDS.items():
                for writer, words in WRITER_WORDS.items():
                    line = '%s, %s, %s:' % (name, state_words, words)
                    found = [l for l in out.splitlines() if l.strip().startswith(line)]
                    expected = owners_list(harness, state).get(writer)
                    if expected is None:
                        self.assertEqual(found, [], line)
                        continue
                    self.assertEqual(len(found), 1, (line, out))
                    if writer == 'agent':
                        self.assertEqual(lines_beneath(out, line), ['%s: %s' % one for one in expected], line)
                        self.assertEqual([one for one in expected if not one[1].strip()], [], 'a class with no meaning')
                    else:
                        names = found[0].strip()[len(line):].strip().split(', ')
                        self.assertEqual(names, [name for name, _signal in expected], line)

    def test_the_shared_check_prints_the_list_from_the_owner_table_it_is_given(self):
        table = {'rows': [dict(r) for r in OWNERS['rows']]}
        moved = next(r for r in table['rows'] if r['harness'] == 'opencode' and r['class'] == 'tool_failed'
                     and r['install_state'] == 'ledger_hooks_present')
        moved['writer'] = 'agent'
        changed = self.tmp / 'owners.json'
        changed.write_text(json.dumps(table), encoding='utf-8')
        done = subprocess.run([sys.executable, '-B', str(SCRIPTS / 'install_check.py'), 'captures', 'opencode',
                               '--owners', str(changed)], capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stderr)
        beneath = lines_beneath(done.stdout, "OpenCode, with subagent-ledger's hooks installed, by the agent:")
        self.assertIn('tool_failed: %s' % moved['signal'], beneath)


class RerunTest(World):

    def test_a_dry_run_changes_nothing(self):
        before = self.home_tree()
        code, out, err = self.setup('--dry-run')
        self.assertEqual(code, 0, out + err)
        self.assertIn('Dry run: nothing was changed.', out)
        self.assertEqual(self.home_tree(), before)

    def test_a_second_run_leaves_the_links_as_they_are(self):
        self.setup()
        before = self.home_tree()
        code, out, err = self.setup()
        self.assertEqual(code, 0, out + err)
        self.assertIn('Claude Code: already linked, left as is', out)
        self.assertEqual(self.home_tree(), before)

    def test_an_occupied_path_is_left_alone_and_named(self):
        (self.home / '.claude' / 'skills').mkdir()
        (self.home / '.claude' / 'skills' / 'agent-ethics').write_text('not ours', encoding='utf-8')
        code, out, err = self.setup()
        self.assertIn('Claude Code: STOPPED, path occupied', out)
        self.assertEqual((self.home / '.claude' / 'skills' / 'agent-ethics').read_text(encoding='utf-8'), 'not ours')

    def test_uninstall_removes_only_the_links_this_script_made(self):
        self.setup()
        (self.home / '.codex' / 'skills' / 'agent-ethics').unlink()
        (self.home / '.codex' / 'skills' / 'agent-ethics').write_text('not ours', encoding='utf-8')
        code, out, err = self.setup('--uninstall')
        self.assertEqual(code, 0, out + err)
        tree = self.home_tree()
        self.assertNotIn('.claude/skills/agent-ethics', tree)
        self.assertNotIn('.config/opencode/skills/agent-ethics', tree)
        self.assertNotIn('.config/opencode/plugins/agent-ethics.js', tree)
        self.assertEqual(tree['.codex/skills/agent-ethics'], 'not ours')
        self.assertNotIn('Claude Code: add these', out)


class OpenCodeAloneTest(World):
    """A home with OpenCode and no other harness: neither its folder nor its command."""

    SKILL_LINK = '.config/opencode/skills/agent-ethics'
    PLUGIN_LINK = '.config/opencode/plugins/agent-ethics.js'

    def setUp(self):
        super().setUp()
        for folder in ('.claude', '.codex'):
            shutil.rmtree(str(self.home / folder))
        commands = self.tmp / 'bin'
        commands.mkdir()
        (commands / 'python3').write_text('#!/bin/sh\nexec "%s" "$@"\n' % sys.executable, encoding='utf-8')
        (commands / 'python3').chmod(0o755)
        self.path = {'PATH': '%s:/usr/bin:/bin' % commands}
        self.empty = self.home_tree()

    def links(self):
        return dict((k, v) for k, v in self.home_tree().items() if v != 'folder')

    def test_it_links_the_skill_and_the_plugin_and_nothing_else(self):
        code, out, err = self.setup(env=self.path)
        self.assertEqual(code, 0, out + err)
        self.assertEqual(self.links(), {
            self.SKILL_LINK: 'link -> %s' % self.skill,
            self.PLUGIN_LINK: 'link -> %s' % (self.skill / 'scripts' / 'opencode-plugin' / 'agent-ethics.js')})
        self.assertIn('OpenCode skill: linked', out)
        self.assertIn('Claude Code: not installed, skipped', out)

    def test_uninstall_removes_both_links(self):
        self.setup(env=self.path)
        self.assertIn(self.SKILL_LINK, self.links())
        code, out, err = self.setup('--uninstall', env=self.path)
        self.assertEqual(code, 0, out + err)
        self.assertEqual(self.links(), {})
        self.assertIn('OpenCode skill: link removed', out)

    def test_a_dry_run_names_the_skill_link_and_changes_nothing(self):
        code, out, err = self.setup('--dry-run', env=self.path)
        self.assertEqual(code, 0, out + err)
        self.assertIn('OpenCode skill: would be linked', out)
        self.assertEqual(self.home_tree(), self.empty)

    def test_a_second_run_leaves_the_skill_link_as_it_is(self):
        self.setup(env=self.path)
        before = self.home_tree()
        code, out, err = self.setup(env=self.path)
        self.assertIn('OpenCode skill: already linked, left as is', out)
        self.assertEqual(self.home_tree(), before)

    def test_a_skill_already_there_is_left_alone_and_the_plugin_still_linked(self):
        (self.home / self.SKILL_LINK).mkdir(parents=True)
        (self.home / self.SKILL_LINK / 'SKILL.md').write_text('not ours', encoding='utf-8')
        for args in ((), ('--uninstall',)):
            code, out, err = self.setup(*args, env=self.path)
            self.assertIn('OpenCode skill: %s' % ('not ours, left alone' if args else 'STOPPED, path occupied'), out)
            self.assertEqual((self.home / self.SKILL_LINK / 'SKILL.md').read_text(encoding='utf-8'), 'not ours')


class PowerShellTest(unittest.TestCase):
    """setup.ps1, read: no PowerShell runs here."""

    def text(self):
        self.assertTrue(SETUP_PS1.is_file(), 'setup.ps1 is missing')
        return SETUP_PS1.read_text(encoding='utf-8')

    def test_it_runs_the_shared_dependency_check_and_capture_list(self):
        text = self.text()
        self.assertRegex(text, r"\$Check = Join-Path \$Scripts 'install_check\.py'")
        self.assertIn("(& $Python $Check 'check' | Out-String)", text, 'the path comes from standard output alone')
        for harness in ('claude-code', 'codex', 'opencode'):
            self.assertIn("& $Python $Check 'captures' '%s'" % harness, text)
        self.assertIn('Install order: subagent-ledger first', text)

    def test_it_names_the_same_hook_events_and_matchers(self):
        text = self.text()
        for event in EVENTS:
            self.assertIn('"%s"' % event, text)
        self.assertEqual(len(re.findall(r'"matcher": "\*"', text)), 2)

    def test_it_links_opencodes_skill_and_plugin_from_the_one_config_folder(self):
        text = self.text()
        self.assertIn('Install-One \'OpenCode skill\' (Join-Path $OpenCodeDir "skills\\$Name") $SkillDir', text)
        self.assertIn('Install-One \'OpenCode plugin\' (Join-Path $OpenCodeDir "plugins\\$Name.js") $Plugin', text)

    def test_it_names_only_the_installer_subagent_ledger_has(self):
        self.assertIn('Install order: subagent-ledger first (its own setup.sh), then this skill.', self.text())

    def test_it_writes_no_settings_file(self):
        text = self.text()
        for line in text.splitlines():
            if re.search(r'Set-Content|Out-File|Add-Content|>\s*\S', line):
                self.assertNotRegex(line, r'settings|hooks\.json|opencode\.json', line)


if __name__ == '__main__':
    unittest.main()
