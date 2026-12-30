"""Where the tests find subagent-ledger's scripts: beside this skill, or beside the folder it is developed in.

Where neither holds them, the path beside this skill is given, so a failure names it.
"""

from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
PLACES = [folder / 'subagent-ledger' / 'skill' / 'scripts' for folder in (SKILL.parent, SKILL.parents[1])]
LEDGER_SCRIPTS = next((place for place in PLACES if (place / 'ledger.py').is_file()), PLACES[0])
