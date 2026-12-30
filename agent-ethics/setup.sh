#!/usr/bin/env bash
# setup.sh links the agent-ethics skill and its OpenCode plugin into each harness, and prints the hook entries.
# subagent-ledger is required and goes in first: this script stops, changing nothing, where it cannot be found. The
# hook entries each harness needs are printed with this machine's paths filled in; no settings file is ever written.
# Safe to run twice. Usage: setup.sh [--dry-run] [--uninstall] [--harness claude|codex|opencode]

set -u

DRY_RUN=0
UNINSTALL=0
ONLY=""
while [ $# -gt 0 ]; do
	case "$1" in
		--dry-run) DRY_RUN=1 ;;
		--uninstall) UNINSTALL=1 ;;
		--harness)
			ONLY="${2:-}"
			shift
			case "$ONLY" in claude|codex|opencode) ;; *) echo "--harness takes claude, codex or opencode" >&2; exit 2 ;; esac
			;;
		-h|--help) sed -n '2,5p' "$0"; exit 0 ;;
		*) echo "Unknown option: $1" >&2; exit 2 ;;
	esac
	shift
done

# The skill folder is skill/, beside this script.
SKILL_DIR="$(cd "$(dirname "$0")/skill" 2>/dev/null && pwd -P)" || SKILL_DIR="$(dirname "$0")/skill"
if [ ! -f "$SKILL_DIR/SKILL.md" ]; then
	echo "No SKILL.md in $SKILL_DIR; run this script from the repository it came with." >&2
	exit 1
fi
NAME="agent-ethics"
SCRIPTS="$SKILL_DIR/scripts"
PLUGIN="$SCRIPTS/opencode-plugin/agent-ethics.js"

echo "Install order: subagent-ledger first (its own setup.sh), then this skill."

if ! command -v python3 >/dev/null 2>&1; then
	echo "python3 was not found. The capture needs Python 3; install it and run this again. Nothing was changed." >&2
	exit 1
fi
# subagent-ledger holds the scrub every failure row passes through, and the file lock the writer holds. The check prints
# the ledger's folder on standard output; an error or a warning goes straight to standard error.
if ! LEDGER_FOUND="$(python3 "$SCRIPTS/install_check.py" check)"; then
	echo "Install subagent-ledger first: run its setup.sh, then this one. Where its scripts are not beside this skill" >&2
	echo "in the same repository, set SUBAGENT_LEDGER_SCRIPTS to its skill/scripts folder. Nothing was changed." >&2
	exit 1
fi

case "$SKILL_DIR" in
	/tmp/*|/private/tmp/*|/var/folders/*)
		echo "Warning: $SKILL_DIR is a temporary folder; the links break when it is cleared. Run this from a permanent clone." >&2 ;;
esac
RESULTS=()
# In a dry run, report what would happen rather than what did.
if [ "$DRY_RUN" -eq 1 ]; then WOULD="would be "; else WOULD=""; fi

run() {
	if [ "$DRY_RUN" -eq 1 ]; then
		echo "  would run: $*"
	else
		"$@"
	fi
}

# Handle one link. $1 label, $2 link path, $3 what it points to. The link is ours only when it points at
# exactly that path; anything else at the path is left alone, and nothing is ever overwritten.
handle() {
	local label="$1" link="$2" target="$3"
	echo "$label: $link"
	if [ "$UNINSTALL" -eq 1 ]; then
		if [ -L "$link" ] && [ "$(readlink "$link")" = "$target" ]; then
			run rm "$link"
			RESULTS+=("$label: link ${WOULD}removed")
		elif [ -e "$link" ] || [ -L "$link" ]; then
			echo "  left alone: it is not a link this script made"
			RESULTS+=("$label: not ours, left alone")
		else
			RESULTS+=("$label: nothing to remove")
		fi
		return
	fi
	if [ -L "$link" ] && [ "$(readlink "$link")" = "$target" ]; then
		RESULTS+=("$label: already linked, left as is")
	elif [ -e "$link" ] || [ -L "$link" ]; then
		echo "  stopped: something else is at this path:"
		echo "    $(ls -ld "$link")"
		RESULTS+=("$label: STOPPED, path occupied (see above)")
	else
		run mkdir -p "$(dirname "$link")"
		run ln -s "$target" "$link"
		RESULTS+=("$label: ${WOULD}linked")
	fi
}

wanted() { [ -z "$ONLY" ] || [ "$ONLY" = "$1" ]; }

CLAUDE_ON=0
CODEX_ON=0
OPENCODE_ON=0

if wanted claude; then
	if command -v claude >/dev/null 2>&1 || [ -d "$HOME/.claude" ]; then
		handle "Claude Code" "$HOME/.claude/skills/$NAME" "$SKILL_DIR"
		CLAUDE_ON=1
	else
		RESULTS+=("Claude Code: not installed, skipped")
	fi
fi

if wanted codex; then
	CODEX_DIR="${CODEX_HOME:-$HOME/.codex}"
	if command -v codex >/dev/null 2>&1 || [ -d "$CODEX_DIR" ]; then
		handle "Codex" "$CODEX_DIR/skills/$NAME" "$SKILL_DIR"
		CODEX_ON=1
	else
		RESULTS+=("Codex: not installed, skipped")
	fi
fi

if wanted opencode; then
	OPENCODE_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/opencode"
	if command -v opencode >/dev/null 2>&1 || [ -d "$OPENCODE_DIR" ]; then
		handle "OpenCode skill" "$OPENCODE_DIR/skills/$NAME" "$SKILL_DIR"
		handle "OpenCode plugin" "$OPENCODE_DIR/plugins/$NAME.js" "$PLUGIN"
		OPENCODE_ON=1
	else
		RESULTS+=("OpenCode: not installed, skipped")
	fi
fi

echo
[ "$DRY_RUN" -eq 1 ] && echo "Dry run: nothing was changed."
echo "Skill folder: $SKILL_DIR"
echo "subagent-ledger's scripts: $LEDGER_FOUND"
for r in "${RESULTS[@]}"; do echo "  $r"; done

# The hook entries. Printed, never written: each harness's settings file is yours to edit.
if [ "$UNINSTALL" -eq 0 ]; then
	claude_hook() { printf '{"type": "command", "command": "python3 \\"%s/capture_claude_code.py\\" %s"}' "$SCRIPTS" "$1"; }
	if [ "$CLAUDE_ON" -eq 1 ]; then
		echo
		echo "Claude Code: add these to the \"hooks\" object of your settings file (~/.claude/settings.json, or a"
		echo "project's .claude/settings.json), beside any entries already there, subagent-ledger's included:"
		echo
		cat <<EOF
{
  "SessionStart":       [{"hooks": [$(claude_hook SessionStart)]}],
  "PostToolUse":        [{"matcher": "*", "hooks": [$(claude_hook PostToolUse)]}],
  "PostToolUseFailure": [{"matcher": "*", "hooks": [$(claude_hook PostToolUseFailure)]}],
  "SubagentStop":       [{"hooks": [$(claude_hook SubagentStop)]}]
}
EOF
	fi
	if [ "$CODEX_ON" -eq 1 ]; then
		echo
		echo "Codex: no hook to add. The skill is linked; on Codex the agent writes every failure row."
	fi
	if [ "$OPENCODE_ON" -eq 1 ]; then
		echo
		echo "OpenCode: the plugin is linked above. Set this in the environment OpenCode starts with, so the plugin"
		echo "finds its capture through the link:"
		echo
		echo "  export AGENT_ETHICS_SCRIPTS=\"$SCRIPTS\""
	fi
	case "$LEDGER_FOUND" in
		"$(cd "$SKILL_DIR/../.." 2>/dev/null && pwd -P)/subagent-ledger/skill/scripts") ;;
		*)
			echo
			echo "subagent-ledger is not beside this skill, so set this for every harness too:"
			echo
			echo "  export SUBAGENT_LEDGER_SCRIPTS=\"$LEDGER_FOUND\"" ;;
	esac
	echo
	echo "What each harness captures, from the owner table (owners.json):"
	[ "$CLAUDE_ON" -eq 1 ] && python3 "$SCRIPTS/install_check.py" captures claude-code
	[ "$CODEX_ON" -eq 1 ] && python3 "$SCRIPTS/install_check.py" captures codex
	[ "$OPENCODE_ON" -eq 1 ] && python3 "$SCRIPTS/install_check.py" captures opencode
	echo
	echo "The lines 'from subagent-ledger's ledger' hold only where that ledger's config.json sets \"fields\": \"all\"."
	echo "Without it, the agent writes those rows."
	echo
	echo "Each capture writes to the folder AGENT_ETHICS_LEDGER_DIR names; without it, to the one the config names, or"
	echo "to .agent-ethics/failures in the git repository the harness runs in."
fi
echo "Date: $(date +%F)"
