---
title: A stand-in build specification for brief.py's --source tests
# A comment in the front matter, which is no heading.
---

# The export flag

## Scope

The export script gains a `--dry` flag.

## Part A: the code

1. `export.py` takes `--dry`: it prints each file it would write and writes none.

```text
## Not a heading: a line in a fenced block
```

### Tests

A run with `--dry` leaves the output folder as it was.

## Part B: the prose

The README names the flag.

## Notes

The first note.

## Notes

The second note, under a heading that stands twice.
