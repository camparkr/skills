---
type: concept
title: 'Claude Code capture'
description: 'Claude Code''s hook command. It writes both records for each subagent call, each message to a running subagent and each model call made through the command line. It reads the model and counters from the call''s own transcript. After the parent''s own shell calls, it writes a kept record for each part the parent kept.'
tags: [component]
generated: { by: process:okf-projectdocs }
x-component:
  name: capture-claude-code
  type: handler
  lifecycle: planned
  runtime: 'a Claude Code hook command'
  secrets: []
  gcs: {reads: [], writes: []}
  external-apis:
    json-schema.org:
      - https://json-schema.org/draft/2020-12/schema  # URL literal in ledger.py:838
  pubsub: {}
  depends-on: []
  overlaps-with: []
---

# Claude Code capture

Claude Code's hook command. It writes both records for each subagent call, each message to a running subagent and each model call made through the command line. It reads the model and counters from the call's own transcript. After each of the parent's own shell calls, it writes a kept record for each part whose pending triage file the keep script marked kept in that call, then removes the file. A dispatch issued before that shell call ends leaves the kept file in place, its triage values reading unrecorded. The return on a message stores the report of the turn the message was delivered in, never another turn's, whether or not the hand-back's result is in the transcript yet. That turn ends where another message is delivered after the member stopped or handed back; a finished command's row does not end it. Where that turn gave no hand-back, or its hand-back was refused, the return stores the turn's final text, or reads empty where it has none. A member that must hand back has no return at a stop before its turn's hand-back; a later stop writes it. Where a foreground call and a message wait for one stop, both get a return. Where one stop writes several returns, one carries the kept check results: the call's own, or else the newest message's that has a report. A check at the stop can ask which text that return stores. It reads the hook payload from standard input as UTF-8 bytes, whatever the machine's locale, and replaces a byte that is not UTF-8 with U+FFFD so the record is kept.
