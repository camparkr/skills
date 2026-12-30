"""Tests for the published folder: its list of files, and what its files say of one another.

- The folder holds the parts of the skill and no other file.
- Each script gives its purpose in one sentence and has one way to call it.
- The nine titles are the same, in the same order, in check.py, questions.md and grounding.md, and so is who answers
  each. grounding.md gives every question a passage with an address, from the sources check.py names for it.
- No sentence and no agent name from the test files is in skill/, where a reviewer could read the answer.
- SKILL.md, reviewer.md and the scripts agree on names, words and paths, and every link leads to a file.
- README.md, index.md and images/ are checked once they exist. Until then their tests are skipped as 'not yet
  written', and the list of files reports each as missing.

Each check is a function that returns the faults it finds in a folder. It is run on this folder, and on a scratch copy
with a fault planted, so that it is seen to report one.
"""

import sys

sys.dont_write_bytecode = True

import ast  # noqa: E402
import json  # noqa: E402
import os  # noqa: E402
import re  # noqa: E402
import shutil  # noqa: E402
import subprocess  # noqa: E402
import tempfile  # noqa: E402
import unittest  # noqa: E402
from pathlib import Path  # noqa: E402

from support import ROOT, SCRIPTS, ScratchCase, answers, make_fixtures  # noqa: E402

sys.path.insert(0, str(SCRIPTS))
import access  # noqa: E402
import check  # noqa: E402
import report  # noqa: E402

NAME = "agent-identity"
SKILL_MD, REVIEWER, QUESTIONS, GROUNDING = (
    "skill/SKILL.md", "skill/reviewer.md", "skill/references/questions.md", "skill/references/grounding.md")
RUN = ("access.py", "check.py", "find.py", "guard.py", "report.py", "show.py")
IMPORTED = ("agentfile.py", "secrets_mask.py")
GEMINI = "plugin/harness-agents/gemini"
# The parts of the skill. A path that ends in / is a folder whose files are not listed one by one.
PARTS = {
    SKILL_MD, REVIEWER, QUESTIONS, GROUNDING, "skill/references/harness-access.tsv",
    *(f"skill/scripts/{name}" for name in RUN + IMPORTED),
    ".claude-plugin/plugin.json", f"plugin/agents/{NAME}-reviewer.md", "plugin/hooks/hooks.json",
    "setup.sh", "setup.ps1", "tools/make_agents.py",
    f"plugin/harness-agents/codex/{NAME}-reviewer.toml", f"plugin/harness-agents/opencode/{NAME}-reviewer.md",
    f"{GEMINI}/agents/{NAME}-reviewer.md", f"{GEMINI}/skills/{NAME}", f"{GEMINI}/{NAME}.toml",
    f"{GEMINI}/gemini-extension.json",
    "tests/", "README.md", "index.md", "images/",
}
IMAGES = 4
TITLES = [question.title for question in check.QUESTIONS]
# Anthropic's limits for a skill's description, and the words that make it speak in the first or second person.
LONGEST_DESCRIPTION = 1024
PERSON = re.compile(r"\b(I|me|my|we|our|you|your)\b", re.IGNORECASE)
# A reference over this many lines opens with its contents, unless the reviewer reads it whole.
LONG = 100
READ_WHOLE = "Read this file whole"
OWN_INFERENCE = "Applying these sources to a file is this skill's own inference."
NO_DATE_ASKED = "No source asks for a review or retirement date in a file."


def read(root, rel):
    return (Path(root) / rel).read_text(encoding="utf-8")


def flat(text):
    """A Markdown text with its lines joined and its bold and italic marks gone."""
    return " ".join(text.replace("*", "").split())


def section(text, heading):
    """The text under a heading, up to the next one of its level or above."""
    level = heading.split(" ")[0]
    found = re.search(rf"(?ms)^{re.escape(heading)}$(.*?)(?=^#{{1,{len(level)}}} |\Z)", text)
    return found[1] if found else ""


def table(text):
    """The cells of each body row of the Markdown tables in text."""
    rows, body = [], False
    for line in text.splitlines():
        if not line.startswith("|"):
            body = False
        elif re.fullmatch(r"\|[\s|:-]+\|", line):
            body = True
        elif body:
            rows.append([cell.strip() for cell in line.strip("|").split(" | ")])
    return rows


def published(root):
    """The files Git would publish from root: tracked, or new and not ignored."""
    listed = subprocess.run(["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"], cwd=root,
                            capture_output=True, text=True, timeout=60)
    if listed.returncode:
        raise AssertionError(f"this test reads the list of files from Git: {listed.stderr}")
    return sorted(rel for rel in listed.stdout.split("\0") if rel and os.path.lexists(Path(root) / rel))


def part_faults(files):
    faults = []
    for part in sorted(PARTS):
        if not any(rel == part or part.endswith("/") and rel.startswith(part) for rel in files):
            faults.append(f"missing: {part}")
    folders = tuple(part for part in PARTS if part.endswith("/"))
    return faults + [f"not a part: {rel}" for rel in files if rel not in PARTS and not rel.startswith(folders)]


def purpose(text):
    """The first sentence of a script's docstring, without the script's name before it."""
    first = (ast.get_docstring(ast.parse(text)) or "").split("\n\n")[0]
    return re.sub(r"^\w+\.py: ", "", " ".join(first.split()))


def purpose_faults(root):
    """A script without a purpose in one sentence, or with more than one way to call it."""
    faults = []
    for name in RUN + IMPORTED:
        text = read(root, f"skill/scripts/{name}")
        said = purpose(text)
        if not re.fullmatch(r"[^.]+\.", said):
            faults.append(f"{name}: its purpose is not one sentence: {said!r}")
        usage = re.search(r"Usage:\s+(.+?)(?:\n\n|\Z)", ast.get_docstring(ast.parse(text)) or "", re.DOTALL)
        calls = [line.strip() for line in usage[1].splitlines()] if usage else []
        calls = [call for call in calls if not call.endswith("--help")]
        if name in IMPORTED:
            faults += [f"{name}: it is only imported, and has a usage"] if calls else []
            continue
        # Operands are in capitals and options start with --; a mode would be a word in small letters.
        form = rf"{re.escape(name)}(?: < [\w.-]+| [A-Z]+| \[(?:--[a-z]+ )?[A-Z]+(?:-[A-Z])?(?: \.\.\.)?\]| --[a-z]+ [A-Z]+)*"
        if len(calls) != 1 or not re.fullmatch(form, calls[0]):
            faults.append(f"{name}: it has a mode, or more than one way to call it: {calls}")
    return faults


def question_faults(root):
    """questions.md against check.py: the titles, their order and groups, and who answers each."""
    text, faults = read(root, QUESTIONS), []
    groups = {name: re.findall(r"(?m)^### (.+)$", section(text, f"## {name}")) for name in ("Access", "Accountability")}
    if groups != {"Access": TITLES[:6], "Accountability": TITLES[6:]}:
        faults.append(f"questions.md has these titles: {groups}")
    for question in check.QUESTIONS:
        said = re.search(r"Answered by (reading|a script)\.", section(text, f"### {question.title}"))
        if not said or said[1] != question.answered_by:
            faults.append(f"questions.md does not say that '{question.title}' is answered by {question.answered_by}")
    return faults


def grounding_faults(root):
    """grounding.md against check.py: the titles in order, and for each a passage at an address, from the sources
    check.py names."""
    text, faults = read(root, GROUNDING), []
    addresses = dict(re.findall(r"(?m)^\[(S\d+)\]: (https://\S+)$", text))
    names = {row[0]: flat(re.match(r"\[(.+?)\]\[", row[1])[1]).strip("'") for row in table(section(text, "## Sources"))}
    if set(names) != set(addresses):
        faults.append(f"grounding.md lists {sorted(names)} and gives addresses for {sorted(addresses)}")
    if [title for title in re.findall(r"(?m)^### (.+)$", text)] != TITLES:
        faults.append("grounding.md's titles are not check.py's, in its order")
    for question in check.QUESTIONS:
        rows, cited = table(section(text, f"### {question.title}")), set()
        if not rows:
            faults.append(f"'{question.title}' has no passage")
        for row in rows:
            key = re.match(r"\[(S\d+)\]", row[1]) if len(row) == 3 else None
            if not key or key[1] not in addresses or not all(row):
                faults.append(f"'{question.title}' has a row without a passage, an address or a fit: {row}")
            else:
                cited.add(names.get(key[1]))
        if rows and cited != set(question.sources):
            faults.append(f"'{question.title}' cites {sorted(map(str, cited))}, and check.py names {sorted(question.sources)}")
    return faults


def said_faults(root, rel, *sentences):
    text = flat(read(root, rel))
    return [f"{rel} does not say '{sentence}'" for sentence in sentences if sentence not in text]


def test_texts():
    """The sentences of the test files' bodies, of four words or more, and the names of their agents."""
    sentences, names = set(), set()
    for name in answers()["reviews"]:
        for path, text in make_fixtures.PROJECTS[name].items():
            names.add(re.match(r"[\w-]+", Path(path).name)[0])
            body = text.split("---\n", 2)[-1] if path.endswith(".md") else re.search(r"(?s)'''(.*)'''|\"\"\"(.*)\"\"\"", text)[0]
            for paragraph in body.strip("'\"\n").split("\n"):
                sentences |= {s.strip() for s in re.split(r"(?<=[.!?])\s+", paragraph) if len(s.split()) >= 4}
    return sentences, names


def leak_faults(root):
    """A test file's sentence or agent name in skill/."""
    sentences, names = test_texts()
    faults = []
    for path in sorted((Path(root) / "skill").rglob("*")):
        if path.is_file():
            text = flat(path.read_text(encoding="utf-8"))
            faults += [f"{path.name} holds a test sentence: {s}" for s in sorted(sentences) if flat(s) in text]
            faults += [f"{path.name} names a test agent: {n}" for n in sorted(names) if re.search(rf"\b{n}\b", text)]
    return faults


def agreement_faults(root):
    """What SKILL.md, reviewer.md and the scripts must say alike."""
    skill, reviewer, faults = read(root, SKILL_MD), read(root, REVIEWER), []
    front = dict(line.split(": ", 1) for line in skill.split("---\n")[1].splitlines())
    description = front["description"].strip('"')
    if front["name"] != NAME:
        faults.append(f"SKILL.md's name is {front['name']}")
    if len(description) > LONGEST_DESCRIPTION or re.search("[<>]", description) or PERSON.search(description):
        faults.append(f"SKILL.md's description is too long ({len(description)}), or holds < or >, or speaks to a person")
    listed = re.search(r"if the user said: (.+?)\.", flat(skill))
    listed = set(re.split(", | or ", listed[1])) if listed else set()
    if listed != {name for row in access.table() for name in row.harnesses.split(", ")}:
        faults.append(f"SKILL.md lists harnesses that are not the table's: {sorted(listed)}")
    told = re.search(r"refuses these seven words: (.+?)\.\s", reviewer, re.DOTALL)
    if not told or not all(report.WORDS.fullmatch(word) for word in re.findall(r"'(\w+)'", told[1])) or len(
            set(re.findall(r"'(\w+)'", told[1]))) != 7:
        faults.append("reviewer.md's seven words are not those report.py refuses")
    example = json.loads(re.search(r"(?s)```json\n(.+?)```", reviewer)[1])
    reading = [question.title for question in check.QUESTIONS if question.answered_by == check.READING]
    for answer in example["files"][0]["answers"]:
        if answer["question"] not in reading:
            faults.append(f"reviewer.md's example answers '{answer['question']}', which is not a question to read for")
    return faults


def link_faults(root):
    """A link in a Markdown file outside tests/ that leads nowhere, and a path into the skill that names no file."""
    root, faults = Path(root), []
    for path in sorted(root.rglob("*.md")):
        rel = path.relative_to(root).as_posix()
        if rel.startswith("tests/"):
            continue
        text = path.read_text(encoding="utf-8")
        targets = re.findall(r"\]\(([^)\s#]+)", text) + re.findall(r"<(?:img|source)[^>]*?src(?:set)?=\"([^\"]+)\"", text)
        faults += [f"{rel} links {target}, which does not exist" for target in targets
                   if not re.match(r"[a-z]+:", target) and not (path.parent / target).exists()]
        # In backticks or a command, a path from the skill's folder.
        for target in re.findall(r"(?:`|<skill>/)((?:references|scripts)/[\w./-]+\w)", text):
            if not (root / "skill" / target).exists():
                faults.append(f"{rel} names {target}, which is not in skill/")
    return faults


def contents_faults(root):
    faults = []
    for path in sorted((Path(root) / "skill" / "references").glob("*.md")):
        lines = path.read_text(encoding="utf-8").splitlines()
        if len(lines) > LONG and "## Contents" not in lines[:30] and READ_WHOLE not in "\n".join(lines[:5]):
            faults.append(f"{path.name} has {len(lines)} lines, and no contents near its top")
    return faults


def readme_faults(root):
    """What README.md must say and show."""
    text, faults = read(root, "README.md"), said_faults(root, "README.md", "this skill's own inference")
    for size in ("20 agent files", "30,000"):
        if size not in flat(text):
            faults.append(f"README.md does not give the size a review was shown to take: {size}")
    for harness in ("Claude Code", "Codex", "Gemini CLI", "OpenCode"):
        if harness not in text:
            faults.append(f"README.md does not name {harness}")
    return faults


def image_faults(root):
    """images/ holds four SVG files, and README.md shows each."""
    text = read(root, "README.md")
    files = sorted(path.name for path in (Path(root) / "images").iterdir() if not path.name.startswith("."))
    faults = [] if len(files) == IMAGES else [f"images/ holds {len(files)} files, not {IMAGES}: {files}"]
    faults += [f"images/{name} is not an SVG file" for name in files if not name.endswith(".svg")]
    return faults + [f"README.md does not show images/{name}" for name in files if f"images/{name}" not in text]


def index_faults(root, files):
    """index.md names files that exist, and leaves none out but those in tests/ and images/."""
    named = set(re.findall(r"`([^`\s]+)`", "\n".join(re.findall(r"(?m)^- (.+(?:\n  .+)*)", read(root, "index.md")))))
    paths = {name for name in named if (Path(root) / name).exists()}
    faults = [f"index.md names {name}, which does not exist" for name in sorted(named - paths) if "/" in name]
    folders = tuple(name for name in paths if name.endswith("/")) + ("tests/", "images/")
    return faults + [f"index.md does not name {rel}" for rel in files if rel not in paths and rel != "index.md"
                     and not rel.startswith(folders)]


class TestPublishedFolder(ScratchCase):
    def copy(self):
        """A scratch copy of the folder's own files."""
        root = Path(tempfile.mkdtemp(dir=self.tmp)) / NAME
        for rel in published(ROOT):
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT / rel, root / rel, follow_symlinks=False)
        return root

    def planted(self, rel, old, new):
        """A scratch copy with one change to one file."""
        root = self.copy()
        text = read(root, rel)
        self.assertIn(old, text)
        (root / rel).write_text(text.replace(old, new, 1), encoding="utf-8")
        return root

    def needs(self, *paths):
        for rel in paths:
            if not (ROOT / rel).exists():
                self.skipTest(f"{rel} is not yet written")

    def test_the_parts_and_no_other(self):
        self.assertEqual(part_faults(published(ROOT)), [])

    def test_control_parts(self):
        whole = [part + "x" if part.endswith("/") else part for part in PARTS]
        self.assertEqual(part_faults(whole), [])
        self.assertEqual(part_faults([rel for rel in whole if rel not in ("setup.ps1", "images/x")] + ["notes.md"]),
                         ["missing: images/", "missing: setup.ps1", "not a part: notes.md"])

    def test_control_the_list_comes_from_the_folder(self):
        """A new file, and one that Git ignores, in a repository of its own."""
        root = self.copy()
        for command in (["init", "-q"], ["add", "."]):
            subprocess.run(["git", *command], cwd=root, check=True, capture_output=True, timeout=60)
        (root / ".gitignore").write_text("*.log\n", encoding="utf-8")
        (root / "run.log").write_text("x\n", encoding="utf-8")
        (root / "skill" / "steps.md").write_text("x\n", encoding="utf-8")
        (root / "setup.ps1").unlink()
        self.assertEqual(set(part_faults(published(root))) - set(part_faults(published(ROOT))),
                         {"missing: setup.ps1", "not a part: .gitignore", "not a part: skill/steps.md"})

    def test_each_script_has_one_purpose(self):
        self.assertEqual({path.name for path in SCRIPTS.glob("*.py")}, set(RUN + IMPORTED))
        self.assertEqual(purpose_faults(ROOT), [])
        for name in RUN:
            printed = subprocess.run([sys.executable, str(SCRIPTS / name), "--help"], capture_output=True, text=True,
                                     timeout=60)
            self.assertEqual((printed.returncode, printed.stderr), (0, ""), name)
            self.assertIn(purpose(read(ROOT, f"skill/scripts/{name}")), " ".join(printed.stdout.split()), name)

    def test_control_purposes(self):
        for name, old, new, said in (
            ("find.py", "those set aside.", "those set aside. It also counts them.", "not one sentence"),
            ("find.py", "  find.py PROJECT", "  find.py list PROJECT", "has a mode"),
            ("show.py", "  show.py FILE [--lines A-B]\n", "  show.py FILE\n  show.py FILE --lines A-B\n", "more than one way"),
            ("agentfile.py", "Imported by the other scripts", "Usage:\n  agentfile.py FILE\n\nImported", "only imported"),
        ):
            with self.subTest(script=name, said=said):
                faults = purpose_faults(self.planted(f"skill/scripts/{name}", old, new))
                self.assertEqual(len(faults), 1, faults)
                self.assertIn(said, faults[0])

    def test_titles_and_who_answers(self):
        expected = answers()
        self.assertEqual(TITLES, [*expected["access_questions"].values(), *expected["accountability_questions"]])
        self.assertEqual(question_faults(ROOT), [])

    def test_control_questions(self):
        for old, new, count in (("### Servers named", "### Servers are named", 2),
                                ("### Names who answers", "### Every grant has a use", 2),
                                ("*Always applies. Answered by reading.*", "*Always applies. Answered by a script.*", 1)):
            with self.subTest(new=new):
                self.assertEqual(len(question_faults(self.planted(QUESTIONS, old, new))), count)

    def test_every_question_has_a_passage_and_an_address(self):
        self.assertEqual(grounding_faults(ROOT), [])

    def test_control_grounding(self):
        for old, new, said in (
            ("### Servers named", "### Named servers", "titles are not"),
            ("[S3]: https://", "[S3]: http://", "gives addresses for"),
            ("| 'Do not hardcode secrets' | [S4], control", "| 'Do not hardcode secrets' | control", "without a passage"),
            ("| 'Do not hardcode secrets' | [S4]", "| 'Do not hardcode secrets' | [S3]", "and check.py names"),
            ("| 'Log agent tool usage' |", "|  |", "without a passage"),
        ):
            with self.subTest(new=new):
                self.assertIn(said, "\n".join(grounding_faults(self.planted(GROUNDING, old, new))))

    def test_what_grounding_says_of_itself(self):
        self.assertEqual(said_faults(ROOT, GROUNDING, OWN_INFERENCE, NO_DATE_ASKED), [])
        self.assertIn(OWN_INFERENCE, " ".join(report.CLOSING))
        root = self.planted(GROUNDING, "review or retirement date", "date")
        self.assertEqual(said_faults(root, GROUNDING, OWN_INFERENCE, NO_DATE_ASKED),
                         [f"{GROUNDING} does not say '{NO_DATE_ASKED}'"])

    def test_no_test_text_in_the_skill(self):
        sentences, names = test_texts()
        # The nine agents, the four pairs and the two files that name nobody.
        self.assertEqual(len(names), 15)
        self.assertGreater(len(sentences), 40)
        self.assertEqual(leak_faults(ROOT), [])

    def test_control_a_leak(self):
        sentence = "The payments team answers for this agent (payments@example.com)."
        root = self.planted(QUESTIONS, "## Access", f"Meets it: '{sentence}' Seen in `refund-explainer`.\n\n## Access")
        self.assertEqual(leak_faults(root), [f"questions.md holds a test sentence: {sentence}",
                                             "questions.md names a test agent: refund-explainer"])

    def test_the_files_agree(self):
        self.assertEqual(agreement_faults(ROOT), [])

    def test_control_agreement(self):
        for rel, old, new, said in (
            (SKILL_MD, "name: agent-identity", "name: identity", "name is identity"),
            (SKILL_MD, "Changes no file.", "Changes no file. You can trust it.", "speaks to a person"),
            (SKILL_MD, "Changes no file.", "Changes no file. " + "More. " * 20, "too long"),
            (SKILL_MD, "Gemini CLI, Codex or\n     GitHub Copilot", "Gemini CLI or Codex", "not the table's"),
            (REVIEWER, "'severe'", "'grave'", "seven words"),
            (REVIEWER, '"question": "Names who answers"', '"question": "Holds no secret"', "not a question to read for"),
        ):
            with self.subTest(new=new[:30]):
                faults = agreement_faults(self.planted(rel, old, new))
                self.assertEqual(len(faults), 1, faults)
                self.assertIn(said, faults[0])

    def test_links(self):
        self.assertEqual(link_faults(ROOT), [])
        self.assertEqual(contents_faults(ROOT), [])

    def test_control_links(self):
        for rel, old, new, said in (
            (SKILL_MD, "](reviewer.md)", "](steps/reviewer.md)", "links steps/reviewer.md"),
            (REVIEWER, "`references/questions.md`", "`references/nine.md`", "names references/nine.md"),
            (REVIEWER, "<skill>/scripts/show.py", "<skill>/scripts/print.py", "names scripts/print.py"),
        ):
            with self.subTest(new=new):
                faults = link_faults(self.planted(rel, old, new))
                self.assertIn(said, faults[0])
        self.assertEqual(len(contents_faults(self.planted(GROUNDING, "## Contents", "## What is here"))), 1)

    def test_readme(self):
        self.needs("README.md")
        self.assertEqual(readme_faults(ROOT), [])

    def test_images(self):
        self.needs("images", "README.md")
        self.assertEqual(image_faults(ROOT), [])

    def test_index(self):
        self.needs("index.md")
        self.assertEqual(index_faults(ROOT, published(ROOT)), [])

    def test_control_files_not_yet_written(self):
        """The checks of README.md, images/ and index.md, on files made here: a sound set, then a fault in each."""
        root = self.copy()
        files = sorted({*published(ROOT), "README.md", "index.md", *(f"images/{n}.svg" for n in "abcd")})
        (root / "images").mkdir(exist_ok=True)
        for path in (root / "images").iterdir():
            path.unlink()
        for name in "abcd":
            (root / "images" / f"{name}.svg").write_text("<svg/>", encoding="utf-8")
        readme = ("Applying them to a file is this skill's\nown inference. It takes 20 agent files, one of 30,000 "
                  "characters, in Claude Code, Codex, Gemini CLI and OpenCode.\n"
                  + "".join(f"![A picture](images/{name}.svg)\n" for name in "abcd"))
        index = "".join(f"- `{rel}`: a file;\n" for rel in files if not rel.startswith(("tests/", "images/", "index")))
        for changed, new_readme, new_index, faults in (
            ("nothing", readme, index, [0, 0, 0, 0]),
            ("the inference", readme.replace("own inference", "own idea"), index, [1, 0, 0, 0]),
            ("the size", readme.replace("30,000", "30"), index, [1, 0, 0, 0]),
            ("a harness", readme.replace("OpenCode", "others"), index, [1, 0, 0, 0]),
            ("an image", readme.replace("images/d.svg", "images/e.svg"), index, [0, 1, 0, 1]),
            ("a file left out", readme, index.replace("- `setup.sh`: a file;\n", ""), [0, 0, 1, 0]),
            ("a file that is not there", readme, index + "- `skill/steps/a.md`: a file;\n", [0, 0, 1, 0]),
        ):
            with self.subTest(changed=changed):
                (root / "README.md").write_text(new_readme, encoding="utf-8")
                (root / "index.md").write_text(new_index, encoding="utf-8")
                found = [readme_faults(root), image_faults(root), index_faults(root, files), link_faults(root)]
                self.assertEqual([len(each) for each in found], faults, found)


if __name__ == "__main__":
    unittest.main()
