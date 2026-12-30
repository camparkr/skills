# Skills

A collection of agent skills for Claude Code, Codex and Gemini CLI, by Cam Parker. Each skill sits in its
own folder with its own README and installers, so you can take only the one you want.

The collection holds these skills:

| Skill | What the skill does |
|---|---|
| [*agent-ethics*](agent-ethics/) | Records an agent's failures as they happen, then drafts an account of how it behaved, citing its evidence. You confirm or reject every item. Pre-release. |
| [*dry-run*](dry-run/) | Tests a planned change before the change is merged, published or put to use, to find what the change would break. Every check must first show that the check can fail, and the agent commits its predictions before looking. |
| [*persona-judge*](persona-judge/) | Reviews dedicated agent personas, such as subagents and custom agents, and scores each out of five stars. Every line that lowered the score is quoted, and no file is changed. |
| [*agent-identity*](agent-identity/) | Shows what an agent may reach, and who answers for it, from its definition file. It scores each file on nine questions, quotes the lines behind the score and changes no file. Pre-release. |
| [*session-handoff*](session-handoff/) | Starts an agent's working session and, when you ask, closes it. The agent accounts for its work, a second agent checks the account, scripts write the records, and the next session gets a brief. Nothing is pushed until you say so. |
| [*subagent-ledger*](subagent-ledger/) | Keeps a record of every call a session makes to a subagent or another model. Hooks write a record when each call goes out and when it comes back, so the agent never writes its own. |
| [*subagent-triage*](subagent-triage/) | Plans a team of subagents before any is sent. For each part it chooses who takes it, on which harness and model and at what effort, writes the part's brief and records why. Pre-release. |
| [*subagent-return*](subagent-return/) | Checks each subagent's report as it comes back, before you act on it, and records each result. A failure holds the session until you record what you decided. Pre-release. |

## Install a skill

Clone this repository, then run the installer inside the skill's folder:

```bash
git clone https://github.com/camparkr/skills.git
cd skills/dry-run
./setup.sh --dry-run   # show what would change
./setup.sh             # link the skill into Claude Code, Codex and Gemini, where installed
```

In Claude Code, *persona-judge* and *agent-identity* also install as plugins from this repository's marketplace:

```text
/plugin marketplace add camparkr/skills
/plugin install persona-judge@camparkr-skills
/plugin install agent-identity@camparkr-skills
```

*session-handoff*, *subagent-triage* and *subagent-return* have no installer yet. Each README's 'Install' section says how to link them by hand, the last two beside *subagent-ledger*.

Each skill's README covers the skill's purpose, its audience and its use.

## Layout

Each skill folder holds the skill itself in `skill/`, which is
what the installers link, beside a README, an index and the installers. `.claude-plugin/marketplace.json` lists the
skills that also install as Claude Code plugins. The `index.md` file here lists every skill.

## Licence

MIT. See `LICENSE`.
