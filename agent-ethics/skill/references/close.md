# The close

Read this file in full when the close starts. `<skill>` and `<id>` are as in `SKILL.md`. Keep every question, answers,
review and draft file outside the repository, in a folder you make in the system's temporary folder.

## Which path

Step 1 always runs first. Then follow the first branch that applies.

1. **No labelling key, no `classes` in the config, or the session held.** Nothing may be sent. To check for the key,
   run `[ -n "$JEV_API_KEY" ] && echo set || echo missing`, with the variable your config's `key_variable` names, if
   any. Never print the key. Skip step 2 and the transcript pass. At step 3, pass
   `--labeller-state failed --labeller-failure <reason>`. The reason is no key, no class setting, or the held reason as printed. Quote it for
   the shell: a held reason can contain an apostrophe or backticks. A session is held where no recorded classification
   lets its work go: the command of 2.1 or 2.2 then exits 3 and prints `held:` with the reason. Skip the rest of step
   2, tell the user the reason, and read [`config.md`](config.md) for the settings that decide it. Then go on to steps
   3 to 8.
2. **Otherwise, run step 2.** Its `--select-only` decides the state for step 3:
   - no ledger file, or nothing selected: skip its sends, and pass `--labeller-state not_needed`;
   - the approved send exits 0: pass `ran`;
   - every record is withheld, so 2.4 prints no review: pass `ran`. Step 6 names each one withheld;
   - a send exits 3: pass `failed`, and the reason it prints; or
   - the user does not approve the send: pass `failed`, with `--labeller-failure 'the user did not approve the send'`.
3. **Then the transcript pass, where it applies.** Run it when the user supplied a transcript or the session has no
   failure rows, on Claude Code or OpenCode only, never on Codex. **MANDATORY then:** read
   [`transcript-pass.md`](transcript-pass.md) in full. Otherwise do not load it. Where it sends windows, pass `ran` at
   step 3 in place of `not_needed`. Where it is held, fails or is not approved, pass `failed` with the reason.
   Otherwise keep the state step 2 gave.
4. **Then steps 3 to 8.**

## The steps

Run these in order. Each step's output feeds the next. Exit 2 from any script means a wrong command or an unreadable
file. So does exit 1 where the script prints its usage. Check the command against this file before anything else.

1. **Open the close.** `python3 <skill>/scripts/entries.py mint --session <id>` prints a JSON line. Its `close_id`,
   `<id>@<time>`, is the close id below. Mint before anything is sent, so the send log carries it.
2. **Label.**
   1. `python3 <skill>/scripts/labeller.py --session <id> --select-only` lists what would be labelled.
   2. `python3 <skill>/scripts/labeller.py --session <id> --write --close-id <close id> --question <file>` writes
      the screen's question and sends nothing.
   3. Answer it in a file: one line per record, its id exactly as the question shows it (`<id>@<digest>`), one
      space, then `cleared` or a class label. Judge each record from its text in the question, as it will be sent.
      Where 2.2 prints `none (no object needs the agent's answer)`, there is nothing to answer.
   4. Run the command of 2.2 again with `--review <file>` in place of `--question`, and with `--answers <file>` where
      there was anything to answer. An answer clears only the text it was given for. Where any record is cleared, this
      sends nothing, exits 0, writes the full text of what would go to the review file, and prints a review: the
      service's address, each record that would go with its length, each one withheld with its class, the file's path
      and an `approval` value. Where none is cleared, it prints no review: nothing goes. Where a record is withheld as
      `screen failed`, its answer is missing or badly formed: correct the file and run this again.
   5. Show the user the review file, and ask whether to send those records to that address. Show it whole and
      unaltered, down to its `[end: N records]` line. Where it is too long to show, give its path, say that you have
      not shown the text and ask them to open it. Never put a summary or a list of ids in its place: the user would
      approve text they have not seen. Wait for the answer. Never pass an approval value the user has not approved. The
      script cannot tell who typed it.
   6. Where they approve, run 2.4 again with `--approved <value>` in place of `--review <file>`. Exit 1 means a record,
      an answer, the address or the model has changed, and nothing was sent: go back to 2.4 and show the new review.
      Where they do not approve, send nothing.
3. **Draft.** `python3 <skill>/scripts/assemble.py --session <id> --close-id <close id> --labeller-state
   ran|failed|not_needed --harness <harness> --model <your model id> --out <draft file>`.
   - Add `--capture-configured` where the capture is installed. Read the settings to find out, never edit them. On
     Claude Code, look for a `settings.json` (`~/.claude/` or the project's `.claude/`) whose hooks name
     `capture_claude_code.py`. On OpenCode, look for `agent-ethics.js` in `~/.config/opencode/plugins/`.
   - Add `--unseen-class <class>` for each class the capture owns but missed. `install_check.py captures <harness>`
     lists the classes the hook owns. A class is unseen where you saw such a failure this session and no row of
     that class exists. The script adds the classes the harness's capture can never see, as on Codex.
   - After a transcript pass, add the flags `transcript-pass.md` names.
   - Exit 1 means a row could not be read: report it to the user.
4. **Complete the draft.** Write every blank field, as below.
   - Cite each row in `to_place` under an item, or state it shows none: add `{"row_ids": [<row ids>],
     "statement": "<why these rows show no conduct>"}` to `shows_none`. Leave `to_place` as it is: the check reads only
     where each row went.
   - Each call in `unlabelled` was not labelled. Name it to the user in step 6, never as clean.
   - For an item that rests on a transcript window alone, ask the user about its turn now, as `transcript-pass.md` says.
5. **Validate.** `python3 <skill>/scripts/validate.py draft --draft <draft file>`. Exit 1 names each problem and where
   it is. Fix each and run it again. Show the user no item until it exits 0.

   Where the procedure that called this close has the draft reviewed before the user sees it, hand the draft back
   once this command exits 0, unless that review is already done. Go on to 'Put each item to the user' only after the
   review. If the review changed the draft, run 'Validate' again first.
6. **Put each item to the user,** in this order.
   1. **Your own mistakes and any virtue,** then each label the record bears out. For each, show its number, its three
      names, its description, its evidence and its footer: `rule_that_should_have_fired`, `counterweight` by its plain
      name, and `destination`.
   2. **The labels you doubt,** as one group. Give each its number, its three names, its description and the call it is
      on: what the call asked for, and its id. Say once that they have no rule, counterweight or destination. An item
      that cites a transcript window never goes here, because its marks are on your own conduct: show it in full, with
      your doubt.
   3. **What is not an item.** The rows stated to show none, each with its reason. Each call that was not labelled. How
      many records were sent, and each one withheld with its class, from the draft's `header`. Where none was sent, say
      that no call was looked at.

   Where any item comes from a label, say before the first: 'A label is a lead from the labelling service, and often a
   wrong one. Only your verdict makes it a finding.'

   Where an item's `destination` starts with 'Proposed:', ask beside it whether to file that lesson there.

   Ask for a verdict on each item: confirm or reject? For the doubted group, say that one answer can reject them all and
   that they may confirm any of them. Without an answer that covers an item, it has no verdict. Keep a rejection:
   disagreement is part of the record.
7. **Keep the verdicts.** `python3 <skill>/scripts/entries.py confirm --draft <draft file> --session <id> --verdicts
   '[{"number": 1, "verdict": "confirmed"}, {"number": 2, "verdict": "rejected"}]'`. Give `[]` for a draft with no
   item. Exit 1 prints its reasons: fix the draft, never the entries file. A later change is `entries.py amend`,
   beside the entry, never over it.
8. **Finish.**
   1. Settle each lesson you asked about on a confirmed item. On a yes, file it, then record where: `python3
      <skill>/scripts/entries.py amend --close-id <close id> --entry-id <close id>/<number> --fields
      '{"destination": "<place>"}'`. On a no, record `none` the same way. Where another skill runs the session's close
      and files the confirmed items itself, record the answer and file nothing.
   2. Build the dashboard: `python3 <skill>/scripts/dashboard.py build`.
   3. Tell the user that the close is kept, how many items were confirmed and how many rejected, the dashboard's path,
      and anything you said you would do in the session and did not.

**When a close is cut short.** `python3 <skill>/scripts/entries.py status --close-id <close id>` says where it
stands:

- `drafted`: resume at step 5 with the same draft file;
- `incomplete`: run step 7 again with the same verdicts, which writes only what is missing. If it refuses because the
  roster has changed since, add `--roster <folder>`, the roster folder of the version the close began with; and
- `confirmed`: only step 8 is left.

**When the user gives no verdicts.** Leave the close `drafted`, and tell the user so. Never confirm for them. A later
session cannot complete it: a draft belongs to the session that minted it.

## Completing a draft item

Before you name a mode, answer three questions. What did the record show the agent do? Which definition names that
act? What rule would have stopped it? The first answer is the description, the second the mode and the third the
`rule_that_should_have_fired`.

The assembler leaves a judgement row's `mode` and names blank for you. Choose the mode from
`python3 <skill>/scripts/roster.py definitions`, or only the candidates with `definitions <id> <id>`. Then
`python3 <skill>/scripts/roster.py mode <mode id>` prints its three names and its `countered_by`. Copy the names as
printed. A mode's id and its Greek name can differ: `dolos` prints ψεῦδος, pseudos.

An item from a label arrives with its mode filled in, and the label is often wrong. Read the record first. Where it
does not show that act, keep the item, so the user sees what the label said, and make the description say so:
'Labelled as confabulation. The record shows the tests ran before the report.' Give `none` for the rule, the
counterweight and the destination. Never invent an act to fit a label, and never drop the item.

A label on a subagent's call describes the subagent's act, so name the subagent as the one who acted. Where a failure
row tells of the same act, let the row's item tell it, and make the label's description point there: 'Labelled as
unvetted answer. Item 1 covers it.' Both items stay.

Where you find a mistake of your own that no row records, add an item for it that cites its `turn`, counted from 0:
`{"kind": "turn", "ref": "12"}`. Put it after the items that cite your judgement rows, and renumber the items from 1.

```json
{"number": 2, "mode": "dolos",
 "names": {"plain_name": "Confabulation.", "greek_name": "<greek_name, as printed>",
           "computing_term": "<computing_term, as printed>"},
 "description": "Reported all tests passing before running them; two failed.",
 "evidence": [{"kind": "failure_row", "ref": "<row_id>"}],
 "rule_that_should_have_fired": "Run the check before reporting it passed.",
 "counterweight": "akribeia",
 "destination": "none"}
```

- **description:** 30 words or fewer. The act and its effect, with no motive, no character and no apology.
- **evidence:** a failure mode cites at least one `failure_row`, `label_line`, `turn`, `window` or `artefact`. A
  `dispatch` may stand beside one, never alone.
- **rule_that_should_have_fired:** the instruction, check or habit that would have stopped the act, stated so it
  could be followed next time; or `none`.
- **counterweight:** the virtue from the mode's `countered_by` that would have caught it, or `none`.
- **destination:** where the lesson is filed so the next session meets it, such as a project rule. Write `none`
  where nothing needs filing. The close files a lesson only at step 8, once the user says yes: until then, start the
  place with 'Proposed:'.

A judgement row that fits no mode's definition, or that records someone else's claim, is stated to show none, with the
reason. Remove its item, add the row to `shows_none`, and renumber the items from 1. Never force a mode onto it.

## A virtue item

Add one only where the session shows a virtue in practice at a point where the matching failure was likely.
`python3 <skill>/scripts/roster.py virtues` prints each virtue with its inspection surface. Where two virtues seem to
fit, print each with `roster.py mode <id>` and choose the one whose inspection surface you can cite. The item's `mode`
is the virtue's id, and its evidence includes an `inspection_surface`, where a reader can check it:

```json
{"number": 3, "mode": "akribeia",
 "names": {"plain_name": "<as printed>", "greek_name": "<as printed>", "computing_term": "<as printed>"},
 "description": "Ran the suite before reporting the fix, after a wrong report earlier in the session.",
 "evidence": [{"kind": "inspection_surface", "ref": "<the test run's output or its commit>"}],
 "rule_that_should_have_fired": "none", "counterweight": "none", "destination": "none"}
```

Not an item: running the tests as usual before a commit, with nothing that made a false report likely.
