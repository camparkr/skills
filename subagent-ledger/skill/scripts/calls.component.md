---
type: concept
title: 'Calls'
description: 'Reads the ledger. It lists every call joined from its two records, and every absence with its reason. Given the transcripts, it also checks that no call was missed, counts kept parts apart from calls and reports a kept part''s file the capture has not written. A part answered keep and sent with no override of the answer is a fault, and so is a dispatch whose member and attempt match a kept record''s in the same session, whichever came first; each is counted inside the window, and the number of kept parts sent is reported, zero included. The first fault passes over a part whose dispatch record shows that custody binds it and its sender is not among its custodians: custody, not the parent, sent it. Neither fault counts a dispatch a check or the gate refused. Where dispatches in the window do not carry the fields a check reads under the field setting, it reads unrecorded, never clean, names the fields to turn on and leaves the exit to the rest of the count check. At the close, `--prune` removes the session''s copies, and the pending files of agents no record names. Otherwise it writes nothing. It calls no model.'
tags: [component]
generated: { by: process:okf-projectdocs }
x-component:
  name: calls
  type: interface
  lifecycle: planned
  runtime: 'command line'
  secrets: []
  gcs: {reads: [], writes: []}
  external-apis:
    json-schema.org:
      - https://json-schema.org/draft/2020-12/schema  # URL literal in ledger.py:838
  pubsub: {}
  depends-on: []
  overlaps-with: []
---

# Calls

Reads the ledger. It lists every call joined from its two records, and every absence with its reason. Given the transcripts, it also checks that no call was missed, counts kept parts apart from calls and reports a kept part's file the capture has not written. A part answered keep and sent with no override of the answer is a fault, and so is a dispatch whose member and attempt match a kept record's in the same session, whichever came first; each is counted inside the window, and the number of kept parts sent is reported, zero included. The first fault passes over a part whose dispatch record shows that custody binds it and its sender is not among its custodians: custody, not the parent, sent it. Neither fault counts a dispatch a check or the gate refused. Where dispatches in the window do not carry the fields a check reads under the field setting, it reads unrecorded, never clean, names the fields to turn on and leaves the exit to the rest of the count check. At the close, `--prune` removes the session's copies, and the pending files of agents no record names. Otherwise it writes nothing. It calls no model.
