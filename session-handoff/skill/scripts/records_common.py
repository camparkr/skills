"""What more than one of the records scripts reads, computed one way.

A module, not a script: it has no `main`, records no run time and does nothing at import. The records
scripts import it, so the three records and the kickoff never derive one value two ways.

    records_home(facts, data)   the home of the primary held task's records: this repository,
                                whose task folders hold each lifecycle and envelope and whose
                                RECORDS_DIR holds the role logs, or one project's PROJECT_RECORDS_DIR,
                                read only from the records tool's PROJECTS rows
    Home.lifecycle, .envelope   where a task's lifecycle and envelope live, for either kind of home:
                                the one place the rule is stated, with paths.TASK_DIR
    is_record_path(path, ...)   whether a claimed path is that task's lifecycle or envelope, by the
                                shape Home gives it
    base_of, at_base            the base a record is compared with
    own_indexes(...)            this close's own entries: entries of this session the file at its
                                base does not hold
    register(figure, data)      the register row through the records tool's own readers
    invocation(...)             invocation_seq and invocation_type
    model_value, model_family   the facts' models as the records tool writes them
    effort_value(facts)         the facts' effort, close_facts.py's reading of the transcript
    group_of(figure)            the role's standing home, from its own file, read by GROUP_READER
    record_fields(...)          environment, harness, role, group, kind of work and effort, as the
                                close's records carry them, under the names the settings give
    pointer(home, task, id)     `<lifecycle, as Home.lifecycle_rel names it> handoff-cost, session <id>`
    text editing                insertions at anchors found by composing the YAML, each
                                proved by the caller against the document it expects
    claimed_set(data, id)       the claimed set, with Claim, manifests, manifest_paths, present_set,
                                record_of, minted_ids, check_kickoff_checkout and check_project_branches
    records_tool()              the records tool (TASK_RECORDS_TOOL) loaded as a module
    holders(document)           an envelope's flagged-uncertainty lists
"""

import copy
import importlib.util
import json
import re
import sys
from pathlib import Path

import yaml

import close_common as common
import handoff_items
import paths
import queue_common
from close_stamp import CannotRun, Refused

REPOSITORY_BASES = 'repository-bases'
LIST_KEYS = ('lifecycle', 'entries')
# The prefix the records tool and the lifecycle template give a named absence.
UNRECORDED = 'unrecorded ('


# ------------------------------------------------------------------ the records tool

_TOOL = {}


def tool():
    """create-task-records.py as a module, loaded by records_tool(), once per run."""
    if 'tool' not in _TOOL:
        _TOOL['tool'] = records_tool()
    return _TOOL['tool']


def tool_root():
    """The root the records tool reads its templates under, as close_facts.py passes it."""
    return str(paths.workspace_root())


def halted(call, *args):
    """A records-tool reader's answer; its halt is a refusal naming what it said."""
    module = tool()
    try:
        return call(*args)
    except module.Halt as exc:
        raise Refused(str(exc))


# ------------------------------------------------------------------ the records home

def own_project():
    """(key, records folder from the workspace root) of this repository in the records tool's own project list: the row
    whose folder is a repository's `records-dir`. A clone under another folder name reads the same row."""
    own = paths.text('RECORDS_DIR')
    found = [(key, value[0]) for key, value in tool().PROJECTS.items() if value[0].partition('/')[2] == own]
    if len(found) != 1:
        raise CannotRun(f'the project list of {paths.TASK_RECORDS_TOOL} has {len(found)} rows for a {own} folder, not one')
    return found[0]


def project_store():
    """A project repository's records folder, from that repository's root, with a slash before it."""
    return f"/{paths.text('PROJECT_RECORDS_DIR')}"


class Home:
    """A records home: the PROJECTS key, the store folder and the working tree holding it."""

    def __init__(self, key, store, repo, store_rel, own=False):
        self.key, self.store, self.repo, self.store_rel, self.own = key, store, repo, store_rel, own

    def is_agents(self):
        return self.own

    def lifecycle(self, task):
        if self.is_agents():
            return paths.TASK_DIR / task / paths.RECORD_NAMES['lifecycle']
        return self.store / 'lifecycles' / f'{task}.yaml'

    def envelope(self, task):
        if self.is_agents():
            return paths.TASK_DIR / task / paths.RECORD_NAMES['envelope']
        return self.store / 'envelopes' / f'{task}.yaml'

    def figure_log(self, task, figure):
        if self.is_agents():
            return paths.FIGURE_LOG_DIR / f'{task}-{figure}.yaml'
        return self.store / 'figure-logs' / f'{task}-{figure}.yaml'

    def kickoffs(self):
        return paths.KICKOFFS_DIR if self.store is None else self.store / 'kickoffs'

    def lifecycle_rel(self, task):
        """The lifecycle as the records tool names it in the records: from this repository
        for its own home, from the workspace root for a project's store."""
        if self.is_agents():
            return self.lifecycle(task).relative_to(paths.REPO_ROOT).as_posix()
        return f'{self.store_rel}/lifecycles/{task}.yaml'


def agents_home():
    """This repository's own records home."""
    if not common.keeps_records():
        return Home(None, None, paths.REPO_ROOT, None, own=True)
    key, store_rel = own_project()
    return Home(key, paths.RECORDS_DIR, paths.REPO_ROOT, store_rel, own=True)


def is_record_path(path, task, kind):
    """Whether `path` is the lifecycle or the envelope (`kind` is `lifecycle` or `envelope`) of `task`, in
    the shape Home gives it: `<task>/<kind>.yaml` in this repository's task folder, or `<task>.yaml` in a
    project's `<kind>s` folder under its records folder."""
    if path == paths.TASK_DIR / task / paths.RECORD_NAMES[kind]:
        return True
    return (path.name == f'{task}.yaml' and path.parent.name == f'{kind}s'
            and path.parent.parent.as_posix().endswith(project_store()))


def project_rows():
    """{name a queue entry may give: (key, folder from the workspace root)} for every PROJECTS row
    other than this repository's: the row's folder, and its last part."""
    rows = {}
    if not paths.named('TASK_RECORDS_TOOL'):
        return rows
    for key, value in tool().PROJECTS.items():
        store = value[0]
        if (key, store) == own_project() or not store.endswith(project_store()):
            continue
        folder = store[:-len(project_store())]
        rows[folder] = (key, folder)
        rows[folder.split('/')[-1]] = (key, folder)
    return rows


def counted_names(branch):
    """[(name, key, folder)] for the names a queue `branch:` value gives that are a PROJECTS row's
    folder; any other name, such as `the` in 'on the laptop' or a repository with no records, is passed
    over."""
    import handoff_items
    rows = project_rows()
    found = []
    for name in handoff_items.other_repositories(branch):
        if name in rows and rows[name][0] not in [f[1] for f in found]:
            found.append((name,) + rows[name])
    return found


def home_for(task, branch, kickoff_home=None):
    """The records home for `task` from its queue `branch:` value and the handoff item's
    `kickoff-home`. Two counted names exit 1, naming both."""
    found = counted_names(branch)
    if len(found) > 1:
        raise Refused(f'{task}: the queue entry\'s branch names {", ".join(f[0] for f in found)}, '
                      'two repositories with records; a task\'s records live in one')
    agents = agents_home()
    if not found:
        return agents
    name, key, folder = found[0]
    main = (paths.workspace_root() / folder).resolve()
    checkout, store_rel = main, f'{folder}{project_store()}'
    if isinstance(kickoff_home, str) and kickoff_home != paths.repository_name():
        named = paths.project_folder(kickoff_home)
        if (named is not None and common.common_folder(named) is not None
                and common.common_folder(named) == common.common_folder(main)):
            checkout, store_rel = named, f'{kickoff_home.rstrip("/")}{project_store()}'
    home = Home(key, checkout.joinpath(*paths.relative('PROJECT_RECORDS_DIR')), checkout, store_rel)
    if home.lifecycle(task).is_file() and agents.lifecycle(task).is_file():
        raise Refused(f'{task}: a lifecycle exists in {paths.repository_name()} ({agents.lifecycle(task)}) '
                      f'and in {name} ({home.lifecycle(task)}); a task\'s records live in one')
    return home


def records_home(facts, data, check_branch=True):
    """The primary held task's records home, its branch checked before any write; None where the close holds no task."""
    held = list(data.get('held-task-ids') or [])
    if not held:
        return None
    primary = (facts.get('held') or [{}])[0]
    if primary.get('task-id') != held[0]:
        raise CannotRun(f'close-facts.yaml\'s first held task is {primary.get("task-id")!r}, not '
                        f'{held[0]!r}; run close_facts.py again')
    import handoff_items
    home = home_for(held[0], primary.get('branch'), handoff_items.kickoff_home_of(data, held[0]))
    if check_branch and not home.is_agents():
        check_home_branch(home, held[0], primary.get('branch'))
    return home


def check_home_branch(home, task, branch):
    """The branch check for a project records home: its checkout's branch must be the one
    the queue entry names for that repository; a detached HEAD or another branch is refused."""
    import handoff_items
    if not home.repo.is_dir():
        raise Refused(f'{task}: the records home {home.store} is in no checkout: {home.repo} does '
                      'not exist')
    code, out, _err = common.git(home.repo, 'symbolic-ref', '--short', 'HEAD')
    current = out.strip() if code == 0 else '(a detached HEAD)'
    named = handoff_items.named_branches(branch)
    names = handoff_items.repository_names(home.repo)
    repo = next((n for n in named if n in names), None)
    if repo is None:
        print(f'branch: {task}: the queue entry names no branch for {home.repo}; it is on '
              f'{current}; going on')
        return
    if named[repo] != current:
        raise Refused(f'{task}: the checkout {home.repo} is on {current}, but the queue entry names '
                      f'{named[repo]} on {repo}; a project checkout is written only on the task\'s '
                      'own branch')


def pointer(home, task, session_id):
    """`<the lifecycle, as Home.lifecycle_rel names it> handoff-cost, session <id>`, the form
    the records tool writes and cost_block.py's target: from this repository for its own
    home, from the workspace root for a project's store."""
    return f'{home.lifecycle_rel(task)} handoff-cost, session {session_id}'


# ------------------------------------------------------------------ the base of a record

def claim_of(path):
    """A record as the claimed set holds it: its path and its repository."""
    return Claim(Path(path).resolve(), 'records')


def base_of(stamps, claim):
    """The commit a claimed file is compared with: the close base
    for this working tree that runs the close, and for any other working tree the base the
    start stamp recorded for it in `repository-bases`; None where none was recorded, so the file
    reads as new."""
    if claim.repo is not None and claim.repo.resolve() == paths.REPO_ROOT.resolve():
        return str(stamps.get('close-base'))
    if claim.repo is None:
        return None
    bases = stamps.get(REPOSITORY_BASES) or {}
    return bases.get(claim.repo.resolve().as_posix())


def at_base(stamps, claim):
    """The file as its base holds it (`base_of`), parsed; None where it did not exist there, or where
    its working tree has no recorded base."""
    base = base_of(stamps, claim)
    if base is None:
        return None
    code, text, err = common.git(claim.repo, 'show', f'{base}:{claim.rel()}')
    if code != 0:
        if 'does not exist' in err or 'exists on disk, but not in' in err:
            return None
        code2, _out, _err = common.git(claim.repo, 'cat-file', '-e', f'{base}^{{commit}}')
        if code2 != 0:
            raise CannotRun(f'the base {base} names no commit in {claim.repo}')
        return None
    try:
        return common.load(text)
    except yaml.YAMLError as exc:
        raise CannotRun(f'{claim.rel()} at {base} does not parse as YAML: {exc}')


def list_of(document):
    """(key, list) for a lifecycle's `lifecycle:` or a role log's `entries:`; (None, [])."""
    if isinstance(document, dict):
        for key in LIST_KEYS:
            if isinstance(document.get(key), list):
                return key, document[key]
    return None, []


def own_indexes(document, base_document, session_id):
    """The indexes of this close's own entries: entries of this session that the file at its base
    does not hold. Lists are appended to, so an entry at an index the base list does not reach is
    one this close wrote; an entry the base holds, the same session's earlier close
    among them, is never this close's."""
    _key, now = list_of(document)
    _key, before = list_of(base_document)
    return [n for n, item in enumerate(now)
            if n >= len(before) and isinstance(item, dict)
            and str(item.get('session')) == session_id]


# ------------------------------------------------------------------ the register row

def register(figure, data):
    """{named, stage, composite, envelope_phase, stage_kind} for the invoking figure: the register's
    row through the records tool's readers, or, for a role it names in no row, the input's
    `stage` and `envelope-phase` with composite id null."""
    module = tool()
    root = tool_root()
    rows = halted(module.read_register, root)
    named = module.rows_naming(rows, figure)
    if named:
        row, composite = halted(module.resolve_stage, rows, figure, None)
        return {'named': True, 'stage': row.get('lifecycle_stage'), 'composite': composite,
                'envelope_phase': row.get('envelope_phase'), 'stage_kind': row.get('stage_kind')}
    stage = data.get('stage')
    return {'named': False, 'stage': stage, 'composite': None,
            'envelope_phase': data.get('envelope-phase'), 'stage_kind': None}


def stage_of(value):
    """A lifecycle_stage as the invocation count reads it: null for null or `unrecorded (…)`."""
    if value is None or (isinstance(value, str) and value.startswith(UNRECORDED)):
        return None
    return value


def invocation(log_document, stage, session_id, staged=True, parallel_stage=2):
    """(invocation_seq, invocation_type): one more than the role log's entries at the
    same stage written by another session; no entry of this session counts, an earlier close's
    or this close's own. `parallel` at the register's stage 2, `rework` above 1, else
    `sequential`, tested in that order. The `rework` branch only where the
    register gives the role a stage (`staged`); a role it names in no row stays `sequential`,
    its sessions still counted."""
    _key, entries = list_of(log_document)
    count = sum(1 for e in entries if isinstance(e, dict)
                and str(e.get('session')) != session_id
                and stage_of(e.get('lifecycle_stage')) == stage_of(stage))
    seq = count + 1
    if stage == parallel_stage:
        kind = 'parallel'
    elif seq > 1 and staged:
        kind = 'rework'
    else:
        kind = 'sequential'
    return seq, kind


# ------------------------------------------------------------------ the model

def models_list(facts):
    models = facts.get('models')
    return [str(m) for m in models] if isinstance(models, list) else None


def model_value(facts):
    """The facts' models as the records tool writes them: one as itself, several joined by `/`,
    the named absence where none is named."""
    models = models_list(facts)
    absence = getattr(tool(), 'ABSENCE_WORDS', ('unrecorded', 'not-measurable', 'none'))
    if models:
        named = [m for m in models if not m.lower().startswith(absence)]
        if named:
            return models[0] if len(models) == 1 else '/'.join(models)
    value = facts.get('models')
    if isinstance(value, str) and value.strip():
        return value.strip()
    return ('unrecorded (the brief\'s session-models-used carries no model for this session)')


def model_family(facts):
    """`actor_model_family` by the records tool's `model_family`; models of several families are a
    refusal naming them."""
    models = models_list(facts) or [str(facts.get('models'))]
    return halted(tool().model_family, models)


def effort_value(facts):
    """The facts' `effort` as close_facts.py read it from the transcript:
    one level, several joined by `/`, or a named absence; where the facts hold none, the absence
    says so."""
    value = facts.get('effort')
    if isinstance(value, str) and value.strip():
        return value.strip()
    return 'unrecorded (close-facts.yaml holds no effort; close_facts.py reads it from the transcript)'


# ------------------------------------------------------------------ the record fields

_GROUPS = {}


def group_reader():
    """GROUP_READER, the one reader of a role's group, loaded by its path, so that no import goes beyond the
    standard library, PyYAML and the skill. Once per run."""
    if 'module' not in _GROUPS:
        where = paths.GROUP_READER
        spec = importlib.util.spec_from_file_location('group_reader', str(where))
        if spec is None or spec.loader is None:
            raise CannotRun(f'no module at {where}; a role\'s group is read through it')
        module = importlib.util.module_from_spec(spec)
        sys.modules['group_reader'] = module
        spec.loader.exec_module(module)
        _GROUPS['module'] = module
    return _GROUPS['module']


def group_of(figure):
    """The role's standing home, read by GROUP_READER under `paths.REPO_ROOT`: the group the role's own file names,
    or `unrecorded (<reason>)`, and the close goes on. A routing view that is missing or does not parse is 'cannot
    run'. The tool's function takes its name from the word the records use for a group: `<word>_of(role, root)`."""
    if not paths.named('GROUP_READER'):
        return f'{UNRECORDED}no tool named)'
    reader = group_reader()
    try:
        return getattr(reader, f'{paths.record_word("group")}_of')(figure, paths.REPO_ROOT)
    except reader.RoutingViewUnreadable as exc:
        raise CannotRun(str(exc))


def record_fields(facts, data):
    """{environment, harness, figure, group, kind of work, effort}, as this close's lifecycle and figure-log entries
    carry them, the group and the kind of work under the words the settings give. `environment` by
    close_common.environment(); `harness` the facts' harness; `figure` the input's invoking-figure; the group by
    group_of; the kind of work the input's own `work-kind`; `effort` by effort_value."""
    figure = str(data.get('invoking-figure') or '').strip()
    # retired-name: surface, the facts' older key, read where `harness` is absent.
    return {'environment': common.environment(), 'harness': facts.get('harness', facts.get('surface')), 'figure': figure,  # retired-name: surface
            paths.record_word('group'): group_of(figure),
            paths.record_word('work-kind'): str(data.get('work-kind') or '').strip(),
            'effort': effort_value(facts)}


# ------------------------------------------------------------------ figure_specific as passed

def passed_value(value):
    """A figure_specific value as task_records_create.py passes it to the tool (`key=<value>`): a
    string as itself, anything else by `json.dumps`. One function renders both the argument and
    the comparison."""
    return value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)


# The two figure-log fields a close fills from the input's `escalations`, for a role whose part of the figure-log
# template lists them.
ESCALATION_KEYS = ('escalations', 'escalation_reasons')


def derived_payload(keys):
    """The fields of `keys`, a role's part of the figure-log template, that the close fills from `escalations`."""
    return tuple(k for k in ESCALATION_KEYS if k in (keys or ()))


def payload(figure, data):
    """The figure-log `figure_specific`: the input's `figure-specific`, with the escalation
    fields from `escalations` where the role's part of the template lists them, in the template's
    key order; `{}` for a role whose sub-schema is empty."""
    keys = halted(tool().payload_keys, tool_root(), figure)
    given = dict(data.get('figure-specific') or {})
    reasons = list(data.get('escalations') or [])
    derived = derived_payload(keys)
    twice = [k for k in derived if k in given]
    if twice:
        raise Refused(f'figure-specific carries {", ".join(twice)}, which come from escalations for '
                      f'{figure}; a field is not the parent\'s to give twice')
    if derived:
        unique = []
        for reason in reasons:
            if reason not in unique:
                unique.append(reason)
        given['escalations'] = len(reasons)
        given['escalation_reasons'] = unique
    return {k: given[k] for k in keys if k in given} if keys else {}


# ------------------------------------------------------------------ text editing

def last_line(node, lines):
    """The last line holding content of a block node, marks read from the composed node."""
    last = node.start_mark.line
    stack = [node]
    while stack:
        current = stack.pop()
        if isinstance(current, yaml.ScalarNode) or getattr(current, 'flow_style', False):
            end = current.end_mark
            last = max(last, end.line if end.column > 0 else end.line - 1)
        elif isinstance(current, yaml.MappingNode):
            for key, value in current.value:
                stack += [key, value]
        elif isinstance(current, yaml.SequenceNode):
            stack += list(current.value)
    while last > node.start_mark.line and not lines[last].strip():
        last -= 1
    return last


def dumped(value, indent):
    """`value` by `yaml.safe_dump`, block style, every line indented by `indent` spaces."""
    text = yaml.safe_dump(value, default_flow_style=False, sort_keys=False, allow_unicode=True,
                          width=1000000)
    if text.endswith('...\n'):
        text = text[:-len('...\n')]
    return [' ' * indent + line for line in text.rstrip('\n').split('\n')]


def scalar_text(value):
    """One scalar as YAML text on one line: a string double-quoted, the rest as safe_dump has them."""
    if isinstance(value, str):
        return json.dumps(value, ensure_ascii=False)
    return dumped(value, 0)[0]


def compose(text):
    root = yaml.compose(text, Loader=common.LOADER)
    if not isinstance(root, yaml.MappingNode):
        raise Refused('the record is not a mapping')
    return root


def child(node, key):
    """(key node, value node) of `key` in a mapping node, or (None, None)."""
    if not isinstance(node, yaml.MappingNode):
        return None, None
    for k, v in node.value:
        if k.value == key:
            return k, v
    return None, None


def node_at(root, keys):
    node = root
    for key in keys:
        if isinstance(key, int):
            node = node.value[key] if isinstance(node, yaml.SequenceNode) else None
        else:
            _k, node = child(node, key)
        if node is None:
            return None
    return node


def replace_span(text, node, new):
    """`text` with the node's own characters replaced by `new`."""
    return text[:node.start_mark.index] + new + text[node.end_mark.index:]


def replace_scalar(text, node, new):
    """A scalar's characters replaced by `new`, keeping the line breaks a block scalar's span ends
    with, so the next key stays on its own line."""
    span = text[node.start_mark.index:node.end_mark.index]
    tail = span[len(span.rstrip('\n')):] if getattr(node, 'style', None) in ('|', '>') else ''
    return replace_span(text, node, new + tail)


def insert_lines(text, at, new_lines):
    lines = text.split('\n')
    lines[at:at] = new_lines
    return '\n'.join(lines)


def mapping_indent(node, fallback):
    if isinstance(node, yaml.MappingNode) and node.value:
        return node.value[0][0].start_mark.column
    return fallback


def set_in_mapping(text, keys, key, value):
    """The mapping at `keys` with `key` set to `value`: its scalar replaced in place where it is a
    scalar, a null or a flow collection; otherwise a `key:` block added after the mapping's last
    line. Returns the new text."""
    root = compose(text)
    mapping = node_at(root, keys)
    if not isinstance(mapping, yaml.MappingNode):
        raise Refused(f'{".".join(map(str, keys)) or "the record"} is not a mapping')
    lines = text.split('\n')
    knode, vnode = child(mapping, key)
    indent = mapping_indent(mapping, 2)
    if knode is not None and (isinstance(vnode, yaml.ScalarNode) or vnode.flow_style):
        if isinstance(value, (dict, list)) and value:
            new_text = replace_scalar(text, vnode, '')
            at = knode.start_mark.line + 1
            return insert_lines(new_text, at, dumped(value, indent + 2))
        return replace_scalar(text, vnode, scalar_text(value) if not isinstance(value, (dict, list))
                              else ('{}' if isinstance(value, dict) else '[]'))
    if knode is not None:
        start, end = knode.start_mark.line, last_line(vnode, lines)
        del lines[start:end + 1]
        lines[start:start] = dumped({key: value}, indent)
        return '\n'.join(lines)
    at = last_line(mapping, lines) + 1
    return insert_lines(text, at, dumped({key: value}, indent))


def append_to_list(text, keys, items):
    """The list at `keys` with `items` appended: after its last item where it is a block list, in
    place of a flow list or a null, or as a new key of the mapping above it where it is absent. A flow
    list holding items is written again in block form, its items first, since nothing can be appended to
    `[…]` as a line; the write's proof checks the record parses to the same values plus `items`."""
    if not items:
        return text
    root = compose(text)
    parent = node_at(root, keys[:-1])
    knode, seq = child(parent, keys[-1])
    lines = text.split('\n')
    if knode is None:
        return set_in_mapping(text, keys[:-1], keys[-1], list(items))
    if isinstance(seq, yaml.SequenceNode) and not seq.flow_style and seq.value:
        dash = seq.start_mark.column
        at = last_line(seq, lines) + 1
        return insert_lines(text, at, dumped(list(items), dash))
    existing = []
    if isinstance(seq, yaml.SequenceNode) and seq.value:
        existing = common.load(text)
        for key in keys:
            existing = existing[key]
    if isinstance(seq, yaml.MappingNode) or (isinstance(seq, yaml.ScalarNode)
                                              and seq.value not in ('', '~', 'null')):
        raise Refused(f'{".".join(map(str, keys))} is not a list')
    indent = mapping_indent(parent, 2) + 2
    lines = replace_span(text, seq, '').split('\n')
    # The key's line, its value now gone, keeps no trailing space.
    lines[knode.start_mark.line] = lines[knode.start_mark.line].rstrip()
    return insert_lines('\n'.join(lines), knode.start_mark.line + 1, dumped(list(existing) + list(items), indent))


def append_list_item(text, key, item):
    """A top-level list (`lifecycle:`, `entries:`) with `item` appended after the last line of its
    last item."""
    return append_to_list(text, [key], [item])


def expect(document, change):
    """A deep copy of `document` with `change(copy)` applied: the document the write must parse to."""
    out = copy.deepcopy(document)
    change(out)
    return out


def save_proved(path, first, new_text, expected, what):
    """Read again just before writing, write, parse back; anything but `expected` restores the
    original bytes (or removes a new file) and refuses."""

    def check(_old, written):
        try:
            after = common.load(written)
        except yaml.YAMLError as exc:
            raise Refused(f'{path} does not parse after the write: {exc}')
        if after != expected:
            raise Refused(f'{path} does not parse to the record before plus {what}')

    common.save_checked(path, first, new_text, check)


class Writes:
    """The files a run wrote, so a failed proof restores every one."""

    def __init__(self):
        self.done = []

    def write(self, path, first, new_text, expected, what):
        try:
            save_proved(path, first, new_text, expected, what)
        except Refused:
            self.undo()
            raise
        self.done.append((path, first))

    def undo(self):
        for path, first in reversed(self.done):
            common.restore(path, first)
        self.done = []

    def paths(self):
        return [p for p, _f in self.done]


def read_bytes(path):
    return common.current_bytes(path)


def parsed(first, path):
    if first is None:
        return None
    try:
        return common.load(first.decode('utf-8'))
    except yaml.YAMLError as exc:
        raise Refused(f'{path} does not parse as YAML: {exc}')


def wrote_this_close(session_id, script, path):
    """True where `path` is in the `wrote` of a run-time row of `script` this session."""
    target = Path(path).resolve()
    for row in common.session_rows(session_id):
        if row.get('script') != script:
            continue
        for rel in row.get('wrote') or []:
            if common.repo_file(rel) == target:
                return True
    return False


def calls_rows(session_id, script, since):
    """This session's run-time rows of `script` at or after `since`, in file order."""
    return [r for r in common.session_rows(session_id)
            if r.get('script') == script and str(r.get('at') or '') >= str(since or '')]


def git_branch(folder):
    """`git -C <folder> rev-parse --abbrev-ref HEAD`."""
    code, out, err = common.git(folder, 'rev-parse', '--abbrev-ref', 'HEAD')
    if code != 0:
        raise CannotRun(f'git could not name the branch of {folder}: {err}')
    return out.strip()


def is_main_tree(folder):
    """True where `folder`'s working tree is its repository's main tree, not a worktree."""
    code, out, _err = common.git(folder, 'rev-parse', '--path-format=absolute', '--git-dir')
    common_dir = common.common_folder(folder)
    return code == 0 and common_dir is not None and Path(out.strip()).resolve() == common_dir


def current_phase(register_row):
    """The envelope phase block this session's records go under."""
    return register_row.get('envelope_phase')


# ------------------------------------------------------------------ the records tool, from close_facts.py

def records_tool():
    """create-task-records.py, loaded as a module for its vocabulary; exit 2 where it cannot be."""
    import importlib.util
    where = paths.TASK_RECORDS_TOOL
    if not where.is_file():
        raise CannotRun(f'task-records: the records tool is not at {where}')
    try:
        spec = importlib.util.spec_from_file_location('create_task_records', str(where))
        tool = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(tool)
    except Exception as exc:
        raise CannotRun(f'task-records: the records tool at {where} cannot be loaded: '
                        f'{type(exc).__name__}: {exc}')
    return tool


# ------------------------------------------------------------------ phase holders, from envelope_uncertainties.py

PHASE_BLOCK = re.compile(r'^phase_\d+_\w+$')


def holders(document):
    """[(keys to a flagged_uncertainties list, list)] for every phase block and phase_gates item."""
    out = []
    for key, value in document.items():
        if isinstance(key, str) and PHASE_BLOCK.match(key) and isinstance(value, dict):
            listed = value.get('flagged_uncertainties')
            if isinstance(listed, list):
                out.append(([key, 'flagged_uncertainties'], listed))
    gates = document.get('phase_gates')
    if isinstance(gates, list):
        for n, item in enumerate(gates):
            if isinstance(item, dict) and isinstance(item.get('flagged_uncertainties'), list):
                out.append((['phase_gates', n, 'flagged_uncertainties'],
                            item['flagged_uncertainties']))
    return out


# ------------------------------------------------------------------ the claimed set, from verify_claims.py

BRIEF = re.compile(r'-close-brief(?:-.*)?\.md$')
LISTED = re.compile(r'^\s*- (.+?)\s*$')
# A manifest line that starts its next field (`elapsed-minutes:`, `notes:` …), which ends the
# files-written list. A Windows path (`c:\…`) has no space after its colon, so it is no key.
MANIFEST_KEY = re.compile(r'^[a-z][a-z0-9-]*:(\s|$)')
# The key written otherwise: spelt with `_` or a space, emboldened, quoted or indented.
OTHER_KEY = re.compile(r'^\s*[*_`]*files[-_ ]written[*_`]*\s*:', re.I)
# A manifest line whose key begins `elapsed`, however spelt, emboldened or quoted, as OTHER_KEY reads
# files-written. No model writes an elapsed time.
ELAPSED_KEY = re.compile(r'^\s*(?P<key>[*_`"\']*elapsed[^:\n]*?[*_`"\']*)\s*:', re.I)
READABLE = ("write the paths on the files-written: line itself, separated by '; ', or as "
            "'- <path>' lines straight beneath an empty 'files-written:'; 'none' where the dispatch "
            "wrote no file")
# The first line is read by its prefix; text after the session id (a dispatch's note such as
# '(second dispatch; …)') is allowed.
# The input field holding the reviewer dispatch's manifest.
MANIFEST_FIELD = 'reviewer-manifest'
# The manifest's first line: `<reviewer> manifest — <session-id>`, a note after it allowed. The old first line,
# `Lane manifest — <letter> — <session-id>`, is refused naming the new form.
OLD_FIRST_LINE = re.compile(r'^Lane manifest — \S+ — ')
# Each store an id is minted in, and the form of its ids. `{figure}` is the invoking role; its two memory files are
# found under `ROLES_DIR/*/<role>/memory/`.
STORES = (
    ('GOTCHAS', re.compile(r'^## ((?:[A-Z]+-)?GOT-\d+) — ', re.M)),
    ('LESSONS', re.compile(r'^## ((?:[A-Z]+-)?LES-\d+) — ', re.M)),
)
FIGURE_STORES = (
    ('standing-rules.md', re.compile(r'^\| (\d+) \| \d{4}-\d\d-\d\d \|', re.M)),
    ('memory-{figure}.md', re.compile(r'^- \*\*(MT-[A-Za-z]+-\d+)', re.M)),
)


def manifest_head():
    """The words the manifest's first line opens with, before the session id."""
    return f'{paths.reviewer()} manifest'


class Claim:
    def __init__(self, path, claimant):
        self.path, self.claimants = path, [claimant]
        self.repo = common.repository_of(path)

    def rel(self):
        return self.path.relative_to(self.repo).as_posix() if self.repo else self.path.as_posix()


def manifest_given(data):
    """The input's `reviewer-manifest`, or None. An old name of the field is refused naming the
    new one, never read."""
    for old, new in common.renamed_keys().items():
        if new == MANIFEST_FIELD and old in data:
            raise Refused(f'{old} is renamed {MANIFEST_FIELD}: write the {paths.reviewer()} '
                          f'dispatch\'s manifest as {MANIFEST_FIELD}: {{agent-ids, manifest}}, with no dispatch key')
    return data.get(MANIFEST_FIELD)


def manifests(data, session_id):
    """[(label, agent ids, manifest text)] from `reviewer-manifest`, shape checked; the label
    is the reviewer's, as the cost keys carry it.

    `{agent-ids, manifest}`, `agent-ids` a non-empty list of strings, one per
    dispatch in order, and `manifest` the last dispatch's. The single `agent-id` is refused. The field holds the
    one manifest, with no dispatch key."""
    item = manifest_given(data)
    if item is None and not common.keeps_memory():
        return []
    if not isinstance(item, dict):
        raise Refused(f'{MANIFEST_FIELD} must be {{agent-ids, manifest}}: the {paths.reviewer()} dispatch\'s, or '
                      'memory_write.py\'s where it wrote in the dispatch\'s place')
    dispatch = paths.reviewer_word()
    ids = item.get('agent-ids')
    if (set(item) != {'agent-ids', 'manifest'}
            or not isinstance(ids, list) or not ids
            or not all(isinstance(i, str) and i.strip() for i in ids)
            or not isinstance(item['manifest'], str) or not item['manifest'].strip()):
        raise Refused(f'{MANIFEST_FIELD} must be {{agent-ids, manifest}}: agent-ids a '
                      'non-empty list of agent ids, one per dispatch in order, and manifest '
                      'the last dispatch\'s, non-empty')
    text = item['manifest']
    head = text.strip('\n').split('\n', 1)[0]
    first = re.match(rf'^{re.escape(manifest_head())} — (?P<session>[^\s()]+)(?:\s.*)?$', head)
    if not first or first.group('session') != session_id:
        old = (' (the lettered form `Lane manifest — B — …` is an older one)'
               if OLD_FIRST_LINE.match(head) else '')
        raise Refused(f'{MANIFEST_FIELD}: the first line is not "{manifest_head()} — {session_id}"{old}')
    # Read by its first word: 'complete, with one item deferred (…)' is complete; the whole line reaches the session
    # log in the manifest.
    for line in text.split('\n'):
        elapsed = ELAPSED_KEY.match(line)
        if elapsed:
            raise Refused(f"{MANIFEST_FIELD}: {elapsed.group('key')} is the close's to derive; remove that line "
                          '(session_log_entry.py derives it from the ledger)')
    status = (manifest_value(text, 'status') or '').split()
    if not status or status[0].rstrip(',;:.') != 'complete':
        raise Refused(f'{MANIFEST_FIELD}: status is not complete; the parent counts any '
                      'other a failed read')
    return [(dispatch, [i.strip() for i in ids], text)]


def manifest_value(text, key):
    for line in text.split('\n'):
        if line.startswith(f'{key}:'):
            return line[len(key) + 1:].strip()
    return None


def listed_paths(text):
    """The paths listed one per line beneath an empty `files-written:` line, each `- <path>`."""
    lines = text.split('\n')
    start = next((i for i, line in enumerate(lines) if line.startswith('files-written:')), None)
    found = []
    for line in lines[start + 1:] if start is not None else []:
        item = LISTED.match(line)
        if not item:
            break
        found.append(item.group(1))
    return found


def split_parts(item):
    """A list item naming several paths ('a, b, c') is split on ', ' where every part
    names an existing path, a part with no folder read in the first part's folder; otherwise it
    stays one path, as written."""
    parts = [p.strip().strip('`').strip() for p in item.split(', ')]
    if len(parts) < 2 or not all(parts):
        return [item]
    first = parts[0]
    folder = first.rsplit('/', 1)[0] + '/' if '/' in first else ''
    out = [first]
    for part in parts[1:]:
        out.append(part if '/' in part else folder + part)
    if all(common.repo_file(p).exists() for p in out):
        return out
    return [item]


def outside_brackets(value):
    """`value` split at each `; ` that lies outside round and square brackets, so a `; ` inside a path's bracketed note
    stays in the note."""
    parts, depth, start, i = [], 0, 0, 0
    while i < len(value):
        char = value[i]
        if char in '([':
            depth += 1
        elif char in ')]':
            depth = max(depth - 1, 0)
        elif depth == 0 and value.startswith('; ', i):
            parts.append(value[start:i])
            start = i + 2
            i += 2
            continue
        i += 1
    parts.append(value[start:])
    return parts


def note_start(item):
    """Where `item`'s trailing bracketed note begins, the brackets matched by balance: the index of the `(`
    that closes at the item's final `)`, the white space before it included; None where the item ends in no
    `)` or its brackets do not balance."""
    end = len(item.rstrip())
    if not end or item[end - 1] != ')':
        return None
    depth = 0
    for at in range(end - 1, -1, -1):
        if item[at] == ')':
            depth += 1
        elif item[at] == '(':
            depth -= 1
            if depth == 0:
                return len(item[:at].rstrip())
    return None


def without_note(item):
    """`item` less every trailing bracketed note, each found by balanced brackets, so a note
    quoting a bracketed heading leaves no part of itself on the path."""
    start = note_start(item)
    while start is not None:
        item = item[:start]
        start = note_start(item)
    return item


def unreadable_files_written(text):
    """Why `files-written:` holds text the reader does not take, or None: no files-written: line at all; a key written
    otherwise; a line beneath the key, before the next field, that is not a `- <path>` item straight beneath an empty
    key; or anything beneath a key line that names its paths, `none` or `[]` on it."""
    lines = text.split('\n')
    start = next((i for i, line in enumerate(lines) if line.startswith('files-written:')), None)
    if start is None:
        other = next((line for line in lines if OTHER_KEY.match(line)), None)
        if other is not None:
            return f'the key is written {other.strip()!r}, which the reader does not take'
        # A manifest with no files-written key is refused too.
        return 'the manifest holds no files-written: line'
    value = lines[start][len('files-written:'):].strip()
    listing = not value
    for line in lines[start + 1:]:
        if MANIFEST_KEY.match(line):
            return None
        if listing and LISTED.match(line):
            continue
        if not line.strip():
            listing = False
            continue
        where = 'beneath an empty key, not as a "- <path>" item straight beneath it' if not value \
            else f'beneath a key line that already reads {value!r}'
        return f'the line {line.strip()!r} stands {where}'
    return None


def manifest_paths(text):
    """Every path `files-written:` names, in either form the closes wrote: one line split on `; ` outside brackets,
    or a list one path per line beneath it. Each trailing bracketed note is removed; a list item naming several
    existing paths separated by ', ' is split."""
    value = manifest_value(text, 'files-written') or ''
    if value.strip().lower() in ('none', '[]'):
        return []
    return item_paths(outside_brackets(value) if value.strip() else listed_paths(text))


def item_paths(items):
    """The paths a list of manifest items names: each item's trailing bracketed notes removed and
    an item naming several existing paths separated by ', ' split."""
    found = []
    for item in items:
        item = item.strip()
        item = without_note(item)
        item = item.strip().strip('`').strip()
        if item:
            found += split_parts(item)
    return found


def in_workspace(path):
    """True where `path` lies under the workspace root, or inside this repository itself, which
    a worktree may hold outside that root."""
    return paths.is_inside(path, paths.workspace_root()) or paths.is_inside(path, paths.REPO_ROOT)


def under_constitution(path):
    """True where `path` lies under CONSTITUTION_DIR: this repository's, or the main
    tree's under the workspace root, which an absolute manifest path may name from a worktree."""
    if not paths.named('CONSTITUTION_DIR'):
        return False
    main = paths.workspace_root().joinpath(paths.repository_name(), *paths.relative('CONSTITUTION_DIR'))
    return paths.is_inside(path, paths.CONSTITUTION_DIR) or paths.is_inside(path, main)


def check_files_written(dispatch, text):
    """A dispatch manifest's files-written in a form the reader takes, refused naming the dispatch where not.
    close_input_check.py runs it too."""
    problem = unreadable_files_written(text)
    if problem:
        raise Refused(f'{MANIFEST_FIELD}: files-written: {problem}, so its paths '
                      f'would be read as none and nothing committed; {READABLE}')


def claimed_set(data, session_id):
    """The claimed set: [Claim], manifests first in dispatch order, then the run-time rows.

    The constitution guard: a claimed path under CONSTITUTION_DIR, whose text only a person changes, is
    refused, naming it and its claimant, so no script reading the set goes on and nothing is committed."""
    claims, by_path = [], {}

    def add(rel, claimant):
        path = common.repo_file(rel)
        if under_constitution(path):
            raise Refused(f'{path.as_posix()} lies under '
                          f'{paths.repository_name()}/{paths.text("CONSTITUTION_DIR")}/ (claimed by '
                          f'{claimant}); no dispatch writes to the constitution, and the close commits '
                          'nothing there')
        if BRIEF.search(path.name):
            return
        if path in by_path:
            if claimant not in by_path[path].claimants:
                by_path[path].claimants.append(claimant)
            return
        claim = Claim(path, claimant)
        by_path[path] = claim
        claims.append(claim)

    for dispatch, _agent, text in manifests(data, session_id):
        check_files_written(dispatch, text)
        for rel in manifest_paths(text):
            # A file in any repository under the workspace root may be claimed.
            if not in_workspace(common.repo_file(rel)):
                raise Refused(f'{common.repo_file(rel)} lies outside the workspace root '
                              f'{paths.workspace_root()} (claimed by {paths.reviewer()}); a manifest path '
                              'names a file in a repository under it: absolute, relative to the '
                              f'{paths.repository_name()} repository, or from the workspace root (projects/<repo>/…)')
            add(rel, paths.reviewer())
    for row in common.session_rows(session_id):
        for rel in row.get('wrote') or []:
            add(rel, row.get('script'))
    return claims


def is_task_record(path, task):
    """Whether `path` is a record of `task`: its lifecycle or envelope in the shape its home gives
    them, or a `<task>.yaml` or `<task>-<role>.yaml` in a figure-logs folder."""
    return (any(is_record_path(path, task, kind) for kind in ('lifecycle', 'envelope'))
            or (path.parent.name == 'figure-logs' and path.suffix == '.yaml'
                and (path.name == f'{task}.yaml' or path.name.startswith(f'{task}-'))))


def task_records(claims, tasks):
    """The claimed records of `tasks`."""
    return [c for c in claims if any(is_task_record(c.path, t) for t in tasks)]


def check_kickoff_checkout(data, session_id):
    """`kickoff-home` names the checkout on the task's own branch, the
    worktree where there is one. Refused, naming both, where a project kickoff's checkout and a
    claimed record of the held or follow-on task lie in one repository by git's common folder but
    in different working trees. Read only where `reviewer-manifest` is given: before the dispatches return
    no record is claimed."""
    if manifest_given(data) is None and common.keeps_memory():
        return
    tasks = list(data.get('held-task-ids') or [])
    if data.get('follow-on-task-id'):
        tasks.append(data['follow-on-task-id'])
    records = None
    for item in data.get('handoff-to') or []:
        if not isinstance(item, dict) or item.get('kickoff') is not True:
            continue
        home = item.get('kickoff-home')
        if not isinstance(home, str) or home == paths.repository_name():
            continue
        checkout = common.repository_of(paths.workspace_root() / home)
        mine = common.common_folder(checkout) if checkout is not None else None
        if mine is None:
            continue
        if records is None:
            records = task_records(claimed_set(data, session_id), tasks)
        for claim in records:
            if claim.repo is None or claim.repo == checkout:
                continue
            if common.common_folder(claim.repo) == mine:
                raise Refused(f'kickoff-home {home} names the checkout {checkout}, but the task\'s '
                              f'record {claim.path} is in {claim.repo}, another working tree of the '
                              'same repository; kickoff-home names the checkout on the task\'s own '
                              'branch, the worktree where there is one')


def check_project_branches(data, session_id):
    """Before any write to a project checkout, a claimed
    record's or the kickoff's, the checkout's branch is compared with the branch the task's queue
    entry names for that repository (`branch: <branch> on <repo>`). A mismatch, or a detached HEAD,
    is refused naming both; no branch named for that repository is a warning, and the close goes on.
    This repository is not a project checkout. Read only where `reviewer-manifest` is given."""
    if manifest_given(data) is None and common.keeps_memory():
        return
    held = list(data.get('held-task-ids') or [])
    tasks = held + ([data['follow-on-task-id']] if data.get('follow-on-task-id') else [])
    agents = common.common_folder(paths.REPO_ROOT)
    checkouts = []
    for claim in task_records(claimed_set(data, session_id), tasks):
        task = next(t for t in tasks if is_task_record(claim.path, t))
        if claim.repo is not None:
            checkouts.append((claim.repo, task))
    # Each item's kickoff is for its own task (handoff_items.py).
    import handoff_items
    for item in handoff_items.resolve(data):
        home = item.home
        if (item.task and item.kickoff is True and isinstance(home, str)
                and home != paths.repository_name()):
            checkout = paths.project_folder(home)
            if checkout is not None:
                checkouts.append((checkout, item.task))
    entries = {e['fields']['task-id']: e for e in
               queue_common.queue_entries(queue_common.queue_text())}
    seen = set()
    for checkout, task in checkouts:
        if (checkout, task) in seen or common.common_folder(checkout) == agents:
            continue
        seen.add((checkout, task))
        code, out, _err = common.git(checkout, 'symbolic-ref', '--short', 'HEAD')
        current = out.strip() if code == 0 else '(a detached HEAD)'
        named = handoff_items.named_branches((entries.get(task) or {}).get('fields', {}).get('branch'))
        names = handoff_items.repository_names(checkout)
        repo = next((n for n in named if n in names), None)
        shown = sorted(names, key=len)[0] if names else str(checkout)
        if repo is None:
            print(f'branch: {task}: the queue entry names no branch for {shown}; the checkout '
                  f'{checkout} is on {current}; going on')
            continue
        if named[repo] != current:
            raise Refused(f'{task}: the checkout {checkout} is on {current}, but the queue entry names '
                          f'{named[repo]} on {repo}; a project checkout is written only on the '
                          "task's own branch")


def record_of(claims, task, kind):
    """The one claimed path that is `task`'s `kind` (`lifecycle` or `envelope`), in the shape its home
    gives it (`records_common.is_record_path`)."""
    found = [c for c in claims if is_record_path(c.path, task, kind)]
    if len(found) != 1:
        raise Refused(f'{task}: {len(found)} claimed paths are the task\'s {kind} (in `{paths.text("TASK_DIR")}/{task}/` or a '
                      f'project\'s {kind}s folder); the close needs exactly one')
    return found[0]


def check_present(claims):
    """Every claimed path exists; the first that does not is a refusal naming it and its claimant."""
    for claim in claims:
        if not claim.path.exists():
            # Forward slashes on every machine, as the manifests write paths.
            raise Refused(f'claimed path missing: {claim.path.as_posix()} (claimed by '
                          f'{", ".join(claim.claimants)})')


def present_set(data, session_id):
    """The claimed set, refused where a claimed path does not exist: every
    script that reads the set refuses a missing path with exit 1, naming it, before it reads any
    file of the set."""
    claims = claimed_set(data, session_id)
    check_present(claims)
    return claims


def store_files(figure):
    """(rel, pattern) for each store, the memory files found for the invoking role."""
    out = [(paths.text(name), pattern) for name, pattern in STORES if paths.named(name)]
    for name, pattern in FIGURE_STORES if paths.named('ROLES_DIR') else ():
        wanted = name.format(figure=figure)
        found = sorted(paths.ROLES_DIR.glob(f'*/{figure}/memory/{wanted}'))
        if len(found) != 1:
            print(f"ids: {wanted}: {len(found)} found under {paths.text('ROLES_DIR')}/*/{figure}/memory/; not checked")
            continue
        out.append((found[0].relative_to(paths.REPO_ROOT).as_posix(), pattern))
    return out


def ids_at(ref, rel, pattern):
    if ref is None:
        where = paths.REPO_ROOT / rel
        text = where.read_text(encoding='utf-8') if where.is_file() else ''
    else:
        code, text, _err = common.git(paths.REPO_ROOT, 'show', f'{ref}:{rel}')
        if code != 0:
            text = ''
    return set(pattern.findall(text))


def minted_ids(figure, close_base, stores=None):
    """{store rel: ids the working tree holds and the close base did not}, from git."""
    return {rel: ids_at(None, rel, pattern) - ids_at(close_base, rel, pattern)
            for rel, pattern in (stores if stores is not None else store_files(figure))}
