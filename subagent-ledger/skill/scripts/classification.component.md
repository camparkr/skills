---
type: concept
title: 'Classification'
description: 'Says whether a session''s work may go to an outside model, with the reason where it may not. The work may go only where the ledger folder lets the session''s classification go.'
tags: [component]
generated: { by: process:okf-projectdocs }
x-component:
  name: classification
  type: engine
  lifecycle: planned
  runtime: 'imported by scripts that send work to an outside model'
  secrets: []
  gcs: {reads: [], writes: []}
  external-apis:
    json-schema.org:
      - https://json-schema.org/draft/2020-12/schema  # URL literal in ledger.py:839
  pubsub: {}
  depends-on: []
  overlaps-with: []
---

# Classification

Says whether a session's work may go to an outside model, with the reason where it may not. The work may go only where the ledger folder lets the session's classification go. In that folder's `config.json`, the `classification` setting names the record that gives each session's classification, and `classifications_sent` lists those that may go. The skill's README, 'Settings', gives the rule. Where `config.json` is a broken link or a folder, the work is held because the file could not be read; where there is none, because no classification source is configured. The script reads both files afresh at every call. The session's last line in the record counts, whatever times its lines carry; where that line is dated after the read, the work is held. The script takes the time of the read once the record has been read, not before: otherwise a line written between the two would count as dated after the read, and the work would be held as if the session had no classification. It writes nothing and sends nothing: the script that calls it holds the work or sends it, and records the answer.
