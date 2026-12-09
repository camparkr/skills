#!/usr/bin/env python3
"""Write one member's brief from its task, persona and settings, or refuse it with the reason.

The brief holds its front matter, the opening instruction, the task, the write set and the return skill's
instruction, in that order. A path that does not resolve stops the brief, save the memory index's.

    python3 brief.py --out <brief path> --member <id> --attempt <n> --persona <name> --persona-file <path>
                     --kind <kind> --task <id> [--body <file>] [--source <path>#<section> ...]
                     --write-set <path> [--write-set <path> ...]
                     [--repository <folder>] [--pending <pending triage file>] [--ledger <folder>] [--session <id>]
                     [--model <model> --effort <effort>]

    --write-set none                  for a read-only member

The front matter carries the persona, the kind, the task, the member and the attempt, each at the key the ledger
folder's config.json `frontmatter` map names for it (the capture's own defaults where it names none), so the capture
reads them. The kind is written as the value config.json's `kind_names` map gives it; an unknown kind is refused.

Fixed front-matter fields, the same in every brief, come first, from config.json's `brief_frontmatter`: an object
mapping each field's key to its value, a dotted key written as nested mappings, as the `frontmatter` map's keys are. A
value is a string on one line or a whole number. A workspace whose front-matter validator requires a field, such as a
`type` from a closed set, sets it here. With no `brief_frontmatter`, or an empty one, the brief carries no field
beyond the five above. A setting that is not such an object, or a key that is, sits under or holds a front matter key
the capture reads (or another of the setting's own keys), stops the brief.

The body's parts and their wording have one home each, and are read from it, never written here. A part is found by
its name, as a bold label or a heading, numbered or not (fenced_block()), so a reference may number its parts or name
them alone:

  * the opening instruction, the sentence for no memory index and the below-the-line sentence: the fenced blocks
    under the parts named 'The opening instruction', 'No memory index' and 'Below the line' in this skill's
    references/brief-format.md;
  * the closing instruction: the fenced block under the part named 'The instruction' in the return skill's
    references/brief-instruction.md, copied word for word with its two placeholders filled from the return check's
    settings (config.json's `return_check`): `<validator>` from `validator`, a relative script path in it read
    against the ledger folder as check 2 reads it (call_context.validator_command()), and `<kinds>` from `markdown`;
  * the output section's grammar: the return skill's output_section.py. The closing instruction must quote that
    parser's heading and its `none` word, or the brief is not written.

The memory index is the file at the path the setting memory_index, in the ledger folder's config.json, names, read
against the persona file's folder; with no path set, `index.md` there. Where a file stands at that path, the opening
instruction names the persona file and the memory index. Where none stands, the brief names no memory index: its
opening instruction names the persona file and says no memory index stands at that path, and the brief goes out. That
sentence is the fenced block under 'No memory index' in references/brief-format.md, and nowhere else.

The task is each --source's section, quoted, in the order given, then the --body file's text, less any front matter.
Either may be left out, not both. A --source names a file and a section of it, `<path>#<section>`, split at the first
`#`: the section is the Markdown heading whose text, less its `#` marks, is <section> exactly, outside any fenced
block and the file's front matter, and it runs to the next heading of its level or above. It is copied whole, its own
heading included, each line quoted with `> `, under a line naming the file by its absolute path and the section by its
heading (source_section()), so what the brief writer adds in --body stands apart from what the source says. The
quoted text is the task's like the rest: a path it names must resolve.

The member's pending triage file is --pending, or, where
that is not given, the file the ledger capture names for the member and attempt in the session's pending folder, the
session being --session or else CLAUDE_CODE_SESSION_ID; where no such file stands, there is none. The below-the-line
sentence is written where that file carries `below_line`, from its probability, line and version. The assigned
settings, the model and effort the parent dispatches the member at, are written where --model and --effort are given,
from the fenced block under 'The assigned settings' in references/brief-format.md, after the below-the-line sentence
and before the write set, so the member can report what it was run at. A pending file
whose persona or kind differs from --persona or --kind stops the brief: record the override first. So does one that
records the member as sent with no persona, by override, and names no persona since: the brief would put --persona on
the dispatch's record.

What stops the brief, each with the reason and exit 1, writing nothing:

  * the persona file is not a file;
  * a --source's file does not exist, or holds no section of that heading, or holds more than one; or a --source is
    not `<path>#<section>`; or neither --body nor --source is given;
  * an absolute path the task names does not exist. A path is `~/` and a name, a drive letter, or `/` and at least
    two names: a word of one name after `/`, such as a quoted slash command, is not a path. A path in quotation marks
    is quoted text, not one the task names, and a bar ends a path (common.ABSOLUTE_PATH);
  * a write-set path is absolute, or leaves the repository; a writer's repository is not a git working tree's top
    folder (--repository, or the working folder's git top); a write-set path may name a file still to be created;
  * the task holds a `## Write set` section of its own, which the capture would read as the write set;
  * the member id holds a character a pending file's name cannot keep, or the attempt is not a whole number from 1;
  * the out path already exists: a brief is never overwritten;
  * --model is given without --effort, or --effort without --model, or either is empty or holds a line break;
  * the settings name no front-matter validator, so the instruction's `<validator>` cannot be filled;
  * the settings' `brief_frontmatter` is not an object of keys and one-line values, or a key of it is, sits under or
    holds a front matter key the capture reads, or another of its own keys.

Before writing, the brief is read back with the capture's own readers: its front matter must give the member and
attempt, and its write-set section the paths given. Output: one JSON object naming the brief and what it holds.

Exit codes: 0 written; 1 refused; 2 cannot run (a reference file, the ledger skill or the return skill not found).
--help prints this text and exits 0; an argument it cannot read exits 1.
"""

import json
import os
import posixpath
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import common  # noqa: E402

FORMAT = common.SKILL / 'references' / 'brief-format.md'
# The names of the parts read from the references: a part is a bold label or a heading whose text, less any number,
# begins with its name.
OPENING_LABEL = 'The opening instruction'
BELOW_LABEL = 'Below the line'
NO_INDEX_LABEL = 'No memory index'
ASSIGNED_LABEL = 'The assigned settings'
PART_MARK = re.compile(r'^(?:#+[ \t]+|\*\*)(?:\d+\.[ \t]*)?')
MEMORY_INDEX_KEY = 'memory_index'
FIXED_FIELDS_KEY = 'brief_frontmatter'  # config.json: the front-matter fields every brief carries as they are
DEFAULT_MEMORY_INDEX = 'index.md'
INSTRUCTION_HEADING = 'The instruction'
PERSONA_SLOT = '<absolute path>'
MEMBER_ID = re.compile(r'^[A-Za-z0-9][A-Za-z0-9._-]*$')
FIELDS = ('persona-name', 'act_kind', 'task', 'member', 'attempt')
PLAIN = re.compile(r'^[A-Za-z_][A-Za-z0-9_./-]*(?: [A-Za-z0-9_./-]+)*$')
YAML_WORDS = ('y', 'n', 'yes', 'no', 'true', 'false', 'on', 'off', 'null', '~')


HEADING = re.compile(r'^(#{1,6})[ \t]+(.*)$')  # a Markdown heading: its marks, then its text
FENCE = re.compile(r'^[ \t]{0,3}(`{3,}|~{3,})')
SOURCE_LINE = 'Quoted from `%s`, the section `%s`:'


class Refused(Exception):
    pass


def headings(lines):
    """(line number, level, text) of each Markdown heading in `lines`, outside the front matter and fenced blocks. A
    heading's text drops a closing run of `#` marks set off by a space."""
    out, fence, start = [], None, 0
    if lines and lines[0].strip() == '---':
        start = next((at + 1 for at in range(1, len(lines)) if lines[at].strip() in ('---', '...')), 0)
    for at in range(start, len(lines)):
        opened = FENCE.match(lines[at])
        if opened:
            mark = opened.group(1)
            if fence is None:
                fence = mark
            elif mark[0] == fence[0] and len(mark) >= len(fence):
                fence = None
            continue
        found = HEADING.match(lines[at]) if fence is None else None
        if found:
            text = re.sub(r'(?:^|[ \t]+)#+[ \t]*$', '', found.group(2)).strip()
            out.append((at, len(found.group(1)), text))
    return out


def source_section(given):
    """(the source file's absolute path, the section's heading, its lines) for a --source `<path>#<section>`.
    Raises Refused where the file or the section is not found, or the section's heading stands more than once."""
    path_text, mark, section = given.partition('#')
    path_text, section = path_text.strip(), section.strip()
    if not mark or not path_text or not section:
        raise Refused('the source %r is not <path>#<section>' % given)
    path = Path(os.path.abspath(os.path.expanduser(path_text)))
    if not path.is_file():
        raise Refused('the source file %s does not exist' % path)
    try:
        lines = path.read_text(encoding='utf-8').splitlines()
    except (OSError, ValueError) as exc:
        raise Refused('the source file %s could not be read: %s' % (path, exc))
    found = headings(lines)
    named = [(at, level) for at, level, text in found if text == section]
    if not named:
        raise Refused('the source file %s holds no section headed %r' % (path, section))
    if len(named) > 1:
        raise Refused('the source file %s holds %d sections headed %r: name a section whose heading stands once'
                      % (path, len(named), section))
    at, level = named[0]
    end = next((later for later, deeper, _ in found if later > at and deeper <= level), len(lines))
    taken = lines[at:end]
    while taken and not taken[-1].strip():
        taken.pop()
    return path, section, taken


def quoted(path, section, lines):
    """The section as the task carries it: the line naming its source, then each of its lines quoted."""
    return '\n'.join([SOURCE_LINE % (path, section), ''] + [('> ' + line).rstrip() for line in lines])


def fenced_block(path, label):
    """The text of the first fenced block after the part of the file at `path` named `label`: the first line that is a
    bold label or a heading whose text, less its `**` or `#` marks and any number such as `1.`, begins with `label`."""
    lines = Path(path).read_text(encoding='utf-8').splitlines()
    starts = [at for at, line in enumerate(lines)
              if PART_MARK.match(line) and line[PART_MARK.match(line).end():].startswith(label)]
    if not starts:
        raise common.CannotRun('%s holds no part named %r' % (path, label))
    opened = next((at for at in range(starts[0] + 1, len(lines)) if lines[at].startswith('```')), None)
    closed = next((at for at in range(opened + 1, len(lines)) if lines[at].startswith('```')), None) \
        if opened is not None else None
    if closed is None:
        raise common.CannotRun('%s holds no fenced block after %r' % (path, label))
    return '\n'.join(lines[opened + 1:closed])


def scalar(value):
    """A front matter value: a whole number or a plain word as it stands, anything else in single quotes."""
    if isinstance(value, int):
        return str(value)
    if PLAIN.match(value) and value.lower() not in YAML_WORDS:
        return value
    return "'%s'" % value.replace("'", "''")


def front_matter(values):
    """YAML front matter for {dotted key: value}, a dotted key written as nested mappings, in the order given."""
    tree = {}
    for dotted, value in values:
        node = tree
        parts = dotted.split('.')
        for part in parts[:-1]:
            node = node.setdefault(part, {})
            if not isinstance(node, dict):
                raise Refused('the front matter key %s sits under a key that already holds a value' % dotted)
        node[parts[-1]] = value
    lines = []

    def emit(node, indent):
        for key, value in node.items():
            if isinstance(value, dict):
                lines.append('%s%s:' % (' ' * indent, key))
                emit(value, indent + 2)
            else:
                lines.append('%s%s: %s' % (' ' * indent, key, scalar(value)))
    emit(tree, 0)
    return '---\n%s\n---\n' % '\n'.join(lines)


def fixed_fields(config, keys):
    """[(dotted key, value)] from config.json's `brief_frontmatter`, in its order; [] where it is absent or empty.
    Raises Refused where it is not an object of keys and one-line string or whole-number values, or where a key is,
    sits under or holds one of the capture's keys `keys`, or another key of its own."""
    held = config.get(FIXED_FIELDS_KEY)
    if held is None:
        return []
    if not isinstance(held, dict):
        raise Refused('the ledger\'s settings give %s as %s, not an object of front matter keys and values'
                      % (FIXED_FIELDS_KEY, type(held).__name__))
    taken = [key for key in keys.values() if isinstance(key, str) and key]
    out = []
    for key, value in held.items():
        if not common.text(key) or any(not part.strip() for part in key.split('.')):
            raise Refused('the ledger\'s settings give %s a key %r that names no front matter field'
                          % (FIXED_FIELDS_KEY, key))
        if isinstance(value, bool) or not isinstance(value, (str, int)) \
                or (isinstance(value, str) and (not value.strip() or '\n' in value)):
            raise Refused('the ledger\'s settings give %s.%s the value %r: give a string on one line or a whole '
                          'number' % (FIXED_FIELDS_KEY, key, value))
        clash = [other for other in taken if other == key or other.startswith(key + '.') or
                 key.startswith(other + '.')]
        if clash:
            raise Refused('the ledger\'s settings give %s the key %s, which clashes with the front matter key %s'
                          % (FIXED_FIELDS_KEY, key, clash[0]))
        out.append((key, value))
        taken.append(key)
    return out


def git_top(folder):
    try:
        done = subprocess.run(['git', '-C', str(folder), 'rev-parse', '--show-toplevel'], capture_output=True,
                              text=True, timeout=20)
    except (OSError, subprocess.SubprocessError):
        return None
    return done.stdout.strip() if done.returncode == 0 and done.stdout.strip() else None


def write_set_paths(given, repository):
    """(the write set's lines, the repository's top folder or None for a read-only member)."""
    if [path.strip() for path in given] == ['none']:
        return ['none'], None
    if not given or any(not path.strip() for path in given) or 'none' in [path.strip() for path in given]:
        raise Refused('the write set is one path or folder prefix a line, or the single word `none`: %r' % given)
    folder = repository or git_top(os.getcwd())
    if not folder or not Path(folder).is_dir():
        raise Refused('the repository %s does not exist' % (folder or '(none named, and the working folder is in '
                                                                     'no git repository)'))
    top = git_top(folder)
    if not top or os.path.realpath(top) != os.path.realpath(folder):
        raise Refused('the repository %s is not the top folder of a git working tree' % folder)
    out = []
    for path in given:
        path = path.strip()
        if posixpath.isabs(path) or re.match(r'^[A-Za-z]:[\\/]', path) or path.startswith('~'):
            raise Refused('the write-set path %s is absolute: give it relative to the repository\'s root' % path)
        tidy = posixpath.normpath(path.replace('\\', '/'))
        if tidy == '..' or tidy.startswith('../'):
            raise Refused('the write-set path %s leaves the repository' % path)
        out.append(path)
    return out, folder


def inputs_named(body):
    """Each absolute path the task names, in order, and whether it exists."""
    out = []
    for found in common.ABSOLUTE_PATH.findall(body):
        path = found.rstrip('.,;:!?')
        if path not in [p for p, _ in out]:
            out.append((path, os.path.exists(os.path.expanduser(path))))
    return out


def sent_with_no_persona(data):
    """Whether the pending file's last override of the persona is the no-persona override."""
    held = stamped_value(data, 'overrides')
    found = [entry.get('decision') for entry in held if isinstance(entry, dict)] if isinstance(held, list) else []
    found = [decision for decision in found if decision in (common.PERSONA_DECISION, common.NO_PERSONA)]
    return bool(found) and found[-1] == common.NO_PERSONA


def stamped_value(data, key):
    held = data.get(key) if isinstance(data, dict) else None
    return held.get('value') if isinstance(held, dict) else None


def compose(args, capture, output_section, call_context):
    """(the brief's text, what the output reports). Raises Refused."""
    if not MEMBER_ID.match(args.member):
        raise Refused('the member id %r holds a character a pending file\'s name cannot keep: use letters, digits, '
                      '".", "_" and "-"' % args.member)
    if not args.attempt.isdigit() or int(args.attempt) < 1:
        raise Refused('the attempt %r is not a whole number from 1' % args.attempt)
    attempt = int(args.attempt)
    if not args.persona.strip() or '\n' in args.persona:
        raise Refused('the persona name is empty or holds a line break')
    if bool(args.model) != bool(args.effort):
        raise Refused('give --model and --effort together, or neither: the brief states both or none')
    for name, given in (('model', args.model), ('effort', args.effort)):
        if given is not None and (not given.strip() or '\n' in given):
            raise Refused('the %s is empty or holds a line break' % name)
    out = Path(args.out)
    if out.exists() or out.is_symlink():
        raise Refused('the brief %s already exists: a brief is never overwritten' % out)

    folder = args.ledger_folder
    config, _ = capture.read_config(folder)
    keys = capture.frontmatter_keys(config)
    for name in ('member', 'attempt'):
        if not keys.get(name):
            raise Refused('the ledger\'s settings name no front matter key for %s' % name)
    fixed = fixed_fields(config, keys)
    table, why = capture.kind_names(folder)
    if table is None:
        raise common.CannotRun(why)
    if args.kind not in table:
        raise Refused('unknown kind %r: the kinds are %s' % (args.kind, ', '.join(table)))
    kind_value = table[args.kind] or args.kind
    settings = config.get(call_context.SETTINGS_KEY) if isinstance(config.get(call_context.SETTINGS_KEY), dict) else {}
    validator = settings.get('validator')
    if not isinstance(validator, str) or not validator.strip():
        raise Refused('the ledger\'s settings name no front-matter validator (%s.validator), so the brief '
                      'instruction\'s <validator> cannot be filled' % call_context.SETTINGS_KEY)
    patterns = [p for p in settings.get('markdown') or [] if isinstance(p, str)] \
        if isinstance(settings.get('markdown'), list) else []
    kinds_text = 'Markdown (%s)' % ', '.join('`%s`' % p for p in patterns) if patterns else 'Markdown'

    persona_file = Path(os.path.abspath(os.path.expanduser(args.persona_file)))
    if not persona_file.is_file():
        raise Refused('the persona file %s does not resolve' % persona_file)
    named = config.get(MEMORY_INDEX_KEY)
    relative = named.strip() if isinstance(named, str) and named.strip() else DEFAULT_MEMORY_INDEX
    looked = Path(os.path.normpath(str(persona_file.parent / os.path.expanduser(relative))))
    memory_index = looked if looked.is_file() else None

    if not args.body and not args.source:
        raise Refused('the brief has no task: give --body, --source or both')
    sources = [source_section(given) for given in args.source or []]
    body_text = ''
    if args.body:
        try:
            body_text = common.full_body(Path(args.body).read_text(encoding='utf-8'))
        except OSError as exc:
            raise Refused('the task text could not be read: %s' % exc)
        if not body_text and not sources:
            raise Refused('the task text %s is empty' % args.body)
    task_text = '\n\n'.join([quoted(*found) for found in sources] + ([body_text] if body_text else []))
    if capture.write_set_of(task_text) is not None:
        raise Refused('the task text holds a %s section of its own, which the capture would read as the write set; '
                      'give the write set with --write-set' % capture.WRITE_SET_HEADING)
    named = inputs_named(task_text)
    missing = [path for path, exists in named if not exists]
    if missing:
        raise Refused('a path the task names does not resolve: %s' % ', '.join(missing))
    write_set, repository = write_set_paths(args.write_set, args.repository)

    below = None
    pending_path = args.pending
    if not pending_path and args.session:
        import pending as pending_files
        found = Path(capture.pending_dir(folder, args.session)) / pending_files.triage_file_name(
            args.member, args.attempt, capture._safe)
        pending_path = str(found) if found.is_file() else None
    if pending_path:
        try:
            pending = json.loads(Path(pending_path).read_text(encoding='utf-8'))
        except (OSError, ValueError) as exc:
            raise Refused('the pending triage file could not be read: %s' % exc)
        named_persona = stamped_value(pending, 'triage_persona')
        if named_persona is None and sent_with_no_persona(pending):
            raise Refused('the pending triage file records member %s, attempt %s, as sent with no persona, by '
                          'override: a brief naming the persona %s would put %s on its record. To send it to a '
                          'persona, record a persona override first' % (args.member, args.attempt, args.persona,
                                                                        args.persona))
        if named_persona is not None and named_persona != args.persona:
            raise Refused('the pending triage file names the persona %s, not %s: record the override first'
                          % (named_persona, args.persona))
        named_kind = stamped_value(pending, 'kind')
        if named_kind is not None and named_kind != args.kind:
            raise Refused('the pending triage file read the kind as %s, not %s' % (named_kind, args.kind))
        mark = stamped_value(pending, 'below_line')
        if isinstance(mark, dict):
            below = {'probability': mark.get('probability'), 'line': mark.get('line'),
                     'line_version': mark.get('line_version')}

    if memory_index is not None:
        opening = fenced_block(FORMAT, OPENING_LABEL)
    else:
        opening = fenced_block(FORMAT, NO_INDEX_LABEL)
    if opening.count(PERSONA_SLOT) != 2:
        raise common.CannotRun('the opening instruction in %s does not hold two %s slots' % (FORMAT, PERSONA_SLOT))
    opening = opening.replace(PERSONA_SLOT, str(persona_file), 1).replace(PERSONA_SLOT, str(memory_index or looked), 1)
    references = Path(output_section.__file__).resolve().parent.parent / 'references'
    instruction = fenced_block(references / 'brief-instruction.md', INSTRUCTION_HEADING)
    for word in (output_section.HEADING, output_section.NONE):
        if '`%s`' % word not in instruction:
            raise common.CannotRun('the brief instruction does not quote the output section\'s %r, as '
                                   'output_section.py reads it' % word)
    validator, _script = call_context.validator_command(validator.strip(), folder)
    instruction = instruction.replace('<validator>', '`%s`' % validator).replace('<kinds>', kinds_text)

    values = fixed + [(keys['persona-name'], args.persona), (keys['act_kind'], kind_value), (keys['task'], args.task),
                      (keys['member'], args.member), (keys['attempt'], attempt)]
    parts = [front_matter([(key, value) for key, value in values if key]), opening, task_text]
    if below is not None:
        sentence = fenced_block(FORMAT, BELOW_LABEL)
        for slot, value in (('<probability>', below['probability']), ('<line>', below['line']),
                            ('<version>', below['line_version'])):
            sentence = sentence.replace(slot, str(value))
        parts.append(sentence)
    if args.model:
        parts.append(fenced_block(FORMAT, ASSIGNED_LABEL).replace('<model>', args.model)
                     .replace('<effort>', args.effort))
    parts.append('%s\n\n%s' % (capture.WRITE_SET_HEADING, '\n'.join(write_set)))
    parts.append(instruction)
    text = parts[0] + '\n' + '\n\n'.join(parts[1:]) + '\n'

    # Read back with the capture's own readers: the brief must give what was asked of it.
    meta = capture.frontmatter(text)
    if capture.lookup(meta, keys['member']) != args.member or capture.lookup(meta, keys['attempt']) != str(attempt):
        raise common.CannotRun('the brief\'s front matter does not read back as member %s, attempt %s'
                               % (args.member, attempt))
    if capture.write_set_of(text) != write_set:
        raise common.CannotRun('the brief\'s write set does not read back as %s' % write_set)
    for slot in (PERSONA_SLOT, '<validator>', '<kinds>', '<probability>', '<line>', '<version>', '<model>', '<effort>'):
        if slot in text:
            raise common.CannotRun('the brief still holds the placeholder %s' % slot)
    report = {'brief': str(out), 'member': args.member, 'attempt': attempt, 'persona': args.persona,
              'kind': args.kind, 'task': args.task,
              'front_matter': dict((key, value) for key, value in values if key),
              'persona_file': str(persona_file), 'memory_index': str(memory_index) if memory_index else None,
              'inputs': [path for path, _ in named], 'write_set': write_set, 'repository': repository,
              'below_line': below, 'pending_file': pending_path,
              'assigned': {'model': args.model, 'effort': args.effort} if args.model else None,
              'sources': [{'path': str(path), 'section': section, 'lines': len(lines)}
                          for path, section, lines in sources]}
    if memory_index is None:
        report['no_memory_index'] = str(looked)
    return text, report


def main(argv=None):
    parser = common.parser(__doc__)
    for name in ('--out', '--member', '--attempt', '--persona', '--persona-file', '--kind', '--task'):
        parser.add_argument(name, required=True)
    parser.add_argument('--body')
    parser.add_argument('--source', action='append')
    parser.add_argument('--write-set', action='append', required=True)
    parser.add_argument('--repository')
    parser.add_argument('--pending')
    parser.add_argument('--ledger')
    parser.add_argument('--session')
    parser.add_argument('--model')
    parser.add_argument('--effort')
    args, code = common.read_arguments(parser, sys.argv[1:] if argv is None else argv)
    if args is None:
        return code
    args.session = args.session or os.environ.get('CLAUDE_CODE_SESSION_ID')
    try:
        common.ledger_scripts()
        common.return_scripts()
        import capture_claude_code as capture
        import ledger
        import output_section
        import call_context
        args.ledger_folder = ledger.ledger_folder(args.ledger)
        text, report = compose(args, capture, output_section, call_context)
    except Refused as exc:
        return common.fail(1, str(exc))
    except common.CannotRun as exc:
        return common.fail(2, str(exc))
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    try:
        with open(str(out), 'x', encoding='utf-8') as handle:
            handle.write(text)
    except FileExistsError:
        return common.fail(1, 'the brief %s already exists: a brief is never overwritten' % out)
    print(json.dumps(report, indent=1, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    sys.exit(main())
