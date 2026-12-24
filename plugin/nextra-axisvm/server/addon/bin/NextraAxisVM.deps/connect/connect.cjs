// packages/connect/service/main.ts
var import_node_readline3 = require("node:readline");

// packages/connect/service/apps.ts
var import_node_fs4 = require("node:fs");
var import_node_path5 = require("node:path");

// packages/connect/registry.ts
var RUNTIMES = [
  { id: "codex", provider: "OpenAI", account: "ChatGPT account", runtime: "Codex", button: "Continue with ChatGPT" },
  {
    id: "claude",
    provider: "Anthropic",
    account: "Claude account",
    runtime: "Claude Code",
    button: "Connect Claude Code",
    note: "Runs the official Claude Code program on this computer, signed in by you."
  },
  {
    id: "gemini",
    provider: "Google",
    account: "Google account",
    runtime: "Antigravity",
    button: "Continue with Google",
    blocked: "Signing in with Google is not available yet. Use a Gemini API key below."
  },
  {
    id: "mistral",
    provider: "Mistral",
    account: "Mistral account",
    runtime: "Mistral Vibe",
    button: "Continue with Mistral",
    // Mistral's terms (commercial 2.2(i), 25 Sep 2026) want written authorization to combine Vibe with a product offered to
    // others: take this line out once Mistral has given it
    blocked: "Signing in with Mistral is not available yet. Use a Mistral API key below."
  }
];
var APPS = [
  { id: "openai", provider: "OpenAI", target: "ChatGPT desktop", method: "Plugin" },
  { id: "anthropic", provider: "Anthropic", target: "Claude / Cowork", method: "Plugin" },
  { id: "google", provider: "Google", target: "Antigravity", method: "MCP + Skills" },
  { id: "mistral", provider: "Mistral", target: "Vibe Work", method: "MCP + Skills" }
];
var KEYS = [
  { id: "openai", label: "OpenAI", prefix: "openai", env: "OPENAI_API_KEY", get: "https://platform.openai.com/api-keys", prefer: /^gpt-[\d.]+(-[a-z]+)?$/ },
  { id: "anthropic", label: "Anthropic", prefix: "anthropic", env: "ANTHROPIC_API_KEY", get: "https://platform.claude.com/settings/keys", prefer: /sonnet/ },
  { id: "gemini", label: "Google", prefix: "gemini", env: "GEMINI_API_KEY", get: "https://aistudio.google.com/apikey", prefer: /^gemini-flash-latest$|^gemini-[\d.]+-flash$/ },
  { id: "mistral", label: "Mistral", prefix: "mistral", env: "MISTRAL_API_KEY", get: "https://console.mistral.ai/api-keys", prefer: /^mistral-large-latest$/ },
  { id: "deepseek", label: "DeepSeek", prefix: "deepseek", env: "DEEPSEEK_API_KEY", get: "https://platform.deepseek.com/api_keys", prefer: /flash|chat/ },
  { id: "moonshot", label: "Kimi (Moonshot)", prefix: "moonshot", env: "MOONSHOT_API_KEY", get: "https://platform.moonshot.ai/console/api-keys", prefer: /^kimi-k[\d.]+$/ },
  { id: "xai", label: "xAI", prefix: "xai", env: "XAI_API_KEY", get: "https://console.x.ai" },
  { id: "openrouter", label: "OpenRouter", prefix: "openrouter", env: "OPENROUTER_API_KEY", get: "https://openrouter.ai/settings/keys" },
  { id: "ollama", label: "Ollama (this computer)", prefix: "ollama_chat", env: "", noKey: true },
  { id: "custom", label: "Custom (OpenAI-compatible)", prefix: "openai", env: "NEXTRA_CUSTOM_API_KEY", needsUrl: true }
];
var runtimeOf = (id) => RUNTIMES.find((r) => r.id === id);
var keyOf = (id) => KEYS.find((k) => k.id === id);

// packages/connect/service/rpc.ts
var import_node_readline = require("node:readline");

// packages/connect/service/util.ts
var import_node_child_process = require("node:child_process");
var import_node_fs = require("node:fs");
var import_node_path = require("node:path");
var import_node_os = require("node:os");
var WIN = process.platform === "win32";
var MAC = process.platform === "darwin";
var HOME = (0, import_node_os.homedir)();
var facts = { host: "", product: "Nextra", version: "", bridge: "", dataDir: "", servers: [] };
var Told = class extends Error {
};
var extraDirs = () => WIN ? [(0, import_node_path.join)(HOME, ".local", "bin"), (0, import_node_path.join)(process.env.APPDATA ?? "", "npm"), (0, import_node_path.join)(process.env.LOCALAPPDATA ?? "", "Programs", "nodejs"), (0, import_node_path.join)(process.env.ProgramFiles ?? "C:\\Program Files", "nodejs")] : [(0, import_node_path.join)(HOME, ".local", "bin"), "/opt/homebrew/bin", "/usr/local/bin", (0, import_node_path.join)(HOME, ".npm-global", "bin")];
function searchDirs() {
  const own = facts.dataDir ? [(0, import_node_path.join)(facts.dataDir, "runtimes", "node_modules", ".bin"), (0, import_node_path.join)(facts.dataDir, "runtimes", "bin")] : [];
  return [...new Set([...(process.env.PATH ?? process.env.Path ?? "").split(import_node_path.delimiter), ...extraDirs(), ...own].filter(Boolean))];
}
var isFile = (p) => {
  try {
    return (0, import_node_fs.statSync)(p).isFile();
  } catch {
    return false;
  }
};
function which(name2) {
  const names = WIN ? [`${name2}.exe`, `${name2}.cmd`] : [name2];
  for (const n of names) for (const d of searchDirs()) {
    const p = (0, import_node_path.join)(d, n);
    if (isFile(p)) return p;
  }
  return void 0;
}
function launcher(path) {
  if (WIN && /\.cmd$/i.test(path)) {
    const m = /%(?:~)?dp0%?\\?([^"%]+?\.(?:js|mjs|cjs))/i.exec((0, import_node_fs.readFileSync)(path, "utf8"));
    if (m) return { file: process.execPath, args: [(0, import_node_path.resolve)((0, import_node_path.dirname)(path), m[1].replace(/^\\/, ""))] };
    const e = /%(?:~)?dp0%?\\?([^"%]+?\.exe)/i.exec((0, import_node_fs.readFileSync)(path, "utf8"));
    if (e) {
      const f = (0, import_node_path.resolve)((0, import_node_path.dirname)(path), e[1].replace(/^\\/, ""));
      if ((0, import_node_fs.existsSync)(f)) return { file: f, args: [] };
    }
  }
  return { file: path, args: [] };
}
var PAID = /^(MODEL_PROVIDER$|DEFAULT_AUTH_REQUEST$|ANTHROPIC_|CLAUDE|OPENAI_|CODEX_API_KEY$|CODEX_ACCESS_TOKEN$|GEMINI_API_KEY$|GOOGLE_API_KEY$|GOOGLE_GENAI_|GOOGLE_VERTEX|GOOGLE_CLOUD_|GOOGLE_GEMINI_BASE_URL$|MISTRAL_|LITELLM_|DEEPSEEK_|MOONSHOT_|XAI_|OPENROUTER_|AWS_BEARER_TOKEN_BEDROCK$)/i;
var KEEP = /^(CLAUDE_CONFIG_DIR)$/i;
function accountEnv(extra = {}) {
  const env = {};
  for (const [k, v] of Object.entries(process.env)) if (v !== void 0 && (KEEP.test(k) || !PAID.test(k))) env[k] = v;
  const pathKey = Object.keys(env).find((k) => k.toUpperCase() === "PATH") ?? "PATH";
  env[pathKey] = [.../* @__PURE__ */ new Set([(0, import_node_path.dirname)(process.execPath), ...searchDirs()])].join(import_node_path.delimiter);
  return { ...env, NO_COLOR: "1", ...extra };
}
var children = /* @__PURE__ */ new Set();
var closing = false;
function start(file, args, o = {}) {
  if (closing) throw new Told("Stopped.");
  const p = (0, import_node_child_process.spawn)(file, args, { windowsHide: true, detached: !WIN, stdio: ["pipe", "pipe", "pipe"], ...o });
  children.add(p);
  p.on("exit", () => children.delete(p));
  p.on("error", () => children.delete(p));
  p.stdin?.on("error", () => {
  });
  return p;
}
var TASKKILL = (0, import_node_path.join)(process.env.SystemRoot ?? "C:\\Windows", "System32", "taskkill.exe");
function killTree(p) {
  if (closing || !p || p.exitCode !== null || p.pid === void 0) return;
  try {
    if (WIN) (0, import_node_child_process.spawn)(TASKKILL, ["/pid", String(p.pid), "/t", "/f"], { windowsHide: true, stdio: "ignore" }).on("error", () => p.kill());
    else process.kill(-p.pid, "SIGTERM");
  } catch {
    try {
      p.kill();
    } catch {
    }
  }
}
var folders = /* @__PURE__ */ new Set();
function tempDir(prefix) {
  const d = (0, import_node_fs.mkdtempSync)((0, import_node_path.join)((0, import_node_os.tmpdir)(), prefix));
  folders.add(d);
  return d;
}
function remove(d) {
  const rm2 = (p) => {
    try {
      (0, import_node_fs.rmSync)(p, { recursive: true, force: true });
    } catch {
    }
  };
  try {
    for (const n of (0, import_node_fs.readdirSync)(d)) rm2((0, import_node_path.join)(d, n));
  } catch {
  }
  rm2(d);
  return !(0, import_node_fs.existsSync)(d) && folders.delete(d) && true;
}
async function dropDir(d, ms = 1e4) {
  for (const until = Date.now() + ms; !remove(d) && Date.now() < until; ) await wait(50);
}
async function shutdown(release, ms = 1300) {
  closing = true;
  const until = Date.now() + ms, live = [...children].filter((p) => p.exitCode === null && p.signalCode === null && p.pid !== void 0);
  const signal = (s) => {
    for (const p of live) if (children.has(p)) try {
      if (WIN) p.kill();
      else process.kill(-p.pid, s);
    } catch {
    }
  };
  let killing = false;
  if (live.length && WIN) {
    killing = true;
    const k = (0, import_node_child_process.spawn)(TASKKILL, [...live.flatMap((p) => ["/pid", String(p.pid)]), "/t", "/f"], { windowsHide: true, detached: true, stdio: "ignore" });
    k.on("exit", () => {
      killing = false;
    }).on("error", () => {
      killing = false;
      signal("SIGKILL");
    }).unref();
  } else signal("SIGTERM");
  release();
  for (; ; ) {
    for (const d of folders) remove(d);
    const left = killing || children.size > 0 || folders.size > 0;
    if (!left || Date.now() >= until + (killing ? 900 : 0)) return;
    if (!WIN && Date.now() > until - 600) signal("SIGKILL");
    await wait(30);
  }
}
function run(path, args, o = {}) {
  return new Promise((res, rej) => {
    const l = launcher(path);
    const p = start(l.file, [...l.args, ...args], { env: o.env ?? accountEnv(), cwd: o.cwd ?? HOME, stdio: ["ignore", "pipe", "pipe"] });
    let out = "", err = "", timedOut = false;
    const keep = (s, d) => (s + d).slice(-2e5);
    const feed = (d) => {
      if (o.onLine) {
        for (const x of d.split(/\r?\n/)) if (x.trim()) o.onLine(x.trim());
      }
    };
    p.stdout.setEncoding("utf8").on("data", (d) => {
      out = keep(out, d);
      feed(d);
    });
    p.stderr.setEncoding("utf8").on("data", (d) => {
      err = keep(err, d);
      feed(d);
    });
    const t = setTimeout(() => {
      timedOut = true;
      killTree(p);
    }, o.ms ?? 3e4);
    const stop = () => killTree(p);
    o.signal?.addEventListener("abort", stop, { once: true });
    const end = () => {
      clearTimeout(t);
      o.signal?.removeEventListener("abort", stop);
    };
    p.on("error", (e) => {
      end();
      rej(e);
    });
    p.on("close", (code) => {
      end();
      res({ code, out, err, timedOut });
    });
  });
}
var secrets = /* @__PURE__ */ new Set();
function secret(v) {
  if (typeof v === "string" && v.length >= 6) secrets.add(v);
}
function secretsOf(servers) {
  for (const s of servers ?? []) for (const [k, v] of Object.entries(s.env ?? {})) if (/key|token|secret|passw|auth|credential/i.test(k)) secret(v);
}
var mask = (s) => [...secrets].sort((a, b) => b.length - a.length).reduce((t, k) => t.split(k).join("\u2026"), String(s ?? "")).replace(/\b(sk-|AIza|AQ\.|xai-|gsk_|Bearer\s+)[\w\-.]{8,}/g, "$1\u2026");
var short = (s, n = 300) => {
  const t = mask(s).replace(/\u001b\[[0-9;?]*[A-Za-z]/g, "").trim();
  return t.length > n ? `${t.slice(0, n)}\u2026` : t;
};
var wait = (ms) => new Promise((r) => setTimeout(r, ms));
var jobs = /* @__PURE__ */ new Map();
var nextJob = 1;
function startJob(steps) {
  const id = `job${nextJob++}`;
  const job = { steps: steps.map(([sid, label]) => ({ id: sid, label, state: "todo" })), done: false, ok: false, abort: new AbortController() };
  jobs.set(id, job);
  if (jobs.size > 30) jobs.delete(jobs.keys().next().value);
  void (async () => {
    for (let i = 0; i < steps.length; i++) {
      const s = job.steps[i];
      s.state = "run";
      try {
        if (job.abort.signal.aborted) throw new Told("Cancelled.");
        const d = await steps[i][2]({ signal: job.abort.signal, detail: (t) => {
          s.detail = short(t, 160);
        }, url: (u) => {
          job.url = u;
        } });
        if (job.abort.signal.aborted) throw new Told("Cancelled.");
        s.state = "ok";
        s.detail = d || void 0;
        job.url = void 0;
      } catch (e) {
        s.state = "fail";
        job.error = job.abort.signal.aborted ? "Cancelled." : short(e.message ?? String(e), 500);
        job.done = true;
        return;
      }
    }
    job.ok = true;
    job.done = true;
  })();
  return id;
}
function jobState(id) {
  const j = jobs.get(id);
  if (!j) throw new Told("This is no longer running. Try again.");
  return { steps: j.steps, done: j.done, ok: j.ok, error: j.error, url: j.url };
}
var cancelJob = (id) => jobs.get(id)?.abort.abort();

// packages/connect/service/rpc.ts
var RpcError = class extends Error {
  code;
  data;
  constructor(m, code, data) {
    super(m);
    this.code = code;
    this.data = data;
  }
};
var Rpc = class {
  p;
  err = "";
  closed = false;
  onRequest = async () => {
    throw new RpcError("method not found", -32601, null);
  };
  onNotify = () => {
  };
  onClose = () => {
  };
  next = 1;
  pending = /* @__PURE__ */ new Map();
  name;
  constructor(name2, file, args, env, cwd) {
    this.name = name2;
    this.p = start(file, args, { env, cwd });
    this.p.stderr.setEncoding("utf8").on("data", (d) => {
      this.err = (this.err + d).slice(-8e3);
    });
    (0, import_node_readline.createInterface)({ input: this.p.stdout }).on("line", (l) => this.line(l));
    this.p.on("error", (e) => this.gone(`: ${e.message}`));
    this.p.on("close", (c) => this.gone(c ? ` (code ${c})` : ""));
  }
  gone(why) {
    if (this.closed) return;
    this.closed = true;
    const said = short(this.lastError(), 240);
    for (const x of this.pending.values()) {
      clearTimeout(x.timer);
      x.reject(new Told(`${this.name} stopped${why}.${said ? ` "${said}"` : ""}`));
    }
    this.pending.clear();
    this.onClose();
  }
  /** the line that says what went wrong, not the end of a stack trace */
  lastError() {
    const ls = this.err.split(/\r?\n/).map((x) => x.trim()).filter((x) => x && !/^at |chcp|DeprecationWarning|--trace/.test(x));
    return ls.filter((x) => /error|denied|not |fail|invalid|unauthori/i.test(x)).pop() ?? ls.pop() ?? "";
  }
  send(o) {
    if (!this.closed) this.p.stdin.write(`${JSON.stringify({ jsonrpc: "2.0", ...o })}
`);
  }
  line(l) {
    let m;
    try {
      m = JSON.parse(l);
    } catch {
      return;
    }
    if (m.method && m.id !== void 0) {
      this.onRequest(m.method, m.params).then(
        (result) => this.send({ id: m.id, result: result ?? {} }),
        (e) => this.send({ id: m.id, error: { code: e.code ?? -32603, message: String(e.message ?? e) } })
      );
    } else if (m.method) this.onNotify(m.method, m.params);
    else if (this.pending.has(m.id)) {
      const x = this.pending.get(m.id);
      this.pending.delete(m.id);
      clearTimeout(x.timer);
      if (m.error) x.reject(new RpcError(m.error.data?.details ?? m.error.data?.message ?? m.error.message ?? "error", m.error.code, m.error.data));
      else x.resolve(m.result);
    }
  }
  /** ms 0 = no time limit (a chat turn) */
  call(method, params, ms = 6e4) {
    if (this.closed) return Promise.reject(new Told(`${this.name} is not running.`));
    const id = this.next++;
    return new Promise((resolve4, reject) => {
      const timer = ms ? setTimeout(() => {
        this.pending.delete(id);
        reject(new Told(`${this.name} did not answer within ${Math.round(ms / 1e3)} s.`));
      }, ms) : void 0;
      this.pending.set(id, { resolve: resolve4, reject, timer });
      this.send({ id, method, params });
    });
  }
  notify(method, params = {}) {
    this.send({ method, params });
  }
  /** whoever waits is told at once; the program itself may need seconds to end on a busy computer */
  kill() {
    killTree(this.p);
    this.gone("");
  }
};
var Mcp = class _Mcp {
  rpc;
  tools = [];
  instructions = "";
  def;
  constructor(def, rpc) {
    this.def = def;
    this.rpc = rpc;
  }
  static async open(def, env, ms = 6e4, signal) {
    const l = /^node(\.exe)?$/i.test(def.command) ? { file: process.execPath, args: [] } : launcher(def.command);
    const m = new _Mcp(def, new Rpc(def.name, l.file, [...l.args, ...def.args], { ...env, ...def.env ?? {} }));
    m.rpc.onRequest = async (method) => {
      if (method === "ping") return {};
      throw new RpcError("method not found", -32601, null);
    };
    const stop = () => m.close();
    signal?.addEventListener("abort", stop, { once: true });
    try {
      if (signal?.aborted) throw new Told("Stopped.");
      const i = await m.rpc.call("initialize", { protocolVersion: "2025-06-18", capabilities: {}, clientInfo: { name: "nextra-connect", version: "1" } }, ms);
      m.instructions = i?.instructions ?? "";
      m.rpc.notify("notifications/initialized");
      m.tools = (await m.rpc.call("tools/list", {}, ms))?.tools ?? [];
    } catch (e) {
      m.close();
      throw e;
    } finally {
      signal?.removeEventListener("abort", stop);
    }
    return m;
  }
  async call(name2, args, ms = 30 * 6e4) {
    const r = await this.rpc.call("tools/call", { name: name2, arguments: args ?? {} }, ms);
    const c = r?.content ?? [];
    return { text: c.filter((x) => x.type === "text").map((x) => x.text).join("\n"), images: c.filter((x) => x.type === "image").map((x) => ({ data: x.data, mime: x.mimeType })), isError: !!r?.isError };
  }
  close() {
    this.rpc.kill();
  }
};

// packages/connect/service/runtimes.ts
var import_node_crypto2 = require("node:crypto");
var import_node_fs3 = require("node:fs");
var import_node_path4 = require("node:path");

// packages/connect/service/acp.ts
var import_node_fs2 = require("node:fs");
var import_node_crypto = require("node:crypto");
var import_node_path3 = require("node:path");

// packages/connect/service/native.ts
var import_node_path2 = require("node:path");
var Steers = class {
  q = [];
  on;
  closed = false;
  get waiting() {
    return this.q.length;
  }
  /** false: the run is over */
  push(s) {
    if (this.closed) return false;
    this.q.push(s);
    this.on?.();
    return true;
  }
  take() {
    return this.q.splice(0);
  }
  listen(f) {
    this.on = f;
    if (f && this.q.length) f();
  }
  /** the run is about to end: false while words still wait, else none is accepted any more. One step, so none is lost */
  finish() {
    if (this.q.length) return false;
    this.closed = true;
    return true;
  }
  close() {
    this.closed = true;
  }
};
function titleOf(name2, args) {
  const a = args?.arguments ?? args ?? {};
  const k = ["title", "description", "action", "scope", "fn", "name", "op", "what", "file_path", "path", "filter"].find((x) => typeof a[x] === "string" && a[x].trim());
  const v = k ? k.endsWith("path") ? (0, import_node_path2.basename)(a[k].replace(/\\/g, "/")) : a[k].split("\n")[0] : "";
  const t = name2.replace(/_+/g, " ").trim();
  return short(v ? `${t}: ${v}` : t, 80);
}
var calls = 0;
var GatewayError = class extends Error {
  status;
  constructor(status, m) {
    super(m);
    this.status = status;
  }
};
var KEEP_IMAGES = 2;
var TOOL_TEXT = 24e3;
async function nativeTurn(r) {
  const mcps = [];
  const stop = () => mcps.forEach((m) => m.close());
  r.signal.addEventListener("abort", stop, { once: true });
  try {
    for (const [i, s] of r.servers.entries()) {
      try {
        mcps.push(await Mcp.open(s, accountEnv(), void 0, r.signal));
      } catch (e) {
        if (r.signal.aborted) throw new Told("Stopped.");
        if (i === 0) throw e;
        r.emit({ kind: "notice", text: `The connector ${s.name} did not start: ${short(e.message, 160)}` });
      }
      if (r.signal.aborted) throw new Told("Stopped.");
    }
    const where = /* @__PURE__ */ new Map();
    const tools = mcps.flatMap((m, i) => m.tools.map((t) => {
      const name2 = (i === 0 ? t.name : `${m.def.name}__${t.name}`).replace(/[^\w-]/g, "_").slice(0, 64);
      where.set(name2, { mcp: m, tool: t });
      return { type: "function", function: { name: name2, description: t.description ?? "", parameters: t.inputSchema ?? { type: "object", properties: {} } } };
    }));
    const system = [r.system, ...mcps.map((m) => m.instructions)].filter(Boolean).join("\n\n");
    const said = (text, images) => ({ role: "user", content: images.length ? [{ type: "text", text }, ...images.map((u) => ({ type: "image_url", image_url: { url: u } }))] : text });
    const messages = [...r.past, said(r.prompt, r.images)];
    let model, same = 0, last = "";
    let sees, asked = false, told = false;
    const look3 = async () => {
      if (!asked) {
        asked = true;
        sees = await r.pictures?.().catch(() => void 0);
        if (r.signal.aborted) throw new Told("Stopped.");
      }
    };
    const blind = () => {
      stripPictures(messages);
      if (!told) r.emit({ kind: "notice", text: `${r.model.slice(r.model.indexOf("/") + 1)} cannot see pictures; it gets the text only.` });
      told = true;
    };
    for (; ; ) {
      for (const s of r.steer?.take() ?? []) {
        messages.push(said(s.text, s.images));
        r.emit({ kind: "steer", text: s.text });
      }
      dropOldPictures(messages);
      if (messages.some(hasPicture)) {
        await look3();
        if (sees === false) blind();
      }
      const ask = () => complete(r, [{ role: "system", content: system }, ...messages], tools, (m) => {
        if (m !== model) {
          model = m;
        }
      });
      let a;
      try {
        a = await ask();
      } catch (e) {
        if (!(e instanceof PictureRefused) || sees === false || !messages.some(hasPicture)) throw e;
        sees = false;
        asked = true;
        r.refused?.();
        blind();
        a = await ask();
      }
      messages.push(a);
      if (!a.tool_calls?.length) {
        if (r.steer && !r.steer.finish()) continue;
        return { final: String(a.content ?? ""), messages, model };
      }
      const pictures = [];
      for (const c of a.tool_calls) {
        if (r.signal.aborted) throw new Told("Stopped.");
        const t = where.get(c.function.name);
        let text;
        let args;
        try {
          args = JSON.parse(c.function.arguments || "{}");
        } catch {
          args = void 0;
        }
        const label = `${c.function.name} ${short(c.function.arguments ?? "", 400)}`;
        const id = `n${++calls}`;
        let ok = false;
        r.emit({ kind: "tool", tool: c.function.name, text: label, id, title: titleOf(c.function.name, args) });
        if (!t) text = `There is no tool ${c.function.name}. Tools: ${[...where.keys()].join(", ")}`;
        else if (args === void 0) text = "The arguments were not valid JSON. Send them again.";
        else {
          const res = await t.mcp.call(t.tool.name, args);
          ok = !res.isError;
          text = res.text || (res.images.length ? "A picture follows." : "done");
          if (res.images.length) await look3();
          if (res.images.length && sees === false) text = `${res.text ? `${res.text}
` : ""}${NO_PICTURES}`;
          else for (const im of res.images) pictures.push({ type: "image_url", image_url: { url: `data:${im.mime};base64,${im.data}` } });
          if (res.isError) {
            same = label === last ? same + 1 : 1;
            last = label;
          } else {
            same = 0;
            last = "";
          }
        }
        if (same >= 4) throw new Told(`The model repeated the same failing step (${c.function.name}). Try another model or say it differently. "${short(text, 200)}"`);
        r.emit({ kind: "result", tool: c.function.name, text: short(text, 2e3), id, ok });
        messages.push({ role: "tool", tool_call_id: c.id, content: text.length > TOOL_TEXT ? `${text.slice(0, TOOL_TEXT)}
\u2026 (cut: ask for less with filter, limit or level)` : text });
      }
      if (pictures.length) messages.push({ role: "user", content: [{ type: "text", text: "The picture(s) from the tool:" }, ...pictures] });
    }
  } catch (e) {
    if (r.signal.aborted) throw new Told("Stopped.");
    throw e;
  } finally {
    r.signal.removeEventListener("abort", stop);
    stop();
  }
}
var NO_PICTURES = "This model cannot see pictures. Use query: it gives the numbers.";
var hasPicture = (m) => Array.isArray(m.content) && m.content.some((x) => x.type === "image_url");
function stripPictures(messages) {
  for (const m of messages) if (hasPicture(m)) m.content = m.content.map((x) => x.type === "image_url" ? { type: "text", text: "[a picture: this model cannot see pictures; query gives the numbers]" } : x);
}
function refusesPictures(status, raw) {
  if (status < 400 || status >= 500 || status === 401 || status === 429) return false;
  return /(does not|doesn't|cannot|can't) (support|accept|process) (the )?(image|vision|multimodal|multi-modal)(?![ _-]?(format|type|size))|\b(image|image_url|vision|multimodal)( input| content| inputs| parts?| messages?)? (is |are )?(not (supported|enabled|allowed|available)|only supported)|unknown variant `?image_url|not a (multimodal|vision)|no endpoints found that support image/i.test(raw);
}
var PictureRefused = class extends Told {
};
function dropOldPictures(messages) {
  let left = KEEP_IMAGES;
  for (let i = messages.length - 1; i >= 0; i--) {
    const c = messages[i].content;
    if (!Array.isArray(c) || !c.some((x) => x.type === "image_url")) continue;
    if (left-- > 0) continue;
    messages[i].content = c.map((x) => x.type === "image_url" ? { type: "text", text: "[an earlier picture]" } : x);
  }
}
async function complete(r, messages, tools, onModel) {
  let text = "", thinking = "";
  const calls2 = [];
  try {
    for await (const j of r.chat({ model: r.model, messages, ...tools.length ? { tools } : {} }, r.signal)) {
      if (j.model) onModel(j.model);
      const x = j.choices?.[0]?.delta;
      if (!x) continue;
      if (x.reasoning_content) {
        thinking += x.reasoning_content;
        r.emit({ kind: "thinking", text: x.reasoning_content });
      }
      if (x.content) {
        text += x.content;
        r.emit({ kind: "text", text: x.content });
      }
      for (const c of x.tool_calls ?? []) {
        const k = c.index ?? calls2.length;
        const t = calls2[k] ??= { id: "", type: "function", function: { name: "", arguments: "" } };
        if (c.id) t.id = c.id;
        if (c.function?.name) t.function.name += c.function.name;
        if (c.function?.arguments) t.function.arguments += c.function.arguments;
        if (c.provider_specific_fields) t.provider_specific_fields = { ...t.provider_specific_fields, ...c.provider_specific_fields };
      }
    }
  } catch (e) {
    if (r.signal.aborted) throw new Told("Stopped.");
    if (e instanceof GatewayError && !text && !calls2.length && refusesPictures(e.status, e.message)) throw new PictureRefused(problem(e.status, e.message));
    throw e instanceof GatewayError ? new Told(problem(e.status, e.message)) : e;
  }
  const tc = calls2.filter(Boolean).map((c, i) => ({ ...c, id: c.id || `call_${Date.now()}_${i}` }));
  return { role: "assistant", content: text || (tc.length ? null : ""), ...tc.length ? { tool_calls: tc } : {}, ...thinking && tc.length ? { reasoning_content: thinking } : {} };
}
function problem(status, raw) {
  let said = raw;
  try {
    const j = JSON.parse(raw);
    said = j.error?.message ?? j.message ?? j.detail ?? raw;
  } catch {
  }
  said = short(String(said).replace(/^litellm\.\w+:\s*/i, ""), 260);
  const t = `${status} ${said}`, quote = said ? ` "${said}"` : "";
  if (/\b401\b|\b403\b|invalid.{0,12}(api.?)?key|api.?key.{0,6}not.valid|authentication|unauthori/i.test(t)) return `The provider did not accept the API key. Check it under AI Connections.${quote}`;
  if (/insufficient|credit|balance|\b402\b/i.test(t) || /insufficient_quota/.test(raw)) return `No credit left on your API account. Add credit on the provider's website, or choose another account under AI Connections.${quote}`;
  if (/\b429\b|rate.?limit|quota|overloaded/i.test(t)) return `Too many requests: the provider's limit is reached. Wait a minute or pick another model. If it stays, check your plan on the provider's website.${quote}`;
  if (/billing/i.test(t)) return `No credit left on your API account. Add credit on the provider's website, or choose another account under AI Connections.${quote}`;
  if (/\b404\b|not.?found|does not exist|unknown model|not a valid model/i.test(t)) return `The provider does not know this model. Pick another one.${quote}`;
  if (/context.?(length|window)|too long|maximum.{0,20}tokens/i.test(t)) return `This chat is too long for the model. Start a new chat.${quote}`;
  return `The provider reported a problem.${quote}`;
}

// packages/connect/service/acp.ts
var nodeCommand = (s) => /^node(\.exe)?$/i.test(s.command) ? process.execPath : s.command;
var imageOf = (u) => {
  const m = /^data:(image\/[\w+.-]+);base64,([\s\S]+)$/.exec(u);
  return m ? { mimeType: m[1], data: m[2] } : void 0;
};
var inside = (dir, p) => {
  const r = (0, import_node_path3.relative)((0, import_node_path3.resolve)(dir), (0, import_node_path3.resolve)(dir, p));
  return r !== "" && !r.startsWith("..") && !(0, import_node_path3.isAbsolute)(r);
};
var STEER_NOTE = "The person said this while you were working. It changes what you are doing from here on; work already done stays unless these words say otherwise:";
var steerLimits = { quietMs: 6e4 };
var AcpChat = class {
  models = [];
  model;
  defaultModel;
  rpc;
  id = "";
  modelOption;
  image = false;
  steering = false;
  // the adapter takes words into a running turn
  running = /* @__PURE__ */ new Set();
  // tool calls not yet finished
  moved = () => {
  };
  // the turn showed activity
  waits;
  // words wait for the turn to be cancelled
  emit = () => {
  };
  final = "";
  tools = /* @__PURE__ */ new Map();
  mcpServer = /* @__PURE__ */ new Map();
  rt;
  dir;
  servers;
  constructor(rt, dir, servers) {
    this.rt = rt;
    this.dir = dir;
    this.servers = servers;
  }
  get closed() {
    return this.rpc.closed;
  }
  async open(signal) {
    if (signal?.aborted) throw new Told("Stopped.");
    const c = acpCommand(this.rt, this.dir);
    this.rpc = new Rpc(c.name, c.file, c.args, c.env, this.dir);
    const stop = () => this.rpc.kill();
    signal?.addEventListener("abort", stop, { once: true });
    this.rpc.onRequest = (m, p) => this.asked(m, p);
    this.rpc.onNotify = (m, p) => {
      if (m === "session/update") this.update(p.update);
    };
    try {
      const i = await this.rpc.call("initialize", { protocolVersion: 1, clientInfo: { name: "nextra", title: "Nextra", version: "1" }, clientCapabilities: { fs: { readTextFile: true, writeTextFile: false }, terminal: false } }, 6e4);
      if (i.protocolVersion !== 1) throw new Told(`${c.name} speaks another version of the agent protocol. Update Nextra.`);
      this.image = !!i.agentCapabilities?.promptCapabilities?.image;
      this.steering = !!(i._meta?.steering?.supported ?? i.agentCapabilities?._meta?.steering?.supported);
      const s = await this.rpc.call("session/new", { cwd: this.dir, mcpServers: this.servers.map((x) => ({ name: x.name, command: nodeCommand(x), args: x.args, env: Object.entries(x.env ?? {}).map(([name2, value]) => ({ name: name2, value })) })) }, 12e4);
      this.id = s.sessionId;
      this.options(s.configOptions);
      if (this.rt === "mistral") await this.rpc.call("session/set_mode", { sessionId: this.id, modeId: "ask" }, 3e4);
      if (!this.models.length && s.models) {
        this.models = (s.models.availableModels ?? []).map((m) => ({ id: m.modelId, name: m.name ?? m.modelId, note: m.description }));
        this.model = this.defaultModel = s.models.currentModelId;
      }
    } catch (e) {
      this.rpc.kill();
      throw plain(this.rt, e);
    } finally {
      signal?.removeEventListener("abort", stop);
    }
    return this;
  }
  options(list2) {
    const o = list2?.find((x) => x.category === "model") ?? list2?.find((x) => x.id === "model");
    if (!o) return;
    this.modelOption = o.id;
    const flat = (o.options ?? []).flatMap((x) => x.options ?? [x]);
    this.models = flat.map((x) => ({ id: x.value, name: x.name ?? x.value, note: x.description }));
    this.model = o.currentValue;
    this.defaultModel ??= o.currentValue;
  }
  async setModel(id) {
    const want = id || this.defaultModel;
    if (!want || want === this.model) return;
    try {
      if (this.modelOption) this.options((await this.rpc.call("session/set_config_option", { sessionId: this.id, configId: this.modelOption, value: want }))?.configOptions);
      else if (this.models.length) await this.rpc.call("session/set_model", { sessionId: this.id, modelId: want });
      else return;
      this.model = want;
    } catch (e) {
      throw new Told(`The model "${short(want, 60)}" is not available with this account. Pick another one under AI Connections. "${short(e.message, 160)}"`);
    }
  }
  /** only the given MCP tools run; everything else the agent asks for is refused */
  async asked(method, p) {
    if (method === "session/request_permission") {
      const names = this.servers.map((s) => s.name);
      const t = p.toolCall ?? {};
      if (this.waits?.()) {
        this.running.delete(t.toolCallId);
        if (!this.running.size) {
          this.moved();
          return { outcome: { outcome: "cancelled" } };
        }
      }
      const server = this.mcpServer.get(t.toolCallId);
      const ok = isMcpCall(server && !t.rawInput ? { ...t, rawInput: { server } } : t, this.tools.get(t.toolCallId), names);
      const pick = (...kinds) => kinds.map((k) => (p.options ?? []).find((o2) => o2.kind === k)).find(Boolean);
      const o = ok ? pick("allow_once", "allow_always") : pick("reject_once", "reject_always");
      if (t.toolCallId) {
        if (ok && o) {
          this.begin(t.toolCallId, t.title ?? "tool", t.rawInput);
          this.running.add(t.toolCallId);
        } else this.running.delete(t.toolCallId);
      }
      if (!ok) this.emit({ kind: "notice", text: `Not allowed here: ${short(t.title ?? "a step outside the open file", 120)}` });
      return { outcome: o ? { outcome: "selected", optionId: o.optionId } : { outcome: "cancelled" } };
    }
    if (method === "fs/read_text_file") {
      if (!inside(this.dir, p.path) || (0, import_node_fs2.statSync)(p.path).size > 8e6) throw Object.assign(new Error("only files attached to this chat can be read"), { code: -32602 });
      const ls = (0, import_node_fs2.readFileSync)(p.path, "utf8").split("\n");
      const from = Math.max(0, (p.line ?? 1) - 1);
      return { content: ls.slice(from, p.limit ? from + p.limit : void 0).join("\n") };
    }
    throw Object.assign(new Error("not allowed here"), { code: -32601 });
  }
  begin(id, title, raw) {
    if (this.tools.has(id)) return;
    this.tools.set(id, title);
    this.final = "";
    this.running.add(id);
    const name2 = toolName(title), nice = titleOf(name2, raw);
    this.emit({ kind: "tool", tool: name2, text: `${title} ${raw ? short(JSON.stringify(raw.arguments ?? raw), 400) : ""}`.trim(), id, title: nice === titleOf(name2) && title !== "tool" && !/MCP|__|\/|^Tool:/.test(title) ? short(title, 80) : nice });
  }
  update(u) {
    const text = (c) => Array.isArray(c) ? c.map(text).filter(Boolean).join("\n") : c?.type === "text" ? c.text : c?.type === "content" ? text(c.content) : c?.type === "image" ? "[picture]" : "";
    switch (u?.sessionUpdate) {
      case "agent_message_chunk": {
        const t = text(u.content);
        this.final += t;
        this.emit({ kind: "text", text: t });
        this.moved();
        break;
      }
      case "agent_thought_chunk":
        this.emit({ kind: "thinking", text: text(u.content) });
        this.moved();
        break;
      case "tool_call":
      case "tool_call_update": {
        if (typeof u.rawInput?.server === "string") this.mcpServer.set(u.toolCallId, u.rawInput.server);
        if (this.rt === "mistral") {
          const s = vibeServer(u._meta?.tool_name, this.servers.map((x) => x.name));
          if (s) this.mcpServer.set(u.toolCallId, s);
        }
        const title = u.title ?? this.tools.get(u.toolCallId) ?? "tool";
        this.begin(u.toolCallId, title, u.rawInput);
        if (u.status === "completed" || u.status === "failed") {
          this.running.delete(u.toolCallId);
          this.emit({ kind: "result", tool: toolName(title), text: short(text(u.content) || text(u.rawOutput?.result?.content) || u.status, 2e3), id: u.toolCallId, ok: u.status === "completed" });
        }
        this.moved(u.status);
        break;
      }
      case "config_option_update":
        this.options(u.configOptions);
        break;
      default:
        break;
    }
  }
  async prompt(t, images, emit, signal, steer) {
    this.emit = emit;
    this.final = "";
    this.running.clear();
    let busy = true, over = false, cancelled = false, saw = false, blocked = false, refused2 = 0;
    let held = [], sending;
    const delivered = [];
    const tell = () => {
      if (!this.running.size) for (const s of delivered.splice(0)) {
        if (!over) this.final = "";
        emit({ kind: "steer", text: s.text });
      }
    };
    const blocks = (text, pics) => {
      const p = this.image ? pics.map(imageOf).filter(Boolean).map((i) => ({ type: "image", ...i })) : [];
      if (pics.length && !p.length) emit({ kind: "notice", text: "This model cannot look at pictures; it gets the text only." });
      return [{ type: "text", text }, ...p];
    };
    const send = async () => {
      while (held.length && !over && !blocked && !signal.aborted) {
        const s = held[0];
        try {
          const r = await this.rpc.call("_session/steering", { sessionId: this.id, prompt: blocks(s.text, s.images), _meta: { steering: { idleBehavior: "promptRequired" } } }, 3e4);
          if (r?.outcome !== "injected" && r?.outcome !== "startedNewTurn") {
            blocked = true;
            if (r?.outcome !== "promptRequired") refused2 = 9;
            return;
          }
          held.shift();
          delivered.push(s);
          tell();
        } catch (e) {
          if (s.images.length && /image/i.test(e.message)) {
            s.images = [];
            emit({ kind: "notice", text: "This model cannot look at pictures; it gets the text only." });
            continue;
          }
          blocked = true;
          refused2 = 9;
          return;
        }
      }
    };
    const pump = () => {
      if (steer) held.push(...steer.take());
      if (over || signal.aborted || !held.length) return;
      if (this.steering) {
        if (!sending && !blocked) sending = send().finally(() => {
          sending = void 0;
          if (!blocked) pump();
        });
      } else if (!cancelled && !this.running.size) {
        cancelled = true;
        this.rpc.notify("session/cancel", { sessionId: this.id });
      }
    };
    const stop = () => {
      if (held.length || steer?.waiting || sending || delivered.length || cancelled) return this.rpc.kill();
      this.rpc.notify("session/cancel", { sessionId: this.id });
      setTimeout(() => {
        if (busy) this.rpc.kill();
      }, 4e3);
    };
    if (signal.aborted) throw new Told("Stopped.");
    signal.addEventListener("abort", stop, { once: true });
    this.moved = (status) => {
      if (over) return;
      saw = true;
      tell();
      if (blocked && refused2++ < 3) blocked = false;
      pump();
    };
    this.waits = () => !this.steering && !over && (held.length > 0 || (steer?.waiting ?? 0) > 0);
    try {
      let ask = blocks(t, images);
      for (; ; ) {
        over = false;
        cancelled = false;
        saw = false;
        blocked = false;
        refused2 = 0;
        this.running.clear();
        const turn = this.rpc.call("session/prompt", { sessionId: this.id, prompt: ask }, 0);
        steer?.listen(pump);
        pump();
        let r;
        try {
          r = await turn;
        } catch (e) {
          if (!cancelled || signal.aborted || this.rpc.closed) throw e;
          r = { stopReason: "cancelled" };
        }
        over = true;
        await sending;
        if (signal.aborted) throw new Told("Stopped.");
        this.running.clear();
        tell();
        if (r.stopReason === "refusal") throw new Told("The model declined this request.");
        if (steer) held.push(...steer.take());
        if (held.length) {
          const next2 = held.splice(0);
          this.final = "";
          for (const s of next2) emit({ kind: "steer", text: s.text });
          ask = blocks(`${cancelled && !saw ? `${t}

` : ""}${STEER_NOTE}
${next2.map((s) => s.text).join("\n")}`, next2.flatMap((s) => s.images));
          continue;
        }
        if (r.stopReason === "cancelled") throw new Told("Stopped.");
        if (r.stopReason !== "end_turn") emit({ kind: "notice", text: `The answer was cut at the model's limit. Say "go on" to continue.` });
        steer?.finish();
        return this.final.trim();
      }
    } catch (e) {
      throw signal.aborted ? new Told("Stopped.") : plain(this.rt, e);
    } finally {
      busy = false;
      over = true;
      steer?.listen();
      this.moved = () => {
      };
      this.waits = void 0;
      signal.removeEventListener("abort", stop);
      this.emit = () => {
      };
    }
  }
  close() {
    this.rpc?.kill();
  }
};
var toolName = (title) => title.replace(/^(Tool:\s*)?/, "").replace(/\s*\([^()]*MCP Server\)\s*$/, "").split(/[/.(:\s]|__/).filter(Boolean).pop() ?? title;
var vibeServer = (tool, servers) => servers.find((s) => String(tool ?? "").startsWith(`mcp_${s.replace(/[^A-Za-z0-9]/g, "_")}.`));
function isMcpCall(t, title, servers) {
  if (["edit", "delete", "move", "execute", "fetch"].includes(t.kind) && !t.rawInput?.server) return false;
  if (typeof t.rawInput?.server === "string") return servers.includes(t.rawInput.server);
  const names = [t.title, title].filter((x) => typeof x === "string");
  return names.some((n) => servers.some((s) => new RegExp(`(^|[\\s(\\[])(Tool:\\s*)?(mcp__)?${s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}(__|[/.:]|( MCP Server)?[)\\]]\\s*$)`).test(n)));
}
var ClaudeChat = class {
  models = [];
  model;
  defaultModel;
  closed = false;
  image = true;
  rpc;
  asked = "";
  dir;
  servers;
  constructor(dir, servers) {
    this.dir = dir;
    this.servers = servers;
  }
  async open(signal) {
    if (signal?.aborted) throw new Told("Stopped.");
    const p = claudePath();
    (0, import_node_fs2.mkdirSync)((0, import_node_path3.join)(this.dir, "attached"), { recursive: true });
    const cfg = { mcpServers: Object.fromEntries(this.servers.map((s) => [s.name, { command: nodeCommand(s), args: s.args, env: s.env ?? {} }])) };
    const l = launcher(p);
    const mcp = (0, import_node_path3.join)(this.dir, "mcp.json");
    (0, import_node_fs2.writeFileSync)(mcp, JSON.stringify(cfg), { mode: 384 });
    const args = [
      ...l.args,
      "-p",
      "--input-format",
      "stream-json",
      "--output-format",
      "stream-json",
      "--verbose",
      "--include-partial-messages",
      "--replay-user-messages",
      "--no-session-persistence",
      "--restricted",
      "--strict-mcp-config",
      "--mcp-config",
      mcp,
      "--tools",
      "Read",
      "--allowedTools",
      ...this.servers.map((s) => `mcp__${s.name}`),
      "--permission-mode",
      "dontAsk"
    ];
    this.rpc = new Line(l.file, args, accountEnv(), this.dir);
    this.rpc.onClose = () => {
      this.closed = true;
    };
    const stop = () => this.rpc.kill();
    signal?.addEventListener("abort", stop, { once: true });
    try {
      const i = await this.rpc.control({ subtype: "initialize" }, 6e4);
      for (const m of i?.models ?? []) {
        if (m.value === "default") this.defaultModel = m.resolvedModel;
        else this.models.push({ id: m.value, name: m.displayName ?? m.value, note: m.resolvedModel });
      }
      this.model = this.defaultModel;
    } catch (e) {
      this.rpc.kill();
      throw plain("claude", e);
    } finally {
      signal?.removeEventListener("abort", stop);
      try {
        (0, import_node_fs2.rmSync)(mcp, { force: true });
      } catch {
        this.rpc.kill();
        throw new Told("A settings file of this chat could not be removed, so Claude Code was not used. Send the question again.");
      }
    }
    return this;
  }
  async setModel(id) {
    if (id === this.asked) return;
    try {
      await this.rpc.control({ subtype: "set_model", model: id || "default" }, 2e4);
      this.asked = id;
      this.model = this.models.find((m) => m.id === id)?.note ?? (id || this.defaultModel);
    } catch (e) {
      throw new Told(`The model "${short(id, 60)}" is not available with this account. Pick another one under AI Connections. "${short(e.message, 160)}"`);
    }
  }
  prompt(t, images, emit, signal, steer) {
    return new Promise((res, rej) => {
      let streamed = false, late, leftOver;
      const names = /* @__PURE__ */ new Map();
      const sent = /* @__PURE__ */ new Map();
      const say = (text, pictures, uuid) => {
        const pics = pictures.map(imageOf).filter(Boolean).map((i) => ({ type: "image", source: { type: "base64", media_type: i.mimeType, data: i.data } }));
        this.rpc.send({ type: "user", ...uuid ? { uuid } : {}, message: { role: "user", content: [{ type: "text", text }, ...pics] }, parent_tool_use_id: null, session_id: "" });
      };
      const flush = () => {
        for (const s of steer?.take() ?? []) {
          const uuid = (0, import_node_crypto.randomUUID)();
          sent.set(uuid, s);
          say(s.text, s.images, uuid);
        }
      };
      const end = (f) => {
        clearTimeout(late);
        steer?.listen();
        signal.removeEventListener("abort", stop);
        this.rpc.onMessage = () => {
        };
        this.rpc.onClose = () => {
          this.closed = true;
        };
        if (sent.size) {
          sent.clear();
          this.close();
        }
        f();
      };
      const stop = () => {
        if (sent.size) return end(() => rej(new Told("Stopped.")));
        void this.rpc.control({ subtype: "interrupt" }, 4e3).catch(() => {
        });
        setTimeout(() => {
          if (this.rpc.onMessage === take) {
            this.rpc.kill();
            end(() => rej(new Told("Stopped.")));
          }
        }, 4e3);
      };
      const take = (m) => {
        clearTimeout(late);
        if (leftOver) late = setTimeout(leftOver, steerLimits.quietMs);
        if (m.type === "user" && m.isReplay) {
          const s = sent.get(m.uuid);
          if (s) {
            sent.delete(m.uuid);
            emit({ kind: "steer", text: s.text });
          }
          if (!sent.size) {
            leftOver = void 0;
            clearTimeout(late);
          }
        } else if (m.type === "system" && m.subtype === "init") {
          if (m.model) {
            this.model = m.model;
            emit({ kind: "model", text: m.model });
          }
          if (m.apiKeySource && m.apiKeySource !== "none") {
            this.rpc.kill();
            return end(() => rej(new Told("Claude Code wanted to use an API key instead of your account, so Nextra stopped it. Nothing was billed.")));
          }
          const bad = (m.mcp_servers ?? []).find((s) => s.name === this.servers[0].name && s.status === "failed");
          if (bad) {
            this.rpc.kill();
            return end(() => rej(new Told("The Nextra tools did not start in Claude Code. Use Test connection under AI Connections.")));
          }
        } else if (m.type === "stream_event") {
          const d = m.event?.delta;
          if (d?.type === "text_delta") {
            streamed = true;
            emit({ kind: "text", text: d.text });
          } else if (d?.type === "thinking_delta") {
            streamed = true;
            emit({ kind: "thinking", text: d.thinking });
          }
        } else if (m.type === "assistant") {
          for (const c of m.message?.content ?? []) {
            if (c.type === "text" && !streamed) emit({ kind: "text", text: c.text });
            if (c.type === "tool_use") {
              const n = toolName(c.name);
              names.set(c.id, n);
              emit({ kind: "tool", tool: n, text: `${n} ${short(JSON.stringify(c.input ?? {}), 400)}`, id: c.id, title: titleOf(n, c.input) });
            }
          }
          streamed = false;
        } else if (m.type === "user") {
          for (const c of Array.isArray(m.message?.content) ? m.message.content : []) if (c.type === "tool_result") {
            const x = typeof c.content === "string" ? c.content : (c.content ?? []).map((y) => y.type === "text" ? y.text : "[picture]").join("\n");
            emit({ kind: "result", tool: names.get(c.tool_use_id), text: short(x, 2e3), id: c.tool_use_id, ok: !c.is_error });
          }
        } else if (m.type === "result") {
          if (signal.aborted) end(() => rej(new Told("Stopped.")));
          else if (m.is_error || m.subtype !== "success") end(() => rej(plain("claude", new Error(m.result || (m.errors ?? []).join(" ") || m.subtype))));
          else {
            const answer = () => end(() => res(String(m.result ?? "").trim()));
            if (sent.size) {
              leftOver = answer;
              clearTimeout(late);
              late = setTimeout(answer, steerLimits.quietMs);
            } else {
              steer?.finish();
              answer();
            }
          }
        }
      };
      if (signal.aborted) return rej(new Told("Stopped."));
      signal.addEventListener("abort", stop, { once: true });
      this.rpc.onMessage = take;
      this.rpc.onClose = (why) => {
        this.closed = true;
        end(() => rej(signal.aborted ? new Told("Stopped.") : plain("claude", new Error(why))));
      };
      say(t, images);
      steer?.listen(flush);
    });
  }
  close() {
    this.closed = true;
    this.rpc?.kill();
  }
};
var Line = class {
  onMessage = () => {
  };
  onClose = () => {
  };
  r;
  n = 1;
  open = /* @__PURE__ */ new Map();
  constructor(file, args, env, cwd) {
    this.r = new Rpc("Claude Code", file, args, env, cwd);
    this.r.line = (l) => {
      let m;
      try {
        m = JSON.parse(l);
      } catch {
        return;
      }
      if (m.type === "control_response") {
        const x = this.open.get(m.response?.request_id);
        this.open.delete(m.response?.request_id);
        if (m.response?.subtype === "error") x?.no(new Error(m.response.error));
        else x?.ok(m.response?.response);
      } else if (m.type === "control_request") {
        this.send({ type: "control_response", response: { subtype: "success", request_id: m.request_id, response: { behavior: "deny", message: "Not allowed here: use the Nextra tools." } } });
      } else this.onMessage(m);
    };
    this.r.onClose = () => {
      const why = this.r.lastError() || "it stopped";
      for (const x of this.open.values()) x.no(new Error(why));
      this.open.clear();
      this.onClose(why);
    };
  }
  send(o) {
    if (!this.r.closed) this.r.p.stdin.write(`${JSON.stringify(o)}
`);
  }
  control(request, ms) {
    const id = `nx${this.n++}`;
    return new Promise((ok, no) => {
      const t = setTimeout(() => {
        this.open.delete(id);
        no(new Told(`Claude Code did not answer within ${Math.round(ms / 1e3)} s.`));
      }, ms);
      this.open.set(id, { ok: (v) => {
        clearTimeout(t);
        ok(v);
      }, no: (e) => {
        clearTimeout(t);
        no(e);
      } });
      if (this.r.closed) {
        this.open.get(id).no(new Error(this.r.lastError() || "it stopped"));
        return;
      }
      this.send({ type: "control_request", request_id: id, request });
    });
  }
  kill() {
    this.r.kill();
  }
};
var AcpSession = {
  open: (rt, dir, servers, signal) => rt === "claude" ? new ClaudeChat(dir, servers).open(signal) : new AcpChat(rt, dir, servers).open(signal)
};

// packages/connect/service/runtimes.ts
var PKG = {
  claude: { pkg: "@anthropic-ai/claude-code", version: "2.1.330", min: "2.1.300" },
  codex: { pkg: "@openai/codex", version: "0.179.0", min: "0.166.0" }
};
var CODEX_ACP = { pkg: "@agentclientprotocol/codex-acp", version: "2.17.0" };
var NPM_BEFORE = "2026-12-22T16:00:00Z";
var VIBE_VERSION = "3.2.9";
var VIBE_BUILDS = {
  "win32-x64": ["vibe-acp-windows-x86_64-3.2.9.zip", "8ff71c1d1ba7a7eb688c1af46d179a942d75c54c30400b2e55933de0f28058d3"],
  "win32-arm64": ["vibe-acp-windows-aarch64-3.2.9.zip", "14feaf6815906fa92147227cd0428cb949c537d204c4a875a933e6c38fa52e0a"],
  "darwin-arm64": ["vibe-acp-darwin-aarch64-3.2.9.tar.gz", "320c50fbe4125096c4ae93344ade941997eddc25444cc6e7ebacb407c2ce76cc"],
  "darwin-x64": ["vibe-acp-darwin-x86_64-3.2.9.tar.gz", "36c3d4155ed339ab6ca89a9865e054cadbf563d172f2fa9720925610f314c96a"]
};
var VIBE_OFF = ["bash", "experimental_bash", "git_bash", "windows_shell", "read_file", "write_file", "edit", "grep", "web_fetch", "web_search", "skill", "task", "todo", "ask_user_question"];
var states = {};
var models = /* @__PURE__ */ new Map();
var FRESH = 36e5;
var seeing = (s) => s.models.map((m) => ({ ...m, pictures: s.image }));
function noteModels(id, s) {
  if (s.models.length) models.set(id, { models: seeing(s), default: s.defaultModel, at: Date.now() });
}
var ownDir = () => (0, import_node_path4.join)(facts.dataDir || (0, import_node_path4.join)(HOME, ".nextra"), "runtimes");
var saveFile = () => (0, import_node_path4.join)(facts.dataDir || (0, import_node_path4.join)(HOME, ".nextra"), "connect.json");
var saved = () => {
  try {
    return JSON.parse((0, import_node_fs3.readFileSync)(saveFile(), "utf8"));
  } catch {
    return {};
  }
};
function remember(id, on) {
  const s = saved();
  s.off = { ...s.off, [id]: !on };
  s.checked = { ...s.checked, [id]: on };
  (0, import_node_fs3.mkdirSync)((0, import_node_path4.dirname)(saveFile()), { recursive: true });
  (0, import_node_fs3.writeFileSync)(saveFile(), JSON.stringify(s));
}
var older = (a, b) => {
  const x = a.split(".").map(Number), y = b.split(".").map(Number);
  for (let i = 0; i < 3; i++) if ((x[i] ?? 0) !== (y[i] ?? 0)) return (x[i] ?? 0) < (y[i] ?? 0);
  return false;
};
var known = (id) => id in PKG;
function claudePath() {
  const p = which("claude");
  if (!p) throw new Told("Claude Code is not installed yet. Connect it under AI Connections.");
  return p;
}
function codexExe() {
  const p = which("codex");
  if (!p || /\.exe$/i.test(p) || !WIN) return p;
  const l = launcher(p);
  const script = l.args[0];
  if (!script) return p;
  const arch = process.arch === "arm64" ? ["win32-arm64", "aarch64"] : ["win32-x64", "x86_64"];
  const tail = (0, import_node_path4.join)("@openai", `codex-${arch[0]}`, "vendor", `${arch[1]}-pc-windows-msvc`);
  const root = (0, import_node_path4.dirname)((0, import_node_path4.dirname)(script));
  for (const base of [(0, import_node_path4.join)(root, "node_modules"), (0, import_node_path4.dirname)((0, import_node_path4.dirname)(root))]) for (const sub of ["bin", "codex"]) {
    const f = (0, import_node_path4.join)(base, tail, sub, "codex.exe");
    if ((0, import_node_fs3.existsSync)(f)) return f;
  }
  return p;
}
var adapterMain = () => (0, import_node_path4.join)(ownDir(), "node_modules", ...CODEX_ACP.pkg.split("/"));
function adapterScript() {
  try {
    const j = JSON.parse((0, import_node_fs3.readFileSync)((0, import_node_path4.join)(adapterMain(), "package.json"), "utf8"));
    if (j.version !== CODEX_ACP.version) return void 0;
    const b = typeof j.bin === "string" ? j.bin : j.bin?.["codex-acp"] ?? Object.values(j.bin ?? {})[0];
    return b ? (0, import_node_path4.join)(adapterMain(), b) : void 0;
  } catch {
    return void 0;
  }
}
function codexConfig(toml = readOr((0, import_node_path4.join)(process.env.CODEX_HOME || (0, import_node_path4.join)(HOME, ".codex"), "config.toml"))) {
  const others = [...toml.matchAll(/^\s*\[mcp_servers\.(?:"([^"]+)"|([\w-]+))/gm)].map((m) => m[1] ?? m[2]);
  const off = ["shell_tool", "unified_exec", "plugins", "remote_plugin", "apps", "browser_use", "browser_use_external", "in_app_browser", "computer_use", "image_generation", "hooks", "multi_agent", "goals", "skill_mcp_dependency_install"];
  return { features: Object.fromEntries(off.map((f) => [f, false])), web_search: "disabled", forced_login_method: "chatgpt", model_provider: "openai", ...others.length ? { mcp_servers: Object.fromEntries([...new Set(others)].map((n) => [n, { enabled: false }])) } : {} };
}
var readOr = (p) => {
  try {
    return (0, import_node_fs3.readFileSync)(p, "utf8");
  } catch {
    return "";
  }
};
var vibeDir = () => (0, import_node_path4.join)(ownDir(), `vibe-${VIBE_VERSION}`);
function vibeExe() {
  const p = (0, import_node_path4.join)(vibeDir(), WIN ? "vibe-acp.exe" : "vibe-acp");
  return (0, import_node_fs3.existsSync)(p) ? p : void 0;
}
function vibeEnv() {
  const home2 = (0, import_node_path4.join)((0, import_node_path4.dirname)(saveFile()), "vibe");
  (0, import_node_fs3.mkdirSync)(home2, { recursive: true });
  return accountEnv({ VIBE_HOME: home2, VIBE_DISABLED_TOOLS: JSON.stringify(VIBE_OFF), VIBE_ENABLE_CONNECTORS: "false", VIBE_ENABLE_TELEMETRY: "false", VIBE_ENABLE_UPDATE_CHECKS: "false" });
}
async function vibeInstall(c) {
  const build = VIBE_BUILDS[`${process.platform}-${process.arch}`];
  if (!build) throw new Told("Mistral has no Vibe program for this computer.");
  const [file, sha] = build, next2 = (0, import_node_path4.join)(ownDir(), "vibe-new"), archive = (0, import_node_path4.join)(next2, file);
  (0, import_node_fs3.rmSync)(next2, { recursive: true, force: true });
  (0, import_node_fs3.mkdirSync)(next2, { recursive: true });
  c.detail("Downloading about 110 MB from Mistral. This can take a few minutes.");
  let data;
  try {
    const r = await fetch(`https://github.com/mistralai/mistral-vibe/releases/download/v${VIBE_VERSION}/${file}`, { signal: c.signal });
    if (!r.ok) throw new Error(`HTTP ${r.status}`);
    data = Buffer.from(await r.arrayBuffer());
  } catch (e) {
    throw new Told(`The download did not finish. Check the internet connection and try again. "${short(e.message, 160)}"`);
  }
  if ((0, import_node_crypto2.createHash)("sha256").update(data).digest("hex") !== sha) throw new Told("The download is not the file Mistral published, so it was not installed. Try again.");
  (0, import_node_fs3.writeFileSync)(archive, data);
  const tar = WIN ? (0, import_node_path4.join)(process.env.SystemRoot || "C:\\Windows", "System32", "tar.exe") : "/usr/bin/tar";
  const x = await run(tar, ["-xf", archive, "-C", next2], { ms: 10 * 6e4, signal: c.signal });
  if (x.code !== 0 || !(0, import_node_fs3.existsSync)((0, import_node_path4.join)(next2, WIN ? "vibe-acp.exe" : "vibe-acp"))) throw new Told(`Mistral Vibe could not be unpacked. "${short(x.err || x.out, 200)}"`);
  (0, import_node_fs3.rmSync)(archive, { force: true });
  (0, import_node_fs3.rmSync)(vibeDir(), { recursive: true, force: true });
  (0, import_node_fs3.renameSync)(next2, vibeDir());
}
async function vibeLogin(c) {
  const dir = (0, import_node_path4.dirname)(saveFile()), rpc = new Rpc("Mistral Vibe", vibeExe(), [], vibeEnv(), dir);
  const stop = () => rpc.kill();
  c.signal.addEventListener("abort", stop, { once: true });
  rpc.onNotify = (_m, p) => {
    const u = /https:\/\/[^\s"]+/.exec(JSON.stringify(p))?.[0];
    if (u) c.url(u);
  };
  try {
    await rpc.call("initialize", { protocolVersion: 1, clientInfo: { name: "nextra", title: "Nextra", version: "1" }, clientCapabilities: {} }, 6e4);
    await rpc.call("authenticate", { methodId: "browser-auth" }, 10 * 6e4);
  } catch (e) {
    if (!c.signal.aborted) throw new Told(`The sign-in was not finished. Try again. "${short(e.message, 200)}"`);
  } finally {
    c.signal.removeEventListener("abort", stop);
    rpc.kill();
  }
}
async function lookVibe() {
  const p = vibeExe();
  if (!p) return { installed: false, signedIn: null, connected: false };
  const s = { installed: true, path: p, version: VIBE_VERSION, signedIn: null, connected: false };
  const dir = tempDir("nextra-probe-");
  try {
    const x = await AcpSession.open("mistral", dir, []);
    noteModels("mistral", x);
    x.close();
    s.signedIn = true;
  } catch (e) {
    const m = e.message;
    if (/not signed in/i.test(m)) s.signedIn = false;
    else s.problem = m;
  } finally {
    void dropDir(dir);
  }
  s.connected = s.signedIn === true && !saved().off?.mistral;
  return s;
}
function acpCommand(id, dir) {
  if (id === "codex") {
    const main = adapterScript(), exe = codexExe();
    if (!main || !exe) throw new Told("Codex is not set up yet. Connect ChatGPT under AI Connections.");
    return { name: "Codex", file: process.execPath, args: [main], env: accountEnv({ CODEX_PATH: exe, MODEL_PROVIDER: "openai", INITIAL_AGENT_MODE: "read-only", CODEX_CONFIG: JSON.stringify(codexConfig()) }) };
  }
  if (id === "mistral") {
    const exe = vibeExe();
    if (!exe) throw new Told("Mistral Vibe is not set up yet. Connect Mistral under AI Connections.");
    return { name: "Mistral Vibe", file: exe, args: [], env: vibeEnv() };
  }
  throw new Told(runtimeOf(id)?.blocked ?? "This account cannot be connected yet.");
}
function plain(id, e) {
  if (e instanceof Told && !/stopped/.test(e.message)) return e;
  const r = runtimeOf(id), raw = String(e?.message ?? e), said = ` "${short(raw, 220)}"`;
  if (/log ?in|sign ?in|not logged|unauthori[sz]ed|\b401\b|authenticat|auth_required|credential|token.{0,12}expired|-32000/i.test(raw)) {
    const s = states[id];
    if (s) {
      s.signedIn = false;
      s.connected = false;
    }
    return new Told(`${r.runtime} is not signed in any more. Press ${r.button} under AI Connections.${said}`);
  }
  if (/rate.?limit|quota|usage limit|\b429\b|limit reached|hit your/i.test(raw)) return new Told(`Your ${r.account} has reached its limit for now. Nextra does not switch to paid use by itself.${said}`);
  return new Told(`${r.runtime} reported a problem.${said}`);
}
async function look(id) {
  if (id === "mistral") return lookVibe();
  const p = known(id) ? which(id) : void 0;
  if (!p) return { installed: false, signedIn: null, connected: false };
  const s = { installed: true, path: p, signedIn: null, connected: false };
  const ver = run(p, ["--version"], { ms: 3e4 }).then((r) => {
    s.version = /\d+\.\d+\.\d+/.exec(r.out + r.err)?.[0];
  }, () => {
  });
  if (id === "claude") {
    const r = await run(p, ["auth", "status"], { ms: 4e4 });
    try {
      const j = JSON.parse(r.out);
      s.signedIn = !!j.loggedIn && j.authMethod === "claude.ai";
      if (j.loggedIn && !s.signedIn) s.problem = "Claude Code is signed in with an API key, not with your Claude account.";
      if (s.signedIn) s.account = j.subscriptionType ? `Claude ${j.subscriptionType}` : void 0;
    } catch {
      s.problem = r.timedOut ? "Claude Code did not answer. Check again." : `Claude Code did not say whether it is signed in. "${short(r.err || r.out, 160)}"`;
    }
  } else if (id === "codex") {
    codexStamp = authStamp();
    const r = await run(p, ["login", "status"], { ms: 4e4 });
    const t = r.out + r.err;
    s.signedIn = /logged in using chatgpt/i.test(t);
    if (!s.signedIn && /logged in/i.test(t) && !/not logged in/i.test(t)) s.problem = "Codex is signed in with an API key, not with your ChatGPT account.";
    if (r.timedOut) {
      s.signedIn = null;
      s.problem = "Codex did not answer. Check again.";
    }
  }
  await ver;
  if (s.version && known(id) && older(s.version, PKG[id].min)) {
    s.problem = `This ${runtimeOf(id).runtime} (${s.version}) is too old. Update it, then check again.`;
    return s;
  }
  const v = saved();
  s.connected = s.signedIn === true && !v.off?.[id] && (id !== "codex" || !!adapterScript());
  return s;
}
var reading = /* @__PURE__ */ new Map();
function refresh(id) {
  let r = reading.get(id);
  if (!r) {
    r = look(id).then((s) => {
      states[id] = s;
    }, (e) => {
      states[id] = { installed: true, signedIn: null, connected: false, problem: short(String(e.message ?? e)) };
    }).finally(() => {
      reading.delete(id);
    });
    reading.set(id, r);
  }
  return r;
}
var authStamp = () => {
  try {
    return (0, import_node_fs3.statSync)((0, import_node_path4.join)(process.env.CODEX_HOME || (0, import_node_path4.join)(HOME, ".codex"), "auth.json")).mtimeMs;
  } catch {
    return 0;
  }
};
var codexStamp = 0;
async function needChatGPT() {
  if (states.codex?.signedIn !== true || authStamp() !== codexStamp) await refresh("codex");
  if (states.codex?.signedIn !== true) throw new Told(`${states.codex?.problem ?? "Codex is not signed in with your ChatGPT account."} Nothing was sent. Press ${runtimeOf("codex").button} under AI Connections.`);
}
function runtimeStates(again) {
  for (const r of RUNTIMES) if (!r.blocked && (again || !states[r.id])) void refresh(r.id);
  return Object.fromEntries(RUNTIMES.map((r) => [r.id, { ...states[r.id] ?? { installed: false, signedIn: null, connected: false }, ...reading.has(r.id) ? { checking: true } : {} }]));
}
function codexMissing() {
  const p = which("codex"), modules = (0, import_node_path4.join)(ownDir(), "node_modules");
  return !p || p.startsWith(modules) && !(0, import_node_fs3.existsSync)((0, import_node_path4.join)(modules, "@openai", `codex-${process.platform}-${process.arch}`));
}
async function npmInstall(spec, c, scripts) {
  const nodeDir = (0, import_node_path4.dirname)(process.execPath);
  const cli = [(0, import_node_path4.join)(nodeDir, "node_modules", "npm", "bin", "npm-cli.js"), (0, import_node_path4.join)(nodeDir, "..", "lib", "node_modules", "npm", "bin", "npm-cli.js")].find(import_node_fs3.existsSync);
  if (!cli) throw new Told("npm was not found next to Node.js. Install Node.js again from nodejs.org.");
  const dir = ownDir();
  (0, import_node_fs3.mkdirSync)(dir, { recursive: true });
  if (!(0, import_node_fs3.existsSync)((0, import_node_path4.join)(dir, "package.json"))) (0, import_node_fs3.writeFileSync)((0, import_node_path4.join)(dir, "package.json"), '{"private":true}');
  c.detail("Downloading. The first time can take a few minutes.");
  const holds = [PKG.codex.pkg, PKG.claude.pkg].some((p) => (0, import_node_fs3.existsSync)((0, import_node_path4.join)(dir, "node_modules", p)));
  const r = await run(process.execPath, [cli, "install", "--no-audit", "--no-fund", "--save-exact", `--before=${NPM_BEFORE}`, ...scripts ? [] : ["--ignore-scripts", ...holds ? [] : ["--omit=optional"]], spec], { cwd: dir, ms: 15 * 6e4, signal: c.signal });
  if (r.code !== 0) throw new Told(`The download did not finish. Check the internet connection and try again. "${short(r.err.split("\n").find((l) => /npm (error|ERR)/i.test(l)) ?? r.err, 220)}"`);
}
var installCodex = (c) => npmInstall(`${PKG.codex.pkg}@${PKG.codex.version}`, c, true);
function connectRuntime(id) {
  const r = runtimeOf(id);
  if (!r) throw new Told("Unknown account.");
  if (r.blocked || !known(id) && id !== "mistral") throw new Told(r.blocked ?? "This account cannot be connected yet.");
  const pin = known(id) ? PKG[id] : void 0;
  return startJob([
    ["find", `Find ${r.runtime}`, async () => {
      await refresh(id);
      const s = states[id];
      return s.installed ? `found ${s.version ?? ""}`.trim() : "not installed yet";
    }],
    ["install", `Install ${r.runtime} if needed`, async (c) => {
      const s = states[id];
      const did = [];
      if (!pin) {
        if (!s.installed) {
          await vibeInstall(c);
          did.push("installed");
          await refresh(id);
        }
        return did.join(", ") || "already there";
      }
      if (!s.installed || id === "codex" && codexMissing()) {
        await npmInstall(`${pin.pkg}@${pin.version}`, c, true);
        did.push("installed");
      } else if (s.version && older(s.version, pin.min)) throw new Told(s.problem ?? "Too old.");
      if (id === "codex" && !adapterScript()) {
        await npmInstall(`${CODEX_ACP.pkg}@${CODEX_ACP.version}`, c, false);
        did.push("connection added");
      }
      if (did.length) await refresh(id);
      return did.join(", ") || "already there";
    }],
    ["login", `Sign in to your ${r.account}`, async (c) => {
      if (states[id].signedIn) return "already signed in";
      c.detail("Finish the sign-in in your browser.");
      if (id === "mistral") {
        await vibeLogin(c);
        if (c.signal.aborted) return;
        await refresh(id);
        if (!states[id].signedIn) throw new Told(states[id].problem ?? "The sign-in was not finished. Try again.");
        return "signed in";
      }
      const p = which(id);
      if (!p) throw new Told(`${r.runtime} was installed but cannot be found.`);
      const x = await run(p, id === "claude" ? ["auth", "login", "--claudeai"] : ["login"], { ms: 10 * 6e4, signal: c.signal, onLine: (l) => {
        const u = /https:\/\/\S+/.exec(l)?.[0];
        if (u) c.url(u);
      } });
      if (c.signal.aborted) return;
      await refresh(id);
      if (!states[id].signedIn) throw new Told(x.timedOut ? "The sign-in was not finished within 10 minutes. Try again." : states[id].problem ?? `The sign-in was not finished. Try again. "${short(x.err || x.out, 200)}"`);
      return "signed in";
    }],
    ["verify", "Check the connection and the Nextra tools", async (c) => {
      const m = await probe(id, c.signal);
      remember(id, true);
      const s = states[id];
      s.signedIn = true;
      s.connected = true;
      s.problem = void 0;
      return m.models.length ? `${m.models.length} models available` : "works";
    }]
  ]);
}
async function probe(id, signal, servers = facts.servers) {
  const dir = tempDir("nextra-probe-");
  try {
    const s = await AcpSession.open(id, dir, servers, signal);
    const m = { models: seeing(s), default: s.defaultModel };
    noteModels(id, s);
    s.close();
    return m;
  } catch (e) {
    const s = states[id];
    if (s) {
      s.connected = false;
      s.problem = e.message;
    }
    throw e;
  } finally {
    void dropDir(dir);
  }
}
async function runtimeModels(id) {
  const m = models.get(id);
  if (m && Date.now() - m.at < FRESH) return { models: m.models, default: m.default };
  return probe(id, void 0, m ? [] : facts.servers);
}
function disconnectRuntime(id) {
  remember(id, false);
  const s = states[id];
  if (s) s.connected = false;
  models.delete(id);
}

// packages/connect/service/apps.ts
var states2 = {};
var reading2 = /* @__PURE__ */ new Set();
var name = () => facts.servers[0]?.name ?? "nextra";
var repo = () => `nextra-studio/${name()}`;
var isDir = (p) => {
  try {
    return (0, import_node_fs4.statSync)(p).isDirectory();
  } catch {
    return false;
  }
};
function skillsRoot() {
  const d = facts.pluginDir;
  if (!d) return void 0;
  if (isDir((0, import_node_path5.join)(d, "skills"))) return (0, import_node_path5.join)(d, "skills");
  return (0, import_node_fs4.existsSync)((0, import_node_path5.join)(d, name(), "SKILL.md")) || (0, import_node_fs4.existsSync)((0, import_node_path5.join)(d, "SKILL.md")) ? d : void 0;
}
function skills() {
  const r = skillsRoot();
  if (!r) return [];
  const many = (0, import_node_fs4.readdirSync)(r).filter((n) => (0, import_node_fs4.existsSync)((0, import_node_path5.join)(r, n, "SKILL.md"))).map((n) => [n, (0, import_node_path5.join)(r, n)]);
  return many.length || !(0, import_node_fs4.existsSync)((0, import_node_path5.join)(r, "SKILL.md")) ? many : [[name(), r]];
}
var skillFile = () => {
  const r = skillsRoot();
  const p = [r && (0, import_node_path5.join)(r, name(), "SKILL.md"), facts.pluginDir && (0, import_node_path5.join)(facts.pluginDir, "SKILL.md")].find((x) => x && (0, import_node_fs4.existsSync)(x));
  return p || void 0;
};
var VIBE = () => process.env.VIBE_HOME || (0, import_node_path5.join)(HOME, ".vibe");
var slash = (p) => p.replace(/\\/g, "/");
var GOOGLE = () => (0, import_node_path5.join)(HOME, ".gemini", "config");
function antigravity() {
  const local = process.env.LOCALAPPDATA || (0, import_node_path5.join)(HOME, "AppData", "Local");
  const apps = ["Antigravity.app", "Antigravity IDE.app"].flatMap((a) => [(0, import_node_path5.join)("/Applications", a), (0, import_node_path5.join)(HOME, "Applications", a)]);
  return !!which("agy") || [(0, import_node_path5.join)(local, "agy", "bin", "agy.exe"), (0, import_node_path5.join)(local, "Programs", "antigravity"), (0, import_node_path5.join)(local, "Programs", "Antigravity IDE"), ...process.platform === "darwin" ? apps : []].some((p) => (0, import_node_fs4.existsSync)(p));
}
var googleFile = () => (0, import_node_path5.join)(GOOGLE(), "mcp_config.json");
var googleConfig = () => serverList(googleFile(), "Antigravity");
function serverList(f, app) {
  const text = (0, import_node_fs4.existsSync)(f) ? (0, import_node_fs4.readFileSync)(f, "utf8").replace(/^\uFEFF/, "").trim() : "";
  let j;
  try {
    j = text ? JSON.parse(text) : {};
  } catch {
    j = null;
  }
  if (!j || typeof j !== "object" || Array.isArray(j) || j.mcpServers !== void 0 && (typeof j.mcpServers !== "object" || !j.mcpServers || Array.isArray(j.mcpServers)))
    throw new Told(`${app}'s connector file could not be read, so it was not changed. Repair ${f}, then press Connect again.`);
  return j;
}
var writeGoogle = () => writeServer(googleFile(), "Antigravity");
function writeServer(f, app) {
  const j = serverList(f, app), { disabled: _, ...old } = j.mcpServers?.[name()] ?? {};
  (0, import_node_fs4.mkdirSync)((0, import_node_path5.dirname)(f), { recursive: true });
  if ((0, import_node_fs4.existsSync)(f) && !(0, import_node_fs4.existsSync)(`${f}.before-nextra`)) (0, import_node_fs4.copyFileSync)(f, `${f}.before-nextra`);
  (0, import_node_fs4.writeFileSync)(f, JSON.stringify({ ...j, mcpServers: { ...j.mcpServers, [name()]: { ...old, command: process.platform === "darwin" && which("node") || "node", args: [slash(facts.bridge)] } } }, null, 2) + "\n");
}
function claudeDesktopFile() {
  if (process.platform === "darwin") {
    const d = (0, import_node_path5.join)(HOME, "Library", "Application Support", "Claude");
    return isDir(d) ? (0, import_node_path5.join)(d, "claude_desktop_config.json") : void 0;
  }
  const roaming = (0, import_node_path5.join)(process.env.APPDATA || (0, import_node_path5.join)(HOME, "AppData", "Roaming"), "Claude");
  const store = (0, import_node_path5.join)(process.env.LOCALAPPDATA || (0, import_node_path5.join)(HOME, "AppData", "Local"), "Packages");
  try {
    for (const n of (0, import_node_fs4.readdirSync)(store)) {
      const f = (0, import_node_path5.join)(store, n, "LocalCache", "Roaming", "Claude", "claude_desktop_config.json");
      if (n.startsWith("Claude_") && (0, import_node_fs4.existsSync)(f)) return f;
    }
  } catch {
  }
  return isDir(roaming) ? (0, import_node_path5.join)(roaming, "claude_desktop_config.json") : void 0;
}
var desktopEntry = () => {
  const f = claudeDesktopFile();
  try {
    return f ? serverList(f, "Claude").mcpServers?.[name()] : void 0;
  } catch {
    return void 0;
  }
};
function codexHas(toml, n, cached) {
  for (const part of toml.split(/^(?=\s*\[)/m)) {
    const m = /^\s*\[plugins\."([^"@]+)@([^"]+)"\]/.exec(part);
    if (m && m[1] === n && !/^\s*enabled\s*=\s*false/m.test(part) && cached(m[2])) return true;
  }
  return false;
}
function chatgptDesktop() {
  if (process.platform === "darwin") return ["ChatGPT.app", "Codex.app"].some((a) => (0, import_node_fs4.existsSync)((0, import_node_path5.join)("/Applications", a)) || (0, import_node_fs4.existsSync)((0, import_node_path5.join)(HOME, "Applications", a)));
  const store = (0, import_node_path5.join)(process.env.LOCALAPPDATA || (0, import_node_path5.join)(HOME, "AppData", "Local"), "Packages");
  try {
    return (0, import_node_fs4.readdirSync)(store).some((n) => n.startsWith("OpenAI.Codex_"));
  } catch {
    return false;
  }
}
function vibeDesktop() {
  if (process.platform === "darwin") return ["Vibe.app", "Le Chat.app"].some((a) => (0, import_node_fs4.existsSync)((0, import_node_path5.join)("/Applications", a)) || (0, import_node_fs4.existsSync)((0, import_node_path5.join)(HOME, "Applications", a)));
  return isDir((0, import_node_path5.join)(process.env.LOCALAPPDATA || (0, import_node_path5.join)(HOME, "AppData", "Local"), "Programs", "le-chat-desktop"));
}
async function listed(id) {
  if (id === "mistral") {
    if (!which("vibe") && !isDir(VIBE()) && !vibeDesktop()) return void 0;
    try {
      return new RegExp(`^\\s*name\\s*=\\s*"${name()}"`, "m").test((0, import_node_fs4.readFileSync)((0, import_node_path5.join)(VIBE(), "config.toml"), "utf8"));
    } catch {
      return false;
    }
  }
  if (id === "google") {
    if (!antigravity()) return void 0;
    const e = googleConfig().mcpServers?.[name()];
    return !!e && !e.disabled;
  }
  const p = which(id === "openai" ? "codex" : "claude");
  if (id === "anthropic" && !p && claudeDesktopFile()) return !!desktopEntry();
  if (!p && !(id === "openai" && chatgptDesktop())) return void 0;
  if (id === "openai") {
    const home2 = process.env.CODEX_HOME || (0, import_node_path5.join)(HOME, ".codex");
    let toml = "";
    try {
      toml = (0, import_node_fs4.readFileSync)((0, import_node_path5.join)(home2, "config.toml"), "utf8");
    } catch {
      return false;
    }
    return codexHas(toml, name(), (market) => isDir((0, import_node_path5.join)(home2, "plugins", "cache", market, name())));
  }
  const r = await run(p, ["plugin", "list", "--json"], { ms: 45e3 });
  if (r.timedOut) throw new Told("The app did not answer in time. Check again.");
  if (r.code !== 0) {
    const why = short(r.err || r.out, 160);
    throw new Told(`The app could not list its plugins.${why ? ` "${why}"` : " Check again."}`);
  }
  const j = JSON.parse(r.out.slice(Math.max(0, r.out.search(/[[{]/))));
  const all = Array.isArray(j) ? j : j.installed ?? j.plugins ?? [];
  return all.some((x) => {
    const n = String(x.id ?? x.pluginId ?? x.name ?? "");
    return (n === name() || n.startsWith(`${name()}@`)) && x.enabled !== false && x.installed !== false;
  });
}
async function look2(id) {
  if (reading2.has(id)) return;
  reading2.add(id);
  try {
    let c = await listed(id);
    if (c && id === "anthropic" && claudeDesktopFile() && !desktopEntry()) c = false;
    const at = c ? configured(id) : void 0;
    states2[id] = c === void 0 ? { installed: false, connected: false } : at && !(0, import_node_fs4.existsSync)(at) ? { installed: true, connected: false, problem: "Nextra here needs an update: press Connect." } : { installed: true, connected: c };
  } catch (e) {
    states2[id] = { installed: true, connected: null, problem: short(e.message, 240) };
  } finally {
    reading2.delete(id);
  }
}
function appStates(again) {
  for (const a of APPS) if (again || !states2[a.id]) void look2(a.id);
  return Object.fromEntries(APPS.map((a) => [a.id, { ...states2[a.id] ?? { installed: false, connected: null }, ...reading2.has(a.id) ? { checking: true } : {} }]));
}
var WHERE = {
  openai: "The Codex part of ChatGPT desktop was not found on this computer. Install ChatGPT desktop with Codex, then try again.",
  anthropic: "Claude was not found on this computer. Install Claude desktop from claude.ai/download, then try again.",
  google: "Antigravity was not found on this computer. Install it from antigravity.google, then try again.",
  mistral: "Mistral Vibe was not found on this computer. Install it, then try again."
};
function source() {
  for (const d of [facts.pluginDir && (0, import_node_path5.join)(facts.pluginDir, "..", "..")]) if (d && (0, import_node_fs4.existsSync)((0, import_node_path5.join)(d, ".claude-plugin", "marketplace.json")) && (0, import_node_fs4.existsSync)((0, import_node_path5.join)(d, ".agents", "plugins", "marketplace.json"))) return d;
  return ownMarket() ?? repo();
}
function hasGit() {
  const g = which("git");
  return !!g && (process.platform !== "darwin" || g !== "/usr/bin/git" || ["/Library/Developer/CommandLineTools/usr/bin/git", "/Applications/Xcode.app"].some((p) => (0, import_node_fs4.existsSync)(p)));
}
function ownMarket() {
  const from = facts.pluginDir, n = name();
  if (!facts.dataDir || !from || ![".claude-plugin", ".codex-plugin"].every((k) => (0, import_node_fs4.existsSync)((0, import_node_path5.join)(from, k, "plugin.json")))) return void 0;
  const d = (0, import_node_path5.join)(facts.dataDir, "marketplace");
  if (hasGit() && !(0, import_node_fs4.existsSync)(d)) return void 0;
  const put = (f, o) => {
    (0, import_node_fs4.mkdirSync)((0, import_node_path5.dirname)(f), { recursive: true });
    (0, import_node_fs4.writeFileSync)(f, JSON.stringify(o, null, 2) + "\n");
  };
  (0, import_node_fs4.cpSync)(from, (0, import_node_path5.join)(d, "plugin"), { recursive: true });
  put((0, import_node_path5.join)(d, ".claude-plugin", "marketplace.json"), { name: n, owner: { name: "Nextra" }, plugins: [{ name: n, source: "./plugin", version: wanted(".claude-plugin") }] });
  put((0, import_node_path5.join)(d, ".agents", "plugins", "marketplace.json"), { name: n, plugins: [{ name: n, source: { source: "local", path: "./plugin" }, policy: { installation: "AVAILABLE", authentication: "ON_INSTALL" }, category: "Design" }] });
  return d;
}
function copySkills(to) {
  const all = skills();
  if (!all.length) throw new Told(`The Nextra tools were added, but the skill is not part of this installation. Reinstall ${facts.product}, then press Connect again.`);
  for (const [n, from] of all) (0, import_node_fs4.cpSync)(from, (0, import_node_path5.join)(to, n), { recursive: true });
}
var filesIn = (d) => (0, import_node_fs4.readdirSync)(d, { withFileTypes: true }).flatMap((e) => e.isDirectory() ? filesIn((0, import_node_path5.join)(d, e.name)) : [(0, import_node_path5.join)(d, e.name)]);
function sameSkills(to) {
  const all = skills();
  return all.length > 0 && all.every(([n, from]) => filesIn(from).every((f) => {
    try {
      return (0, import_node_fs4.readFileSync)(f).equals((0, import_node_fs4.readFileSync)((0, import_node_path5.join)(to, n, (0, import_node_path5.relative)(from, f))));
    } catch {
      return false;
    }
  }));
}
var readJson = (p) => {
  try {
    return JSON.parse((0, import_node_fs4.readFileSync)(p, "utf8"));
  } catch {
    return void 0;
  }
};
var older2 = (a, b) => a.localeCompare(b, void 0, { numeric: true }) < 0;
var CODEX = () => process.env.CODEX_HOME || (0, import_node_path5.join)(HOME, ".codex");
var CLAUDE = () => process.env.CLAUDE_CONFIG_DIR || (0, import_node_path5.join)(HOME, ".claude");
var wanted = (kind) => String(facts.pluginDir && readJson((0, import_node_path5.join)(facts.pluginDir, kind, "plugin.json"))?.version || facts.version || "");
var vibeBlock = (toml) => toml.split(/^(?=[ \t]*\[)/m).find((p) => /^[ \t]*\[\[mcp_servers\]\]/.test(p) && new RegExp(`^[ 	]*name[ 	]*=[ 	]*"${name()}"`, "m").test(p));
function configured(id) {
  if (id === "google") {
    try {
      return googleConfig().mcpServers?.[name()]?.args?.[0];
    } catch {
      return void 0;
    }
  }
  if (id === "anthropic") return desktopEntry()?.args?.[0];
  if (id !== "mistral") return void 0;
  let toml = "";
  try {
    toml = (0, import_node_fs4.readFileSync)((0, import_node_path5.join)(VIBE(), "config.toml"), "utf8");
  } catch {
    return void 0;
  }
  const m = /^[ \t]*args[ \t]*=[ \t]*\[[ \t]*("(?:\\.|[^"\\])*"|'[^']*')/m.exec(vibeBlock(toml) ?? "")?.[1];
  if (!m) return void 0;
  if (m.startsWith("'")) return m.slice(1, -1);
  try {
    return JSON.parse(m);
  } catch {
    return void 0;
  }
}
var elsewhere = (id) => {
  const c = configured(id);
  return !!c && !!facts.bridge && slash(c).toLowerCase() !== slash(facts.bridge).toLowerCase();
};
function refresher(id, cli) {
  const n = name(), ours = `${n}@${n}`;
  const result = (now, want) => older2(now, want) ? `version ${now} is installed; ${want} is not available from the plugin's source yet` : "updated";
  if (id === "anthropic") {
    const installed = () => {
      const have = readJson((0, import_node_path5.join)(CLAUDE(), "plugins", "installed_plugins.json"))?.plugins?.[ours];
      return String((Array.isArray(have) ? have.find((x) => x.scope === "user") ?? have[0] : have)?.version ?? "");
    };
    const want = wanted(".claude-plugin");
    if (!installed() || !older2(installed(), want)) return void 0;
    return async () => {
      const src = source(), known3 = readJson((0, import_node_path5.join)(CLAUDE(), "plugins", "known_marketplaces.json"))?.[n]?.source?.path;
      if (known3 && (!(0, import_node_fs4.existsSync)(known3) || src !== repo() && (0, import_node_path5.resolve)(known3) !== (0, import_node_path5.resolve)(src))) {
        await cli(["plugin", "marketplace", "remove", n]);
        await cli(["plugin", "marketplace", "add", src]);
        await cli(["plugin", "install", ours, "--scope", "user"]);
      } else {
        await cli(["plugin", "marketplace", "update", n]);
        await cli(["plugin", "update", ours, "--scope", "user"]);
      }
      return result(installed(), want);
    };
  }
  if (id === "openai") {
    const installed = () => {
      try {
        return (0, import_node_fs4.readdirSync)((0, import_node_path5.join)(CODEX(), "plugins", "cache", n, n)).filter((v) => /^\d+\.\d+/.test(v)).sort((a, b) => older2(a, b) ? -1 : 1).pop() ?? "";
      } catch {
        return "";
      }
    };
    const want = wanted(".codex-plugin");
    if (!installed() || !older2(installed(), want)) return void 0;
    return async () => {
      const src = source();
      let toml = "";
      try {
        toml = (0, import_node_fs4.readFileSync)((0, import_node_path5.join)(CODEX(), "config.toml"), "utf8");
      } catch {
      }
      if (src === repo() && new RegExp(`^\\[marketplaces\\.(?:${n}|"${n}")\\][^\\[]*?^source_type[ \\t]*=[ \\t]*"git"`, "m").test(toml)) {
        await cli(["plugin", "marketplace", "upgrade", n]);
        await cli(["plugin", "add", ours]);
      } else {
        await cli(["plugin", "marketplace", "remove", n], /not (found|configured|added)/i);
        try {
          await cli(["plugin", "marketplace", "add", src]);
          await cli(["plugin", "add", ours]);
        } catch (e) {
          throw new Told(`The old Nextra plugin was removed, but the new one could not be added. Check the internet connection, then press Connect again. ${e.message}`);
        }
      }
      return result(installed(), want);
    };
  }
  const to = (0, import_node_path5.join)(id === "google" ? GOOGLE() : VIBE(), "skills");
  const moved = elsewhere(id);
  if (!moved && (!skills().length || sameSkills(to))) return void 0;
  return async () => {
    if (moved && id === "google") writeGoogle();
    else if (moved) {
      const f = (0, import_node_path5.join)(VIBE(), "config.toml"), old = (0, import_node_fs4.readFileSync)(f, "utf8"), block = vibeBlock(old);
      (0, import_node_fs4.copyFileSync)(f, `${f}.before-nextra`);
      (0, import_node_fs4.writeFileSync)(f, old.replace(block, () => block.replace(/^([ \t]*args[ \t]*=[ \t]*\[[ \t]*)("(?:\\.|[^"\\])*"|'[^']*')/m, (_, a) => a + JSON.stringify(slash(facts.bridge)))));
    }
    copySkills(to);
    return "updated";
  };
}
function vibeToml(old, n, bridge) {
  const flat = old.replace(/"""[\s\S]*?"""|'''[\s\S]*?'''|"(?:\\.|[^"\\\n])*"|'[^'\n]*'|#[^\n]*/g, (m) => (m[0] === "#" ? " " : "x").repeat(m.length));
  const at = (r, s, i) => {
    r.lastIndex = i;
    return r.exec(s)?.[0];
  };
  let t = old, depth = 0;
  for (let i = old.startsWith("\uFEFF") ? 1 : 0, start2 = true; i < flat.length; i++) {
    if (start2 && !depth) {
      if (at(/[ \t]*\[/y, flat, i)) break;
      const key = at(/[ \t]*(?:mcp_servers|"mcp_servers"|'mcp_servers')[ \t]*=[ \t]*/y, old, i);
      if (key) {
        const empty = at(/\[\s*\]/y, flat, i + key.length);
        if (!empty) throw new Told(`Mistral Vibe's config.toml already lists connectors as "mcp_servers = [...]", which Nextra cannot add to without breaking the file, so it was not changed. Turn them into [[mcp_servers]] entries, then try again.`);
        const end = i + key.length + empty.length;
        t = old.slice(0, i) + old.slice(end + (at(/[^\n]*\n?/y, old, end)?.length ?? 0));
        break;
      }
    }
    if (flat[i] === "[" || flat[i] === "{") depth++;
    else if (flat[i] === "]" || flat[i] === "}") depth--;
    start2 = flat[i] === "\n";
  }
  return `${t}${t && !t.endsWith("\n") ? "\n" : ""}
[[mcp_servers]]
name = "${n}"
transport = "stdio"
command = "node"
args = [${JSON.stringify(slash(bridge))}]
`;
}
function appConnect(id) {
  const app = APPS.find((a) => a.id === id);
  if (!app) throw new Told("Unknown app.");
  const cli = async (args, again = /already/i) => {
    const p = which(id === "openai" ? "codex" : "claude");
    let r = await run(p, args, { ms: 5 * 6e4 });
    if (r.code !== 0 && /access is denied|EPERM|EBUSY|os error (5|32)\b/i.test(r.out + r.err)) {
      await new Promise((s) => setTimeout(s, 2e3));
      r = await run(p, args, { ms: 5 * 6e4 });
    }
    if (r.code !== 0 && !again.test(r.out + r.err)) throw new Told(`${app.target} did not accept the plugin. "${short(r.err || r.out, 240)}"`);
  };
  const n = name();
  const install = {
    anthropic: async () => {
      const code = !!which("claude"), file = claudeDesktopFile();
      if (code) {
        await cli(["plugin", "marketplace", "add", source()]);
        await cli(["plugin", "install", `${n}@${n}`, "--scope", "user"]);
      }
      if (file) writeServer(file, "Claude");
      return code && file ? "plugin installed, tools added to Claude desktop" : code ? "plugin installed" : "tools added to Claude desktop";
    },
    openai: async () => {
      (0, import_node_fs4.mkdirSync)(CODEX(), { recursive: true });
      await cli(["plugin", "marketplace", "add", source()]);
      await cli(["plugin", "add", `${n}@${n}`]);
      return "plugin installed";
    },
    google: async () => {
      writeGoogle();
      copySkills((0, import_node_path5.join)(GOOGLE(), "skills"));
      return "tools and skills added";
    },
    mistral: async () => {
      const f = (0, import_node_path5.join)(VIBE(), "config.toml");
      (0, import_node_fs4.mkdirSync)(VIBE(), { recursive: true });
      const old = (0, import_node_fs4.existsSync)(f) ? (0, import_node_fs4.readFileSync)(f, "utf8") : "";
      const next2 = vibeToml(old, n, facts.bridge);
      if (old) (0, import_node_fs4.copyFileSync)(f, `${f}.before-nextra`);
      (0, import_node_fs4.writeFileSync)(f, next2);
      copySkills((0, import_node_path5.join)(VIBE(), "skills"));
      return "tools and skills added";
    }
  };
  let had = false;
  const steps = [
    ["find", `Find ${app.target}`, async () => {
      const c = await listed(id);
      if (c === void 0) throw new Told(WHERE[id]);
      had = c;
      return c ? "Nextra is already there" : "found";
    }],
    ["install", "Add Nextra", async (c) => {
      if (id === "openai" && codexMissing()) await installCodex(c);
      if (had) {
        const file = id === "anthropic" ? claudeDesktopFile() : void 0;
        const added = !!file && !desktopEntry();
        if (file && (added || elsewhere(id))) writeServer(file, "Claude");
        const update = refresher(id, cli);
        if (update) {
          c.detail("Updating. This can take a minute.");
          return update();
        }
        if (added) return "tools added to Claude desktop";
        if ((id === "google" || id === "mistral") && !skills().length) copySkills("");
        return "already added";
      }
      c.detail("This can take a minute.");
      return install[id]();
    }],
    ["tools", "Check the Nextra tools", async () => (await appTest()).text],
    ["verify", `Check in ${app.target}`, async () => {
      await look2(id);
      if (!states2[id]?.connected) throw new Told(states2[id]?.problem ?? `${app.target} does not list Nextra yet. Restart it and check again.`);
      const left = { openai: "Restart ChatGPT desktop and start a new chat.", anthropic: claudeDesktopFile() ? process.platform === "darwin" ? "Quit Claude completely (Cmd+Q) and open it again." : "Quit Claude completely (its icon by the clock, Quit) and open it again." : "Start a new chat in Claude Code.", google: "Restart Antigravity and start a new chat.", mistral: vibeDesktop() ? "Start a new Vibe session. In the Vibe desktop app, also switch on local MCP servers in the Vibe Work settings." : "Start a new Vibe session." }[id];
      states2[id].step = left;
      return left;
    }]
  ];
  return startJob(steps);
}
async function appTest() {
  if (!facts.bridge || !(0, import_node_fs4.existsSync)(facts.bridge)) throw new Told(`The ${facts.product} tools were not found. Reinstall ${facts.product}.`);
  const m = await Mcp.open({ name: name(), command: "node", args: [facts.bridge], env: facts.servers[0]?.env }, accountEnv(), 3e4);
  try {
    const tools = m.tools.map((t) => t.name);
    if (!tools.length) throw new Told("The Nextra tools started but offered no tool.");
    return { text: `${tools.length} tools answer: ${tools.join(", ")}`, tools };
  } finally {
    m.close();
  }
}
function universal(what) {
  const b = slash(facts.bridge), n = name();
  switch (what) {
    case "json":
      return { text: JSON.stringify({ mcpServers: { [n]: { command: "node", args: [b] } } }, null, 2) };
    case "command":
      return { text: `node "${b}"` };
    case "instructions":
      return { text: `Use the ${facts.product} MCP server (${n}) to work on the file that is open in ${facts.host === "axisvm" ? "AxisVM" : "Rhino and Grasshopper"}. Start with memory {action:'list'}, then query. Query before you change something, check the result with query or view, and use undo when a change was wrong. Read the skill ${n} (SKILL.md) before the first change.` };
    case "skill": {
      const f = skillFile();
      if (!f) throw new Told("The skill is not part of this installation.");
      return { text: (0, import_node_fs4.readFileSync)(f, "utf8"), path: f };
    }
    case "plugin": {
      if (!facts.pluginDir || !isDir(facts.pluginDir)) throw new Told("The plugin package is not part of this installation.");
      return { path: facts.pluginDir };
    }
    default:
      throw new Told("Unknown item.");
  }
}

// packages/connect/service/chat.ts
var import_node_fs6 = require("node:fs");
var import_node_os2 = require("node:os");
var import_node_path7 = require("node:path");

// packages/connect/service/litellm.ts
var import_node_crypto3 = require("node:crypto");
var import_node_readline2 = require("node:readline");
var import_node_fs5 = require("node:fs");
var import_promises = require("node:fs/promises");
var import_node_path6 = require("node:path");
var VERSION = "1.114.2";
var UNTIL = "2026-12-20T00:00:00Z";
var PYTHON = "3.13";
var UV = "0.14.0";
var UV_FILE = {
  "win32-x64": ["uv-x86_64-pc-windows-msvc.zip", "4599e5fcab7f4eb1c1524c2ead0a95f825971b5d32015cdc22477193b4b7e27f"],
  "win32-arm64": ["uv-aarch64-pc-windows-msvc.zip", "8499027486706f43a068b484e8ff22cc2eafe84d9207da46de848832544ff404"],
  "darwin-arm64": ["uv-aarch64-apple-darwin.tar.gz", "9f29a3f22aff771cb5695eb5e3f77e359177e6d09ea0278b0aa3928ec6b63fb1"],
  "darwin-x64": ["uv-x86_64-apple-darwin.tar.gz", "07fdb9ee2c47f75a690aa112499a47795d16f4d4c6003e1fb039d129a7f75f45"]
};
var home = () => (0, import_node_path6.join)(WIN ? process.env.LOCALAPPDATA ?? (0, import_node_path6.join)(HOME, "AppData", "Local") : MAC ? (0, import_node_path6.join)(HOME, "Library", "Application Support") : (0, import_node_path6.join)(HOME, ".local", "share"), "NextraConnect");
var envDir = () => process.env.NEXTRA_LITELLM_ENV || (0, import_node_path6.join)(home(), `litellm-${VERSION}`);
var python = () => (0, import_node_path6.join)(envDir(), WIN ? "Scripts" : "bin", WIN ? "python.exe" : "python");
var ready = () => (0, import_node_fs5.existsSync)(python()) && (!!process.env.NEXTRA_LITELLM_ENV || (0, import_node_fs5.existsSync)((0, import_node_path6.join)(envDir(), "nextra-ok")));
var baseModel = (p, m) => {
  const x = m.trim();
  return x.startsWith(`${p.prefix}/`) ? x : `${p.prefix}/${x}`;
};
function checkUrl(raw) {
  let u;
  try {
    u = new URL(String(raw ?? "").trim());
  } catch {
    throw new Told("Give the address of the service, for example https://example.com/v1.");
  }
  const local = /^(localhost|\[::1\]|[\w-]+\.local|(127|10)(\.\d+){3}|192\.168(\.\d+){2}|172\.(1[6-9]|2\d|3[01])(\.\d+){2})$/.test(u.hostname);
  if (u.protocol !== "https:" && !(u.protocol === "http:" && local)) throw new Told("Use an https address, so that your key is not sent in the open.");
  if (u.username || u.password) throw new Told("Leave names and passwords out of the address.");
  return u.toString().replace(/\/+$/, "");
}
var proc;
var starting;
var installing = "";
var failed = "";
var QUIET = { LITELLM_MODE: "PRODUCTION", LITELLM_TELEMETRY_DISABLED: "true", LITELLM_LOCAL_MODEL_COST_MAP: "True", PYTHONUTF8: "1" };
var gateway = {
  idleMs: 15 * 6e4,
  /** how long a model list waits for the gateway's model info; after that it is simply not known */
  infoMs: 8e3,
  launch() {
    const dir = (0, import_node_path6.join)(home(), "run"), file = (0, import_node_path6.join)(dir, "gateway.py");
    (0, import_node_fs5.mkdirSync)(dir, { recursive: true });
    (0, import_node_fs5.writeFileSync)(file, `# The model gateway for bring-your-own-key: LiteLLM's library behind stdin / stdout, one JSON object per line. No web server and
# no port, so nothing else on this computer or network can reach it. A key comes with its request and is kept nowhere.
#   in : {"id", "key"?, "base"?, "body": {model, messages, tools?...}}  |  {"id", "cancel": true}
#        {"id", "info": [model, ...]}: which of these see pictures, where LiteLLM's model info says ({"info": {model: bool}})
#   out: {"ready": true}  |  {"id", "chunk": {...}} ...  {"id", "done": true}  |  {"id", "error": {"status", "message"}}
import json
import os
import sys
import threading

out, lock, live = sys.stdout.buffer, threading.Lock(), {}
sys.stdout = sys.stderr            # a library's print must not end up between the answers


def say(o):
    with lock:
        out.write((json.dumps(o, ensure_ascii=True, default=str) + "\\n").encode("ascii"))
        out.flush()


import litellm  # noqa: E402

litellm.drop_params = True
litellm.telemetry = False
litellm.suppress_debug_info = True


def work(i, body, key, base):
    try:
        kw = dict(body, stream=True, timeout=600, num_retries=0)
        if base:
            kw["api_base"] = base
        if key:
            kw["api_key"] = key
        for c in litellm.completion(**kw):
            if i not in live:
                return
            say({"id": i, "chunk": c.model_dump(exclude_none=True)})
        say({"id": i, "done": True})
    except Exception as e:
        say({"id": i, "error": {"status": getattr(e, "status_code", 500) or 500, "message": str(getattr(e, "message", e))[:2000]}})
    finally:
        live.pop(i, None)


# LiteLLM's DeepSeek adapter passes pictures on only to a model its own info marks as seeing, and drops them without a word
# for every other: there, "not marked" is "cannot see"
DROPS_PICTURES = ("deepseek/",)


def info(i, names):
    got = {}
    for n in names:
        try:
            v = litellm.supports_vision(n) if n.startswith(DROPS_PICTURES) else litellm.get_model_info(n).get("supports_vision")
            if isinstance(v, bool):
                got[n] = v
        except Exception:
            pass                        # a model LiteLLM does not know
    say({"id": i, "chunk": {"info": got}})
    say({"id": i, "done": True})


say({"ready": True})
for line in sys.stdin.buffer:
    try:
        m = json.loads(line)
    except ValueError:
        continue
    if m.get("cancel"):
        live.pop(m.get("id"), None)
    elif "info" in m:
        threading.Thread(target=info, args=(m["id"], m["info"]), daemon=True).start()
    elif "body" in m:
        live[m["id"]] = True
        threading.Thread(target=work, args=(m["id"], m["body"], m.get("key"), m.get("base")), daemon=True).start()
os._exit(0)
`);
    return { file: python(), args: ["-I", "-X", "utf8", file], dir };
  }
};
function boot() {
  killTree(proc);
  const how = gateway.launch();
  const env = accountEnv(QUIET);
  for (const k of Object.keys(env)) if (/^PYTHON(PATH|HOME)$/i.test(k)) delete env[k];
  const c = start(how.file, how.args, { env, cwd: how.dir });
  proc = c;
  let err = "", n = 1;
  c.stderr.setEncoding("utf8").on("data", (d) => {
    err = (err + d).slice(-6e3);
  });
  const open = /* @__PURE__ */ new Map();
  let dead = "", idle;
  const rest2 = () => {
    clearTimeout(idle);
    if (dead || open.size) return;
    idle = setTimeout(() => {
      dead = "The model gateway was stopped after a rest. Send the request again.";
      if (proc === c) {
        proc = void 0;
        starting = void 0;
      }
      killTree(c);
    }, gateway.idleMs).unref();
  };
  return new Promise((res, rej) => {
    const t = setTimeout(() => {
      killTree(c);
      rej(new Told("The model gateway did not start within 5 minutes. Try again when the computer is less busy."));
    }, 3e5);
    const gone = () => {
      clearTimeout(t);
      clearTimeout(idle);
      const m = `The model gateway stopped. Send the request again. "${short(err.trim().split("\n").pop() ?? "", 240)}"`;
      dead ||= m;
      if (proc === c) {
        proc = void 0;
        starting = void 0;
      }
      for (const w of open.values()) w.push({ dead: m });
      rej(new Told(m));
    };
    c.on("exit", gone);
    c.on("error", gone);
    const raw = (key, base) => async function* (body, signal) {
      const id = n++, queue = [];
      let wake = () => {
      };
      const push = (o) => {
        queue.push(o);
        wake();
      };
      const stop = () => {
        c.stdin.write(`${JSON.stringify({ id, cancel: true })}
`);
        push({ done: true });
      };
      if (dead) throw new Told(dead);
      clearTimeout(idle);
      open.set(id, { push });
      signal.addEventListener("abort", stop, { once: true });
      try {
        if (signal.aborted) throw new Told("Stopped.");
        const info = body.info;
        c.stdin.write(`${JSON.stringify(info ? { id, info } : { id, body, ...key ? { key } : {}, ...base ? { base } : {} })}
`);
        for (; ; ) {
          while (!queue.length) await new Promise((r) => {
            wake = r;
          });
          const o = queue.shift();
          if (signal.aborted) throw new Told("Stopped.");
          if (o.dead) throw new Told(o.dead);
          if (o.error) throw new GatewayError(o.error.status, o.error.message);
          if (o.done) return;
          yield o.chunk;
        }
      } finally {
        open.delete(id);
        signal.removeEventListener("abort", stop);
        rest2();
      }
    };
    (0, import_node_readline2.createInterface)({ input: c.stdout }).on("line", (l) => {
      let o;
      try {
        o = JSON.parse(l);
      } catch {
        return;
      }
      if (o.ready) {
        clearTimeout(t);
        rest2();
        res(raw);
      } else open.get(o.id)?.push(o);
    });
  });
}
async function getUv(c) {
  const own = (0, import_node_path6.join)(home(), "bin", WIN ? "uv.exe" : "uv");
  const p = which("uv") ?? ((0, import_node_fs5.existsSync)(own) ? own : void 0);
  if (p) return p;
  const f = UV_FILE[`${process.platform}-${process.arch}`];
  if (!f) throw new Told("Your own API key is not supported on this kind of computer yet.");
  c.detail("Downloading the installer.");
  const r = await fetch(`https://github.com/astral-sh/uv/releases/download/${UV}/${f[0]}`, { signal: c.signal });
  if (!r.ok) throw new Told(`The download did not finish (${r.status}). Try again.`);
  const b = Buffer.from(await r.arrayBuffer());
  if ((0, import_node_crypto3.createHash)("sha256").update(b).digest("hex") !== f[1]) throw new Told("The download was not what was expected, so it was not used. Try again later.");
  const tmp = (0, import_node_path6.join)(home(), "uv-unpack");
  (0, import_node_fs5.rmSync)(tmp, { recursive: true, force: true });
  (0, import_node_fs5.mkdirSync)(tmp, { recursive: true });
  (0, import_node_fs5.mkdirSync)((0, import_node_path6.join)(home(), "bin"), { recursive: true });
  (0, import_node_fs5.writeFileSync)((0, import_node_path6.join)(tmp, f[0]), b);
  const x = await run(WIN ? (0, import_node_path6.join)(process.env.SystemRoot ?? "C:\\Windows", "System32", "tar.exe") : "/usr/bin/tar", ["-xf", f[0]], { cwd: tmp, ms: 6e4 });
  const found = [tmp, ...(0, import_node_fs5.readdirSync)(tmp).map((n) => (0, import_node_path6.join)(tmp, n)).filter((d) => (0, import_node_fs5.statSync)(d).isDirectory())].map((d) => (0, import_node_path6.join)(d, WIN ? "uv.exe" : "uv")).find(import_node_fs5.existsSync);
  if (x.code !== 0 || !found) throw new Told(`The installer could not be unpacked. "${short(x.err)}"`);
  (0, import_node_fs5.copyFileSync)(found, own);
  if (!WIN) (0, import_node_fs5.chmodSync)(own, 493);
  (0, import_node_fs5.rmSync)(tmp, { recursive: true, force: true });
  return own;
}
function up() {
  if (!starting) {
    const p = boot().catch((e) => {
      if (starting === p) starting = void 0;
      throw e;
    });
    starting = p;
  }
  return starting;
}
function seesOf(m) {
  const c = m?.capabilities, ways = m?.architecture?.input_modalities ?? m?.input_modalities;
  if (Array.isArray(c)) return c.includes("vision");
  for (const v of [c?.image_input?.supported, c?.vision, m?.supports_image_in]) if (typeof v === "boolean") return v;
  return Array.isArray(ways) ? ways.includes("image") : void 0;
}
function listed2(j, prefer) {
  const time = (m) => Number(m.created) || Date.parse(m.created_at ?? m.modified_at ?? "") / 1e3 || 0;
  const all = (j?.data ?? j?.models ?? []).filter((m) => !m.supportedGenerationMethods || m.supportedGenerationMethods.includes("generateContent")).map((m) => ({ id: String(m.id ?? m.name).replace(/^models\//, ""), name: String(m.display_name ?? m.displayName ?? m.id ?? m.name).replace(/^models\//, ""), at: time(m), pictures: seesOf(m) })).filter((m) => !/embed|tts|whisper|transcri|image|audio|moderation|realtime|ocr|imagen|veo|dall|robotics|live|lyria|banana|sora|aqa/i.test(m.id)).sort((a, b) => b.at - a.at || b.id.localeCompare(a.id, void 0, { numeric: true }));
  const models2 = [...new Map(all.map((m) => [m.id, { id: m.id, name: m.name, ...m.pictures === void 0 ? {} : { pictures: m.pictures } }])).values()], steady = models2.filter((m) => !/preview|exp|beta/i.test(m.id));
  const own = prefer && [...steady, ...models2].filter((m) => prefer.test(m.id));
  return { models: models2, default: (own?.find((m) => /-latest$/.test(m.id)) ?? own?.[0] ?? steady[0] ?? models2[0])?.id };
}
function setAside() {
  const root = (0, import_node_path6.dirname)(envDir()), old = `${envDir()}.old-`;
  try {
    if ((0, import_node_fs5.existsSync)(envDir())) (0, import_node_fs5.renameSync)(envDir(), `${old}${Date.now()}`);
  } catch {
  }
  try {
    for (const n of (0, import_node_fs5.readdirSync)(root)) if ((0, import_node_path6.join)(root, n).startsWith(old)) void (0, import_promises.rm)((0, import_node_path6.join)(root, n), { recursive: true, force: true }).catch(() => {
    });
  } catch {
  }
}
var known2 = /* @__PURE__ */ new Map();
var refused = /* @__PURE__ */ new Set();
var listedAt = /* @__PURE__ */ new Map();
var whose = (p, baseUrl) => `${p.id} ${baseUrl?.trim() ?? ""}`;
var seeKey = (p, m, baseUrl) => `${whose(p, baseUrl)} ${baseModel(p, m)}`;
async function getJson(url, init, ms) {
  try {
    const r = await fetch(url, { ...init, signal: AbortSignal.timeout(ms), redirect: "error" });
    return r.ok ? await r.json() : void 0;
  } catch {
    return void 0;
  }
}
async function fromGateway(p, ids) {
  if (!ids.length || p.id === "ollama" || !ready()) return {};
  const limit = new AbortController();
  const ask = async () => {
    const chat = (await up())(void 0, "");
    let info = {};
    for await (const c of chat({ info: ids.map((id) => baseModel(p, id)) }, limit.signal)) if (c?.info) info = c.info;
    return Object.fromEntries(ids.flatMap((id) => {
      const v = info[baseModel(p, id)];
      return typeof v === "boolean" ? [[id, v]] : [];
    }));
  };
  let t;
  const late = new Promise((res) => {
    t = setTimeout(() => {
      limit.abort();
      res({});
    }, gateway.infoMs);
  });
  try {
    return await Promise.race([ask().catch(() => ({})), late]);
  } finally {
    clearTimeout(t);
  }
}
async function addSight(p, models2, headers, baseUrl) {
  const set = (m, v) => {
    if (v !== void 0) m.pictures = v;
  };
  if (p.id === "xai" && models2.length) {
    const j = await getJson("https://api.x.ai/v1/language-models", { headers }, 8e3);
    const by = new Map((j?.models ?? []).flatMap((x) => [x.id, ...x.aliases ?? []].map((n) => [n, x])));
    for (const m of models2) set(m, seesOf(by.get(m.id)));
  }
  if (p.id === "ollama") await Promise.all(models2.map(async (m) => set(m, seesOf(await getJson("http://127.0.0.1:11434/api/show", { method: "POST", body: JSON.stringify({ model: m.id }) }, 5e3)))));
  const info = await fromGateway(p, models2.filter((m) => m.pictures === void 0).map((m) => m.id));
  for (const m of models2) {
    set(m, info[m.id]);
    const k = seeKey(p, m.id, baseUrl);
    if (refused.has(k)) m.pictures = false;
    else if (m.pictures !== void 0) known2.set(k, m.pictures);
  }
}
var litellm = {
  /** true, false, or undefined when nobody says. The list is read at most once an hour for this */
  async sees(p, model, key, baseUrl) {
    const k = seeKey(p, model, baseUrl);
    const now = () => refused.has(k) ? false : known2.get(k);
    if (now() === void 0 && !(Date.now() - (listedAt.get(whose(p, baseUrl)) ?? 0) < 36e5)) await this.models(p.id, key, baseUrl).catch(() => {
    });
    if (now() !== void 0) return now();
    const v = (await fromGateway(p, [model]))[model];
    if (v !== void 0) known2.set(k, v);
    return v;
  },
  /** the provider refused a picture for this model: `models` says so from now on */
  refusedPictures(p, model, baseUrl) {
    refused.add(seeKey(p, model, baseUrl));
  },
  state() {
    return { engine: installing ? "installing" : ready() ? "ready" : failed ? "error" : "missing", detail: failed || void 0, job: installing || void 0 };
  },
  install() {
    if (installing) return installing;
    failed = "";
    let uv = "";
    const guard = (f) => async (c) => {
      try {
        return await f(c);
      } catch (e) {
        installing = "";
        failed = c.signal.aborted ? "" : short(e.message);
        throw e;
      }
    };
    const step = async (args, c) => {
      const r = await run(uv, args, { ms: 20 * 6e4, signal: c.signal, env: accountEnv({ UV_NO_CONFIG: "1", UV_NO_PROGRESS: "1" }) });
      if (r.code !== 0 && !c.signal.aborted) throw new Told(`The installation did not finish. Check the internet connection and try again. "${short(r.err.trim().split("\n").pop() ?? "", 240)}"`);
    };
    return installing = startJob([
      ["get", "Prepare the installer", guard(async (c) => {
        uv = await getUv(c);
      })],
      ["python", "Prepare a private Python", guard((c) => {
        c.detail("This can take a few minutes on a busy computer.");
        setAside();
        return step(["venv", "--clear", "--python", PYTHON, envDir()], c);
      })],
      ["litellm", "Install the model gateway (LiteLLM)", guard(async (c) => {
        c.detail("The first time can take a few minutes.");
        await step(["pip", "install", "--python", python(), "--compile-bytecode", "--exclude-newer", UNTIL, `litellm==${VERSION}`], c);
      })],
      ["check", "Check it", guard(async (c) => {
        const r = await run(python(), ["-I", "-c", "import litellm"], { ms: 18e4, signal: c.signal, env: accountEnv(QUIET) });
        if (r.code !== 0) throw new Told(`The gateway does not start. "${short(r.err)}"`);
        (0, import_node_fs5.writeFileSync)((0, import_node_path6.join)(envDir(), "nextra-ok"), VERSION);
        installing = "";
      })]
    ]);
  },
  running: () => !!starting,
  /** the running gateway, set for this provider, key and address */
  async ensure(p, key, baseUrl) {
    if (!p.noKey && !key && p.id !== "custom") throw new Told(`Save your ${p.label} key under AI Connections first.`);
    if (p.needsUrl) checkUrl(baseUrl);
    if (!ready()) throw new Told('The model gateway is not installed yet. Use "Save and test" under AI Connections, Advanced.');
    const base = p.needsUrl ? checkUrl(baseUrl) : p.id === "ollama" ? "http://127.0.0.1:11434" : "";
    secret(key);
    await up();
    const k = p.noKey ? void 0 : key || "none";
    return { chat: async function* (body, signal) {
      yield* (await up())(k, base)(body, signal);
    } };
  },
  async test(id, key, model, baseUrl) {
    const p = keyOf(id);
    if (!p) throw new Told("Choose a provider.");
    const m = model?.trim() || (await this.models(id, key, baseUrl)).default;
    if (!m) throw new Told("Type the name of a model.");
    const g = await this.ensure(p, key, baseUrl);
    const t0 = Date.now(), limit = AbortSignal.timeout(9e4);
    try {
      for await (const _ of g.chat({ model: baseModel(p, m), messages: [{ role: "user", content: "Reply with the single word OK." }], max_tokens: 400 }, limit)) {
      }
    } catch (e) {
      if (e instanceof GatewayError) throw new Told(problem(e.status, e.message));
      throw e instanceof Told && !limit.aborted ? e : new Told(`${p.label} did not answer in time. Try again.`);
    }
    return { text: `${p.label} works with ${m}.`, ms: Date.now() - t0, model: m };
  },
  /** the provider's own model list, read directly and newest first, and the model a new key starts with */
  async models(id, key, baseUrl) {
    const p = keyOf(id);
    if (!p) throw new Told("Choose a provider.");
    secret(key);
    if (ready() && (key || p.noKey || p.needsUrl)) void up().catch(() => {
    });
    const bearer = key ? { authorization: `Bearer ${key}` } : {};
    const at = {
      openai: ["https://api.openai.com/v1/models", bearer],
      anthropic: ["https://api.anthropic.com/v1/models?limit=100", { "x-api-key": key ?? "", "anthropic-version": "2023-06-01" }],
      gemini: ["https://generativelanguage.googleapis.com/v1beta/models?pageSize=200", { "x-goog-api-key": key ?? "" }],
      mistral: ["https://api.mistral.ai/v1/models", bearer],
      deepseek: ["https://api.deepseek.com/models", bearer],
      moonshot: ["https://api.moonshot.ai/v1/models", bearer],
      xai: ["https://api.x.ai/v1/models", bearer],
      openrouter: ["https://openrouter.ai/api/v1/models", bearer],
      ollama: ["http://127.0.0.1:11434/api/tags", {}],
      ...p.needsUrl && baseUrl ? { custom: [`${checkUrl(baseUrl)}/models`, bearer] } : {}
    };
    const q = at[id];
    if (!q || !key && !p.noKey && !p.needsUrl) return { models: [] };
    const none = (why) => new Told(`The model list of ${p.label} could not be read${why}. Type the name of a model.`);
    let j;
    try {
      const r = await fetch(q[0], { headers: q[1], signal: AbortSignal.timeout(15e3), redirect: "error" });
      if (!r.ok) throw r.status === 401 || r.status === 403 || /api.key.not.valid|invalid.api.key/i.test(await r.text().catch(() => "")) ? new Told(problem(401, "")) : none(` (${r.status})`);
      j = await r.json();
    } catch (e) {
      throw e instanceof Told ? e : none("");
    }
    const out = listed2(j, p.prefer);
    await addSight(p, out.models, q[1], baseUrl);
    listedAt.set(whose(p, baseUrl), Date.now());
    return out;
  }
};

// packages/connect/service/chat.ts
var limits = { idleMs: 20 * 6e4 };
var runs = /* @__PURE__ */ new Map();
var chats = /* @__PURE__ */ new Map();
var next = 1;
var MAX_FILES = 6;
var MAX_BYTES = 8 * 1024 * 1024;
function writeFiles(dir, files = []) {
  const out = [];
  for (const f of files.slice(0, MAX_FILES)) {
    const m = /^data:[^;,]*(?:;[^,]*)?;base64,([\s\S]+)$/.exec(f.data ?? "");
    if (!m) continue;
    const bytes = Buffer.from(m[1], "base64");
    if (!bytes.length || bytes.length > MAX_BYTES) continue;
    let name2 = (0, import_node_path7.basename)((f.name ?? "").replace(/\\/g, "/")).replace(/[^\p{L}\p{N}_.\- ]/gu, "_").trim().replace(/\.+$/, "").slice(-120);
    if (!name2 || name2.startsWith(".")) name2 = `file${out.length + 1}${name2}`;
    (0, import_node_fs6.mkdirSync)(dir, { recursive: true });
    let p = (0, import_node_path7.join)(dir, name2);
    for (let i = 2; (0, import_node_fs6.existsSync)(p); i++) p = (0, import_node_path7.join)(dir, `${i}_${name2}`);
    (0, import_node_fs6.writeFileSync)(p, bytes);
    out.push(p);
  }
  return out;
}
var PREFIX = "nextra-chat-";
function cleanOld() {
  try {
    for (const n of (0, import_node_fs6.readdirSync)((0, import_node_os2.tmpdir)())) if (n.startsWith(PREFIX) || n.startsWith("nextra-probe-")) {
      const p = (0, import_node_path7.join)((0, import_node_os2.tmpdir)(), n);
      const age = Date.now() - (0, import_node_fs6.statSync)(p).mtimeMs;
      try {
        if (age > 2 * 864e5) (0, import_node_fs6.rmSync)(p, { recursive: true, force: true });
        else if (age > 36e5 && !(0, import_node_fs6.readdirSync)(p).length) (0, import_node_fs6.rmdirSync)(p);
      } catch {
      }
    }
  } catch {
  }
}
function chatOf(id) {
  let c = chats.get(id);
  if (!c) {
    c = { dir: tempDir(PREFIX), past: [], active: /* @__PURE__ */ new Set(), files: [] };
    chats.set(id, c);
  }
  return c;
}
var list = (t, files) => files.length ? `${t}
${files.map((f) => `- ${f}`).join("\n")}

` : "";
var skillText = () => {
  try {
    return (universal("skill").text ?? "").replace(/^---[\s\S]*?\n---\s*/, "");
  } catch {
    return "";
  }
};
var inline = (files) => files.filter((f) => /\.(txt|csv|tsv|json|md|xml|ya?ml|log|py|cs)$/i.test(f)).map((f) => `--- ${(0, import_node_path7.basename)(f)}
${(0, import_node_fs6.readFileSync)(f, "utf8").slice(0, 4e4)}

`).join("");
var ROLE = () => `You are Nexiy, the assistant inside ${facts.host === "axisvm" ? "AxisVM" : "Rhino and Grasshopper"}. You work on the file the person has open, only through the ${facts.product} tools. Answer in the person's language, short and concrete. After a change say what was made, with sizes and units, and what to check. Never claim a change a tool did not confirm.`;
function startChat(a) {
  const servers = a.servers?.length ? a.servers : facts.servers;
  if (!servers.length) throw new Told(`The ${facts.product} tools are not available. Reinstall ${facts.product}.`);
  if (a.runtime !== "byok" && !runtimeOf(a.runtime)) throw new Told("Choose an account under AI Connections first.");
  const c = chatOf(String(a.chat || "default"));
  const run2 = { events: [], done: false, abort: new AbortController(), at: Date.now(), steer: new Steers() };
  const tools = /* @__PURE__ */ new Map();
  const id = `chat${next++}`;
  runs.set(id, run2);
  for (const [k, r] of runs) if (r.done && Date.now() - r.at > 36e5) runs.delete(k);
  const emit = (e) => {
    if (e.kind === "model") run2.model = e.text;
    if (e.kind === "tool" && e.id) tools.set(e.id, Date.now());
    if (e.kind === "result" && e.id && tools.has(e.id)) {
      e = { ...e, ms: Date.now() - tools.get(e.id) };
      tools.delete(e.id);
    }
    const l = run2.events[run2.events.length - 1];
    if (l && l.kind === e.kind && (e.kind === "text" || e.kind === "thinking")) l.text += e.text;
    else run2.events.push({ ...e });
  };
  const active = { abort: run2.abort, rt: a.runtime };
  c.active.add(active);
  clearTimeout(c.idle);
  (a.runtime === "byok" ? byok(a, c, servers, run2, emit) : account(a, c, servers, run2, emit)).then((final) => {
    run2.final = final;
  }, (e) => {
    run2.error = run2.abort.signal.aborted ? "Stopped." : short(e.message ?? String(e), 600);
  }).finally(() => {
    run2.steer.close();
    run2.done = true;
    run2.at = Date.now();
    c.active.delete(active);
    rest(c);
  });
  return id;
}
function rest(c) {
  clearTimeout(c.idle);
  if (c.gone || c.active.size || !c.acp) return;
  c.idle = setTimeout(() => {
    c.acp?.close();
    c.acp = void 0;
    c.slept = true;
  }, limits.idleMs).unref();
}
function still(c, run2) {
  if (c.gone || run2.abort.signal.aborted) throw new Told("Stopped.");
}
async function account(a, c, servers, run2, emit) {
  if (a.runtime === "codex") {
    try {
      await needChatGPT();
    } catch (e) {
      c.acp?.close();
      c.acp = void 0;
      throw e;
    }
    still(c, run2);
  }
  const signature = JSON.stringify([a.runtime, servers]);
  if (c.acp && (c.signature !== signature || c.acp.closed)) {
    c.acp.close();
    c.acp = void 0;
  }
  const fresh = !c.acp;
  if (!c.acp) {
    still(c, run2);
    (0, import_node_fs6.mkdirSync)(c.dir, { recursive: true });
    const opened = await AcpSession.open(a.runtime, c.dir, servers, run2.abort.signal);
    noteModels(a.runtime, opened);
    if (c.gone || run2.abort.signal.aborted) {
      opened.close();
      still(c, run2);
    }
    c.acp?.close();
    c.acp = opened;
    c.signature = signature;
  }
  const s = c.acp;
  await s.setModel(a.model ?? "");
  still(c, run2);
  if (s.model) emit({ kind: "model", text: s.model });
  const files = writeFiles((0, import_node_path7.join)(c.dir, "attached"), a.files);
  let earlier = fresh ? writeFiles((0, import_node_path7.join)(c.dir, "earlier"), a.earlier) : [];
  if (fresh && c.slept && !earlier.length) earlier = c.files.filter((f) => (0, import_node_fs6.existsSync)(f));
  c.slept = false;
  c.files.push(...files);
  const text = (fresh ? `${ROLE()}

${a.history?.trim() ? `Earlier in this chat (oldest first):
${a.history.trim()}

---
` : ""}` : "") + list("Files from earlier in this chat (open one only when the request refers to it):", earlier) + list("The person attached (read first):", files) + (a.runtime === "claude" ? "" : inline(files)) + a.prompt;
  return s.prompt(text, a.images ?? [], emit, run2.abort.signal, run2.steer);
}
var defaults = /* @__PURE__ */ new Map();
async function liveDefault(p, key, baseUrl) {
  const k = JSON.stringify([p.id, baseUrl?.trim() ?? ""]), had = defaults.get(k);
  if (had && Date.now() - had.at < 36e5) return had.id;
  const id = (await litellm.models(p.id, key, baseUrl)).default;
  if (!id) throw new Told(`Choose a ${p.label} model under AI Connections.`);
  defaults.set(k, { id, at: Date.now() });
  return id;
}
async function byok(a, c, servers, run2, emit) {
  const p = keyOf(a.provider ?? "");
  if (!p) throw new Told("Choose a provider for your own key under AI Connections.");
  if (!litellm.running()) emit({ kind: "notice", text: "Starting the model gateway. The first request takes longer." });
  const gate = await litellm.ensure(p, a.keys?.[p.id], a.baseUrl);
  still(c, run2);
  const model = a.model?.trim() || await liveDefault(p, a.keys?.[p.id], a.baseUrl);
  still(c, run2);
  emit({ kind: "model", text: model });
  const signature = `byok:${p.id}:${model}`;
  if (c.signature !== signature) {
    c.past = [];
    c.signature = signature;
  }
  const files = writeFiles((0, import_node_path7.join)(c.dir, "attached"), a.files);
  const prompt = (!c.past.length && a.history?.trim() ? `Earlier in this chat (oldest first):
${a.history.trim()}

---
` : "") + list("The person attached (full paths):", files) + inline(files) + a.prompt;
  const past = c.past;
  c.past = [];
  const key = a.keys?.[p.id];
  const r = await nativeTurn({ pictures: () => litellm.sees(p, model, key, a.baseUrl), refused: () => litellm.refusedPictures(p, model, a.baseUrl), chat: gate.chat, model: baseModel(p, model), system: `${ROLE()}

${skillText()}`, prompt, images: a.images ?? [], servers, past, emit, signal: run2.abort.signal, steer: run2.steer });
  c.past = r.messages;
  return r.final;
}
var pollChat = (id, n) => pollRun(runs.get(id), n);
function pollRun(r, n) {
  if (!r) return { events: [], done: true, error: "This request is no longer running." };
  const events = n !== void 0 && r.sent?.n === n ? r.sent.events : r.events.splice(0);
  if (n !== void 0) r.sent = { n, events };
  return { events, done: r.done && !r.events.length, final: r.final, error: r.error, model: r.model };
}
function steerChat(id, text, images) {
  const pics = Array.isArray(images) ? images.filter((x) => typeof x === "string") : [];
  const words = typeof text === "string" ? text.trim() : "";
  if (!words && !pics.length) throw new Told("There is nothing to add.");
  const r = runs.get(id);
  return { how: r && !r.done && !r.abort.signal.aborted && r.steer?.push({ text: words, images: pics }) ? "joined" : "ended" };
}
var cancelChat = (id) => {
  runs.get(id)?.abort.abort();
};
function resetChat(id) {
  const c = chats.get(id);
  if (!c) return;
  chats.delete(id);
  c.gone = true;
  clearTimeout(c.idle);
  for (const r of c.active) r.abort.abort();
  c.acp?.close();
  void dropDir(c.dir);
}
var resetAll = () => {
  for (const id of [...chats.keys()]) resetChat(id);
};
function dropRuntime(rt) {
  for (const c of chats.values()) {
    for (const r of c.active) if (r.rt === rt) r.abort.abort();
    if (c.signature?.startsWith(`["${rt}"`)) {
      c.acp?.close();
      c.acp = void 0;
    }
  }
}

// packages/connect/service/main.ts
var ops = {
  hello: (a) => {
    Object.assign(facts, a);
    cleanOld();
    return {};
  },
  status: (a) => ({ runtimes: runtimeStates(!!a.refresh), apps: appStates(!!a.refresh), byok: litellm.state(), node: { version: process.version } }),
  connect: (a) => ({ job: connectRuntime(a.runtime) }),
  job: (a) => jobState(a.job),
  "job.cancel": (a) => {
    cancelJob(a.job);
    return {};
  },
  disconnect: (a) => {
    disconnectRuntime(a.runtime);
    dropRuntime(a.runtime);
    return {};
  },
  models: (a) => a.runtime ? runtimeModels(a.runtime) : litellm.models(a.provider, a.keys?.[a.provider], a.baseUrl),
  "chat.start": (a) => ({ id: startChat(a) }),
  "chat.poll": (a) => pollChat(a.id, typeof a.n === "number" ? a.n : void 0),
  "chat.steer": (a) => steerChat(a.id, a.text, a.images),
  "chat.cancel": (a) => {
    cancelChat(a.id);
    return {};
  },
  "chat.reset": (a) => {
    resetChat(a.chat);
    return {};
  },
  "byok.install": () => ({ job: litellm.install() }),
  "byok.test": (a) => litellm.test(a.provider, a.keys?.[a.provider], a.model, a.baseUrl),
  "app.connect": (a) => ({ job: appConnect(a.app) }),
  "app.test": () => appTest(),
  universal: (a) => universal(a.what)
};
var reply = (o) => process.stdout.write(`${JSON.stringify(o)}
`);
async function handle(line) {
  let m;
  try {
    m = JSON.parse(line.replace(/^\uFEFF/, ""));
  } catch {
    return;
  }
  try {
    for (const k of Object.values(m.args?.keys ?? {})) secret(k);
    secretsOf(m.args?.servers);
    const f = Object.hasOwn(ops, m.op) ? ops[m.op] : void 0;
    if (!f) throw new Told(`This version does not know "${short(String(m.op), 40)}". Update ${facts.product}.`);
    reply({ id: m.id, ok: true, data: await f(m.args ?? {}) ?? {} });
  } catch (e) {
    reply({ id: m.id, ok: false, error: short(e.message ?? String(e), 600) });
  }
}
var leaving = false;
function leave() {
  if (leaving) return;
  leaving = true;
  setTimeout(() => process.exit(0), 2350);
  void shutdown(resetAll).finally(() => process.exit(0));
}
(0, import_node_readline3.createInterface)({ input: process.stdin }).on("line", (l) => {
  if (l.trim()) void handle(l);
}).on("close", leave);
process.on("SIGTERM", leave);
process.on("SIGINT", leave);
process.on("unhandledRejection", (e) => console.error("unhandled", short(String(e?.stack ?? e), 600)));
process.on("uncaughtException", (e) => console.error("uncaught", short(String(e?.stack ?? e), 600)));
