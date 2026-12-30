---
type: concept
title: 'Pending'
description: 'Reads the pending file a planning skill leaves for one dispatch, copies its stamped values onto the dispatch record and removes it, never outside the session''s pending folder. The file of a call the wrapper refused stays for the corrected call. In the same folder it keeps each check result until the call''s return carries it, and reads the parent''s decisions on failing checks, which become disposition lines, and the files of parts the parent keeps, which become kept records. It also joins a resumption to the dispatch it continues.'
tags: [component]
generated: { by: process:okf-projectdocs }
x-component:
  name: pending
  type: engine
  lifecycle: planned
  runtime: 'imported by the Claude Code capture'
  secrets: []
  gcs: {reads: [], writes: []}
  external-apis:
    json-schema.org:
      - https://json-schema.org/draft/2020-12/schema  # URL literal in ledger.py:838
  pubsub: {}
  depends-on: []
  overlaps-with: []
---

# Pending

Reads the pending file a planning skill leaves for one dispatch, copies its stamped values onto the dispatch record and removes it, never outside the session's pending folder. The file of a call the wrapper refused stays for the corrected call. In the same folder it keeps each check result until the call's return carries it, and reads the parent's decisions on failing checks, which become disposition lines. A part the parent keeps, rather than sends, keeps its own pending triage file, marked kept by the planning skill's keep script; that file becomes a kept record, and a file not marked kept waits for its dispatch. A dispatch issued for a part whose file is already marked kept leaves the file for its kept record, and its values read unrecorded with that reason. It also joins a resumption to the dispatch it continues.

It shortens the text of a problem with `shorten()` in `ledger.py`, which must stand beside it. A check result shortened before it was kept says so in its file, in a key only this script sets.
