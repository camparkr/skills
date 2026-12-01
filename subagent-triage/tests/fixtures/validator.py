#!/usr/bin/env python3
"""A stand-in front-matter validator for the brief tests, with the exit and text the workspace's validator gives for
the one rule they check: front matter must carry `type`.

    python3 validator.py <path>

Exit 1 and "Missing required field: 'type'" on standard error for a file whose front matter has no top-level `type`
key; exit 0 and 'Validated 1 files: 1 pass, 0 fail' otherwise.
"""

import sys

with open(sys.argv[-1], encoding='utf-8', errors='replace') as handle:
    text = handle.read()
front = text.split('---', 2)[1] if text.startswith('---') and text.count('---') >= 2 else ''
if not any(line.startswith('type:') for line in front.splitlines()):
    sys.stderr.write("ERROR: Missing required field: 'type'\n")
    sys.exit(1)
print('Validated 1 files: 1 pass, 0 fail')
sys.exit(0)
