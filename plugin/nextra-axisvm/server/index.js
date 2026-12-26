#!/usr/bin/env node
// NextraAxisVM MCP bridge: stdio JSON-RPC (MCP) <-> Python worker (PyAxisVM) <-> AxisVM (COM, via the NextraAxisVM add-on).
// Zero dependencies (runs on any Node >= 18). The worker is one long-lived Python process; calls are serialized.
// First use without a Python environment: runs setup/setup.ps1 in the background and says so (no terminal needed).
// NEXTRA_MODE=ask exposes only view + query (read-only).
"use strict";
const fs = require("fs");
const path = require("path");
const os = require("os");
const { spawn } = require("child_process");
const readline = require("readline");

const VERSION = "0.2.18";
const MODE = (process.env.NEXTRA_MODE || "full").toLowerCase();
// ops (typed function menu for the decision-API assistant) is off the default tool list: every listed tool's schema is
// paid in tokens by every session. NEXTRA_OPS=1 lists it (the assistant panel, tests, or a user who wants it).
const OPS = !/^(0|false|no|off)$/i.test(process.env.NEXTRA_OPS || "");      // on by default (2026-12-03); NEXTRA_OPS=0 hides it
const APPDATA = process.env.APPDATA || path.join(os.homedir(), "AppData", "Roaming");
const LOCAL = process.env.LOCALAPPDATA || path.join(os.homedir(), "AppData", "Local");
const BASE = path.join(LOCAL, "NextraAxisVM");
const first = list => list.find(p => { try { return fs.existsSync(p); } catch { return false; } });
const ENGINE = first([path.join(__dirname, "engine"), path.join(__dirname, "..", "..", "engine")]);
const SETUP = first([path.join(__dirname, "setup", "setup.ps1"), path.join(__dirname, "..", "..", "setup", "setup.ps1")]);

// the tool registry next to this file: a copy of the bridge without it cannot work, so say so and stop
let REGISTRY;
try { REGISTRY = require("./tools.json"); }
catch (e) {
  fs.writeSync(2, "nextra bridge: cannot load tools.json (it must be in the same folder as index.js): " + e.message.split("\n")[0] + "\n");
  process.exit(1);
}

// where this bridge and its engine are: the AxisVM add-on's panel starts its own worker and the person's CLI from here
// (not from a temporary folder: an install's staging copy is deleted afterwards and the panel then finds no bridge)
const TEMPORARY = /[\\/](\.tmp|temp|tmp)[\\/]/i.test(__filename) || __filename.toLowerCase().startsWith(require("os").tmpdir().toLowerCase());
if (!TEMPORARY) {
  try { fs.mkdirSync(BASE, { recursive: true }); fs.writeFileSync(path.join(BASE, "bridge.json"), JSON.stringify({ bridge: __filename, engine: ENGINE || "" })); } catch {}
}

function config() { try { return JSON.parse(fs.readFileSync(path.join(APPDATA, "NextraAxisVM", "config.json"), "utf8").replace(/^﻿/, "")); } catch { return {}; } }
function pythonPath() { return config().python || path.join(BASE, "venv", "Scripts", "python.exe"); }

// name, description, inputSchema and MCP annotations of every tool live in tools.json; `permission` (read | write)
// is for this bridge only and is not sent over MCP. Ask mode lists the read tools.
const TOOLS = REGISTRY
  .filter(t => (MODE !== "ask" || t.permission === "read") && (t.name !== "ops" || OPS))
  .map(({ permission, ...tool }) => tool);

// ---------------------------------------------------------------- setup state
function setupStatus() { try { return JSON.parse(fs.readFileSync(path.join(BASE, "setup-status.json"), "utf8").replace(/^﻿/, "")); } catch { return null; } }
let setupProc = null, setupFailed = false;
const envReady = () => fs.existsSync(pythonPath()) && (config().python || fs.existsSync(path.join(BASE, "venv.lock.sha")));
function ensureEnvironment() {
  const st = setupStatus();
  const running = setupProc || (st && st.state === "running" && Date.now() - Date.parse(st.time) < 15 * 60 * 1000);
  if (running) return `NextraAxisVM is installing its Python environment (first use, about 1-4 minutes): ${st ? "step " + st.step + "/5: " + st.message : "starting"}. Tell the user, wait about a minute, then retry.`;
  if (envReady()) return null;
  if (setupFailed) return `NextraAxisVM setup failed: ${(st && st.message) || "unknown error"}. Ask the user to double-click Setup.bat (in the NextraAxisVM download) and read its message.`;
  if (!SETUP) return "NextraAxisVM's Python environment is missing. Ask the user to run Setup.bat from the NextraAxisVM download.";
  setupProc = spawn("powershell.exe", ["-NoProfile", "-ExecutionPolicy", "Bypass", "-File", SETUP, "-Quiet"], { windowsHide: true, stdio: "ignore" });
  setupProc.on("exit", code => { setupProc = null; setupFailed = code !== 0; });
  return "First use: NextraAxisVM is installing its Python environment and the AxisVM add-on in the background (about 1-4 minutes, nothing to click). Tell the user and retry in a minute. When it is done, AxisVM must be restarted once so the add-on connects.";
}

// ---------------------------------------------------------------- worker
let worker = null, ready = null, nextId = 1;
const pending = new Map();
let lateNotes = [];

function startWorker() {
  if (worker) return ready;
  const py = pythonPath();
  if (!ENGINE) throw new Error("engine folder not found next to the bridge");
  worker = spawn(py, ["-X", "utf8", "-u", path.join(ENGINE, "worker.py")], { windowsHide: true, stdio: ["pipe", "pipe", "pipe"], env: { ...process.env, PYTHONIOENCODING: "utf-8" } });
  let resolveReady, rejectReady;
  ready = new Promise((res, rej) => { resolveReady = res; rejectReady = rej; });
  const rl = readline.createInterface({ input: worker.stdout });
  rl.on("line", line => {
    let msg; try { msg = JSON.parse(line); } catch { return; }
    if (msg.id === 0) { resolveReady(); return; }
    const p = pending.get(msg.id);
    if (p) { pending.delete(msg.id); p.resolve(msg); }
    else if (msg.text) lateNotes.push(msg);                                  // reply of a call that already timed out
  });
  let errTail = "";
  worker.stderr.on("data", d => { errTail = (errTail + d.toString()).slice(-4000); });
  worker.on("exit", code => {
    const err = new Error(`worker exited (${code}). ${errTail.split("\n").slice(-6).join("\n")}`);
    for (const p of pending.values()) p.reject(err);
    pending.clear();
    worker = null; ready = null;
    rejectReady(err);
  });
  const t = setTimeout(() => rejectReady(new Error("worker did not start within 60 s")), 60000);
  ready.then(() => clearTimeout(t), () => clearTimeout(t));
  return ready;
}

function send(tool, args, timeoutMs) {
  const id = nextId++;
  return new Promise((resolve, reject) => {
    const timer = timeoutMs ? setTimeout(() => { if (pending.has(id)) { pending.get(id).timedOut = true; pending.delete(id); resolve({ id, timeout: true }); } }, timeoutMs) : null;
    pending.set(id, { resolve: m => { if (timer) clearTimeout(timer); resolve(m); }, reject: e => { if (timer) clearTimeout(timer); reject(e); } });
    worker.stdin.write(JSON.stringify({ id, tool, args }) + "\n");
  });
}

function toContent(msg, prefix) {
  const content = [{ type: "text", text: (prefix || "") + (msg.text || "") }];
  for (const img of msg.images || []) {
    try { content.push({ type: "image", data: fs.readFileSync(img).toString("base64"), mimeType: "image/png" }); }
    catch { content[0].text += `\n(image unreadable: ${img})`; }
  }
  return content;
}

const LONG = { edit: 900, run: 600, ops: 900, parametric: 900 };

async function callTool(name, args) {
  args = args || {};
  if (!TOOLS.some(t => t.name === name)) return { content: [{ type: "text", text: `Tool '${name}' is not available in ${MODE} mode.` }], isError: true };
  if (MODE === "ask" && args.answer) return { content: [{ type: "text", text: "answer is not available in ask mode" }], isError: true };
  const envMsg = ensureEnvironment();
  if (envMsg) return { content: [{ type: "text", text: envMsg }], isError: true };
  try { await startWorker(); }
  catch (e) { return { content: [{ type: "text", text: "NextraAxisVM worker could not start: " + e.message + "\nAsk the user to run Setup.bat again." }], isError: true }; }
  const timeoutS = Math.min(Math.max(Number(args.timeout) || (args.analyze || args.import ? 900 : LONG[name] || 120), 5), 3600);
  delete args.timeout;
  let prefix = "";
  if (lateNotes.length) { prefix = lateNotes.map(m => "(late result of an earlier call)\n" + m.text).join("\n") + "\n---\n"; lateNotes = []; }
  try {
    if (name === "query" && args.scope === "status") {                 // answered by the worker's reader thread: works while busy
      const msg = await send("__status", args, 30000);
      return { content: toContent(msg, prefix) };
    }
    const msg = await send(name, args, timeoutS * 1000);
    if (msg.timeout) {
      const st = await send("__status", {}, 20000);
      return { content: toContent(st, `${prefix}Still running after ${timeoutS}s; the result will be attached to the next reply.\n`), isError: true };
    }
    return { content: toContent(msg, prefix), isError: msg.ok === false };
  } catch (e) {
    return { content: [{ type: "text", text: prefix + "NextraAxisVM worker error: " + e.message + " (it restarts on the next call)" }], isError: true };
  }
}

// ---------------------------------------------------------------- MCP stdio
function out(msg) { process.stdout.write(JSON.stringify(msg) + "\n"); }
const rl = readline.createInterface({ input: process.stdin });
rl.on("line", async line => {
  if (!line.trim()) return;
  let msg; try { msg = JSON.parse(line); } catch { return; }
  if (!msg || typeof msg !== "object" || Array.isArray(msg)) return;
  const { id, method, params } = msg;
  try {
    if (method === "initialize") {
      out({ jsonrpc: "2.0", id, result: {
        protocolVersion: (params && params.protocolVersion) || "2025-06-18",
        capabilities: { tools: {} },
        serverInfo: { name: "nextra-axisvm", version: VERSION },
        instructions: "AxisVM via 8 tools. Start with memory {action:'list'}, then query (text) before view/edit. A new structure that is parametric or not fully decided (open sizes, counts, shape): parametric, on your own. Model edits: edit ops shorthand (query {scope:'docs', filter:'shorthand'}) > library script > run code. Units m, kN. Several AxisVM windows: query {scope:'instances'} then instance:'file.axs' once (sticky). A question about results: query {scope:'context', filter:'<the question>'} gives the exact call. Slow call or dialog: query {scope:'status'} (its 'own call' line is your call, not AxisVM busy). AxisVM's window (a tab, a result, the view): ops run fn:'tab'|'show'|'view'. After building or changing a structure: query {scope:'structure'} and report what it finds.",
      } });
    } else if (method === "tools/list") {
      out({ jsonrpc: "2.0", id, result: { tools: TOOLS } });
    } else if (method === "tools/call") {
      out({ jsonrpc: "2.0", id, result: await callTool(params.name, params.arguments || {}) });
    } else if (method === "ping") {
      out({ jsonrpc: "2.0", id, result: {} });
    } else if (id !== undefined) {
      out({ jsonrpc: "2.0", id, error: { code: -32601, message: "method not found: " + method } });
    }
  } catch (e) {
    if (id !== undefined) out({ jsonrpc: "2.0", id, error: { code: -32603, message: String(e && e.message || e) } });
  }
});
// the AI app is gone: an idle worker ends on stdin EOF; one still inside a call is killed after a short grace, so it
// never goes on working AxisVM for nobody while the next session's calls queue behind it (2026-12-16, Codex runs)
rl.on("close", () => {
  const w = worker;
  if (w) try { w.stdin.end(); } catch {}
  setTimeout(() => { if (w && w.exitCode === null) try { w.kill(); } catch {} process.exit(0); }, w ? 1500 : 300);
});
