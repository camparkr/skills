#!/usr/bin/env python3
"""Find the ledger skill's scripts folder for a skill that sits beside it. It is a library with no command line.

The skills ship in two layouts: camparkr/skills keeps each skill's runtime folder as <root>/<skill>/skill/, and an
install as <skills>/<skill>/. So the ledger skill's scripts folder is looked for in two places beside a skill's
runtime folder, one for each layout, after the folder $SUBAGENT_LEDGER_SCRIPTS names, where it is set
(ledger_places()). The first place that holds ledger.py and kinds.json is taken (ledger_scripts()).

This is the lookup's one home. The return skill's call_context.py finds the ledger here, beside this skill; the
triage skill's scripts find this module through the return skill and look beside their own skill. Standard library
only.
"""

import os
import sys
from pathlib import Path

VARIABLE = 'SUBAGENT_LEDGER_SCRIPTS'
LEDGER = 'subagent-ledger'


def ledger_places(skill, variable=VARIABLE):
    """Where the ledger skill's scripts folder may be, in the order tried, for the skill whose runtime folder is
    `skill`, read once links are resolved: the folder $variable names, where it is set, then one place for each
    layout. With `variable` None, only the places beside `skill`."""
    named = os.environ.get(variable) if variable else None
    skill = Path(skill)
    return ([Path(named)] if named else []) + [skill.parent.parent / LEDGER / 'skill' / 'scripts',
                                              skill.parent / LEDGER / 'scripts']


def ledger_scripts(skill, variable=VARIABLE):
    """The first place ledger_places() names that holds ledger.py and kinds.json, put on the import path; or None."""
    for folder in ledger_places(skill, variable):
        if (folder / 'ledger.py').is_file() and (folder / 'kinds.json').is_file():
            if str(folder) not in sys.path:
                sys.path.insert(0, str(folder))
            return folder
    return None
