"""The input's `handoff-to` list, each item resolved to the task it hands on.

A session sometimes hands on more than one piece of work, so each item can name its `task-id`. A module, not a script:
it is imported, never run, records no run time and does nothing at import.

    resolve(data)           every item, each with its task, role, who-part, kickoff flag and
                            kickoff-home; refused, naming the item, where the list does not read
    for_task(items, task)   the item that hands `task` on, or None
    is_multi(data)          True where the input hands on more than one piece of work
    check(data)             the list's rules, for close_facts.py's input checks

    named_branches, repository_names, without_notes, AND, BRANCH_ON
                            the `<branch> on <repo>` parts a `branch:` value names
    kickoff_pointer, kickoff_path, pointer_file, handoff_who
                            the kickoff pointer a close writes for an item, and the file it names
    kickoff_home_of(data, task)
                            the `kickoff-home` of the item handing `task` on

One item with no `task-id` reads as it always has: its task is the follow-on where it differs from
the primary held task, else the primary, else none (a close to triage holding no task), and every
held task is handed to it. More than one item, or any item naming `task-id`, is a several-target
close: every item names its own `task-id`, each once; each is a held task or the follow-on; every
held task and the follow-on is named, except a succession's source whose disposition is
`completed` or `superseded`, which hands to nobody and may not be named. Each such item carries its
own composed parts, which a single-item close keeps at the top of the input: `kickoff-parts`,
`read-order`, `kickoff-task-line` and `kickoff-goal` where it writes a kickoff, and
`postbox-heading` and `postbox-body` where it names a role other than triage. `view(data)` gives
the script the input as that item sees it: the item's own parts in place of the top-level ones, so a
part an item lacks is absent and the script that needs it refuses, naming it.
"""

import re

import close_common as common
import paths
from close_stamp import Faults, Refused

# The keys an item may carry: who and where, then its own composed parts. `branch`: the repositories the item's task
# works in that its queue entry's `branch:` does not name, as `<branch> on <repo>` parts joined by `; `. `environment`:
# the machine the next act should run on, a folder the machine declarations give, optional.
ITEM_KEYS = ('task-id', 'figure', 'environment', 'kickoff', 'kickoff-home', 'branch')
# A key an item once took, whose name is now the record's field for a group: an item carrying it is
# refused, naming `environment`.
RETIRED_KEY = 'geography'
OWN_PARTS = ('kickoff-parts', 'read-order', 'kickoff-task-line', 'kickoff-goal', 'postbox-heading',
             'postbox-body')
KICKOFF_PARTS = ('kickoff-parts', 'read-order', 'kickoff-task-line', 'kickoff-goal')
POSTBOX_PARTS = ('postbox-heading', 'postbox-body')
# A succession source with one of these dispositions hands to nobody (queue_upsert.py's write_source).
NO_NEXT_HOLDER = ('completed', 'superseded')
# The word a handoff gives for the person who decides, whatever name the settings give them.
USER_WORD = 'user'


def user_word():
    """The person who decides, as one word a queue heading holds: their name in the settings, else `user`."""
    return USER_WORD if paths.user() == paths.TEXTS['user'] else '-'.join(paths.user().lower().split())


def handed_to(figure):
    """The word the records give for whoever an item names: `user`, and the settings' name in any case, are the person
    who decides; every other word stands."""
    given = str(figure or '').strip()
    return user_word() if given.lower() in (USER_WORD, user_word(), paths.user().lower()) else given


def without_inbox(figure):
    """The name a message gives whoever has no inbox even where every role has a folder, triage and the person who
    decides; None for a role."""
    given = handed_to(figure)
    return given if given == 'triage' else paths.user() if given == user_word() else None


def has_inbox(figure):
    """Whether an entry is written for `figure`: not for triage or the user, and for nobody where no role has a
    folder."""
    return paths.named('ROLES_DIR') and without_inbox(figure) is None


class Item:
    """One `handoff-to` item and the task it hands on."""

    def __init__(self, index, raw, task, multi):
        self.index, self.raw, self.task, self.multi = index, raw, task, multi
        self.figure = handed_to(raw.get('figure'))
        environment = raw.get('environment')
        self.environment = str(environment).strip() if environment else None
        self.kickoff = raw.get('kickoff')
        home = raw.get('kickoff-home')
        self.home = home.strip() if isinstance(home, str) else None
        branch = raw.get('branch')
        self.branch = branch.strip() if isinstance(branch, str) else None

    @property
    def who(self):
        """The who-part: `<role>`, then ` (<environment>)` where the item gives one."""
        return f'{self.figure} ({self.environment})' if self.environment else self.figure

    def label(self):
        """How a refusal names this item."""
        return f'handoff-to item {self.index + 1}' + (f' ({self.task})' if self.task else '')

    def view(self, data):
        """The input as this item sees it: `handoff-to` this item alone; in a several-target close
        the top-level composed parts removed and the item's own laid in their place; in a
        single-item close any part the item carries laid over the top-level one."""
        seen = dict(data)
        seen['handoff-to'] = [self.raw]
        if self.multi:
            for key in OWN_PARTS:
                seen.pop(key, None)
        for key in OWN_PARTS:
            if key in self.raw:
                seen[key] = self.raw[key]
        return seen


def _items(data):
    items = data.get('handoff-to')
    if not isinstance(items, list) or not items:
        raise Refused('handoff-to must be a list of at least one item')
    for index, item in enumerate(items):
        if not isinstance(item, dict):
            raise Refused(f'handoff-to item {index + 1} is not a mapping')
    return items


def is_multi(data):
    items = data.get('handoff-to')
    if not isinstance(items, list):
        return False
    return len(items) > 1 or any(isinstance(i, dict) and 'task-id' in i for i in items)


def _scope(data):
    """(held tasks, follow-on or None, succession source needing no item or None)."""
    held = [t for t in data.get('held-task-ids') or [] if isinstance(t, str)]
    follow = data.get('follow-on-task-id')
    follow = follow if isinstance(follow, str) and follow and follow != (held[0] if held else None) \
        else None
    source = held[0] if follow and held and data.get('source-task-disposition') in NO_NEXT_HOLDER \
        else None
    return held, follow, source


def branch_parts(value):
    """The item's `branch`, checked: text whose every `;` part reads `<branch> on <repo>`, as the
    queue's `branch:` does (handoff_items.named_branches); refused where it does not."""
    shape = ('branch must be `<branch> on <repo>` parts joined by `; `, naming the repositories the '
             "queue entry's branch: does not")
    if not isinstance(value, str) or not value.strip():
        raise Refused(f'branch {value!r}: {shape}')
    for part in without_notes(value).split(';'):
        first = AND.split(part.split(' — ')[0])[0]
        if not BRANCH_ON.match(first):
            raise Refused(f'branch part {part.strip()!r}: {shape}')
    return value.strip()


def resolve(data):
    """Every item of `handoff-to`, each with its task (module docstring). Refused, naming the item,
    where an item is not one word, its kickoff flag is not true or false, it names a key outside
    ITEM_KEYS and OWN_PARTS or the retired key, its `environment` is no declared machine
    (close_common.declared_environment), its `branch` does not read, or the
    several-target rules fail. Every item's faults are raised together;
    the several-target rules wait until every item reads."""
    items = _items(data)
    multi = is_multi(data)
    held, follow, source = _scope(data)
    resolved = []
    faults = Faults()
    for index, raw in enumerate(items):
        own = Faults()
        with own.field():
            if RETIRED_KEY in raw:
                raise Refused(f'handoff-to item {index + 1} carries {RETIRED_KEY}, which the OKF profile '
                              'retired: name the machine the next act should run on as environment, '
                              'a declared machine, or name none')
        with own.field():
            outside = sorted(str(k) for k in raw if k not in ITEM_KEYS + OWN_PARTS + (RETIRED_KEY,))
            if outside:
                raise Refused(f'handoff-to item {index + 1} carries keys an item does not take: '
                              f'{", ".join(outside)}')
        task = None
        with own.field():
            if multi:
                task = raw.get('task-id')
                if not isinstance(task, str) or not task.strip():
                    raise Refused(f'handoff-to item {index + 1} names no task-id; where the close '
                                  'hands on more than one piece of work, every item names the task '
                                  'it hands on')
                task = task.strip()
            else:
                task = follow or (held[0] if held else None)
        item = Item(index, raw, task, multi)
        with own.field():
            if not item.figure or ' ' in item.figure:
                raise Refused(f'{item.label()} names {item.figure!r}, which is not one word')
        with own.field():
            if not isinstance(item.kickoff, bool):
                raise Refused(f'{item.label()}: kickoff {item.kickoff!r} is not true or false')
        if raw.get('environment') is not None:
            with own.field():
                import close_common
                try:
                    close_common.declared_environment(raw['environment'])
                except Refused as exc:
                    raise Refused(f'{item.label()}: {exc}')
        if 'branch' in raw:
            with own.field():
                try:
                    branch_parts(raw['branch'])
                except Refused as exc:
                    raise Refused(f'{item.label()}: {exc}')
        if own.found:
            faults.found += own.found
        else:
            resolved.append(item)
    faults.done()
    if multi:
        named = [i.task for i in resolved]
        twice = sorted({t for t in named if named.count(t) > 1})
        with faults.field():
            if twice:
                raise Refused(f'handoff-to names {", ".join(twice)} in more than one item; each task '
                              'is handed on once')
        allowed = set(held) | ({follow} if follow else set())
        for item in resolved:
            with faults.field():
                if item.task not in allowed:
                    raise Refused(f'{item.label()}: {item.task} is neither held by this session nor '
                                  f'its follow-on; open its queue entry first, on the word of {paths.user()}, so '
                                  'the session holds it (session-handover/queue-rules.md)')
                if item.task == source:
                    raise Refused(f'{item.label()}: {item.task} is the succession\'s source, whose '
                                  f'disposition {data.get("source-task-disposition")} hands it to '
                                  'nobody')
        wanted = [t for t in held + ([follow] if follow else []) if t != source]
        missing = [t for t in wanted if t not in named]
        with faults.field():
            if missing:
                raise Refused(f'handoff-to names no item for {", ".join(missing)}; where the close '
                              'hands on more than one piece of work, every held task and the '
                              'follow-on is handed on by its own item')
        faults.done()
    return resolved


def for_task(items, task):
    """The item handing `task` on: in a single-item close the one item, for any task; in a
    several-target close the item naming it, or None."""
    if len(items) == 1 and not items[0].multi:
        return items[0]
    return next((i for i in items if i.task == task), None)


def check(data):
    """The list's rules (module docstring), and in a several-target close each item's own parts
    present where it needs them. Raises Refused naming the item and the part."""
    items = resolve(data)
    if not is_multi(data):
        return items
    faults = Faults()
    for item in items:
        with faults.field():
            if item.kickoff is True:
                lacking = [k for k in KICKOFF_PARTS if k not in item.raw]
                if lacking:
                    raise Refused(f'{item.label()} writes a kickoff, and carries no '
                                  f'{", ".join(lacking)}; where the close hands on more than one '
                                  'piece of work, each item carries its own')
        with faults.field():
            if has_inbox(item.figure):
                lacking = [k for k in POSTBOX_PARTS if k not in item.raw]
                if lacking:
                    raise Refused(f'{item.label()} names {item.figure}, and carries no '
                                  f'{", ".join(lacking)} for its postbox entry; where the close hands '
                                  'on more than one piece of work, each item carries its own')
    faults.done()
    return items


# ------------------------------------------------------------------ branch names, from verify_claims.py

# `<branch> on <repo>`, the parts of a queue entry's `branch:` value separated by `;` or `and`, a note
# after it allowed: `dates on notes-app (worktree …); main on recipes`, and `main on notes-app and
# recipes`, which names main on both.
BRANCH_ON = re.compile(r'^\s*`?(?P<branch>[^\s`]+)`?\s+on\s+`?(?P<repo>[^\s`(;,]+?)`?(?:[\s(.,].*)?$')
BARE_REPOSITORY = re.compile(r'^\s*`?(?P<repo>[^\s`(;,]+?)`?[.,]?\s*$')
AND = re.compile(r'\s+and\s+')


def without_notes(value):
    """`value` less every bracketed note, brackets matched by balance, and less any note after
    ` — `, so a separator inside a note is never read."""
    out, depth = [], 0
    for char in value:
        if char in '([':
            depth += 1
        elif char in ')]':
            depth = max(depth - 1, 0)
        elif depth == 0:
            out.append(char)
    return ''.join(out)


def named_branches(value):
    """{repository name: branch} from a queue entry's `branch:` value: each part separated by `;` or
    `and` reads `<branch> on <repo>`, and a part naming a repository alone takes the branch before it
    (`main on notes-app and recipes`). The first branch named for a repository stands."""
    found = {}
    for part in without_notes(str(value or '')).split(';'):
        branch = None
        for piece in AND.split(part.split(' — ')[0]):
            match = BRANCH_ON.match(piece)
            if match:
                branch = match.group('branch')
                found.setdefault(match.group('repo').rstrip('.'), branch)
                continue
            bare = BARE_REPOSITORY.match(piece)
            if bare and branch is not None:
                found.setdefault(bare.group('repo'), branch)
    return found


def repository_names(checkout):
    """The names a queue entry may give the repository `checkout` belongs to: its main clone's folder
    name and that folder's path from the workspace root, with and without `projects/`."""
    common_dir = common.common_folder(checkout)
    if common_dir is None:
        return set()
    main = common_dir.parent
    names = {main.name}
    if paths.is_inside(main, paths.workspace_root()):
        rel = main.resolve().relative_to(paths.workspace_root().resolve()).as_posix()
        names |= {rel, rel[len('projects/'):] if rel.startswith('projects/') else rel}
    return names


# ------------------------------------------------------------------ kickoff pointers, from queue_upsert.py

ON_REPOSITORY = re.compile(r'\bon (\S+)')


def project_kickoffs():
    """The kickoff folder of a project repository's own records, from that repository's root, a slash at its end."""
    return f"{paths.text('PROJECT_RECORDS_DIR')}/kickoffs/"


def in_project(pointer):
    """Whether a kickoff pointer names a file in a project repository's records, not in this repository's."""
    return f'/{project_kickoffs()}' in pointer and not pointer.startswith(f'{paths.repository_name()}/')


def kickoff_path(handoff_figure, invoking_figure, session_date, task_id, kickoff_home=None):
    """The kickoff pointer: null for `triage`; otherwise in the kickoff folder of the handoff role, or of the invoking
    role for `self` (paths.kickoff_folder), named `<session-date>-<task-id>-for-<role>.md`, `<task-id>` being the task
    the kickoff is for. For a project `kickoff-home` it is in that repository's own records folder,
    `<kickoff-home>/<PROJECT_RECORDS_DIR>/kickoffs/<session-date>-<task-id>-for-<role>.md`. kickoff_stamp.py imports
    this rather than deriving the path again."""
    if handoff_figure == 'triage':
        return None
    figure = invoking_figure if handoff_figure == 'self' else handoff_figure
    name = f'{session_date}-{task_id}-for-{figure}.md'
    if kickoff_home is not None and kickoff_home != paths.repository_name():
        return f'{kickoff_home}/{project_kickoffs()}{name}'
    return f'{paths.repository_name()}/{paths.kickoff_folder(figure).relative_to(paths.REPO_ROOT).as_posix()}/{name}'


def pointer_file(pointer):
    """The file a kickoff pointer names, or None for a form no rule reads: `<this repository's name>/<rest>` and the
    older `sessions/<rest>` against the repository's root, and a project's
    `<home>/<PROJECT_RECORDS_DIR>/kickoffs/<name>` against the workspace root."""
    own = f'{paths.repository_name()}/'
    if pointer.startswith(own):
        return paths.REPO_ROOT / pointer[len(own):]
    if pointer.startswith('sessions/'):
        return paths.REPO_ROOT / pointer
    if in_project(pointer):
        return paths.workspace_root() / pointer
    return None


def kickoff_pointer(who_figure, invoking, session_date, kickoff_home, kickoff_flag, fact, task_id):
    """The kickoff pointer a close writes for `task_id`, or None (written null). This repository's own path
    where neither field of `fact` names a project and no kickoff-home is given, or where kickoff-home
    is this repository; the question of which one, exit 1, where a field names a project and no kickoff-home is given;
    a project's own path where kickoff-home names a repository's top under the workspace root. An item with
    `kickoff: false` writes null: no file will exist. `triage` writes null. queue_upsert.py's queue write and
    `stamp_memory_brief.py`'s argument 13 both call it, so the brief, the queue and the kickoff name one file."""
    if not kickoff_flag:
        return None
    path = kickoff_path(who_figure, invoking, session_date, task_id)
    if path is None:
        return None
    if kickoff_home is None:
        if names_project(fact):
            raise Refused(ask_kickoff_home(task_id))
        return path
    if paths.project_folder(kickoff_home) is None:
        raise Refused(f'{task_id}: kickoff-home {kickoff_home} names '
                      f'{paths.workspace_root() / kickoff_home}, which is not the top of a '
                      'repository under the workspace root')
    return kickoff_path(who_figure, invoking, session_date, task_id, kickoff_home)


def other_repositories(branch):
    """The repositories a queue `branch` value names other than this one (`<branch> on <repo>`)."""
    named = [r.strip('`.,;:') for r in ON_REPOSITORY.findall(branch or '')]
    return [r for r in named if r and r != paths.repository_name()]


def names_project(fact):
    """The entry's `kickoff:` points into a project's kickoffs folder, or its `branch:` names
    a repository other than this one. Either field naming a project is enough to ask."""
    kickoff = fact.get('kickoff') or ''
    return in_project(kickoff) or bool(other_repositories(fact.get('branch')))


def ask_kickoff_home(task):
    """The question of the kickoff's home, put to the user through the parent: exit 1, nothing written."""
    return (f'Where does the kickoff for {task} go? Set kickoff-home on its handoff-to item: '
            f'{paths.repository_name()}, or the project repository.')


def handoff_who(data, item=None):
    """(<who>, <who-figure>, <kickoff-home>, <kickoff>) of `item`, a `handoff_items.Item`, or of
    the input's one `handoff-to` item. A close handing on more than one piece of work names each
    item's task, and the caller passes the item it writes for. `kickoff-home` is optional;
    `kickoff` is true or false."""
    if item is None:
        items = resolve(data)
        if len(items) != 1:
            raise Refused(f'handoff-to holds {len(items)} items, and this reader takes one; name the '
                          'item it writes for')
        item = items[0]
    home = item.raw.get('kickoff-home')
    if home is not None and (not isinstance(home, str) or not home.strip()
                             or len(home.split()) != 1):
        raise Refused(f'handoff-to: kickoff-home {home!r} is not one word; it names where the '
                      f'kickoff goes: {paths.repository_name()}, or the project repository')
    return item.who, item.figure, item.home, item.kickoff


# ------------------------------------------------------------------ an item's kickoff-home, from close_facts.py

def kickoff_home_of(data, task=None):
    """The `kickoff-home` of the handoff-to item handing `task` on (handoff_items.py), or None."""
    try:
        item = for_task(resolve(data), task)
    except Refused:
        return None
    return item.home if item is not None else None
