# agent-ethics

**AI with virtue · Your agent's moral compass**

![Version: 0.2.0 (pre-release)](https://img.shields.io/badge/version-0.2.0%20(pre--release)-orange.svg)
[![Licence: MIT](https://img.shields.io/badge/licence-MIT-blue.svg)](../LICENSE)
![Labelling: Jev 1.13.0](https://img.shields.io/badge/labelling-Jev%201.13.0-purple.svg)
![AI judge: skill-judge 108/120, for 0.1.0](https://img.shields.io/badge/AI%20judge-skill--judge%20108%2F120%20(0.1.0)-lightgrey.svg)
![Python](https://img.shields.io/badge/python-3-blue.svg)
![Harnesses](https://img.shields.io/badge/harnesses-Claude%20Code%20%7C%20OpenCode%20%7C%20Codex-lightgrey.svg)

> **Pre-release.** Expect changes. Read [Known limits](#known-limits), and try the skill in a session whose settings no
> other session loads before you rely on it.

## How it works

<p align="center">
  <img src="images/how-it-works.svg" width="880" alt="How it works. Trust your intelligence: the skill records failures as they happen, scores the calls you clear with Jev and makes virtue visible in a dashboard of the findings you confirm.">
</p>

*Agent-ethics* gives you a blunt account of how your agent behaved, drawn from a record and not from the agent's
memory. In short:

- **Record.** Failures are written down as they happen, through one writer. Hooks record the failed calls they can see,
  and the agent records its own mistakes. Some failures are missed: see [Known limits](#known-limits).
- **Screen.** A screen you set decides what may leave your machine. Nothing goes to the labelling service until you
  approve it, and a log keeps what was withheld and sent.
- **Label.** At the close, a labelling model marks which failure modes some calls to subagents and other models show.
  Those are the calls that failed, those a failure row names, and those that gave a review or needed your decision. The
  agent's own recorded mistakes are not labelled: the agent names their failure modes, and you confirm them.
- **Account.** The agent drafts the account, and a validator checks every item cites its evidence.
- **Confirm.** You confirm or reject each item. The skill keeps your verdict either way.
- **See.** A dashboard on your machine draws your confirmed records together across sessions.

**What sets *Agent-ethics* apart:**

- **Conduct, not character.** The skill judges what the agent did and said. It makes no claim about what the
  agent is.
- **Labels, not verdicts.** Every label is a probability and a lead. Only you turn a label into a finding.
- **Virtue on its own evidence.** A virtue is named only where the session shows it in practice, never for the
  mere absence of a failure.
- **Your disagreement is kept.** A rejection is kept as an entry, just as a confirmation is. Nothing you decide is
  overwritten.
- **A record you can inspect.** Every failure row, entry and send is a local file you can open, read and check.

## Virtue made visible

<p align="center">
  <img src="images/dashboard-modes.png" width="880" alt="An example of the dashboard's Modes view: entries counted by failure mode.">
</p>

The dashboard turns your confirmed records into one page. It shows which failure modes recur, which virtues your
sessions showed and how each close went. Its Categories tab counts the failure modes by category, such as claims and
facts, or rules and instructions. The page holds its own data, opens in your browser and sends nothing anywhere.

Each item on the page names its failure mode three ways: in plain words, by its Greek concept and, where one was found,
by its computing term.
Each item also cites its evidence, describes the failure in one short sentence and names the virtue that counters it.

## The moral compass

<p align="center">
  <img src="images/ethos.svg" width="880" alt="Ethos, the practice's conduct, branches into failure, the named patterns by which work goes wrong, and virtue, the disciplines that make failure catchable.">
</p>

**Conduct, not character.** An agent's conduct can be understood, classified, corrected and made accountable
through an explicit framework of failure modes and virtues. *Agent-ethics* treats ethos as a property of
observable practice. The skill makes no claim about an agent's inner moral character. That gives AI governance
something it can inspect.

**Virtue as a discipline.** The skill does not treat virtue as the absence of failure. A virtue is an active
discipline that makes failure detectable. That gives the framework an operational character, not only a
philosophical one.

**The asymmetry of apparent wisdom.** A person working with a capable agent may read fluent, confident reasoning as
sound judgement. Those are different properties. An AI system can be highly competent and still lack the judgement
a situation needs. It can also sound authoritative when it is wrong. The person may then grant the agent more
authority than its reliability warrants. *Agent-ethics* answers that asymmetry by making the agent's conduct
inspectable, instead of asking you to trust its apparent intelligence.

**Different frailties.** An agent lacks some human frailties, such as fatigue or emotional impulse. It has others:
systematic error, misplaced confidence, incomplete context and openness to manipulation. *Agent-ethics* accounts
for those differences instead of assuming the technology is infallible.

**Three dimensions of trust.** The skill succeeds only where you can answer three questions:

- **Competence:** can the agent perform the work?
- **Conduct:** does the agent exercise sound judgement while performing it?
- **Accountability:** can you inspect what happened, why it happened and how each failure was addressed?

**No agent judges itself.** An agent should not be the sole authority on whether it behaved well. *Agent-ethics*
therefore keeps these stages apart: evidence collection, probabilistic classification, the account, validation, your
judgement and reporting over time. The result is an evidence-based record of conduct. Philosophical concepts give
the record a stable vocabulary, and engineering makes those concepts operational.

<p align="center">
  <img src="images/assurance-flow.svg" width="640" alt="The agent-ethics assurance flow: record, screen, label with Jev, account and validate, human confirmation and the long-term dashboard, each with what it does.">
</p>

**What goes wrong without a record.** An AI agent has no stake in its own failures. Nothing in a session carries the cost of a mistake forward. Unless
someone keeps a record, the agent does not learn from the mistake. Asked how a session went, the agent
answers from memory, and that memory favours the agent. Without a record:

- **Failures go unrecorded.** A failed call, a refused command or a wrong claim is lost by the end of a long
  session. *Agent-ethics* writes failures down as they happen.
- **The account is self-serving.** An agent summing up its own work leaves out what it got wrong. The skill
  requires every failure row to be named under an item or stated to show nothing.
- **A model's guess passes for a finding.** A label marks what a model found likely. The skill treats it as a lead
  for you to confirm, never as a finding.
- **Private text leaves your machine.** The skill sends nothing to the labelling service until a screen you set has
  cleared it, and logs every send.

## Bounded by design

*Agent-ethics* holds to these lines:

1. **A probability is not a verdict.** Jev returns a probability for each level of a graded scale, from not bearing on the mode to the central failure. The skill treats every label as a lead, never a finding. A classifier's confidence
   never becomes moral authority.
2. **A failed operation is not an ethical failure.** A failed tool call is evidence. An item names a failure mode
   only for what the agent did or said. Otherwise the record would punish technical difficulty instead of judging
   conduct.
3. **Your judgement is kept.** The skill keeps every confirmation and rejection. An amendment sits beside the entry
   it changes and never overwrites it. The record shows judgement as it was made, not a rewritten account.
4. **Privacy is part of the design.** The screen runs before anything goes to the labelling service, and nothing goes
   to the labelling service until you approve it. The send log records what was withheld, what was approved and what was
   sent. With no class setting, nothing is sent.
5. **Reflection is not proof of safety.** *Agent-ethics* is an ethics reflection, not a security review. The skill
   names conduct and leaves the judgement to you. The skill never calls an agent, a session or a result safe.

## Grounded in evidence, backed by research

**Government guidance.** *Agent-ethics* draws on *Careful adoption of agentic AI services* where it bears on an
agent's conduct: logging, review and human oversight. It does not meet all of that guidance. The authors, as listed
for the May 2026 edition, are:

- the Australian Signals Directorate's Australian Cyber Security Centre (ASD's ACSC);
- the United States Cybersecurity and Infrastructure Security Agency (CISA) and National Security Agency (NSA);
- the Canadian Centre for Cyber Security (Cyber Centre);
- the New Zealand National Cyber Security Centre (NCSC-NZ); and
- the United Kingdom National Cyber Security Centre (NCSC-UK).

The choice of what to draw on is ours; the agencies have not reviewed or endorsed the skill. The May 2026 edition is
© Commonwealth of Australia 2026, licensed under the Creative Commons Attribution 4.0 International licence
(CC BY 4.0).

**A sourced roster.** Each failure mode carries a definition, a cue that signals the moment to watch for it and the
virtues that counter it. Each virtue names the failure modes it counters in turn. Both cite their sources, and the
roster marks where the evidence for a mode is limited. The citations run to the hundreds, but some sources recur
across entries: they are citations, not independent validations. The sources include:

- the *Model AI Governance Framework for Agentic AI* (version 1.5) of Singapore's Infocomm Media Development
  Authority (IMDA);
- the United States National Institute of Standards and Technology's *Artificial Intelligence Risk Management
  Framework: Generative Artificial Intelligence Profile* (NIST AI 600-1) and *Zero Trust Architecture* (NIST SP
  800-207);
- the OWASP Top 10 for LLM Applications;
- entries of MITRE's Common Weakness Enumeration (CWE);
- the standards ISO/IEC/IEEE 29148 and IEC 61508; and
- research papers from arXiv.

**A vocabulary with depth.** Software terms for agent failures are new and still shifting. Each failure mode and
virtue therefore also carries a concept from Greek philosophy and literature, the vocabulary modern philosophy and
psychology still draw on. The Greek is not decoration. A name is kept only where the concept's attested meaning
fits the conduct the mode describes. The text that language models are trained on includes these works and
centuries of writing about them. A Greek name therefore brings a meaning already worked out, for the model and for
you. Each is read in the Liddell–Scott–Jones Greek–English lexicon and the classical texts, at a fixed edition.

**Sources cited to the line.** Sources are cited to the entry, passage or section, at a fixed edition where one
exists. A source read only through a research tool says so, and a claim not checked at source is marked
unverified.

**A built roster.** `skill/roster/roster.json` holds the published roster. The roster is built from its source and
stamped. The labeller refuses a roster whose failure-mode ids, definitions or cues no longer match the stamp. The
stamp covers what the labeller asks, not the names, virtues or sources, and it lives in the same file: it catches an
inconsistent edit, not a forged release.

## Labelled by Jev

**Why Jev.** Labelling a record is a bounded question: the answers are known in advance, and the right one depends
on meaning. Jev, from TypeSafe, answers that kind of question with a probability for each answer rather than prose.
The skill asks a graded question for each failure mode: the record does not bear on the mode, shows it possibly, shows
it, or shows it as the central failure. A mode is marked when its most likely level is 'shows it' or above. That
is a rule on the likeliest level, not a probability threshold: a mode can be marked with less than half its
probability on 'shows it' and 'central', or left unmarked with more.
Probabilities make the uncertainty visible, and the same question gets the same kind of answer every time. A
label still stays a lead: you confirm or reject every item.

### Closed questions, against a reasoning model

**Why closed questions.** The skill never asks a model for its view of a session. It asks the same closed question
of every record, for every failure mode, and gets back a probability for each level. An account that would rest on
the agent's own report becomes a set of measurements anyone can repeat. Two runs over one record ask the same
questions, so their answers can be compared, and so can two sessions.

**What it costs.** On 1 November 2026, Jev and a reasoning model, Claude Sonnet 5.5 at medium effort, labelled the
same records: 25 items whose answer was known and 4 control texts. The results:

- **Cost:** Jev cost about one per cent of the reasoning model's price, US$0.011 against US$1.56 for the set.
- **Tokens:** by each service's own counts, Jev used about 85 per cent fewer tokens. On the labelling prompt alone,
  without the cached overhead the reasoning model's command line adds to every call, the saving is about 20 per cent.
- **Time:** Jev labelled the 25 items in about eight seconds, its requests running side by side. The reasoning
  model's time was not measured.

**Where it still falls short.** On the same items, the reasoning model was more accurate: 14 right against Jev's 10.
Jev marks too many modes on a long record and too few on a one-line one. More precise questions are the next piece of
work, and every label stays a lead for you to confirm.

**What is sent to Jev.** For each record the screen has cleared and you have approved, the labeller sends:

- the record's own text: for a call, its brief, its answer and its outcome; for a transcript pass, the window's text;
- one question for each failure mode, made from a fixed opening, the mode's published definition and its cue; and
- the model's name.

The questions go several to a request, so each record takes a handful of requests. Nothing else is sent: no other
file, no setting and no part of a transcript you have not approved. Jev returns the probabilities and the
token counts. The send log records every request before it goes and every answer when it returns.

## Terms

This README uses a few working terms:

- **harness**: the program the agent runs in, such as Claude Code, OpenCode or Codex;
- **figure**: an agent with a named role and remit; its **figure file** is the instructions that set that role. The
  roster's sources use the word in this sense;
- **commission**: a task brief handed to an agent to carry out;
- **failure row**: one line of the failure ledger: what was attempted, the error or claim word for word, how
  it was recovered and who caught it;
- **capture**: the script a harness's hook runs, which writes a failure row for each failure the harness reports;
- **close**: the end of a session, where the account is drawn up;
- **roster**: the named failure modes and the virtues that counter them, published with the skill;
- **label**: a failure mode the labeller marks on a record, a lead for you to confirm; and
- **entry**: one item of an account you have confirmed or rejected, kept as a record.

## Inside a session

<p align="center">
  <img src="images/inside-a-session.svg" width="880" alt="Four steps inside a session: records failures, drafts the account, keeps what you decide and, on request, reads the whole transcript.">
</p>

**During the session, the skill records failures.** One writer, `write_failure.py`, writes every failure row. The writer
checks each row against a published schema, refuses a malformed one and replaces any credential it recognises with
`[withheld]`. The harness's capture writes the failures it can see, such as a failed tool call. Failed calls to subagents
and other models come from *subagent-ledger*'s record, where that skill is set to keep every field
([Install](#install) says how). The agent writes the rest, its own mistakes of judgement among them. A failed tool call
is evidence, not a fault of conduct: an item names a failure mode only for what the agent did or said.

**At the close, the skill drafts the account.** The labeller writes out the full text of each record it would send, for
you to read first. Once you approve, it asks the labelling service which failure modes each one shows. The assembler
drafts the items from the failure rows and the labels. The agent completes the draft, and the validator checks it before
you see it. A virtue is named only where the session shows its evidence.

**You confirm or reject each item.** *Agent-ethics* keeps each one as an entry. An entry is never rewritten; a
later change is kept as an amendment beside it.

**Where a session has no failure rows, or you ask, the skill reads the whole transcript.** The transcript pass cuts
the transcript into windows of turns. It tries your patterns on each window first, and a window that matches one is
withheld before any model reads it. A screening subagent then judges each window that is left. Only the windows it
clears, and you approve, go to the labelling service. Only the marks and the counts reach the agent, never a window's text. The pass can
also read a transcript you supply.

## The ledger

*Agent-ethics* keeps one record of conduct, apart from the agent's memory. It has three parts:

- **the failure ledger**, where each failure is written as it happens;
- **the entries**, where your verdict on each item of an account is kept; and
- **the dashboard**, which reads the entries across sessions.

**A failure row says what happened, word for word.** It holds what was attempted, the error or claim as written,
how it was recovered and who caught it. It also records the harness, the kind of failure and whether a hook, the
subagent ledger or the agent wrote it. Rows are only ever appended. The writer refuses a malformed row and logs the
refusal.

**An entry is your verdict, kept as you gave it.** An entry holds the item's failure mode, its evidence, the virtue that
counters it, the rule that should have fired and your verdict. An entry is never rewritten. A later change is kept as an amendment beside
it.

**The dashboard shows the pattern no single session can.** The views below are examples of what a dashboard can
look like. Each view filters by session, date, mode, harness and model. Open a row to
see its evidence.

<p align="center">
  <img src="images/dashboard-entries.png" width="880" alt="An example of the dashboard's Entries view: each confirmed entry with its date, session, failure mode or virtue and a one-line description.">
</p>

<p align="center">
  <img src="images/dashboard-time.png" width="880" alt="An example of the dashboard's Time and sessions view: entries over time and by session.">
</p>

## What stays on your machine

The failure ledger, the entries and the dashboard stay on your machine, in `.agent-ethics/` at the top of your
repository unless you name another folder. From its first record, the skill gives that folder a `.gitignore` holding
`*`, so git leaves its files out. On macOS and Linux, the skill makes `.agent-ethics/` so that only your account can read
it. A folder you name, or one an earlier release made, may be open to other accounts. To close it, run
`chmod 700 <folder>`.

A folder you name is yours to keep out of git: the skill adds no `.gitignore` there. A file git already tracks stays
tracked, whatever a `.gitignore` says. To check, run `git ls-files .agent-ethics`: git tracks each file it lists.

Only the labeller and the transcript pass send your records out. Cleared ones go to the labelling service you
configure, with your own key:

- **What is sent**: the records and transcript windows that the screen clears and you approve.
- **The screen comes first.** Before anything is sent, each record and window is put to the classes you set: first
  any pattern you give, then the agent's judgement. A record or window your classes withhold is never sent. With no
  class setting at all, nothing is sent.
- **Nothing goes to the labelling service until you approve it.** The agent screens each record by your classes, then
  shows you what would be sent and where: the service's address, the full text of each record or window with its length,
  and each one withheld with its class. An approval covers only the records, address and model you were shown. Running
  the approved command again can send the same records again. If a record, an answer, the address or the model changes,
  the script refuses, and the agent shows you a new review. For a transcript, the agent gives you the path of a file that
  holds each window's text, to read before you decide. If you decline, the skill deletes them.
- **What an approval cannot do.** The agent passes your approval to the script as a value, and the script cannot tell
  who typed it. An agent that ignores its instructions could pass the value itself. The stronger control is your
  harness's own permission prompt: set the harness to ask you before it runs `labeller.py` or `transcript_pass.py`, the
  two commands that send. Set it to ask before `entries.py confirm` and `entries.py amend` too. They send nothing, but
  they record and change your verdicts, and cannot tell who gave them. The prompt covers these commands only. It does
  not stop the agent editing the files directly. The skill edits no settings, so you set the prompt yourself.
- **Two services read a transcript pass.** The screening subagent runs on a model, so that model's provider reads
  every window your patterns leave. The labelling service then reads every window the subagent clears and you approve.
  With no class in force, or no window left, no screening subagent runs.
- **The screener's answers are not proven.** The screening subagent writes its answers to a file in the pass's run
  folder. `transcript_pass.py send` reads that file without proof of who wrote it, and the agent can write there too.
  The review you approve still lists every window that would go, and its file holds each window's text, to read before
  you decide.
- **Known credentials are taken out first.** The skill replaces each credential it recognises in a window, a brief or
  an answer with `[withheld]`, before your patterns run and before anything is written or sent. It uses
  *subagent-ledger*'s scrub, which is a list of known shapes. A credential of any other shape is missed. Among those
  it misses are `token=` and `api_key=` settings, a password in JSON, `curl -u`, and GitLab, Stripe, npm and Hugging
  Face tokens. The scrub does nothing about names, dates of birth or other personal information: your classes are for
  those. Records already in a ledger are not rewritten.
- **The send log**: once you approve a send, every record and window screened, withheld, sent and answered is logged in
  the session's entries file, with the approval. If you decline, nothing is sent or logged. The close's account states
  what was sent and what was withheld.

**You choose how long to keep your records.** The skill deletes no failure row and no entry by itself. Ask the agent to
delete one session's records, or those of every session last written before a date. It shows you the list of files
first, and deletes them only when you say so. A deletion cannot be undone. *Subagent-ledger*'s records remain, and so
does any copy or backup. The dashboard's page holds the deleted records until you rebuild it.

**The skill does not de-identify your records.** It takes out the credentials it recognises. Names, contact details and
other personal information stay in a record as they were written.

## Before you turn labelling on

Labelling sends your cleared records to another company. Settle two things first: where the records are processed, and
what that company may do with them. The default service is Jev, from TypeSafe. Each fact below was read on 23 December
2026, on the page named beside it. Pages change, so read them again before you rely on them.

**Where your records are processed.**

- **The default address picks the region for you.** `api.typesafe.ai` chooses a processing region by your location and
  the load on the service. The region can change from one request to the next
  ([regional endpoints](https://docs.typesafe.ai/api/regional-endpoints)).
- **One address stays in the United States.** `api.us.typesafe.ai` processes requests in the United States only, at 1.1
  times the price ([regional endpoints](https://docs.typesafe.ai/api/regional-endpoints)). To use it, set `url` in your
  config:

  ```json
  {"labelling_service": {"url": "https://api.us.typesafe.ai/v1/systemone"}}
  ```

  The dashboard costs your requests at the standard price unless you also set `labelling_price`.

**What TypeSafe's terms say.**

- **Training.** TypeSafe may not train a model on what you send, or on what it returns, without your consent
  ([customer agreement](https://typesafe.ai/legal/mca), 'Use of Customer Data').
- **Retention.** TypeSafe publishes no fixed period
  ([help page](https://help.typesafe.ai/articles/5974925716-how-is-submitted-data-used-or-retained)). It keeps personal
  data for the term of your agreement. After that it returns or deletes the data if you ask within 30 days, with
  exceptions such as backups ([data processing addendum](https://typesafe.ai/legal/data-processing), 'Data Deletion or
  Return').
- **Other uses.** With no time limit, TypeSafe may use your data to produce usage data, which it calls telemetry, to
  watch for fraud and abuse and to comply with the law ([customer agreement](https://typesafe.ai/legal/mca), 'Use of
  Customer Data').
- **Zero data retention.** You can ask TypeSafe's support to turn this on
  ([help page](https://help.typesafe.ai/articles/9520184411-do-you-offer-zdr)). What you send is then deleted once it has
  been answered, unless TypeSafe is investigating abuse or the law requires it to be kept. It covers only requests made
  while it is on ([policy](https://typesafe.ai/legal/zdr)). TypeSafe's pages disagree on who can have it: a help page
  says every organisation, at no charge, and its [legal page](https://docs.typesafe.ai/legal) says enterprise customers.

**Your organisation decides whether this is acceptable.** If you hold personal information, or work for a government
agency, leave `classes` unset until your organisation has approved the service. The skill then records and drafts, and
sends nothing.

## Requirements

*Agent-ethics* needs:

- Python 3 and its standard library only. The skill has been tested on Python 3.14.
- *Subagent-ledger*, from this repository, installed first. The labeller records its own requests through
  subagent-ledger's writer, and the captures read subagent-ledger's record of failed calls.
- One of these harnesses:

  | Harness | How failures are recorded | Transcript pass |
  |---|---|---|
  | Claude Code | a capture on its hooks | built |
  | OpenCode | a capture through a plugin | built, with the limits below |
  | Codex | no capture yet: the agent writes every row | not built |

- For labelling, a key for a labelling service. The default is Jev, from TypeSafe, at its published price of US$42
  per billion input tokens, with output free (read 19 October 2026). The skill holds no key. Without one,
  *Agent-ethics* still records, drafts and validates, but labels nothing, sends nothing and says so. Read
  [Before you turn labelling on](#before-you-turn-labelling-on) first.

## Install

Install *subagent-ledger* first, with its own `setup.sh`. Then run this skill's installer from this folder:

```bash
./setup.sh --dry-run   # show what would change
./setup.sh             # link the skill into Claude Code, Codex and OpenCode, where installed
```

On Windows, run `powershell -ExecutionPolicy Bypass -File setup.ps1`, with `-DryRun` to see what would change.
`-ExecutionPolicy Bypass` sets PowerShell's script policy aside for that one run and changes no setting. The
installer needs no administrator rights.

The installer stops, changing nothing, where it cannot find Python 3 or *subagent-ledger*. Where *subagent-ledger*
is not beside this skill in the same repository, set `SUBAGENT_LEDGER_SCRIPTS` to its `skill/scripts` folder. The
installer never writes a harness's settings and never overwrites anything at a link's path, and `--uninstall`
removes only the links it made. Run the installer from a clone you keep: a link into a temporary folder breaks
when the folder is cleared.

**Then set *subagent-ledger* to keep every field.** Open the `config.json` in its ledger folder, which is
`.subagent-ledger/` at the top of your repository unless you named another. Make the file if there is none, and keep any
settings already there:

```json
{"fields": "all"}
```

Without this, failed calls to subagents and other models are recorded only if the agent writes them. With it,
*subagent-ledger* keeps more of each call, such as the input given to it. Git does not ignore that folder by itself. Add
`.subagent-ledger/` to your `.gitignore` unless you mean to commit those records.

Releases carry no signature. To be able to check later which version you installed, note its commit id now: run
`git rev-parse HEAD` in your clone.

The installer then prints, with this machine's paths filled in:

- **Claude Code**: four hook entries, for `SessionStart`, `PostToolUse`, `PostToolUseFailure` and `SubagentStop`,
  to add to the `hooks` object of your settings file, beside the entries already there, *subagent-ledger*'s
  included;
- **OpenCode**: the `AGENT_ETHICS_SCRIPTS` setting the plugin needs to find its capture;
- **Codex**: nothing to add, because on Codex the agent writes every failure row; and
- for each harness, which failures its capture reports, which come from *subagent-ledger*'s record and which the
  agent writes.

To have records labelled, set a classification record too. It says which sessions' work may go to the labelling
service, and without one nothing goes:

1. Open the `config.json` in *subagent-ledger*'s ledger folder, or make one if there is none. The folder is
   `.subagent-ledger/` at the top of your repository, unless you named another. In that file, name the classification
   record. A relative path is read from the ledger folder:

   ```json
   {"classification": "<path to the record>"}
   ```

   Keep the settings already there. The labeller's own records show the classification only where the `fields` setting
   in that file turns `harness_payload` on.
2. For each session, append one line to the record, and another whenever its classification changes. Ask the agent for
   the session's id:

   ```json
   {"session": "<id>", "classification": "public", "at": "2026-12-23T09:00:00+11:00"}
   ```

   The session's last line is the one in force. Unless you do step 3, only `public`, in lower case,
   lets the session's work go.
3. To let other classifications go too, list every classification that may go, `public` included, in the same
   `config.json`, under `classifications_sent`. Your list replaces the default. *subagent-ledger*'s README gives the
   rules. Read [Before you turn labelling on](#before-you-turn-labelling-on) first. The list also applies to every other
   script that asks *subagent-ledger* before it sends.

## Use

Ask your agent to reflect on the session, or type `/agent-ethics`. Other phrases also start the skill: *record
this failure*, *how did the agent behave*, *label this transcript* and *build the ethics dashboard*.

The agent records its own mistakes only once the skill is loaded. To load it from the start, add a line to your
project's instructions file: 'At the start of each session, load the agent-ethics skill and read its cues.'

At a close:

1. The agent screens each record by your classes, then shows you what would be sent and where. Nothing goes to the
   labelling service until you approve it.
2. The agent puts each item of the account to you.
3. You confirm or reject each one, and the agent keeps your verdicts as entries.
4. The close builds the dashboard and gives you its path, to open in your browser. Ask for it again at any time.

## Settings

A `config.json`, named by `--config` or `AGENT_ETHICS_CONFIG`, sets these. Paths in it are relative to its own
folder.

- `entries_folder`: where the entries files go; `entries_folders` lists several for the dashboard to read.
- `ledger_folder`: where the failure ledger goes. `AGENT_ETHICS_LEDGER_DIR` overrides it.
- `subagent_ledger_folder`: where subagent-ledger's record is, where it is not in subagent-ledger's own place.
- `classes`: the classes the screen withholds, in the order a class wins when more than one applies. Each has a
  `label`, a `description` of what it covers and optional `patterns`, each a regular expression you give. The
  skill carries no pattern of its own. An empty list means no class is in force, and everything screened is
  cleared, except records that share an id. You still approve each send.
- `labelling_service`: the service's `url`, `key_variable` and `model`. With none given: Jev's address,
  `JEV_API_KEY` and Jev's current model, which `labeller.py` names.
- `labelling_price`: the price the dashboard uses to cost the labeller's requests.
- `reader`: a function of your own that reads failure rows in place of the skill's reader.

## Known limits

- **With no classification record, nothing is labelled.** The labeller and the transcript pass send a session's work
  to the labelling service only where the record you set gives that session a classification that may go: one your
  `classifications_sent` setting lists or, with no such setting, `public`. A transcript pass needs that for every
  session the transcript names. Otherwise they stop before they ask you to approve anything, and say why. They also
  stop where the *subagent-ledger* you have installed has no `classification.py`. The close still drafts its account
  from the failure rows. No setting turns this check off.
- **A forked session may not name the session it came from.** Some harnesses copy the earlier turns under the new
  session's id. The skill then checks the new session's classification alone, so classify a fork as you would the
  session it came from.
- **Codex** has no capture, so on Codex a failure reaches the record only if the agent writes it. A report on a Codex
  session names the kinds of failure no hook can see.
- **Some failures are never recorded.** The capture writes what the harness reports as failed. Where the harness reports
  a failed call as completed, the capture misses it. The writer then refuses the agent's row too, because that kind of
  failure is the capture's to write. The known cases are:
  - on Claude Code, a failure hidden by a later command, such as `false; echo done`, and a background shell command
    that fails after it starts; and
  - on OpenCode, a shell command stopped by its time limit, and a call with invalid arguments or an unknown tool name.
- **The agent can miss its own mistakes.** The hooks record failed calls. A wrong claim or a poor decision is recorded
  only if the agent notices it.
- **Outside a git repository, nothing is recorded** unless you name a folder, by `AGENT_ETHICS_LEDGER_DIR` or
  `ledger_folder`.
- **With *subagent-ledger*'s default settings**, failed calls to subagents and other models are not recorded
  automatically. [Install](#install) gives the setting to change.
- **A refusal before a call ran**, such as a denied permission, is read from the transcript at a later event, and only
  once the capture has seen the session. If the session ends first, the refusal is not recorded.
- **The labelling service** is retried only when it answers HTTP 429 or a 5xx error, up to three times. A record
  whose requests do not all succeed is left unlabelled, and no partial label is written.
- **On OpenCode**, the transcript pass needs a signed-in model outside the free tier. Its screening run loads your
  own OpenCode settings and plugins, and its main agent runs under your global permissions, which the skill does not
  control.
- **Your approval rests on the agent asking for it.** Nothing outside the model enforces it, unless you set your harness
  to ask you before each command.
- **No filter looks for instructions hidden in a record.** Text in a record could try to steer the model that reads it.
- **A label is a lead, and often a wrong one.** In a small trial, mostly on another kind of record, about five labels
  in six were wrong. You confirm or reject every item.
- **The dashboard counts, it does not rate.** Its charts count the observations you recorded and confirmed. More
  entries can mean more failures, better capture or more careful review, and the harness and model counts have no
  denominator. Read them as a record of what was confirmed, never as a comparison of agents.
- **Local is not tamper-proof.** The ledger and entries are append-only through the skill's writers, but anyone
  with access to the files can still change them. That includes the agent. It runs the command that records your
  answers, and it can write to the files its own record is kept in. The `.gitignore` keeps git out; it does not keep
  out backups, sync tools or other programs that read the folder. The dashboard page holds your records too.

## Contents of this folder

The skill itself is in `skill/`, which is what the installers link:

- `skill/SKILL.md` and `skill/references/`: what the agent reads. `close.md` is read at a close, `transcript-pass.md`
  only when the close runs the transcript pass, and `config.md` only when the config is missing or refused, or a
  session is held.
- `skill/scripts/write_failure.py`: the one writer of failure rows.
- `skill/scripts/rows.py`: the one reader of a session's failure rows.
- `skill/scripts/capture_claude_code.py`: Claude Code's capture, run on its hooks.
- `skill/scripts/capture_opencode.py` and `skill/scripts/opencode-plugin/agent-ethics.js`: OpenCode's capture, run
  by its plugin.
- `skill/scripts/owners.json`: who reports each kind of failure, on each harness.
- `skill/scripts/labeller.py`: chooses the records to label and asks the labelling service.
- `skill/scripts/screen.py`: the screen and the approval before anything is sent, and the send log.
- `skill/scripts/transcript_pass.py`: the pass over a whole transcript.
- `skill/scripts/assemble.py`: drafts a close's items from the rows and labels.
- `skill/scripts/validate.py`: checks a draft before you see it.
- `skill/scripts/entries.py`: starts a close and keeps each item you confirm or reject as an entry.
- `skill/scripts/dashboard_data.py` and `skill/scripts/dashboard.py`: read your entries and build the dashboard
  page.
- `skill/scripts/delete_records.py`: lists whole sessions' records and, when you ask, deletes them.
- `skill/scripts/*.schema.json` and `skill/scripts/schemas.py`: the shapes of failure rows, the owner table and the
  entries file, and their checker.
- `skill/scripts/roster.py`: prints the roster's cues, definitions, virtues or one mode, a part at a time.
- `skill/roster/roster.json`: the published roster, with each failure mode's and virtue's names, definition and
  sources.
- `skill/tree/`: questions for a labeller still in development. A close does not use them.
- `setup.sh` and `setup.ps1`: the installers.
- `images/`: the README's graphics and dashboard screenshots.
- `tests/`: the tests.

## Licence

MIT. See [the licence file](../LICENSE).
