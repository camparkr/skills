---
type: concept
title: 'The subagent-ledger folder'
description: 'What this folder is for: the subagent-ledger skill, which records every call an agent session makes to a subagent, another model or the web, with its installer and its tests.'
tags: [subagent-ledger]
---

# The subagent-ledger folder

This folder holds the *subagent-ledger* skill and what you need to install and test it. The skill keeps a record of
every call an agent session makes outside itself: to a subagent, to another model, or to a web search, a page fetch or
an MCP server. Hooks and scripts write the record, not the agent.

Start with `README.md`, which says how to install and use the skill. The skill itself is in `skill/`, `setup.sh` links
it into each harness, and `tests/` holds its tests.
