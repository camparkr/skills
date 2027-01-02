# The transcript pass

Read this file in full only where `close.md` sends you: the user supplied a transcript, or the session has no failure
rows. It runs on Claude Code or OpenCode, never on Codex. `<skill>`, `<id>` and `<close id>` are as in `close.md`.

**For a transcript the user supplies, run the whole close for the session it records, not for this one.** `<id>` is that
session's own id: on Claude Code, the file's name without `.jsonl`. `<harness>` and the model are that session's too.
The id decides whose classification is checked, so never give your own. `prepare` refuses an id that is not the
transcript's, and prints the right one. Where the file names several sessions, one held session stops the pass. Where
you cannot tell one of these, ask the user. Where the transcript is this session's own, run one close, for this session.

Before `screen`, tell the user which company's model will read every window their patterns did not withhold, and wait
for their go-ahead. The screener runs on the harness's default model, or on the one you give `screen` by `--model`. On
Claude Code that is a Claude model, run by Anthropic or by the cloud service Claude Code is set to use. On OpenCode, the
provider is the part of the model's name before the slash. Where you cannot tell, say so.

Where they refuse, do not run `screen`. Run `send` with `--declined` in place of `--approved <value>`: it deletes the
windows and sends nothing. Draft from the rows, with `--labeller-failure 'the user did not approve the screener'`.

```bash
python3 <skill>/scripts/transcript_pass.py prepare --session <id> --close-id <close id> --harness <harness>
python3 <skill>/scripts/transcript_pass.py screen --session <id> --close-id <close id> --run <run folder>
python3 <skill>/scripts/transcript_pass.py send --session <id> --close-id <close id> --run <run folder>
python3 <skill>/scripts/transcript_pass.py send --session <id> --close-id <close id> --run <run folder> \
  --approved <value> > <marks file>
```

- `<harness>` is `claude-code` or `opencode`.
- `prepare` prints the run folder. Add `--transcript <file>` to it for a supplied transcript.
- Where `screen` says `not started`, nothing is left for a screener to judge: go on to `send`.
- The first `send` sends nothing and prints a review: the service's address, each window that would go with its length,
  each one withheld with its class, the run folder and an `approval` value. Show it to the user and wait for the answer.
  Give them the path of the run folder's `review.md`, which holds each window's text, and ask them to read it before
  they decide. Do not open it yourself. Never pass an approval value the user has not approved.
- Where they approve, run the second `send` with that value. Exit 1 means nothing was sent, and the message says why.
  Where something has changed, run the first again and show the new review.
- Where they do not approve, run `send` with `--declined` in place of `--approved <value>`. It deletes the windows and
  sends nothing. Draft from the rows.
- The windows are kept until the user decides. Starting the pass again for this session deletes them.
- Where the first `send` prints no review, no window was cleared. Nothing was sent, and there are no marks to add.
- Exit 3 from any step but the approved `send` means nothing went to the labelling service: a session the transcript
  names is held by its classification, the screen failed, or the run folder fell inside a git work tree. Report it,
  and draft from the rows. A held session stops at `prepare`, before any window is written. Where it is held later,
  the next step stops and deletes the windows.
- Exit 3 from the approved `send` means a session was held before its windows went, or while they were going. The
  marks file gives the reason, and says what went. Report both. Where it holds marks, use it at the close's step 3.
- Only marks and counts reach you, never a window's text. Do not open the run folder's `windows.jsonl`: the screener
  reads it.
- So for an item that rests on windows alone, tell the user the mode and the turn, which is the number after `:t` in the
  window's id. Say how to find it: each message sent to the agent starts a turn, and the count starts at 0, so turn 12
  starts at the thirteenth message. A notice the harness sends as the user can count as one. Ask them to read that turn,
  and write the description from what they say. If they do not, write 'Marked at turn 12. Not read.', with that turn's
  number.

At the close's step 3, add `--window-marks <marks file>`. Add `--transcript <file>` too: the supplied file, or on
Claude Code the session's own, `~/.claude/projects/<project>/<id>.jsonl` (under `$CLAUDE_CONFIG_DIR` where it is
set). On OpenCode leave it out: the assembler reads Claude Code transcripts only.
