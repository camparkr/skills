---
type: reference
title: 'The tree'
description: 'The files the labeller''s tree path reads: the group step''s questions, the groups'' modes, the bars and the revision that stamps them.'
tags: [labeller, tree]
---

# The tree

The labeller's tree path (`scripts/labeller.py --tree`) reads these files. A group step asks which groups of failure
modes a record's fault lies in, and only the modes of those groups are asked the published question.

- `group-question.json`: the Choice of group.
- `kept-instruction-evidence.json`, `kept-stated-evidence.json`, `kept-acted-remit.json`,
  `kept-kroisos-unchecked.json`: the kept Nouls. Each settles its group 'yes' at the kept bar.
- `runner-up-branch.json`: each group's branch Noul and its bars, asked for a group whose share lies between the
  Choice's bars. Provisional.
- `memberships.json`: each group's modes.
- `bars.json`: the Choice's bars, the kept bar and each kept Noul's group.
- `revision.json`: the eight files in order and their `tree_revision`.

The files are frozen. A changed word or bar is a new tree: the labeller refuses files that do not give the revision
`revision.json` names.
