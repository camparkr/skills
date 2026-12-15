# The plan file

Load this file only when you write a proposal or a plan file, or when you read what `close` reports. Do not load it
for a delegation sent as one part.

The plan file says how a delegation is divided into a team. It is written before the first dispatch, inside the
repository, in the plan folder beside the briefs, and the skill's `close` reads it last. It is an input to the calls,
not their record. The ledger's dispatch and return records are the record.

So the plan holds no value that belongs on a record and nowhere else. It never holds an effort, a decision's
probability, an override or a check result. Those go into the member's pending triage file, and from there onto its
dispatch record.

## Fields

The plan file is JSON, so the scripts and `close` read it exactly. `scripts/plan.py` writes it from the
proposal the parent approved ('The proposal' below), and never over a file that already stands.

| Key | Holds |
|---|---|
| `plan_request` | the plan's id, unique within the session. The Triage Subagent's own dispatch names it. Without one, the script makes one |
| `task` | the task's id |
| `written_at` | when the plan was first written, from the clock |
| `pattern` | the set of act kinds the plan's parts carry, sorted by name |
| `members` | one entry per member and attempt, as below. A part answered `keep` has no entry: it is the parent's, and its kept record holds its answer |
| `parallel` | the order the members run in: a list of groups, each group a list of member ids that run together. Each member appears once |
| `synthesiser` | `parent`, or the member id of the member that writes the synthesis |
| `hops` | each hand-over between a member and the parent, and the Triage Subagent's own hop where he ran, as below |
| `changes` | each change made to the proposal before the plan was written, and each hop left out or restored, as below |
| `closed_at` | when `close` ran; absent until then |

Each **member** entry holds:

| Key | Holds |
|---|---|
| `member` | the member's id |
| `attempt` | `1`, or the attempt number of a re-dispatch |
| `part` | what the part asks for, in a sentence |
| `act_kind` | the kind the act decision read |
| `persona` | the persona the brief names |
| `brief` | the brief's absolute path in the main checkout. The brief must already exist where it was written: where the plan is written in a worktree with `--main`, that is the worktree |
| `repository` | the repository the write set lies in, or `none` for a read-only member |
| `write_set` | the write set's paths, each relative to the repository's root, or `none` |
| `redispatch_reason` | for an attempt after the first: why the parent sent it again |

A re-dispatch is a new entry under the same member id, with the next attempt number. It never replaces the earlier
entry. `scripts/redispatch.py` adds it to a plan not yet closed: it copies the member's last entry, raises the
attempt by one, and sets the new brief, the reason and, where given, a new persona.

Each **hop** holds:

| Key | Holds |
|---|---|
| `from` | the member id whose output is handed over, or, for the Triage Subagent's hop, the plan request id |
| `to` | `parent`, or the member id that receives it |
| `kind` | `return` for a member's report to the parent, `synthesis` for the synthesiser's, or `plan` for the Triage Subagent's own |
| `cited` | `null` until `close`; then `true` or `false` |
| `citation` | where `cited` is `true`: what the parent's output named or quoted. `close` writes it |

Each **change** holds these keys, each as text: `part`, the part it changes; `proposed`, what was proposed;
`chosen`, what was chosen instead; and `reason`, why. A change never re-divides the delegation. Once the plan is
written, another division is a new plan request, with a new Triage Subagent run and a new plan file. The old plan
stays as it is, the record of the division it proposed.

## The proposal

`plan.py` reads the approved proposal from a JSON file. It holds `task`, `members`, `parallel` and
`synthesiser`, and may hold `plan_request`, `hops`, `changes` and `restore`. It holds no other key, and each member
entry holds only the member keys above. A value that belongs on a record, such as an effort, has no place in it.

- **Members** carry `attempt` where it is not 1. Each member's attempts run 1, 2 and so on, and each after the first
  gives its `redispatch_reason`. Each `act_kind` is one of the ledger's kinds.
- **Hops** may be left out. Then each member's return to the parent is a hop: `synthesis` for the synthesiser's, and
  `return` for the rest. A hop given in the proposal holds `from`, `to` and `kind` only, and never the kind `plan`.
  The Triage Subagent's hop is not the proposal's: `plan.py` adds it, as 'His hop' below says.
- **`restore`** names each hop the parent keeps although the last closed plan of this pattern marked it not cited
  ('The next plan' below). Each entry holds `from`, `to`, `kind` and `reason`. A restore naming a hop that would not
  be left out is refused. It never names the Triage Subagent's hop: `planner.py --restore` does.

The script refuses the proposal, writing nothing, where a rule above is broken, a brief is not an existing file by
absolute path, or the parallel order does not hold each member once, or a member is a part the parent kept under the
plan request given or, with no plan request, in the session `--session` names, else `CLAUDE_CODE_SESSION_ID`.

## The Triage Subagent's own pending file

Where the Triage Subagent runs, the parent runs `scripts/planner.py` before it is dispatched. The script writes the
Triage Subagent's pending file, `<ledger>/.pending/<session>/planner-<plan request>.json`, holding the plan request id
and the time. Where the last closed plan of the delegation's pattern marked his hop not cited, and the parent gives no
restore, it writes no such file ('The next plan' below). The ledger's capture reads no value from it: its name is the evidence. Where the Triage Subagent's
brief carries no member key and names that plan request id, standing alone, the capture records the dispatch as the
planner's own, naming the plan request, and removes the file, unless the gate refused the call. Give the same id to
`plan.py`, so the plan names it too.

Beside it, the script writes the parent's unaided effort for each piece of the delegation,
`<ledger>/.pending/<session>/unaided-<plan request>.effort`, each level stamped from the clock. Its name ends in
`.effort`, so no capture takes it or removes it. `scripts/decide.py` reads a part's level from it by `--plan-request`
and `--piece`, with that stamp. The file is JSON and holds:

| Key | Holds |
|---|---|
| `plan_request` | the plan request id |
| `pieces` | each piece's unaided effort, `{value, stamped_at}` |
| `kinds` | each piece's act kind, as the parent named it with `--kind`. The set of them is the pattern the lock reads |
| `left_out` | only where the Triage Subagent was left out: the plan that marked his hop not cited, as its `plan_file`, `plan_request` and `closed_at`, and `stamped_at` |
| `restore` | only where the parent restored him: the same, with the parent's `reason` |

`plan.py` reads `left_out` and `restore` from this file, so the file, and not the proposal, decides whether the plan
lists his hop.

## His hop

Where the Triage Subagent runs, `plan.py` lists his hop first: `from` the plan request id, `to` `parent`, `kind` `plan`,
`cited` `null` until the close. A restore adds a change recording it, with its reason. Where the effort file marks him
left out, the plan lists no such hop, and a change records that he was left out and which plan marked his hop not
cited. Given no plan request, he did not run, and the plan lists no hop of his. A plan request whose effort file the
ledger does not hold is refused: give `--ledger`, which the Triage Subagent gives from its worktree.

His hop is cited by the parent's use of his plan, as 'Closing the plan' says.

## Example

```json
{
  "plan_request": "plan-3",
  "task": "2026-01-15-report-refresh",
  "written_at": "2026-01-15T03:12:40Z",
  "pattern": ["build", "verdict-or-review"],
  "members": [
    {"member": "m1", "attempt": 1, "part": "Rebuild the report's tables from the new data.", "act_kind": "build",
     "persona": "builder", "brief": "/work/report/plans/plan-3/brief-m1-1.md", "repository": "report",
     "write_set": ["tables/"]},
    {"member": "m2", "attempt": 1, "part": "Review the rebuilt tables against the data standard.",
     "act_kind": "verdict-or-review", "persona": "reviewer", "brief": "/work/report/plans/plan-3/brief-m2-1.md",
     "repository": "none", "write_set": "none"}
  ],
  "parallel": [["m1"], ["m2"]],
  "synthesiser": "parent",
  "hops": [
    {"from": "plan-3", "to": "parent", "kind": "plan", "cited": null},
    {"from": "m1", "to": "parent", "kind": "return", "cited": null},
    {"from": "m2", "to": "parent", "kind": "return", "cited": null}
  ],
  "changes": [
    {"part": "m2", "proposed": "a separate synthesiser", "chosen": "parent", "reason": "two short reports"}
  ]
}
```

## Closing the plan

The parent runs `close`, `scripts/close.py`, when the team's work is done. It runs `scripts/mark_hops.py`, then
`scripts/team_report.py`. For each hop, `mark_hops.py` reads the parent's transcript and marks the hop cited or not
cited. It writes each hop's `cited` and `citation`, and `closed_at`, into the plan file, and refuses a plan already
closed. `team_report.py` reports what the team's records show, as below, and writes nothing.

**The return it reads.** The hop's member's return is that of its last attempt that returned. Its returned text is
the ledger's copy of the return's answer, and its output paths are the lines of that text's output section. A hop
whose member never returned is not cited.

**The output it reads.** The parent's first output after the hop's return. Where the hop ran in a parallel group, it
is the first output after the group's last return. An output is one of:

- a reply: a text block the parent writes;
- a file the parent writes, by Write, Edit, MultiEdit or NotebookEdit: its path and its new text; or
- the prompt of its next dispatch, by Agent or Task.

**Cited** means that output does one of these:

- names one of the hop's output paths, or its call id, standing alone and not inside a longer name; or
- carries a run of at least 20 consecutive words of the hop's returned text, word for word. A word is a run of
  letters, digits and underscores, with any apostrophe inside it.

**The Triage Subagent's hop** has a rule of its own. It is cited where the first dispatch after his return whose record
names a plan request names his, or where the parent's first output after his return names his plan file or one of his
briefs by path. A dispatch whose record names no plan request, such as a pipeline stage's, the Checking Subagent's or a
delegation sent as one part, is passed over, as are his own, a member's own and a resumption. Reading the plan request
keeps his hop cited where the parent overrides a persona and writes the brief again at a new path. His paths are read
against the main checkout, since he wrote them in his worktree, and each is matched as given and with its links
resolved. Naming his output or his call id is no citation of his hop. His return is the last return of his dispatches
that name the plan's request.

Reading the hop's output is not a citation. Nor is acting on it in the parent's own words. The 20 words are a starting
value the skill's specification set, not yet measured. The report gives each hop the output it was judged by, so a miss
can be seen.

**The next plan.** When `plan.py` writes a plan, it looks for the most recent closed plan, by `closed_at`, with
the same `pattern`, among the plan files under its history folders: the new plan's own folder unless others are
named. That folder holds no earlier plan, so name the folder that holds every plan folder. It matches each hop that
plan marked not cited by the hop's kind and the act kinds of its two ends, and leaves out each matching hop of the new
plan, unless the proposal's `restore` names it. Each hop left out, and each one restored, is recorded as a change, with
its reason. A closed plan's Triage Subagent hop matches no member's hop.

**The next plan, for the Triage Subagent.** The pattern is known only once the delegation is divided, so the parent
names each piece's kind to `planner.py`, beside its unaided effort, and the script reads the pattern from those kinds.
Where the last closed plan of that pattern, found under the `--history` folders, marked his hop not cited, and no
restore is given, `planner.py` writes no pending file for him. It still issues the plan request and writes the effort
file, with `left_out` naming that plan. The parent divides the delegation itself, asks each part's decisions under
that plan request and writes the plan with `plan.py` before its first dispatch. The plan lists no hop of his, and it
closes as any plan does. A restore with a reason runs him, and it is recorded in the effort file and among the plan's
changes. A restore where no plan left him out is refused. A closed plan with no hop of his leaves him out of nothing.

Where the plan's own pattern, as the act decision read it, differs from the kinds the parent named, the lock at
`planner.py` ran on another pattern than the plan's. `close` reports both, and reads the plan's own for its checks.

**What `close` reports.** Besides the hops, `close` reports:

- each pending triage file and planner's file whose dispatch never happened. It removes none of them;
- the plan's entries and how many were dispatched, the entries not dispatched and each dispatch the plan does not
  list: the planner's, members' own, refused ones, those with no persona, those outside the plan and any other.
  Resumptions are left out of every count. A part the parent kept has no call: it is not among the dispatches. A kept
  record of the session that names the plan's request, at a planned entry's member and attempt, clears that entry: the
  part is counted under `kept`, not among the entries not dispatched;
- the parts kept in the plan's window, as `kept`: the count, zero included, and each part's member, attempt, plan
  request and time. A kept record is in the window where it was marked kept at or after the plan was written, or names
  the plan's request. It is counted apart from calls, and is no fault. A kept part with a planned entry is counted
  here, and its entry is cleared from those not dispatched;
- the keep-or-send answers on the parent's dispatches, in the plan or outside it, as `keep_answers`: how many could be
  read, how many were answered `keep` or `send` (`answered`, 0 where no part was triaged; a failed request is neither),
  how many were answered `keep`, those sent against `keep` with no override, those custody sent (a record showing
  custody bound the part and the sender not among its custodians, which is no fault) and those whose record does not
  carry the values the check reads, each with why. A record that does not carry them is no fault and changes no exit;
- the plan's pattern beside the pattern of the kinds the parent named to `planner.py`, read from the effort file, as
  `pattern`, with whether they differ;
- the Triage Subagent's check, as `planner_lock`: whether he ran, the restore the effort file records and the last
  closed plan of the plan's own pattern, with whether it marked his hop not cited;
- the count of parts dispatched below the persona decision's line, and which parts they were, with each probability,
  line and line version;
- the override rates, each as a count of overrides out of the dispatches decided, never a percentage: the persona
  decision's overall, by its adequacy band in tenths from 0.0 to 1.0 and by parent; and the effort decision's
  overall. The parent is the persona `close` is given, or else the parent's own persona the overrides name, where
  they name exactly one. A pipeline stage's persona was neither chosen nor overridden, so a planned dispatch with a
  fixed persona is left out of the persona decision's rate and counted apart, as `fixed_left_out`. A dispatch
  outside the plan counts in neither;
- for each of the parent's dispatches the triage decided, planned or outside the plan, the parent's unaided effort
  beside the effort decision's level, with `in_plan` saying whether the plan holds the dispatch, as `efforts`. An
  effort or model check that fails on a dispatch outside the plan is listed in its entry's `checks_failed`, not among
  the plan's faults; and
- each fault:
  - a dispatch the plan does not list: a member the plan names, at an attempt it does not list, or a member it does
    not name whose record carries no `chosen_by` from the triage;
  - a kept part that was sent: a dispatch of the parent's, in the plan or outside it, whose member and attempt match a
    kept record's in the session, whichever came first;
  - a part answered `keep` and sent with no override of the answer;
  - the Triage Subagent ran, no restore was recorded and the last closed plan of the plan's own pattern marked his hop
    not cited;
  - an override missing a value it records;
  - an effort passed other than the effort to pass, or an unaided effort stamped after the decisions;
  - a model passed other than the model to pass; and
  - where the dispatch carries the harness assigned, a member run on another harness, or a return that names no
    harness run and gives no reason.

The effort to pass is the last effort override's level, else the effort decision's level, else, where it gave none,
the parent's unaided level. The model to pass is the last model override's, else the model decision's, else, where
it gave none, the parent's own. `close` exits 0 when it closed with no fault, and 3 when it closed with faults.

**A plan request with no plan.** Where `planner.py` left the Triage Subagent out and the parent wrote no plan file, there
is no plan to close. `close --plan-request <id> --history <folder> ...` reads the plan request's effort file and
reports, as a fault, each dispatch of the session whose record names the plan request: the delegation divided with no
plan. A kept record naming it is counted under `kept`, and is no fault. It is refused where `--history` is missing, the
effort file cannot be read or does not mark him left out, or a plan file under the history folders names the plan
request: close that plan with `--plan`. It exits 0 with no fault, 3 with faults. Its output holds `plan_request`,
`effort_file`, `left_out`, `dispatches`, `kept` and `faults`.

**Outside the plan.** Some of the parent's dispatches go through the triage but belong to no plan: a pipeline stage with
its fixed persona, the Checking Subagent among them, a delegation sent as one part or a member of another plan. Where
the plan names a dispatch's member at no attempt, the dispatch went out at or after the plan's `written_at` and its
record carries the `chosen_by` the triage stamps, `close` lists it under `dispatches.outside_plan` with its reason, and
under `efforts` with `in_plan` false. The reason names the pipeline where the persona decision's record names
`fixed_by`. Otherwise it says the dispatch was a delegation sent as one part or a part of another plan, since the record
does not tell those apart. A dispatch outside the plan is not a fault, and is left out of the plan's counts and rates. A
member of another plan is reported at that plan's own close. Any other dispatch the plan does not list is a fault, as
'What `close` reports' says.
