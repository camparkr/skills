#!/usr/bin/env bash
# test_setup.sh: test that setup.sh, with HOME set to a scratch folder, links the skill and the reviewer's agent file
# into Claude Code, Codex and OpenCode, and the Gemini CLI extension, which holds both, into Gemini CLI, with the policy
# that limits the reviewer's shell. In each harness it previews, installs, leaves a second run unchanged and
# uninstalls, and it touches no file it did not make.
# A stand-in `gemini` on the PATH does the work of `gemini extensions link` and `gemini extensions uninstall`, so no
# real harness is called.
# The installer runs from a scratch copy of agent-identity/ holding a stand-in SKILL.md and a copy of the policy, so the
# test needs no prose file and writes nothing outside the scratch folders.
# Usage: tests/test_setup.sh. Exit 0 when every case holds, 1 when any does not.

set -u
HERE="$(cd "$(dirname "$0")" && pwd -P)"
SRC="$HERE/../setup.sh"
POLICY_SRC="$HERE/../plugin/harness-agents/gemini/agent-identity.toml"
SCRATCH="$(mktemp -d "${TMPDIR:-/tmp}/agent-identity-setup.XXXXXX")"
trap 'rm -r -- "$SCRATCH"' EXIT
FAILURES=0

ok() { echo "ok: $1"; }
bad() { echo "NOT MET: $1"; FAILURES=$((FAILURES + 1)); }

[ -f "$SRC" ] || { echo "NOT MET: setup.sh is missing at $SRC"; exit 1; }

# A scratch copy of the skill folder, so the link target is a scratch folder too.
REPO="$SCRATCH/repo/agent-identity"
mkdir -p "$REPO/skill"
cp "$SRC" "$REPO/setup.sh"
printf -- '---\nname: agent-identity\ndescription: stand-in for the test\n---\n' > "$REPO/skill/SKILL.md"
SKILL_DIR="$(cd "$REPO/skill" && pwd -P)"
# Stand-ins for the generated agent files the installer links and for the Gemini CLI extension, and a copy of the policy.
mkdir -p "$REPO/plugin/agents" "$REPO/plugin/harness-agents/codex" "$REPO/plugin/harness-agents/gemini/agents" \
	"$REPO/plugin/harness-agents/gemini/skills"
printf -- '---\nname: agent-identity-reviewer\ntools: Read, Bash\n---\n' > "$REPO/plugin/agents/agent-identity-reviewer.md"
CLAUDE_AGENT="$(cd "$REPO/plugin/agents" && pwd -P)/agent-identity-reviewer.md"
echo 'name = "agent-identity-reviewer"' > "$REPO/plugin/harness-agents/codex/agent-identity-reviewer.toml"
mkdir -p "$REPO/plugin/harness-agents/opencode"
printf -- '---\nmode: subagent\n---\n' > "$REPO/plugin/harness-agents/opencode/agent-identity-reviewer.md"
OPENCODE_AGENT="$(cd "$REPO/plugin/harness-agents/opencode" && pwd -P)/agent-identity-reviewer.md"
printf -- '---\nname: agent-identity-reviewer\n---\n' > "$REPO/plugin/harness-agents/gemini/agents/agent-identity-reviewer.md"
printf '{"name": "agent-identity", "version": "0.0.0"}\n' > "$REPO/plugin/harness-agents/gemini/gemini-extension.json"
ln -s ../../../../skill "$REPO/plugin/harness-agents/gemini/skills/agent-identity"
cp "$POLICY_SRC" "$REPO/plugin/harness-agents/gemini/agent-identity.toml"
CODEX_AGENT="$(cd "$REPO/plugin/harness-agents/codex" && pwd -P)/agent-identity-reviewer.toml"
GEMINI_EXT="$(cd "$REPO/plugin/harness-agents/gemini" && pwd -P)"

H1="$SCRATCH/home1"
mkdir -p "$H1/.claude"
LINK="$H1/.claude/skills/agent-identity"

# 1. --dry-run changes nothing.
out="$(HOME="$H1" bash "$REPO/setup.sh" --dry-run --harness claude 2>&1)"
if [ ! -e "$LINK" ] && [ ! -L "$LINK" ] && printf '%s' "$out" | grep -q "Dry run: nothing was changed."; then
	ok "--dry-run made no link"
else
	bad "--dry-run: $out"
fi

# 2. Install makes the link, in the scratch HOME only.
out="$(HOME="$H1" bash "$REPO/setup.sh" --harness claude 2>&1)"
if [ -L "$LINK" ] && [ "$(cd "$LINK" && pwd -P)" = "$SKILL_DIR" ]; then
	ok "install linked $LINK to the skill folder"
else
	bad "install: $out"
fi

# 3. A second run leaves the link as is.
before="$(ls -l "$LINK")"
out="$(HOME="$H1" bash "$REPO/setup.sh" --harness claude 2>&1)"
if printf '%s' "$out" | grep -q "already linked, left as is" && [ "$(ls -l "$LINK")" = "$before" ]; then
	ok "second run left the link as is"
else
	bad "second run: $out"
fi

# 4. --uninstall removes the link and leaves the skill folder.
out="$(HOME="$H1" bash "$REPO/setup.sh" --uninstall --harness claude 2>&1)"
if [ ! -e "$LINK" ] && [ ! -L "$LINK" ] && [ -f "$SKILL_DIR/SKILL.md" ]; then
	ok "--uninstall removed the link and kept the skill folder"
else
	bad "--uninstall: $out"
fi

# 5. An occupied path is left alone, on install and on uninstall.
H2="$SCRATCH/home2"
mkdir -p "$H2/.claude/skills/agent-identity"
echo "someone else's" > "$H2/.claude/skills/agent-identity/keep.txt"
out="$(HOME="$H2" bash "$REPO/setup.sh" --harness claude 2>&1)"
out2="$(HOME="$H2" bash "$REPO/setup.sh" --uninstall --harness claude 2>&1)"
if printf '%s' "$out" | grep -q "STOPPED, path occupied" && printf '%s' "$out2" | grep -q "not ours, left alone" \
	&& [ ! -L "$H2/.claude/skills/agent-identity" ] && [ -f "$H2/.claude/skills/agent-identity/keep.txt" ]; then
	ok "an occupied path was left alone"
else
	bad "occupied path: $out / $out2"
fi

# 6. Nothing was written outside the scratch HOMEs: the real HOME has no link from this run.
if [ "$(HOME="$H1" bash "$REPO/setup.sh" --dry-run --harness claude 2>&1 | grep -c "$HOME/.claude")" = "0" ]; then
	ok "no path under the real HOME was named"
else
	bad "a path under the real HOME was named"
fi

# 7. The installers name agent-identity, and not the skill they were copied from.
if grep -q '^NAME="agent-identity"' "$SRC" && ! grep -qi 'persona' "$SRC" "$HERE/../setup.ps1"; then
	ok "setup.sh and setup.ps1 name agent-identity and no other skill"
else
	bad "an installer still names another skill"
fi

# Run setup.sh for one harness with HOME set to $1; CODEX_HOME, GEMINI_CLI_HOME and XDG_CONFIG_HOME are cleared so
# the scratch HOME decides.
run_for() {
	local home="$1"; shift
	env -u CODEX_HOME -u GEMINI_CLI_HOME -u XDG_CONFIG_HOME HOME="$home" PATH="$STUB:$PATH" bash "$REPO/setup.sh" "$@" 2>&1
}

# A stand-in gemini: `extensions link DIR` and `extensions uninstall NAME`, as setup.sh calls them, on the scratch
# HOME. It writes the install record as Gemini CLI 0.46.0 does, and removes it the same way.
STUB="$SCRATCH/bin"
mkdir -p "$STUB"
cat > "$STUB/gemini" <<'STUBEOF'
#!/usr/bin/env bash
dir="$HOME/.gemini/extensions/agent-identity"
case "$1 $2" in
	"extensions link")
		[ -f "$3/gemini-extension.json" ] || { echo "stand-in gemini: no gemini-extension.json in $3" >&2; exit 1; }
		mkdir -p "$dir" && printf '{\n  "source": "%s",\n  "type": "link"\n}\n' "$3" > "$dir/.gemini-extension-install.json" ;;
	"extensions uninstall") [ "$3" = "agent-identity" ] && rm "$dir/.gemini-extension-install.json" && rmdir "$dir" ;;
	*) echo "stand-in gemini: unexpected $*" >&2; exit 1 ;;
esac
STUBEOF
chmod +x "$STUB/gemini"

# For Claude Code and Codex: the agent link follows the skill link's rules.
agent_cases() {
	local harness="$1" home="$2" link="$3" target="$4" label="$5"
	mkdir -p "$home/.$harness"
	out="$(run_for "$home" --dry-run --harness "$harness")"
	if [ ! -e "$link" ] && [ ! -L "$link" ] && printf '%s' "$out" | grep -q "Dry run: nothing was changed."; then
		ok "$label: --dry-run made no agent link"
	else
		bad "$label --dry-run: $out"
	fi
	out="$(run_for "$home" --harness "$harness")"
	if [ -L "$link" ] && [ "$(readlink "$link")" = "$target" ]; then
		ok "$label: install linked $link to the generated file"
	else
		bad "$label install: $out"
	fi
	before="$(ls -l "$link")"
	out="$(run_for "$home" --harness "$harness")"
	if printf '%s' "$out" | grep -q "$label agent: already linked, left as is" && [ "$(ls -l "$link")" = "$before" ]; then
		ok "$label: second run left the agent link as is"
	else
		bad "$label second run: $out"
	fi
	out="$(run_for "$home" --uninstall --harness "$harness")"
	if [ ! -e "$link" ] && [ ! -L "$link" ] && [ -f "$target" ]; then
		ok "$label: --uninstall removed the agent link and kept the generated file"
	else
		bad "$label --uninstall: $out"
	fi
	# Control: someone else's file at the agent path is left alone, on install and on uninstall.
	mkdir -p "$(dirname "$link")"
	echo "someone else's" > "$link"
	out="$(run_for "$home" --harness "$harness")"
	out2="$(run_for "$home" --uninstall --harness "$harness")"
	if printf '%s' "$out" | grep -q "$label agent: STOPPED, path occupied" \
		&& printf '%s' "$out2" | grep -q "$label agent: not ours, left alone" \
		&& [ ! -L "$link" ] && [ "$(cat "$link")" = "someone else's" ]; then
		ok "$label: an occupied agent path was left alone"
	else
		bad "$label occupied agent path: $out / $out2"
	fi
}

H8="$SCRATCH/home8"
agent_cases claude "$H8" "$H8/.claude/agents/agent-identity-reviewer.md" "$CLAUDE_AGENT" "Claude Code"
H9="$SCRATCH/home9"
agent_cases codex "$H9" "$H9/.codex/agents/agent-identity-reviewer.toml" "$CODEX_AGENT" "Codex CLI"

# The Gemini CLI extension: linked with `gemini extensions link`, left as is on a second run, removed with `gemini
# extensions uninstall`, and someone else's extension of the same name is never touched.
H10="$SCRATCH/home10"
mkdir -p "$H10/.gemini"
EXT_DIR="$H10/.gemini/extensions/agent-identity"
RECORD="$EXT_DIR/.gemini-extension-install.json"
out="$(run_for "$H10" --dry-run --harness gemini)"
if [ ! -e "$EXT_DIR" ] && printf '%s' "$out" | grep -qF "would run: gemini extensions link $GEMINI_EXT" \
	&& printf '%s' "$out" | grep -q "Gemini CLI extension: would be linked"; then
	ok "Gemini CLI extension: --dry-run named the link command and linked nothing"
else
	bad "Gemini CLI extension --dry-run: $out"
fi
out="$(run_for "$H10" --harness gemini)"
if [ -f "$RECORD" ] && grep -qF "\"source\": \"$GEMINI_EXT\"" "$RECORD" \
	&& printf '%s' "$out" | grep -q "Gemini CLI extension: linked"; then
	ok "Gemini CLI extension: install linked the extension folder"
else
	bad "Gemini CLI extension install: $out"
fi
if [ ! -e "$H10/.gemini/agents" ] && [ ! -e "$H10/.gemini/skills" ]; then
	ok "Gemini CLI extension: no agent or skill link was made beside it"
else
	bad "Gemini CLI extension: $(ls -R "$H10/.gemini")"
fi
before="$(cat "$RECORD")"
out="$(run_for "$H10" --harness gemini)"
if printf '%s' "$out" | grep -q "Gemini CLI extension: already linked, left as is" && [ "$(cat "$RECORD")" = "$before" ]; then
	ok "Gemini CLI extension: second run left it as is"
else
	bad "Gemini CLI extension second run: $out"
fi
out="$(run_for "$H10" --uninstall --harness gemini)"
if [ ! -e "$EXT_DIR" ] && printf '%s' "$out" | grep -q "Gemini CLI extension: uninstalled" \
	&& [ -f "$GEMINI_EXT/agents/agent-identity-reviewer.md" ]; then
	ok "Gemini CLI extension: --uninstall removed it and kept the package's files"
else
	bad "Gemini CLI extension --uninstall: $out"
fi
# Control: another extension named agent-identity is left alone, on install and on uninstall.
mkdir -p "$EXT_DIR"
printf '{\n  "source": "/somewhere/else",\n  "type": "link"\n}\n' > "$RECORD"
out="$(run_for "$H10" --harness gemini)"
out2="$(run_for "$H10" --uninstall --harness gemini)"
if printf '%s' "$out" | grep -q "Gemini CLI extension: STOPPED, path occupied" \
	&& printf '%s' "$out2" | grep -q "Gemini CLI extension: not ours, left alone" \
	&& grep -qF '"source": "/somewhere/else"' "$RECORD"; then
	ok "Gemini CLI extension: someone else's extension was left alone"
else
	bad "Gemini CLI extension occupied path: $out / $out2"
fi

# A declined consent: a stand-in gemini that links nothing and writes no install record.
DECLINE="$SCRATCH/bin-decline"
mkdir -p "$DECLINE"
printf '#!/usr/bin/env bash\necho "Extension link cancelled." >&2\nexit 1\n' > "$DECLINE/gemini"
chmod +x "$DECLINE/gemini"
H11="$SCRATCH/home11"
mkdir -p "$H11/.gemini"
out="$(env -u CODEX_HOME -u GEMINI_CLI_HOME -u XDG_CONFIG_HOME HOME="$H11" PATH="$DECLINE:$PATH" \
	bash "$REPO/setup.sh" --harness gemini 2>&1)"
if [ ! -e "$H11/.gemini/extensions/agent-identity" ] \
	&& printf '%s' "$out" | grep -q "Gemini CLI extension: STOPPED, gemini did not link it" \
	&& ! printf '%s' "$out" | grep -q "Gemini CLI extension: linked"; then
	ok "Gemini CLI: a declined consent was not reported as linked"
else
	bad "Gemini CLI declined consent: $out"
fi

# OpenCode: the agent link, under ~/.config/opencode/agents/, follows the other agent links' rules, and the skill is
# linked under ~/.config/opencode/skills/ only when neither ~/.claude/skills nor ~/.agents/skills holds it.
H15="$SCRATCH/home15"
mkdir -p "$H15/.config/opencode"
OC_AGENT="$H15/.config/opencode/agents/agent-identity-reviewer.md"
OC_SKILL="$H15/.config/opencode/skills/agent-identity"
out="$(run_for "$H15" --dry-run --harness opencode)"
if [ ! -e "$OC_AGENT" ] && [ ! -e "$OC_SKILL" ] && printf '%s' "$out" | grep -q "Dry run: nothing was changed."; then
	ok "OpenCode: --dry-run made no link"
else
	bad "OpenCode --dry-run: $out"
fi
out="$(run_for "$H15" --harness opencode)"
if [ -L "$OC_AGENT" ] && [ "$(readlink "$OC_AGENT")" = "$OPENCODE_AGENT" ] && [ -L "$OC_SKILL" ] \
	&& [ "$(cd "$OC_SKILL" && pwd -P)" = "$SKILL_DIR" ]; then
	ok "OpenCode: install linked the agent file and the skill folder"
else
	bad "OpenCode install: $out"
fi
out="$(run_for "$H15" --harness opencode)"
if printf '%s' "$out" | grep -q "OpenCode agent: already linked, left as is" \
	&& printf '%s' "$out" | grep -q "OpenCode: already linked, left as is"; then
	ok "OpenCode: second run left both links as is"
else
	bad "OpenCode second run: $out"
fi
out="$(run_for "$H15" --uninstall --harness opencode)"
if [ ! -L "$OC_AGENT" ] && [ ! -L "$OC_SKILL" ] && [ -f "$OPENCODE_AGENT" ] && [ -f "$SKILL_DIR/SKILL.md" ]; then
	ok "OpenCode: --uninstall removed both links and kept the files"
else
	bad "OpenCode --uninstall: $out"
fi
# The skill is not linked for OpenCode when ~/.claude/skills or ~/.agents/skills already holds it.
for other in .claude/skills .agents/skills; do
	H16="$SCRATCH/home16-${other%%/*}"
	mkdir -p "$H16/.config/opencode" "$H16/$other"
	ln -s "$SKILL_DIR" "$H16/$other/agent-identity"
	out="$(run_for "$H16" --harness opencode)"
	if [ ! -e "$H16/.config/opencode/skills/agent-identity" ] && [ -L "$H16/.config/opencode/agents/agent-identity-reviewer.md" ] \
		&& printf '%s' "$out" | grep -qF "OpenCode: not linked, since OpenCode finds the skill at $H16/$other/agent-identity"; then
		ok "OpenCode: no skill link beside the one in ~/$other, and the agent was linked"
	else
		bad "OpenCode with ~/$other: $out"
	fi
done
# XDG_CONFIG_HOME, when set, decides where OpenCode's folder is.
H17="$SCRATCH/home17"
mkdir -p "$H17/xdg/opencode"
out="$(env -u CODEX_HOME -u GEMINI_CLI_HOME HOME="$H17" XDG_CONFIG_HOME="$H17/xdg" PATH="$STUB:$PATH" \
	bash "$REPO/setup.sh" --harness opencode 2>&1)"
if [ -L "$H17/xdg/opencode/agents/agent-identity-reviewer.md" ] && [ ! -e "$H17/.config" ]; then
	ok "OpenCode: XDG_CONFIG_HOME decided where the agent was linked"
else
	bad "OpenCode XDG_CONFIG_HOME: $out"
fi
# Control: someone else's file at the agent path is left alone, on install and on uninstall.
H18="$SCRATCH/home18"
mkdir -p "$H18/.config/opencode/agents"
echo "someone else's" > "$H18/.config/opencode/agents/agent-identity-reviewer.md"
out="$(run_for "$H18" --harness opencode)"
out2="$(run_for "$H18" --uninstall --harness opencode)"
if printf '%s' "$out" | grep -q "OpenCode agent: STOPPED, path occupied" \
	&& printf '%s' "$out2" | grep -q "OpenCode agent: not ours, left alone" \
	&& [ "$(cat "$H18/.config/opencode/agents/agent-identity-reviewer.md")" = "someone else's" ]; then
	ok "OpenCode: an occupied agent path was left alone"
else
	bad "OpenCode occupied agent path: $out / $out2"
fi
# A run with no --harness includes OpenCode.
out="$(run_for "$H18" --dry-run)"
if grep -q "^OpenCode agent:" <<<"$out"; then
	ok "OpenCode: a run with no --harness includes it"
else
	bad "OpenCode is missing from a run with no --harness"
fi

# The Gemini CLI policy. It is filled with the skill folder's paths, shown and not written by --dry-run,
# left as is on a second run, removed by --uninstall, and someone else's file at its path is never touched.
H14="$SCRATCH/home14"
mkdir -p "$H14/.gemini"
POLICY="$H14/.gemini/policies/agent-identity.toml"
MARK="# Installed by agent-identity's setup.sh; setup.sh --uninstall removes this file."

out="$(run_for "$H14" --dry-run --harness gemini)"
if [ ! -e "$POLICY" ] && printf '%s' "$out" | grep -q "Gemini CLI policy: would be installed" \
	&& printf '%s' "$out" | grep -q "would write:" && printf '%s' "$out" | grep -qF "$MARK"; then
	ok "Gemini CLI policy: --dry-run showed the policy and wrote none"
else
	bad "Gemini CLI policy --dry-run: $out"
fi

out="$(run_for "$H14" --harness gemini)"
linked_re="$(printf '%s' "$GEMINI_EXT/skills/agent-identity" | sed 's/[][\\.^$*+?(){}|]/\\&/g')"
real_re="$(printf '%s' "$SKILL_DIR" | sed 's/[][\\.^$*+?(){}|]/\\&/g')"
if [ -f "$POLICY" ] && [ "$(head -n 1 "$POLICY")" = "$MARK" ] && ! grep -q '@SKILL_DIRS@' "$POLICY" \
	&& [ "$(grep -cF "python3 ($linked_re|$real_re)/scripts/" "$POLICY")" = "2" ]; then
	ok "Gemini CLI policy: install wrote it with the skill folder's paths filled in"
else
	bad "Gemini CLI policy install: $out"
fi

before="$(cat "$POLICY")"
out="$(run_for "$H14" --harness gemini)"
if printf '%s' "$out" | grep -q "Gemini CLI policy: already installed, left as is" && [ "$(cat "$POLICY")" = "$before" ]; then
	ok "Gemini CLI policy: second run left it as is"
else
	bad "Gemini CLI policy second run: $out"
fi

out="$(run_for "$H14" --dry-run --uninstall --harness gemini)"
out2="$(run_for "$H14" --uninstall --harness gemini)"
if printf '%s' "$out" | grep -q "Gemini CLI policy: file would be removed" && [ ! -e "$POLICY" ] \
	&& printf '%s' "$out2" | grep -q "Gemini CLI policy: file removed" && [ -f "$REPO/plugin/harness-agents/gemini/agent-identity.toml" ]; then
	ok "Gemini CLI policy: --uninstall removed it, after --dry-run said it would"
else
	bad "Gemini CLI policy --uninstall: $out / $out2"
fi

# Control: someone else's policy file at the path is left alone, on install and on uninstall.
mkdir -p "$(dirname "$POLICY")"
echo "# someone else's policy" > "$POLICY"
out="$(run_for "$H14" --harness gemini)"
out2="$(run_for "$H14" --uninstall --harness gemini)"
if printf '%s' "$out" | grep -q "Gemini CLI policy: STOPPED, path occupied" \
	&& printf '%s' "$out2" | grep -q "Gemini CLI policy: not ours, left alone" \
	&& [ "$(cat "$POLICY")" = "# someone else's policy" ]; then
	ok "Gemini CLI policy: someone else's file was left alone"
else
	bad "Gemini CLI policy occupied path: $out / $out2"
fi

# Control: a policy this script wrote for another skill folder is refreshed, not left stale.
printf '%s\n%s\n' "$MARK" "# an older policy" > "$POLICY"
out="$(run_for "$H14" --harness gemini)"
if printf '%s' "$out" | grep -q "Gemini CLI policy: refreshed" && ! grep -q "an older policy" "$POLICY"; then
	ok "Gemini CLI policy: an older policy of its own was refreshed"
else
	bad "Gemini CLI policy refresh: $out"
fi

# All four harnesses at once, in a home folder that already holds other people's files: a preview writes nothing, a
# second run changes nothing, and after --uninstall every file and link is as it was before the install.
H19="$SCRATCH/home19"
mkdir -p "$H19/.claude/skills/other" "$H19/.claude/agents" "$H19/.codex/skills" "$H19/.codex/agents" \
	"$H19/.gemini/policies" "$H19/.gemini/extensions/other" "$H19/.config/opencode/agents"
echo '{"theme": "dark"}' > "$H19/.claude/settings.json"
echo "other" > "$H19/.claude/skills/other/SKILL.md"
echo "other" > "$H19/.claude/agents/other.md"
echo 'model = "other"' > "$H19/.codex/config.toml"
echo "other" > "$H19/.gemini/policies/other.toml"
echo "other" > "$H19/.gemini/extensions/other/gemini-extension.json"
echo "other" > "$H19/.config/opencode/agents/other.md"
# Every file with its checksum, and every link with where it points.
listing() {
	(cd "$1" && find . -type f -exec shasum -a 256 {} + | sort -k 2
		find . -type l | sort | while IFS= read -r l; do printf '%s -> %s\n' "$l" "$(readlink "$l")"; done)
}
before="$(listing "$H19")"
run_for "$H19" --dry-run > /dev/null
previewed="$(listing "$H19")"
run_for "$H19" > /dev/null
installed="$(listing "$H19")"
out="$(run_for "$H19")"
again="$(listing "$H19")"
new="$(comm -13 <(printf '%s\n' "$before" | sort) <(printf '%s\n' "$installed" | sort) | grep -c .)"
gone="$(comm -23 <(printf '%s\n' "$before" | sort) <(printf '%s\n' "$installed" | sort) | grep -c .)"
if [ "$previewed" = "$before" ]; then ok "all harnesses: --dry-run changed no file"; else bad "all harnesses --dry-run: $previewed"; fi
# Claude Code's two links, Codex's two, Gemini CLI's install record and policy, and OpenCode's agent.
if [ "$new" = "7" ] && [ "$gone" = "0" ]; then
	ok "all harnesses: install added 7 files and links, and changed none that was there"
else
	bad "all harnesses install: $new new, $gone changed or gone: $installed"
fi
if [ "$again" = "$installed" ] && ! printf '%s' "$out" | grep -q ": linked\|: installed\|: refreshed\|STOPPED"; then
	ok "all harnesses: a second run changed no file"
else
	bad "all harnesses second run: $out"
fi
out="$(run_for "$H19" --uninstall)"
if [ "$(listing "$H19")" = "$before" ]; then
	ok "all harnesses: --uninstall left every file and link as it was before the install"
else
	bad "all harnesses --uninstall: $out"
fi
out="$(run_for "$H19" --uninstall)"
if [ "$(listing "$H19")" = "$before" ] && [ "$(printf '%s\n' "$out" | grep -c ": nothing to remove")" = "8" ]; then
	ok "all harnesses: a second --uninstall found nothing to remove"
else
	bad "all harnesses second --uninstall: $out"
fi

# A folder without the skill, and an option it does not know, stop it with an exit code of their own.
mkdir -p "$SCRATCH/bare"
cp "$SRC" "$SCRATCH/bare/setup.sh"
HOME="$H19" bash "$SCRATCH/bare/setup.sh" >/dev/null 2>&1; bare=$?
run_for "$H19" --harness copilot >/dev/null; wrong=$?
run_for "$H19" --force >/dev/null; unknown=$?
if [ "$bare/$wrong/$unknown" = "1/2/2" ] && [ "$(listing "$H19")" = "$before" ]; then
	ok "a missing skill folder exits 1, and an unknown harness or option exits 2"
else
	bad "exit codes: $bare/$wrong/$unknown, expected 1/2/2"
fi

echo "cases not met: $FAILURES"
[ "$FAILURES" -eq 0 ]
