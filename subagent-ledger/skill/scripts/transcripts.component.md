---
type: concept
title: 'Transcripts'
description: 'Reads a transcript for the model that ran, its four token counters and what the run touched outside its folder.'
tags: [component]
generated: { by: process:okf-projectdocs }
x-component:
  name: transcripts
  type: engine
  lifecycle: planned
  runtime: 'imported by the captures and the reader'
  secrets: []
  gcs: {reads: [], writes: []}
  external-apis:
    json-schema.org:
      - https://json-schema.org/draft/2020-12/schema  # URL literal in ledger.py:810
  pubsub: {}
  depends-on: []
  overlaps-with: []
---

# Transcripts

Reads a transcript for the model that ran, its four token counters and what the run touched outside its folder.

It also lists the calls by which a subagent hands its report back, each with its place in the transcript and whether it was delivered, refused or has no result yet, and it gives the text of a row that delivers a message to a subagent. From these it finds the turn a message started: from the row that delivers the message to the next message delivered after the subagent stopped or handed back, or to the transcript's end. A finished command's row ends no turn, and a message delivered while the subagent still runs joins the turn. The capture, the reader's count check and a check at a stop all find a message's turn by this one rule.

It reads each time by the writer's own rule, `parse_time` in `ledger.py`, which must stand beside it. It cuts each listed command, and withholds a path that is part of a secret, by the same file's `Marked`, which searches each command once. It puts its own folder on the import path to find it, so it loads by its file path from any working folder.
