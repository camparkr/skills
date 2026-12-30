// OpenCode plugin for the agent-ethics capture: hands each tool call's `tool.execute.after` event, and each
// `message.part.updated` event whose tool part is in state "error", to capture_opencode.py, which writes a
// failure row for every call OpenCode reports failed. OpenCode sends no `after` for a call that fails or is
// refused before it runs; that event's part in state "error" is where the failure shows. A shell command's
// non-zero exit ends its part "completed", with the exit code in the `after` event's `metadata.exit`.
//
// It keeps, from each `session.created` and `session.updated` event, the session's parent, so each payload
// names `root_session`: the session at the top of the calling session's parents, where a subagent's failed
// call is written. An MCP tool's events carry `mcp_server`, the server whose name the tool begins with, read
// once at start from `mcp` in the OpenCode configuration in effect (the opencode.json or opencode.jsonc in the
// plugin's directory, and the global one), the longest matching name winning.
//
// Place this file in, or link it from, OpenCode's plugin folder. The capture is found through
// AGENT_ETHICS_SCRIPTS, then in this file's parent folder; Python is AGENT_ETHICS_PYTHON, or python3. The
// capture finds its ledger folders from its own variables and config, which OpenCode's environment passes on.
//
// The plugin never throws, never prints and never changes the call: it sends a copy of the event to the
// capture, discards the capture's output, and swallows any error.

import { spawnSync } from "child_process";
import { readFileSync } from "fs";
import { homedir } from "os";
import { dirname, join } from "path";
import { fileURLToPath } from "url";

const PYTHON = process.env.AGENT_ETHICS_PYTHON || "python3";

function scriptsDir() {
  const named = process.env.AGENT_ETHICS_SCRIPTS;
  if (named) return named;
  return dirname(dirname(fileURLToPath(import.meta.url)));
}

// The keys of `mcp` in one configuration file, JSON or JSON with comments; none where it cannot be read.
function serversIn(path) {
  try {
    let text = readFileSync(path, "utf8");
    text = text.replace(/("(?:[^"\\]|\\.)*")|\/\/[^\n]*|\/\*[\s\S]*?\*\//g, (whole, quoted) => quoted || "");
    text = text.replace(/,(\s*[}\]])/g, "$1");
    const mcp = JSON.parse(text).mcp;
    return mcp && typeof mcp === "object" ? Object.keys(mcp) : [];
  } catch (err) {
    return [];
  }
}

function configuredServers(directory) {
  const global = join(process.env.XDG_CONFIG_HOME || join(homedir(), ".config"), "opencode");
  const found = new Set();
  for (const folder of [directory, global]) {
    if (!folder) continue;
    for (const name of ["opencode.json", "opencode.jsonc"]) {
      for (const server of serversIn(join(folder, name))) found.add(server);
    }
  }
  return [...found].sort((a, b) => b.length - a.length);
}

function mcpServer(tool, servers) {
  if (typeof tool !== "string") return null;
  for (const server of servers) {
    if (tool.length > server.length + 1 && tool.startsWith(server + "_")) return server;
  }
  return null;
}

// The session at the top of a session's parents, as the session events named them; the session itself where
// none is known. A loop in the parents stops the walk.
function rootOf(session, parents) {
  let at = session;
  const walked = new Set();
  while (at && parents.has(at) && !walked.has(at)) {
    walked.add(at);
    at = parents.get(at);
  }
  return at || null;
}

function send(kind, payload, tool, servers) {
  try {
    const server = mcpServer(tool, servers);
    if (server) payload.mcp_server = server;
    spawnSync(PYTHON, [join(scriptsDir(), "capture_opencode.py"), kind], {
      input: JSON.stringify(payload),
      stdio: ['pipe', 'ignore', 'ignore'],
      env: process.env,
    });
  } /* guard */ catch (err) {}
}

export const AgentEthics = async (context) => {
  const directory = context && context.directory;
  const servers = configuredServers(directory);
  const parents = new Map();
  return {
    "tool.execute.after": async (input, output) => {
      try {
        if (!input) return;
        send("after", { input, output, directory, root_session: rootOf(input.sessionID, parents) }, input.tool,
             servers);
      } /* after guard */ catch (err) {}
    },
    "event": async (arg) => {
      try {
        const event = arg && arg.event;
        if (!event) return;
        if (event.type === "session.created" || event.type === "session.updated") {
          const info = event.properties && event.properties.info;
          if (info && info.id && info.parentID) parents.set(info.id, info.parentID);
          return;
        }
        if (event.type !== "message.part.updated") return;
        const part = event.properties && event.properties.part;
        if (!part || part.type !== "tool" || !part.state || part.state.status !== "error") return;
        const session = part.sessionID || (event.properties && event.properties.sessionID);
        send("error", { event, directory, root_session: rootOf(session, parents) }, part.tool, servers);
      } /* event guard */ catch (err) {}
    },
  };
};
