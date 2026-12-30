# The config

Read this only when a command says the config is missing or refuses it, or when a session is held.

`$AGENT_ETHICS_CONFIG`, or `--config <file>` on a command, names one JSON file. Paths in it are relative to its own
folder.

- `classes`: what the screen withholds, in the order a class wins when several apply. Each has a `label`, a
  `description` of what it covers and optional `patterns`, each `{"regex": "<expression>"}`. With no `classes` at
  all, nothing is ever sent. An empty list withholds only records that share an id, and the user still
  approves each send.
- `labelling_service`: `url`, `key_variable` and `model`. With none, Jev, its key in `$JEV_API_KEY`. The `url` must be
  `https`, or `http` to this machine: `localhost`, `127.0.0.1` or `::1`. Any other is refused, and nothing is sent.
- `entries_folder`: where the entries go. With none, `.agent-ethics/` at the repository's top level, kept out of git.
- `ledger_folder`: where the failure rows go. `$AGENT_ETHICS_LEDGER_DIR` overrides it.
- `classification`: the path of the record that says which sessions' work may be sent. This setting and the next go in
  another file: the `config.json` in *subagent-ledger*'s ledger folder. The path is relative to that folder. The
  record is JSON Lines, one change a line:
  `{"session": "<id>", "classification": "<text>", "at": "<ISO 8601 time with a UTC offset>"}`. A session's last line
  is the one in force. Its work goes only where that classification may go. With any other, no line for the session, a
  last line dated in the future, no record or no setting, the session is held: nothing goes to the
  labelling service.
- `classifications_sent`: the classifications that may go, in the same `config.json`. With no such setting, only
  `public`, in lower case. *subagent-ledger*'s README gives its rules.

The config and *subagent-ledger*'s `config.json` are the user's: never write or change them. Never add a line to the
classification record unless the user has given you that session's classification.

**What runs without it.** With no `classes`, no labelling key, or no classification that may go for the session,
nothing goes to the labelling service: the close still runs, from the failure rows alone, with
`--labeller-state failed`. Tell the user which is missing. The default labelling service is Jev, from TypeSafe; its key
goes in `$JEV_API_KEY`. Where the user is deciding whether to turn labelling on, point them to
the README's 'Before you turn labelling on', beside `skill/` in the release. It says where their records would be
processed and what TypeSafe's terms say. The decision is theirs.
