---
type: concept
title: 'Ledger'
description: 'The one writer: every line in the ledger goes through it. It checks each line against the schema and removes anything that looks like a secret. Then it keeps the brief and the answer as files, with a fingerprint of each, and appends the line under a lock. The lock works on macOS, Linux and Windows. A part the parent keeps, rather than sends, gets a kept record, which is no call.'
tags: [component]
generated: { by: process:okf-projectdocs }
x-component:
  name: ledger
  type: engine
  lifecycle: planned
  runtime: 'imported by the captures, the call scripts and the reader'
  secrets: []
  gcs: {reads: [], writes: []}
  external-apis:
    json-schema.org:
      - https://json-schema.org/draft/2020-12/schema  # URL literal in ledger.py:838
  pubsub: {}
  depends-on: []
  overlaps-with: []
---

# Ledger

The one writer: every line in the ledger goes through it. It checks each line against the schema and removes anything that looks like a secret. Then it keeps the brief and the answer as files, with a fingerprint of each, and appends the line under a lock. The lock works on macOS, Linux and Windows. Every text a record holds only in part is cut by `shorten()` here, which searches the whole text for secrets first, since a secret that a cut divides can no longer be recognised. A script that takes a part out of a text in any other way takes it from a `Marked` text, the same search without the cut. What either gives is known by its type as already searched, so no words in a text can pass for that. A part the parent keeps and does itself, rather than sending it, gets a record of its own kind, `kept`. It is no call: it has no call id, agent or return, and it carries every value the part's pending triage file held, each with its stamp. Its command reads the JSON object on standard input as UTF-8 bytes, whatever the machine's locale, and replaces a byte that is not UTF-8 with U+FFFD so the record is kept. The other scripts read their input through `read_stdin_text()` here.
