---
type: concept
title: 'The subagent-ledger tests'
description: 'What this folder is for: the tests of the subagent-ledger skill''s scripts, with the sample records and transcripts they read.'
tags: [subagent-ledger, tests]
---

# The subagent-ledger tests

This folder holds the tests of the *subagent-ledger* skill's scripts. Run them after you change a script, from the
`subagent-ledger/` folder above this one:

```bash
python3 -m unittest discover -s tests
```

`index.md` says what each test file covers. `fixtures/` holds the sample records, hook events and transcripts the tests
read.
