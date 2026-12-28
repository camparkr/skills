# The output section

Load this file only when check 1's result surprises you, or when you need the exact grammar of a report's output
section.

A member ends its report with an output section. The section lists the files the member claims as its output, and
nothing else in the report is a claim. Check 1 reads the section and nothing else. This file states the grammar the
parser applies. The parser is `<skill>/scripts/output_section.py`, where `<skill>` is this skill's folder; where it
and this file differ, one of them is wrong, and the difference is reported. The parser also runs alone: given a
report on standard input, as in `python3 <skill>/scripts/output_section.py < report.txt`, it prints the section's
state and its claims.

## Which text is read

The parser reads the text the parent receives, and never the member's closing text:

- **At a hand-back**, the text is that call's `message`, the report the member hands back by its hand-back tool.
- **At a stop after a hand-back in the same turn**, the text is that hand-back's `message`. The stop's own last message
  is closing text, and is not read.
- **At a stop with no hand-back in that turn**, the text is the member's final message.

A message from the parent, delivered after the member has stopped or handed back, starts a new turn, and an earlier
turn's hand-back is not read as its answer. A message delivered while the member still works joins the turn. Where no
message waits for the stop, the last delivered hand-back is read.

Closing text is never a claim, whatever it holds. A section in closing text after a delivered hand-back is not read.

A member that hands back by a tool, and stops before it has handed back in that turn, has no report at that stop.
Check 1 reads `not_applicable (no report at this stop)` there, and its result still names the final message and that
text's SHA-256.

## Where the section is

The section is the text after the last line of the report that reads exactly `## Output`, up to the next line that
begins with `#`, or to the end of the report.

- *Exactly* means the line holds those nine characters and nothing else once its line ending is removed. A line
  reading `## Output:`, `## Outputs`, `### Output` or `## Output ` (with a trailing space) does not open a section.
- *The last line* means a report holding two such lines has its section after the second. The first is ordinary text.
- *A line that begins with `#`* ends the section, whatever follows the `#`. A line indented before its `#` does not.

## What each line holds

Each non-blank line in the section is one claim. A line is blank when it holds only spaces or tabs. A claim is
one of:

- **one path**, absolute or relative to the member's working root. A writer's working root is its worktree. A
  read-only member's is the main checkout. The path may be wrapped in one pair of backticks, and the line may open
  with `- ` or `* `; or
- **the single word `none`**, in lower case, with the same optional marker and backticks. `None` or `NONE` is read
  as a path.

The parser reads each line in this order. It trims the spaces and tabs around the line, then removes one marker,
then one pair of backticks, then the spaces and tabs around what is left. So an indented `  - a.md` claims `a.md`.
A line of `- ` alone is trimmed to `-` before the marker is looked for, and claims the path `-`, which fails as a
file that does not exist. A line holding only an empty pair of backticks, after any marker, is read as blank. A path
listed twice is one claim.

A path named anywhere else in the report, as evidence or for any other reason, is not a claim. No semantic question
is asked of the report.

## Results

Check 1 applies only to a call whose brief carries the member key (see `brief-instruction.md`). Any other call was
never told to write the section, so its check 1 reads `not_applicable (no member brief)`. Such calls include the
planner's own dispatch and a dispatch whose first file is not a brief.

For a call whose brief carries the member key:

| The section | Check 1 |
|---|---|
| reads `none` and nothing else | `not_applicable` |
| is missing: no line reads exactly `## Output` | `fail (no output section)` |
| has no non-blank line | `fail (output section malformed)` |
| holds `none` beside a path | `fail (output section malformed)` |
| lists one or more paths | each path is judged as a claimed file; check 1 passes only when every one is the member's |

A read-only member owns no output file, so a read-only member that claims any path fails check 1 as
`fail (a read-only member claims output)`, before any file is looked for.

For a writer, a claimed file is the member's when all of these hold:

- it exists;
- it changed after the dispatch time of this member's attempt; and
- its worktree's changes against the baseline include it, committed or not, however it was written.

The baseline and the dispatch time sit on the member's dispatch record. Each claim that fails is named in the
result's reason, under the first rule it breaks:

| The claimed file | Check 1's reason names it under |
|---|---|
| does not exist | `claimed file does not exist: <paths>` |
| exists, and has not changed since the dispatch time | `claimed file not changed since the dispatch: <paths>` |
| changed since then, and is not among the worktree's changes | `claimed file not among the worktree's changes: <paths>` |

Where claims fail under two rules, the reason gives both, separated by a semicolon.

A worktree the harness makes at the dispatch gives every file it checks out a modification time after the dispatch.
So in such a worktree a claimed file the member did not change reads `claimed file not among the worktree's changes`,
not `claimed file not changed since the dispatch`. The second reads only where the file is older than the dispatch,
as in a worktree made before it. Either way the claim fails.

Check 1 cannot judge the claims, and reads `not_checkable (<reason>)`, where:

- the report's text cannot be read;
- no dispatch record carries this member and attempt, so there is no dispatch time or baseline to read against;
- the dispatch record carries no readable dispatch time; or
- git cannot read the worktree against its baseline.

## Examples

Each example is the end of a report the parent receives from a member whose brief carries the member key.

**A claim, read only from the section.** The prose names `report.md` and the section lists it. `report.md` is
claimed once, from the section. The prose's mention is not a claim.

```text
I checked `report.md` against the standard and found two gaps.

## Output
- `report.md`
```

**No output file.** A read-only reviewer cites its inputs in prose and claims nothing. Check 1 reads
`not_applicable`.

```text
The brief's three inputs (`a.md`, `b.md`, `c.md`) agree.

## Output
none
```

**Two headings.** The section is the text after the second `## Output`. `draft.md` is not claimed.

```text
## Output
draft.md

Revised after review.

## Output
final.md
```

**The section ends at the next heading.** `notes.md` is claimed. `appendix.md` sits under `## Appendix` and is not.

```text
## Output
notes.md
## Appendix
appendix.md
```

**Fails.**

| Report ends with | Check 1 |
|---|---|
| `## Outputs` then `a.md` | `fail (no output section)`: the heading is not exact |
| `## Output` and nothing after it | `fail (output section malformed)` |
| `## Output` then `none` then `a.md` | `fail (output section malformed)` |
| `## Output` then `missing.md`, a file that does not exist | `fail (claimed file does not exist: missing.md)` |
| `## Output` then `old.md`, a file the member did not change, older than the dispatch | `fail (claimed file not changed since the dispatch: old.md)` |
| `## Output` then `old.md`, a file the member did not change, in a worktree made at the dispatch | `fail (claimed file not among the worktree's changes: old.md)` |
| `## Output` then `a.md`, from a read-only member | `fail (a read-only member claims output)` |

**Closing text after a hand-back.** A member hands back a report ending `## Output` then `a.md`, which it wrote. Its
closing text then ends `## Output` then `none`. Check 1 reads the hand-back's message and passes. The closing text
is not read.

## What the grammar does not settle

- A code fence inside the section is not special. Its fence lines are read as paths, and each fails as a file that
  does not exist. Members are told to write no fence in the section.
- A path holding spaces is read whole, as written. A path that needs quoting in a shell needs none here.
