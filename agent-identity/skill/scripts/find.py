#!/usr/bin/env python3
"""find.py: sort a project's files into agent files and those set aside.

Usage:
  find.py PROJECT [TARGET ...] [--harness NAME]

An agent file is one at a location its harness reads agents from:
  Claude Code      .claude/agents/, .md files, subfolders included
  Gemini CLI       .gemini/agents/, .md files
  Codex            .codex/agents/, .toml files, subfolders included
  GitHub Copilot   .github/agents/, .agent.md files

With no TARGET the whole project is searched: the Git top level of PROJECT, or PROJECT itself outside Git, without
.git/, node_modules/ and .claude/worktrees/. A TARGET is a file or a folder, by its path in PROJECT or its full path.
A folder gives the agent files at the four locations inside it.

--harness says which harness a named file is for when it is at none of the four locations: Claude Code, Claude Code
plugin, Gemini CLI, Codex or GitHub Copilot. A file at one of them keeps its own.

Output, one line for each file, separated by tabs: an agent file's path and harness, or the path, 'set aside' and the
reason. A path is relative to PROJECT where the file is inside it. Where a search sets aside more than 20 files for one
reason, one line stands for them: the first path and how many more there are. The last line gives the number of lines:
'[end: 8 lines]'. If it is missing, the output was cut short.

Exit codes: 0 done; 2 a usage error or an unreadable path; 3 nothing to review, because there is no agent file or
there are more than the 20 this skill is tested with. This script changes no file.
"""

import argparse
import os
import subprocess
import sys
from fnmatch import fnmatchcase

# Write no bytecode beside the scripts: a review changes no file, and an import would otherwise leave __pycache__.
sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import agentfile  # noqa: E402
import show  # noqa: E402

EXIT_DONE, EXIT_USAGE, EXIT_NONE = 0, 2, 3

# The most agent files a review has been tested with.
TESTED = 20

COPILOT = "GitHub Copilot"
# A pattern matches the end of a file's path: '*' within one name, and '**' any number of folders. Claude Code and
# Codex read the subfolders too. Gemini CLI does not, and GitHub Copilot's documentation does not say.
LOCATIONS = (
    (".claude/agents/**/*.md", "Claude Code"),
    (".gemini/agents/*.md", "Gemini CLI"),
    (".codex/agents/**/*.toml", "Codex"),
    (".github/agents/*.agent.md", COPILOT),
)
HARNESSES = ("Claude Code", "Claude Code plugin", "Gemini CLI", "Codex", COPILOT)

# Set aside wherever it is and whether or not it is named. Read before LOCATIONS, so that a README.md inside an
# agents folder is set aside.
INSTRUCTIONS = "project instructions: context for the agent, not an agent file"
SET_ASIDE = (
    ("CLAUDE.md", INSTRUCTIONS),
    ("CLAUDE.local.md", INSTRUCTIONS),
    ("AGENTS.md", INSTRUCTIONS),
    ("GEMINI.md", INSTRUCTIONS),
    (".gemini/system.md", INSTRUCTIONS),
    (".github/copilot-instructions.md", INSTRUCTIONS),
    (".github/instructions/**/*.instructions.md", INSTRUCTIONS),
    (".cursor/rules/*.mdc", INSTRUCTIONS),
    (".cursor/rules/*.md", INSTRUCTIONS),
    (".claude/output-styles/*.md", "an output style: it sets the main agent's tone, and is not an agent file"),
    ("README.md", "a README: documentation for people, not an agent file"),
    ("SKILL.md", "a skill: review it with `skill-judge`"),
    (".gemini/agents/_*", "Gemini CLI passes over a file whose name starts with `_`"),
)
# Set aside unless the user names the file and its harness. GitHub Copilot reads the first kind.
COPILOT_MD = ".github/agents/*.md"
NOT_AGENT_MD = "its name does not end in `.agent.md`: name it and say GitHub Copilot to have it reviewed"
OTHER_HARNESS = "an agent for a harness this skill does not cover"
UNKNOWN = "harness not known; say which harness it is for"
NOT_OPENED = "this folder cannot be opened, so it was not searched"

# The most files a search lists one by one where all are set aside for the same reason.
ONE_BY_ONE = 20

# A search passes over these, wherever they are. .claude/worktrees/ holds copies of the project.
SKIP_FOLDERS = (".git", "node_modules", ".claude/worktrees")


def _posix(path):
    return path.replace(os.sep, "/")


def _parts_match(parts, wanted):
    """Whether the parts of a path match a pattern's parts exactly, '**' standing for any number of them."""
    if not wanted:
        return not parts
    if wanted[0] == "**":
        return any(_parts_match(parts[n:], wanted[1:]) for n in range(len(parts) + 1))
    return bool(parts) and fnmatchcase(parts[0], wanted[0]) and _parts_match(parts[1:], wanted[1:])


def _ends_with(path, pattern):
    parts, wanted = _posix(path).split("/"), pattern.split("/")
    return any(_parts_match(parts[n:], wanted) for n in range(len(parts)))


def _in_other_agents_folder(shown):
    """Whether a path has a harness's agents folder in it, such as .opencode/agents/, that is none of the four."""
    ours = {pattern.split("/")[0] for pattern, _ in LOCATIONS}
    folders = shown.split("/")[:-1]
    return any(one[:1] == "." and one not in ours and two == "agents" for one, two in zip(folders, folders[1:]))


def classify(path, shown, named, harness):
    """(harness, None) for an agent file, (None, reason) for one set aside, or (None, None) for any other file."""
    for pattern, reason in SET_ASIDE:
        if _ends_with(path, pattern):
            return None, reason
    for pattern, its_own in LOCATIONS:
        if _ends_with(path, pattern):
            return its_own, None
    if _ends_with(path, COPILOT_MD) and not (named and harness == COPILOT):
        return None, NOT_AGENT_MD
    if named and harness:
        return harness, None
    if _in_other_agents_folder(shown):
        return None, OTHER_HARNESS
    return None, UNKNOWN if named else None


def top_level(project):
    """The Git top level of a folder, or the folder itself outside Git."""
    try:
        git = subprocess.run(["git", "-C", project, "rev-parse", "--show-toplevel"],
                             capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return project
    top = git.stdout.strip()
    return top if git.returncode == 0 and top and not os.path.samefile(top, project) else project


def _display(path, project):
    """A path as it is printed: relative to the project where it is inside it, with forward slashes always."""
    for base in (os.path.abspath(project), os.path.realpath(project)):
        if os.path.commonprefix([path, base + os.sep]) == base + os.sep:
            return _posix(os.path.relpath(path, base))
    return _posix(path)


def _grouped(aside):
    """The (path, reason) rows of a search, with one row for each reason that more than ONE_BY_ONE files share."""
    paths = {}
    for path, reason in sorted(aside):
        paths.setdefault(reason, []).append(path)
    return [(path, reason) for reason, all_of in paths.items() for path in (
        all_of if len(all_of) <= ONE_BY_ONE else [f"{all_of[0]} and {len(all_of) - 1} more"])]


def search(project, targets=(), harness=None):
    """The agent files as (path, harness) and the files set aside as (path, reason), each sorted by path.

    With no targets, every file of the project. A file set aside by its name in targets has a row of its own, and those
    a search comes upon may share one (_grouped). Raise agentfile.Unreadable for a path that does not exist.
    """
    if not os.path.isdir(project):
        raise agentfile.Unreadable(f"{project} cannot be read: no such folder")
    agents, by_name, by_search, seen = [], [], [], set()

    def sort(path, named=False):
        path = os.path.abspath(path)
        if path not in seen:
            seen.add(path)
            shown = _display(path, project)
            its_own, reason = classify(path, shown, named, harness)
            if its_own:
                agents.append((shown, its_own))
            elif reason:
                (by_name if named else by_search).append((shown, reason))

    def not_opened(error):
        by_search.append((_display(os.path.abspath(error.filename), project), NOT_OPENED))

    def sort_folder(folder):
        for root, folders, files in os.walk(folder, onerror=not_opened):
            folders[:] = [name for name in folders
                          if not any(_ends_with(os.path.join(root, name), skipped) for skipped in SKIP_FOLDERS)]
            for name in files:
                sort(os.path.join(root, name))

    paths = [os.path.join(project, target) for target in targets]
    for target, path in zip(targets, paths):
        if not os.path.exists(path):
            raise agentfile.Unreadable(f"{target} cannot be read: no such file or folder")
        # The files come before the folders, so that a file named beside its own folder still counts as named.
        if not os.path.isdir(path):
            sort(path, named=True)
    for folder in filter(os.path.isdir, paths) if targets else [top_level(project)]:
        sort_folder(folder)
    return sorted(agents), sorted(by_name + _grouped(by_search))


def nothing_to_review(agents, aside):
    """Why what a search found cannot be reviewed, or None where it can."""
    if len(agents) > TESTED:
        return (f"{len(agents)} agent files found, and this skill is tested with up to {TESTED} at once. "
                "Name a folder or some of the files to review.")
    if not agents:
        what_next = "Each file set aside is listed with its reason." if aside else "Name a file or a folder to review."
        return f"No agent file found. {what_next}"
    return None


def main(argv):
    parser = argparse.ArgumentParser(description=__doc__, usage=argparse.SUPPRESS, allow_abbrev=False,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("project", metavar="PROJECT")
    parser.add_argument("targets", metavar="TARGET", nargs="*")
    parser.add_argument("--harness", metavar="NAME", choices=HARNESSES)
    args = parser.parse_intermixed_args(argv)
    try:
        agents, aside = search(args.project, args.targets, args.harness)
    except agentfile.Unreadable as error:
        print(f"find.py: {error}", file=sys.stderr)
        return EXIT_USAGE
    reason = nothing_to_review(agents, aside)
    if reason:
        print(f"find.py: {reason}", file=sys.stderr)
    rows = [] if len(agents) > TESTED else agents + [(path, "set aside", why) for path, why in aside]
    show.print_lines(["\t".join(row) for row in rows])
    return EXIT_NONE if reason else EXIT_DONE


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
