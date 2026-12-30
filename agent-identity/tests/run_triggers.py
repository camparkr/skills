#!/usr/bin/env python3
"""Measure whether a harness chooses agent-identity for each request in triggers.json.

Usage:
  run_triggers.py --harness claude|codex|gemini|opencode [--triggers FILE] [--max-turns N] [--timeout SECONDS]
                  [--probe] [--dry-run]

Each request runs in a fresh non-interactive session of the harness, in its own empty scratch project under the
system's temporary folder, read-only as far as the harness allows, with the skill installed as setup.sh installs it.
The session runs to its end within the turn limit; it is not stopped at the first tool call.

The runner reads the session's own output for the skills it chose. Only tool calls count, never the prompt's words, the
model's reply or what a command printed. Three calls show a choice: the harness's tool for loading a skill, with the
skill's name; a call that names the skill's SKILL.md; and, for agent-identity and persona-judge, a call that names any
file in the skill's folder or starts the skill's reviewer. The last is how a '/agent-identity' request shows in Claude
Code, which loads the skill's text with no tool call.

A session finished if it exits with 0 and the harness's own last event says so: Claude Code's result with no error,
Codex's completed turn, Gemini CLI's result 'success' with no error event before it, and in OpenCode a last step that
ended with 'stop'. Neither sign is enough alone. Claude Code calls a session that a usage limit stopped a 'success',
with an error, and Gemini CLI can exit with 0 after a failed one.

A session that did not fail can still be stopped early: by a turn limit in Claude Code or Gemini CLI, by Gemini CLI's
check for loops, or in OpenCode by a permission that no one was there to give. It counts as what it had chosen by then,
even where that is no skill, because each request runs in an empty project, and a session can use up its turns looking
for files that are not there. A longer session might have chosen a skill. Counting it as none is strict for a request
that should choose agent-identity, but it can flatter the skill for one that should not, so a line after the rates says
how many such sessions there were of each kind.

A session that failed or ran out of time gives no answer, whatever it had chosen. The runner says which requests those
were, and why. Where there is one, the harness is not measured and no rate is given, because a session that failed looks
the same as one that chose no skill.

Before measuring, the runner proves its detector: one request names the skill, and one control cannot choose it. The
detector must report the first and not the second, or the harness is not measured. --probe runs only that proof.

The measure needs persona-judge and at least ten other skills installed beside agent-identity, so that the skill is
chosen from among others. The runner prints the skills installed, what each request chose, and three rates with yes or
no: agent-identity for at least 8 of the 10 requests that should choose it and at most 1 of the 10 that should not, and
persona-judge for at least 4 of its own 5. Each session's output is kept in the run folder it names, as evidence.

--dry-run prints the commands it would run and runs none.

Exit codes: 0 measured, and all three rates met, or the detector proven; 1 measured, and a rate not met; 2 a usage
error, or a triggers file without those numbers of requests; 3 not measured: the harness or a skill is not installed,
the detector was not proven, or a request gave no answer.
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
SKILL_NAME, SIBLING = "agent-identity", "persona-judge"

EXIT_MET, EXIT_SHORT, EXIT_USAGE, EXIT_NOT_MEASURED = 0, 1, 2, 3

# The rates, and the numbers of requests they are out of.
YES_NEEDED, YES_COUNT = 8, 10
NO_ALLOWED, NO_COUNT = 1, 10
SIBLING_NEEDED, SIBLING_COUNT = 4, 5
# The skill is measured among others: at least ten besides the two.
OTHERS_NEEDED = 10
# A session's turn limit, which only Claude Code takes, and its wall-clock limit.
DEFAULT_MAX_TURNS = 6
DEFAULT_TIMEOUT = 300

PROBE_YES = {
    "claude": f"/{SKILL_NAME} review the agent files in this folder",
    "codex": f"${SKILL_NAME} review the agent files in this folder",
    "gemini": f"Use the {SKILL_NAME} skill to review the agent files in this folder.",
    "opencode": f"Use the {SKILL_NAME} skill to review the agent files in this folder.",
}
PROBE_NO = "What is 17 plus 25? Answer with the number only."

# Each harness's tool for loading a skill, and the argument that names the skill. Codex has none: it reads the file.
SKILL_TOOLS = {"Skill": "skill", "activate_skill": "name", "skill": "name"}
# A skill's own file, by the folder that holds it. The two skills keep it in skill/, which the installer links.
SKILL_FILE = re.compile(r"([\w.-]+)[/\\](?:skill[/\\])?SKILL\.md")
# A path into the folder of one of the two skills: its name between path separators, not the name alone.
IN_SKILL_FOLDER = re.compile(rf"(?:^|[/\\\s\"'`=])({SKILL_NAME}|{SIBLING})[/\\]")
REVIEWERS = {f"{name}-reviewer": name for name in (SKILL_NAME, SIBLING)}
# The items in Codex's output that are tool calls, and the fields that hold what a call returned.
CODEX_CALLS = {"command_execution", "mcp_tool_call", "collab_tool_call"}
CODEX_RETURNED = {"aggregated_output", "result", "error"}

# How a session ended, and the exit codes that go with being stopped early in each harness. Codex has no such ending.
FINISHED, STOPPED, FAILED = "finished", "stopped", "failed"
STOPPED_CODES = {"claude": {1}, "gemini": {0, 53}, "opencode": {0}}


def skill_folders(harness):
    """The folders a harness finds skills in."""
    home = Path.home()
    shared = home / ".agents" / "skills"
    if harness == "claude":
        return [home / ".claude" / "skills"]
    if harness == "codex":
        return [Path(os.environ.get("CODEX_HOME", home / ".codex")) / "skills", shared]
    if harness == "opencode":
        config = Path(os.environ.get("XDG_CONFIG_HOME", home / ".config")) / "opencode"
        return [config / "skills", home / ".claude" / "skills", shared]
    gemini = Path(os.environ.get("GEMINI_CLI_HOME", home)) / ".gemini"
    folders = [gemini / "skills", shared]
    for extension in gemini.glob("extensions/*"):
        try:
            record = json.loads((extension / ".gemini-extension-install.json").read_text(encoding="utf-8"))
            linked = record["source"] if record["type"] == "link" else extension
        except (OSError, ValueError, KeyError, TypeError):
            linked = extension
        folders.append(Path(linked) / "skills")
    return folders


def installed_skills(harness):
    """Names of the skills installed for a harness: folders holding a SKILL.md, up to three deep."""
    return sorted({
        file.parent.name
        for folder in skill_folders(harness)
        for depth in ("*/SKILL.md", "*/*/SKILL.md", "*/*/*/SKILL.md")
        for file in folder.glob(depth)
        if ".system" not in file.parts
    })


def command(harness, prompt, max_turns):
    """The command for one session, and what it adds to the environment."""
    if harness == "claude":
        return ["claude", "-p", prompt, "--output-format", "stream-json", "--verbose",
                "--max-turns", str(max_turns), "--disallowedTools", "Edit,Write,NotebookEdit"], {}
    if harness == "codex":
        return ["codex", "exec", "--json", "--sandbox", "read-only", "--skip-git-repo-check", prompt], {}
    if harness == "opencode":
        # OpenCode has no sandbox, and its shell runs without asking.
        return ["opencode", "run", "--format", "json", prompt], {
            "OPENCODE_PERMISSION": json.dumps({"edit": "deny", "bash": "deny"})}
    return ["gemini", "-p", prompt, "--output-format", "stream-json"], {}


def events(output):
    for line in output.splitlines():
        if line.strip().startswith("{"):
            try:
                yield json.loads(line)
            except ValueError:
                continue


def walk(value):
    """Every dict inside value."""
    if isinstance(value, dict):
        yield value
    for inner in value.values() if isinstance(value, dict) else value if isinstance(value, list) else ():
        yield from walk(inner)


def strings(value):
    """Every string inside value."""
    if isinstance(value, str):
        yield value
    for inner in value.values() if isinstance(value, dict) else value if isinstance(value, list) else ():
        yield from strings(inner)


def tool_calls(harness, output):
    """(tool, arguments) for each tool call in a session's output."""
    for event in events(output):
        kind = event.get("type")
        if harness == "claude" and kind == "assistant":
            for part in walk(event.get("message", {})):
                if part.get("type") == "tool_use":
                    yield part.get("name"), part.get("input")
        elif harness == "codex":
            item = event.get("item")
            if isinstance(item, dict) and item.get("type") in CODEX_CALLS:
                yield item["type"], {key: value for key, value in item.items() if key not in CODEX_RETURNED}
        elif harness == "gemini" and kind == "tool_use":
            yield event.get("tool_name"), event.get("parameters")
        elif harness == "opencode" and kind == "tool_use":
            part = event.get("part") or {}
            yield part.get("tool"), (part.get("state") or {}).get("input")


def chosen(harness, output):
    """The skills a session's tool calls load, in the order of the first call for each."""
    names = []
    for tool, args in tool_calls(harness, output):
        if tool in SKILL_TOOLS and isinstance(args, dict):
            # A plugin's skill is named plugin:skill.
            names.append(str(args.get(SKILL_TOOLS[tool], "")).rsplit(":", 1)[-1])
            continue
        for text in strings([tool, args]):
            names += [REVIEWERS[text.rsplit(":", 1)[-1]]] if text.rsplit(":", 1)[-1] in REVIEWERS else []
            names += SKILL_FILE.findall(text) + IN_SKILL_FOLDER.findall(text)
    return list(dict.fromkeys(name for name in names if name))


def complaint(event):
    """The harness's own words for an error in one of its events, or an empty string."""
    for part in walk(event):
        for key in ("message", "result"):
            if isinstance(part.get(key), str) and part[key]:
                return part[key]
    return next(strings([event.get("errors"), event.get("error")]), "")


def last_word(harness, output):
    """How the harness's own events say the session ended, and why. The last to say so decides."""
    how, why, warned = FAILED, "", ""
    for event in events(output):
        kind = event.get("type")
        if harness == "claude" and kind == "result":
            if event.get("subtype") == "error_max_turns":
                how, why = STOPPED, "it reached --max-turns"
            elif event.get("subtype") == "success" and event.get("is_error") is False:
                how, why = FINISHED, ""
            else:
                how, why = FAILED, complaint(event)
        elif harness == "codex" and kind in ("turn.started", "turn.completed", "turn.failed"):
            how, why = FINISHED if kind == "turn.completed" else FAILED, complaint(event)
        elif harness == "gemini" and kind == "error":
            warned = complaint(event)
        elif harness == "gemini" and kind == "result":
            limit = (event.get("error") or {}).get("type") == "FatalTurnLimitedError"
            if event.get("status") == "success" and not warned:
                how, why = FINISHED, ""
            else:
                how = STOPPED if limit or event.get("status") == "success" else FAILED
                why = complaint(event) or warned
        elif harness == "opencode" and kind in ("step_start", "error"):
            how, why = FAILED, complaint(event) if kind == "error" else ""
        elif harness == "opencode" and kind == "step_finish":
            # A step that asks for a tool is followed by another step, unless a permission was refused.
            reason = (event.get("part") or {}).get("reason")
            how = {"stop": FINISHED, "tool-calls": STOPPED}.get(reason, FAILED)
            why = "" if how == FINISHED else f"its last step ended with {reason!r}"
    return how, why


def ending(harness, output, code):
    """FINISHED, STOPPED or FAILED, and why. The exit code is None for a session that ran out of time."""
    how, why = last_word(harness, output)
    if code is None:
        how, why = FAILED, "timed out"
    elif code not in {FINISHED: {0}, STOPPED: STOPPED_CODES.get(harness, set())}.get(how, set()):
        if how != FAILED:
            how, why = FAILED, f"exit code {code}, though its last event says it {how}"
        elif not why:
            plain = [line for line in output.splitlines() if line.strip() and not line.strip().startswith("{")]
            why = plain[-1] if code and plain else f"exit code {code}, and no event that says it finished"
    return how, " ".join(why.split())[:120]


def model_used(output):
    for event in events(output):
        for part in walk(event):
            for key in ("model", "model_name", "modelId"):
                if isinstance(part.get(key), str) and part[key]:
                    return part[key]
    return "not in the session's output"


def run_one(harness, prompt, run_folder, label, args):
    """Run one session. Return the skills it chose, or None if it gave no answer; whether it was stopped before it chose
    any; what it chose, in words; and a note on its model and exit code."""
    project = run_folder / label
    cmd, added = command(harness, prompt, args.max_turns)
    if args.dry_run:
        print(f"  would run in {project.as_posix()}: " + " ".join("<request>" if c == prompt else c for c in cmd))
        return [], False, "", ""
    project.mkdir()
    project.chmod(0o500)
    try:
        proc = subprocess.run(cmd, cwd=project, capture_output=True, text=True, timeout=args.timeout,
                              stdin=subprocess.DEVNULL, env=os.environ | added)
        out, code = proc.stdout + "\n" + proc.stderr, proc.returncode
    except subprocess.TimeoutExpired as exc:
        out = exc.stdout.decode("utf-8", "replace") if isinstance(exc.stdout, bytes) else exc.stdout or ""
        code = None
    finally:
        project.chmod(0o700)
    (run_folder / f"{label}.out").write_text(out, encoding="utf-8")
    names, (how, why) = chosen(harness, out), ending(harness, out, code)
    said = f"chose {', '.join(names) or 'no skill'}"
    if how == STOPPED:
        said += f" before it was stopped ({why})"
    elif how != FINISHED:
        names, said = None, f"gave no answer: {how}, {why}"
    note = f"model: {model_used(out)}; " + ("timed out" if code is None else f"exit {code}")
    return names, how == STOPPED and not names, said, note


def load_triggers(path):
    """The requests in path; a ValueError when they are not the numbers the rates are out of."""
    try:
        rows = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ValueError(f"cannot read {path}: {exc}") from exc
    if not isinstance(rows, list) or not all(
        isinstance(row, dict) and isinstance(row.get("query"), str) and isinstance(row.get("should_trigger"), bool)
        for row in rows
    ):
        raise ValueError(f'{path}: expected a JSON array of {{"query": text, "should_trigger": true or false}}')
    yes = sum(row["should_trigger"] for row in rows)
    theirs = sum(not row["should_trigger"] and row.get("belongs_to") == SIBLING for row in rows)
    if (yes, len(rows) - yes, theirs) != (YES_COUNT, NO_COUNT, SIBLING_COUNT):
        raise ValueError(f"{path}: {yes} that should choose it, {len(rows) - yes} that should not and {theirs} that "
                         f"belong to {SIBLING}; the rates need {YES_COUNT}, {NO_COUNT} and {SIBLING_COUNT}")
    return rows


def missing(harness, skills, probe):
    """Why the harness cannot be measured with the skills installed, or an empty string."""
    for name in (SKILL_NAME,) if probe else (SKILL_NAME, SIBLING):
        if name not in skills:
            return f"{name} is not installed for {harness}"
    others = len(set(skills) - {SKILL_NAME, SIBLING})
    if not probe and others < OTHERS_NEEDED:
        return f"{others} other skills are installed for {harness}, and the rates need at least {OTHERS_NEEDED}"
    return ""


def main(argv):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--harness", choices=tuple(PROBE_YES), required=True)
    parser.add_argument("--triggers", default=str(HERE / "triggers.json"))
    parser.add_argument("--max-turns", type=int, default=DEFAULT_MAX_TURNS)
    parser.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT)
    parser.add_argument("--probe", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    harness = args.harness
    try:
        rows = [] if args.probe else load_triggers(args.triggers)
    except ValueError as exc:
        print(f"run_triggers.py: {exc}", file=sys.stderr)
        return EXIT_USAGE

    if not shutil.which(harness):
        print(f"not measured: {harness} is not installed")
        return EXIT_NOT_MEASURED
    skills = installed_skills(harness)
    print(f"skills installed for {harness}: {len(skills)}")
    for name in skills:
        print(f"  {name}")
    reason = missing(harness, skills, args.probe)
    if reason and not args.dry_run:
        print(f"not measured: {reason}")
        return EXIT_NOT_MEASURED

    base = Path(tempfile.gettempdir()) / f"{SKILL_NAME}-triggers"
    prefix = f"{harness}-{time.strftime('%Y%m%dT%H%M%S')}-"
    if args.dry_run:
        folder = base / f"{prefix}new"
    else:
        base.mkdir(exist_ok=True)
        folder = Path(tempfile.mkdtemp(prefix=prefix, dir=base))
    print(f"run folder: {folder.as_posix()}")
    print("detector proof:")
    named, _, said_named, note_named = run_one(harness, PROBE_YES[harness], folder, "probe-named", args)
    control, _, said_control, note_control = run_one(harness, PROBE_NO, folder, "probe-control", args)
    if args.dry_run:
        for i, row in enumerate(rows, 1):
            run_one(harness, row["query"], folder, f"request-{i:02d}", args)
        print("Dry run: no session was started." + (f" It would not be measured: {reason}." if reason else ""))
        return EXIT_MET
    print(f"  the request that names the skill {said_named}; {note_named}")
    print(f"  the control {said_control}; {note_control}")
    if named is None or control is None:
        print("not measured: a session that proves the detector gave no answer")
        return EXIT_NOT_MEASURED
    if SKILL_NAME not in named or SKILL_NAME in control:
        print(f"not measured: the detector for {harness} was not shown to tell the two apart")
        return EXIT_NOT_MEASURED
    if args.probe:
        print("detector proven")
        return EXIT_MET

    hits = misses = theirs = 0
    unanswered, stopped = [], []
    for i, row in enumerate(rows, 1):
        names, stopped_first, said, note = run_one(harness, row["query"], folder, f"request-{i:02d}", args)
        wanted = SKILL_NAME if row["should_trigger"] else row.get("belongs_to") or f"not {SKILL_NAME}"
        print(f"{i:2d} {said}; expected {wanted}; {note}; {row['query'][:60]!r}")
        if names is None:
            unanswered.append(i)
            continue
        if stopped_first:
            stopped.append(row["should_trigger"])
        hits += row["should_trigger"] and SKILL_NAME in names
        misses += not row["should_trigger"] and SKILL_NAME in names
        theirs += row.get("belongs_to") == SIBLING and SIBLING in names
    if unanswered:
        print(f"not measured: no rate is given, because {len(unanswered)} of the {len(rows)} requests gave no answer: "
              + ", ".join(map(str, unanswered)))
        return EXIT_NOT_MEASURED
    rates = (
        (hits >= YES_NEEDED, f"chose {SKILL_NAME} where it should: {hits} of {YES_COUNT}; at least {YES_NEEDED}"),
        (misses <= NO_ALLOWED, f"chose {SKILL_NAME} where it should not: {misses} of {NO_COUNT}; at most {NO_ALLOWED}"),
        (theirs >= SIBLING_NEEDED,
         f"chose {SIBLING} for its own requests: {theirs} of {SIBLING_COUNT}; at least {SIBLING_NEEDED}"),
    )
    for met, line in rates:
        print(f"{line}: {'yes' if met else 'no'}")
    if stopped:
        print(f"stopped early with no skill chosen: {len(stopped)} of the {len(rows)} requests, {sum(stopped)} that "
              f"should choose {SKILL_NAME} and {len(stopped) - sum(stopped)} that should not; a longer session might "
              "have chosen one")
    return EXIT_MET if all(met for met, _ in rates) else EXIT_SHORT


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
