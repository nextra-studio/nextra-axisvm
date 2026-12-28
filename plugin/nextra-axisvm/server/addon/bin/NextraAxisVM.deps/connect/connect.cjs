// service/main.ts
var import_node_readline3 = require("node:readline");

// service/restart.ts
var import_node_fs2 = require("node:fs");
var import_node_path2 = require("node:path");

// service/util.ts
var import_node_child_process = require("node:child_process");
var import_node_fs = require("node:fs");
var import_node_path = require("node:path");
var import_node_os = require("node:os");
var WIN = process.platform === "win32";
var MAC = process.platform === "darwin";
var HOME = (0, import_node_os.homedir)();
var facts = { host: "", product: "Nextra", version: "", bridge: "", dataDir: "", servers: [] };
var Told = class extends Error {
  help;
  constructor(message, help) {
    super(message);
    this.help = help;
  }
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
function which(name3) {
  const names = WIN ? [`${name3}.exe`, `${name3}.cmd`] : [name3];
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
    const keep2 = (s, d) => (s + d).slice(-2e5);
    const feed2 = (d) => {
      if (o.onLine) {
        for (const x of d.split(/\r?\n/)) if (x.trim()) o.onLine(x.trim());
      }
    };
    p.stdout.setEncoding("utf8").on("data", (d) => {
      out = keep2(out, d);
      feed2(d);
    });
    p.stderr.setEncoding("utf8").on("data", (d) => {
      err = keep2(err, d);
      feed2(d);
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
        if (!job.abort.signal.aborted && e instanceof Told) job.help = e.help;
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
  return { steps: j.steps, done: j.done, ok: j.ok, error: j.error, help: j.help, url: j.url };
}
var cancelJob = (id) => jobs.get(id)?.abort.abort();

// service/restart.ts
var DESK = {
  openai: { name: "ChatGPT", in: String.raw`\\WindowsApps\\OpenAI\.(Codex|ChatGPT)(-Desktop)?_[^\\]+\\`, id: String.raw`^OpenAI\.(Codex|ChatGPT)`, mac: ["ChatGPT", "Codex"] },
  anthropic: { name: "Claude", in: String.raw`(\\WindowsApps\\Claude_[^\\]+|\\AppData\\Local\\AnthropicClaude)\\`, id: String.raw`^(Claude_[^!]+!|com\.squirrel\.AnthropicClaude)`, mac: ["Claude"] },
  google: { name: "Antigravity", in: String.raw`\\Programs\\antigravity\\`, id: String.raw`^electron\.app\.Antigravity$`, mac: ["Antigravity"] },
  mistral: { name: "Vibe", in: String.raw`\\Programs\\(le-chat-desktop|vibe)\\`, id: String.raw`^ai\.mistral\.(lechat|vibe)`, mac: ["Vibe", "Le Chat"] }
};
var macApp = (id) => DESK[id].mac.flatMap((n) => [(0, import_node_path2.join)("/Applications", `${n}.app`), (0, import_node_path2.join)(HOME, "Applications", `${n}.app`)]).find((p) => (0, import_node_fs2.existsSync)(p));
var q = (s) => `'${s.replace(/'/g, "''")}'`;
var shell = (0, import_node_path2.join)(process.env.SystemRoot ?? "C:\\Windows", "System32", "WindowsPowerShell", "v1.0", "powershell.exe");
var ps = async (script, signal) => {
  const r = await run(shell, ["-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", `$ErrorActionPreference='SilentlyContinue'; ${script}`], { ms: 45e3, signal });
  return r.out.trim();
};
var mine = (id) => `(Get-Process | Where-Object { $_.Path -match ${q(DESK[id].in)} })`;
async function close(id, signal) {
  const n = DESK[id].name;
  if (WIN) {
    const out = await ps(`$p=${mine(id)}; if(-not $p){'none';exit}; $p | ForEach-Object { [void]$_.CloseMainWindow() }; for($i=0;$i -lt 6 -and ${mine(id)};$i++){Start-Sleep -Milliseconds 500}; ${mine(id)} | Stop-Process -Force; for($i=0;$i -lt 10 -and ${mine(id)};$i++){Start-Sleep -Milliseconds 300}; if(${mine(id)}){'left'}else{'closed'}`, signal);
    if (/left/.test(out)) throw new Told(`${n} did not close. Close it yourself, then open it again.`);
    return /none/.test(out) ? "was not open" : "closed";
  }
  const app = macApp(id);
  if (!app) throw new Told(`${n} was not found. Quit it (Cmd+Q) and open it again yourself.`);
  const open2 = async () => (await run("/usr/bin/pgrep", ["-f", `^${app}/Contents/MacOS/`], { ms: 5e3 })).code === 0;
  if (!await open2()) return "was not open";
  await run("/usr/bin/osascript", ["-e", `tell application "${app}" to quit`], { ms: 15e3, signal });
  for (let i = 0; i < 20 && await open2(); i++) await new Promise((r) => setTimeout(r, 500));
  if (await open2()) throw new Told(`${n} did not close; it may be asking you something. Quit it (Cmd+Q), then open it again.`);
  return "closed";
}
var WAIT = 10 * 6e4;
var updating = (id) => `$a=Get-StartApps | Where-Object AppID -match ${q(DESK[id].id)} | Select-Object -First 1; if(-not $a){'busy';exit}; if($a.AppID -notmatch '^([^!]+)!'){'ready';exit}; $f=$Matches[1]; $k=Get-AppxPackage | Where-Object PackageFamilyName -eq $f; if(-not $k -or "$($k.Status)" -ne 'Ok'){'busy'}else{'ready'}`;
async function open(id, signal, detail) {
  const n = DESK[id].name, self = () => new Told(`${n} is closed. Open it again from the ${WIN ? "Start menu" : "Applications folder"}.`);
  if (!WIN) {
    const app = macApp(id);
    if (!app || (await run("/usr/bin/open", ["-a", app], { ms: 15e3, signal })).code !== 0) throw self();
    return "open again";
  }
  const start2 = () => ps(`$a=Get-StartApps | Where-Object AppID -match ${q(DESK[id].id)} | Select-Object -First 1; if(-not $a){'none';exit}; explorer.exe ('shell:AppsFolder\\'+$a.AppID); for($i=0;$i -lt 24 -and -not ${mine(id)};$i++){Start-Sleep -Milliseconds 500}; if(${mine(id)}){'open'}else{'none'}`, signal);
  const t0 = Date.now();
  let busy = false;
  for (let n2 = 1; ; n2++) {
    if (/open/.test(await start2())) return busy ? "updated and open again" : "open again";
    if (signal.aborted) return "";
    const now = /busy/.test(await ps(updating(id), signal));
    busy ||= now;
    if (Date.now() - t0 > WAIT || !busy && n2 >= 3) throw self();
    detail(busy ? `Windows is installing an update of ${n}. This can take a few minutes. It opens by itself.` : "Trying once more.");
    await new Promise((r) => setTimeout(r, 5e3));
  }
}
var canRestart = (id) => WIN || MAC && !!macApp(id);
function restartApp(id, done) {
  if (!DESK[id]) throw new Told("Choose an app.");
  const n = DESK[id].name;
  const said = (f) => f.catch((e) => {
    throw e instanceof Told ? e : new Told(`${n} could not be restarted. Quit it and open it again yourself. "${short(e.message, 160)}"`);
  });
  return startJob([
    ["close", `Close ${n}`, (c) => said(close(id, c.signal))],
    ["open", `Open ${n}`, async (c) => {
      const r = await said(open(id, c.signal, c.detail));
      done();
      return r;
    }]
  ]);
}

// service/apps.ts
var import_node_fs6 = require("node:fs");
var import_node_path7 = require("node:path");

// registry.ts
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
    note: "Runs the official Antigravity program from Google on this computer, signed in by you."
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
  { id: "anthropic", provider: "Anthropic", target: "Claude", method: "Plugin" },
  { id: "google", provider: "Google", target: "Antigravity", method: "Plugin" },
  { id: "mistral", provider: "Mistral", target: "Vibe Code", method: "Plugin" }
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

// service/plugin.ts
var import_node_fs3 = require("node:fs");
var import_node_path3 = require("node:path");
var readJson = (p) => {
  try {
    return JSON.parse((0, import_node_fs3.readFileSync)(p, "utf8"));
  } catch {
    return void 0;
  }
};
var older = (a, b) => a.localeCompare(b, void 0, { numeric: true }) < 0;
var name = () => facts.servers[0]?.name ?? "nextra";
var feed = () => process.env.NEXTRA_PLUGIN_FEED || "";
var listUrl = () => feed() ? `${feed()}/marketplace.json` : `https://raw.githubusercontent.com/nextra-studio/${name()}/main/.claude-plugin/marketplace.json`;
var zipUrl = (v) => feed() ? `${feed()}/plugin.zip` : `https://github.com/nextra-studio/${name()}/releases/download/v${v}/${name()}-plugin.zip`;
var versionIn = (d, kind) => String(d && readJson((0, import_node_path3.join)(d, kind, "plugin.json"))?.version || "");
var fetched = () => facts.dataDir ? (0, import_node_path3.join)(facts.dataDir, "plugin") : "";
function pluginDir() {
  const own = facts.pluginDir, got = fetched(), v = versionIn(got, ".claude-plugin");
  return v && older(versionIn(own, ".claude-plugin") || facts.version || "0", v) ? got : own;
}
var wanted = (kind) => versionIn(pluginDir(), kind) || facts.version || "";
var seen = { at: 0, version: "", name: "" };
async function newest(again = false) {
  if (feed() === "off") return "";
  if (!again && seen.name === name() && Date.now() - seen.at < 30 * 6e4) return seen.version;
  let version = "";
  try {
    const r = await fetch(listUrl(), { signal: AbortSignal.timeout(4e3) });
    const v = r.ok ? (await r.json()).plugins?.find((p) => p.name === name())?.version : "";
    if (/^\d+(\.\d+){1,3}$/.test(String(v))) version = String(v);
  } catch {
  }
  seen = { at: Date.now(), version: version || (seen.name === name() ? seen.version : ""), name: name() };
  return version;
}
var knownNewest = () => {
  const w = wanted(".claude-plugin"), n = seen.name === name() ? seen.version : "";
  return older(w, n) ? n : w;
};
function productState() {
  if (facts.version) void newest();
  const top = seen.name === name() ? seen.version : "";
  return { version: facts.version || "", ...facts.version && top && older(facts.version, top) ? { newest: top } : {} };
}
async function fetchNewest(signal) {
  const to = fetched();
  if (to && (0, import_node_fs3.existsSync)(to) && pluginDir() !== to) (0, import_node_fs3.rmSync)(to, { recursive: true, force: true });
  const v = await newest(true);
  if (!to || !v || !older(wanted(".claude-plugin"), v)) return void 0;
  const next2 = `${to}-new`, zip = (0, import_node_path3.join)(next2, "plugin.zip"), out = (0, import_node_path3.join)(next2, "plugin");
  try {
    (0, import_node_fs3.rmSync)(next2, { recursive: true, force: true });
    (0, import_node_fs3.mkdirSync)(out, { recursive: true });
    const r = await fetch(zipUrl(v), { signal: AbortSignal.any([signal, AbortSignal.timeout(12e4)]) });
    if (!r.ok) throw new Error(`HTTP ${r.status}`);
    (0, import_node_fs3.writeFileSync)(zip, Buffer.from(await r.arrayBuffer()));
    const x = await run(WIN ? (0, import_node_path3.join)(process.env.SystemRoot || "C:\\Windows", "System32", "tar.exe") : "/usr/bin/tar", ["-xf", zip, "-C", out], { ms: 6e4, signal });
    if (x.code !== 0) throw new Error(x.err || x.out);
    const from = (0, import_node_fs3.existsSync)((0, import_node_path3.join)(out, ".claude-plugin")) ? out : (0, import_node_path3.join)(out, (0, import_node_fs3.readdirSync)(out).find((n) => (0, import_node_fs3.existsSync)((0, import_node_path3.join)(out, n, ".claude-plugin"))) ?? "");
    const about = readJson((0, import_node_path3.join)(from, ".claude-plugin", "plugin.json"));
    if (about?.name !== name() || String(about.version) !== v || !(0, import_node_fs3.existsSync)((0, import_node_path3.join)(from, "skills"))) throw new Error("it is not the plugin that was announced");
    (0, import_node_fs3.rmSync)(to, { recursive: true, force: true });
    (0, import_node_fs3.renameSync)(from, to);
    return v;
  } catch (e) {
    if (signal.aborted) throw new Told("Cancelled.");
    throw new Told(`Version ${v} could not be downloaded from GitHub, so nothing was changed. Try again later. "${short(e.message, 160)}"`);
  } finally {
    (0, import_node_fs3.rmSync)(next2, { recursive: true, force: true });
  }
}

// service/rpc.ts
var import_node_readline = require("node:readline");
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
  constructor(name3, file, args, env, cwd) {
    this.name = name3;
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
  async call(name3, args, ms = 30 * 6e4) {
    const r = await this.rpc.call("tools/call", { name: name3, arguments: args ?? {} }, ms);
    const c = r?.content ?? [];
    return { text: c.filter((x) => x.type === "text").map((x) => x.text).join("\n"), images: c.filter((x) => x.type === "image").map((x) => ({ data: x.data, mime: x.mimeType })), isError: !!r?.isError };
  }
  close() {
    this.rpc.kill();
  }
};

// service/runtimes.ts
var import_node_crypto2 = require("node:crypto");
var import_node_fs5 = require("node:fs");
var import_node_path6 = require("node:path");
var import_node_stream = require("node:stream");
var import_promises = require("node:stream/promises");

// service/acp.ts
var import_node_fs4 = require("node:fs");
var import_node_crypto = require("node:crypto");
var import_node_path5 = require("node:path");

// service/native.ts
var import_node_path4 = require("node:path");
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
function titleOf(name3, args) {
  const a = args?.arguments ?? args ?? {};
  const k = ["title", "description", "action", "scope", "fn", "name", "op", "what", "file_path", "path", "filter"].find((x) => typeof a[x] === "string" && a[x].trim());
  const v = k ? k.endsWith("path") ? (0, import_node_path4.basename)(a[k].replace(/\\/g, "/")) : a[k].split("\n")[0] : "";
  const t = name3.replace(/_+/g, " ").trim();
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
var native = {
  /** waits before a request that did not get through is sent again */
  againMs: [2e3, 8e3],
  /** tool answers in the conversation before the old ones are cut */
  toolsText: 16e4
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
      const name3 = (i === 0 ? t.name : `${m.def.name}__${t.name}`).replace(/[^\w-]/g, "_").slice(0, 64);
      where.set(name3, { mcp: m, tool: t });
      return { type: "function", function: { name: name3, description: t.description ?? "", parameters: t.inputSchema && /gemini/i.test(r.model) ? wholeSchema(t.inputSchema) : t.inputSchema ?? { type: "object", properties: {} } } };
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
      cutOldAnswers(messages);
      if (messages.some(hasPicture)) {
        await look3();
        if (sees === false) blind();
      }
      const ask = () => complete(r, forCache(r.model, [{ role: "system", content: system }, ...messages]), tools, (m) => {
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
function wholeSchema(s) {
  if (Array.isArray(s)) return s.map(wholeSchema);
  if (!s || typeof s !== "object") return s;
  const o = Object.fromEntries(Object.entries(s).map(([k, v]) => [k, k === "properties" && v && typeof v === "object" ? Object.fromEntries(Object.entries(v).map(([n, x]) => [n, wholeSchema(x)])) : k === "enum" || k === "required" || k === "default" ? v : wholeSchema(v)]));
  if ([o.type].flat().includes("array") && !o.items) o.items = { type: "object" };
  return o;
}
function forCache(model, messages) {
  if (!/^anthropic\/|^openrouter\/anthropic\//.test(model)) return messages;
  const mark = (m) => {
    const parts = typeof m.content === "string" && m.content ? [{ type: "text", text: m.content }] : Array.isArray(m.content) && m.content.length ? m.content : void 0;
    return parts ? { ...m, content: parts.map((x, i) => i === parts.length - 1 ? { ...x, cache_control: { type: "ephemeral" } } : x) } : m;
  };
  return messages.map((m, i) => i === 0 || i === messages.length - 1 ? mark(m) : m);
}
function cutOldAnswers(messages, max = native.toolsText) {
  const all = messages.filter((m) => m.role === "tool" && typeof m.content === "string");
  if (all.reduce((n, m) => n + m.content.length, 0) <= max) return;
  for (const m of all.slice(0, -6)) if (m.content.length > 700) m.content = `${m.content.slice(0, 600)}
\u2026 (an earlier answer, cut: ask again if you need it)`;
}
var passing = (status, raw) => !/insufficient|credit|balance|billing|per.?day|daily/i.test(raw) && ([408, 429, 500, 502, 503, 504, 529].includes(status) || /overloaded|no capacity|connection error|timed? ?out/i.test(raw));
var rest = (ms, signal) => new Promise((res) => {
  const t = setTimeout(end, ms);
  function end() {
    clearTimeout(t);
    signal.removeEventListener("abort", end);
    res();
  }
  signal.addEventListener("abort", end, { once: true });
});
async function complete(r, messages, tools, onModel) {
  for (let i = 0; ; i++) {
    const said = { any: false };
    try {
      return await once(r, messages, tools, onModel, said);
    } catch (e) {
      const wait2 = native.againMs[i], g = e instanceof Told ? e.gateway : void 0;
      if (said.any || wait2 === void 0 || r.signal.aborted || !g || !passing(g.status, g.message)) throw e;
      if (!i) r.emit({ kind: "notice", text: "The provider is busy. Trying again." });
      await rest(wait2, r.signal);
      if (r.signal.aborted) throw new Told("Stopped.");
    }
  }
}
async function once(r, messages, tools, onModel, said) {
  let text = "", thinking = "";
  const calls2 = [];
  try {
    for await (const j of r.chat({ model: r.model, messages, ...tools.length ? { tools } : {} }, r.signal)) {
      if (j.spent) {
        r.spent?.(j.spent);
        continue;
      }
      if (j.model) onModel(j.model);
      const x = j.choices?.[0]?.delta;
      if (!x) continue;
      if (x.reasoning_content || x.content || x.tool_calls?.length) said.any = true;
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
    throw e instanceof GatewayError ? Object.assign(new Told(problem(e.status, e.message)), { gateway: e }) : e;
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
  if (/\b(503|529)\b|overloaded|no capacity|unavailable/i.test(t)) return `The provider is too busy right now. Try again in a minute, or pick another model.${quote}`;
  if (/\b429\b|rate.?limit|quota/i.test(t)) return `Too many requests: the provider's limit is reached. Wait a minute or pick another model. If it stays, check your plan on the provider's website.${quote}`;
  if (/billing/i.test(t)) return `No credit left on your API account. Add credit on the provider's website, or choose another account under AI Connections.${quote}`;
  if (/\b404\b|not.?found|does not exist|unknown model|not a valid model/i.test(t)) return `The provider does not know this model. Pick another one.${quote}`;
  if (/context.?(length|window)|too long|maximum.{0,20}tokens/i.test(t)) return `This chat is too long for the model. Start a new chat.${quote}`;
  return `The provider reported a problem.${quote}`;
}

// service/acp.ts
var nodeCommand = (s) => /^node(\.exe)?$/i.test(s.command) ? process.execPath : s.command;
var imageOf = (u) => {
  const m = /^data:(image\/[\w+.-]+);base64,([\s\S]+)$/.exec(u);
  return m ? { mimeType: m[1], data: m[2] } : void 0;
};
var inside = (dir, p) => {
  const r = (0, import_node_path5.relative)((0, import_node_path5.resolve)(dir), (0, import_node_path5.resolve)(dir, p));
  return r !== "" && !r.startsWith("..") && !(0, import_node_path5.isAbsolute)(r);
};
var STEER_NOTE = "The person said this while you were working. It changes what you are doing from here on; work already done stays unless these words say otherwise:";
var REFUSED_NOTE = "That step is not available in this chat. Go on without it: use only the connected MCP tools, or answer with what you know.";
var steerLimits = {
  quietMs: 6e4,
  /** Antigravity without a first sign of life this long: the person is told */
  busyMs: 25e3
};
var startMs = (rt) => rt === "gemini" ? { hello: 24e4, session: 24e4 } : { hello: 6e4, session: 12e4 };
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
  refusedStep = false;
  // Antigravity ends the turn, without an answer, when a step is refused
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
      const i = await this.rpc.call("initialize", { protocolVersion: 1, clientInfo: { name: "nextra", title: "Nextra", version: "1" }, clientCapabilities: { fs: { readTextFile: true, writeTextFile: false }, terminal: false } }, startMs(this.rt).hello);
      if (i.protocolVersion !== 1) throw new Told(`${c.name} speaks another version of the agent protocol. Update Nextra.`);
      this.image = !!i.agentCapabilities?.promptCapabilities?.image;
      this.steering = !!(i._meta?.steering?.supported ?? i.agentCapabilities?._meta?.steering?.supported);
      const s = await this.rpc.call("session/new", { cwd: this.dir, mcpServers: this.servers.map((x) => ({ name: x.name, command: nodeCommand(x), args: x.args, env: Object.entries(x.env ?? {}).map(([name3, value]) => ({ name: name3, value })) })) }, startMs(this.rt).session);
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
      if (this.rt === "gemini") {
        const s = agyServer(t);
        if (s) this.mcpServer.set(t.toolCallId, s);
      }
      const server = this.mcpServer.get(t.toolCallId);
      const own = this.rt === "gemini" && agyReads(t);
      const ok = own || isMcpCall(server && (!t.rawInput || this.rt === "gemini") ? { ...t, rawInput: { server } } : t, this.tools.get(t.toolCallId), names);
      const pick = (...kinds) => kinds.map((k) => (p.options ?? []).find((o2) => o2.kind === k)).find(Boolean);
      const o = ok ? pick("allow_once", "allow_always") : pick("reject_once", "reject_always");
      if (t.toolCallId && !own) {
        if (ok && o) {
          this.begin(t.toolCallId, t.title ?? "tool", t.rawInput);
          this.running.add(t.toolCallId);
        } else this.running.delete(t.toolCallId);
      }
      if (!ok) this.refusedStep = true;
      if (!ok) this.emit({ kind: "notice", text: `Not allowed here: ${short(t.title ?? "a step outside the open file", 120)}` });
      return { outcome: o ? { outcome: "selected", optionId: o.optionId } : { outcome: "cancelled" } };
    }
    if (method === "fs/read_text_file") {
      if (!inside(this.dir, p.path) || (0, import_node_fs4.statSync)(p.path).size > 8e6) throw Object.assign(new Error("only files attached to this chat can be read"), { code: -32602 });
      const ls = (0, import_node_fs4.readFileSync)(p.path, "utf8").split("\n");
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
    const name3 = toolName(title), nice = titleOf(name3, raw);
    this.emit({ kind: "tool", tool: name3, text: `${title} ${raw ? short(JSON.stringify(raw.arguments ?? raw), 400) : ""}`.trim(), id, title: stepName(title, name3, raw) });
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
        if (this.rt === "gemini") {
          if (agyReads(u)) break;
          const s = agyServer(u);
          if (s) this.mcpServer.set(u.toolCallId, s);
          if (s) u = { ...u, title: u.rawInput.ToolName, rawInput: { server: s, arguments: u.rawInput.Arguments } };
        }
        const title = u.title ?? this.tools.get(u.toolCallId) ?? "tool";
        this.begin(u.toolCallId, title, u.rawInput);
        if (u.status === "completed" || u.status === "failed") {
          this.running.delete(u.toolCallId);
          this.emit({ kind: "result", tool: toolName(title), text: short(text(u.content) || text(u.rawOutput?.result?.content) || (typeof u.rawOutput === "string" ? u.rawOutput : "") || u.status, 2e3), id: u.toolCallId, ok: u.status === "completed" });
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
    let quiet, said = false;
    const wait2 = () => {
      clearTimeout(quiet);
      if (this.rt === "gemini" && !said && !this.running.size) quiet = setTimeout(() => {
        said = true;
        emit({ kind: "notice", text: "No answer from Google yet: its servers may be busy. It keeps trying. To go faster, press Stop and pick another model." });
      }, steerLimits.busyMs);
    };
    wait2();
    this.moved = (status) => {
      if (over) return;
      wait2();
      saw = true;
      tell();
      if (blocked && refused2++ < 3) blocked = false;
      pump();
    };
    this.waits = () => !this.steering && !over && (held.length > 0 || (steer?.waiting ?? 0) > 0);
    try {
      let ask = blocks(t, images), again = 0;
      for (; ; ) {
        this.refusedStep = false;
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
        if (this.rt === "gemini" && this.refusedStep && !this.final.trim() && again++ < 2) {
          ask = blocks(REFUSED_NOTE, []);
          continue;
        }
        if (r.stopReason !== "end_turn") emit({ kind: "notice", text: `The answer was cut at the model's limit. Say "go on" to continue.` });
        steer?.finish();
        return this.final.trim();
      }
    } catch (e) {
      throw signal.aborted ? new Told("Stopped.") : plain(this.rt, e);
    } finally {
      clearTimeout(quiet);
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
function stepName(title, name3, raw) {
  const nice = titleOf(name3, raw);
  if (title === "tool" || /MCP|__|^mcp_|^Tool:/.test(title)) return nice;
  return /\s/.test(title.trim()) || nice === titleOf(name3) && !title.includes("/") ? short(title, 80) : nice;
}
var toolName = (title) => title.replace(/^(Tool:\s*)?/, "").replace(/\s*\([^()]*MCP Server\)\s*$/, "").split(/[/.(:\s]|__/).filter(Boolean).pop() ?? title;
var vibeServer = (tool, servers) => servers.find((s) => String(tool ?? "").startsWith(`mcp_${s.replace(/[^A-Za-z0-9]/g, "_")}.`));
var agyServer = (t) => t?.name === "call_mcp_tool" && typeof t.rawInput?.ServerName === "string" ? t.rawInput.ServerName : void 0;
function agyReads(t, at = (0, import_node_path5.join)(agyHome(), "antigravity-cli")) {
  const p = t?.name === "read_file" ? t.rawInput?.Path : void 0;
  if (typeof p !== "string" || !(0, import_node_path5.isAbsolute)(p)) return false;
  return inside((0, import_node_path5.join)(at, "mcp"), p) || inside((0, import_node_path5.join)(at, "brain"), p) && /^[^\\/]+[\\/]\.system_generated[\\/]steps[\\/]\d+[\\/]output\.txt$/.test((0, import_node_path5.relative)((0, import_node_path5.join)(at, "brain"), (0, import_node_path5.resolve)(p)));
}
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
    (0, import_node_fs4.mkdirSync)((0, import_node_path5.join)(this.dir, "attached"), { recursive: true });
    const cfg = { mcpServers: Object.fromEntries(this.servers.map((s) => [s.name, { command: nodeCommand(s), args: s.args, env: s.env ?? {} }])) };
    const l = launcher(p);
    const mcp = (0, import_node_path5.join)(this.dir, "mcp.json");
    (0, import_node_fs4.writeFileSync)(mcp, JSON.stringify(cfg), { mode: 384 });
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
        (0, import_node_fs4.rmSync)(mcp, { force: true });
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

// service/runtimes.ts
var PKG = {
  claude: { pkg: "@anthropic-ai/claude-code", version: "2.1.358", min: "2.1.300" },
  codex: { pkg: "@openai/codex", version: "0.180.0", min: "0.166.0" }
};
var CODEX_ACP = { pkg: "@agentclientprotocol/codex-acp", version: "2.17.0" };
var NPM_BEFORE = "2026-12-24T04:00:00Z";
var VIBE_VERSION = "3.2.9";
var VIBE_BUILDS = {
  "win32-x64": ["vibe-acp-windows-x86_64-3.2.9.zip", "8ff71c1d1ba7a7eb688c1af46d179a942d75c54c30400b2e55933de0f28058d3"],
  "win32-arm64": ["vibe-acp-windows-aarch64-3.2.9.zip", "14feaf6815906fa92147227cd0428cb949c537d204c4a875a933e6c38fa52e0a"],
  "darwin-arm64": ["vibe-acp-darwin-aarch64-3.2.9.tar.gz", "320c50fbe4125096c4ae93344ade941997eddc25444cc6e7ebacb407c2ce76cc"],
  "darwin-x64": ["vibe-acp-darwin-x86_64-3.2.9.tar.gz", "36c3d4155ed339ab6ca89a9865e054cadbf563d172f2fa9720925610f314c96a"]
};
var VIBE_OFF = ["bash", "experimental_bash", "git_bash", "windows_shell", "read_file", "write_file", "edit", "grep", "web_fetch", "web_search", "skill", "task", "todo", "ask_user_question"];
var AGY_VERSION = "1.6.4";
var AGY_AT = "https://storage.googleapis.com/antigravity-public/antigravity-cli/1.6.4-4620199824064512/";
var AGY_BUILDS = {
  "win32-x64": ["windows-x64/cli_windows_x64.exe", "23a63ac81eac53b55b62f41638b684a38c80a961a875999e71a14279e6e338582264a270c1fa09871006522839c3af8dd1e22a980f14e6e6728c90fced14bb2c"],
  "win32-arm64": ["windows-arm/cli_windows_arm64.exe", "341f64047dc01d631ff023af9f739989812cd476f9d5137e1e986a286154308f57fdf298b05fe659db6fb5d92cc0cde8ef722db683bce0fc1a2c5f8f05a6ab2d"],
  "darwin-arm64": ["darwin-arm/cli_mac_arm64.tar.gz", "e250fdfbb7203499e66f1516668378a42695ce4500808cfc2bed571579c0f567d66fd7918c60782021685642cf4ac1ccb371f8785e5b3c69b6ea97b6b43c31e9"],
  "darwin-x64": ["darwin-x64/cli_mac_x64.tar.gz", "722eef2cb110c311eda0ea161cc87234d87591f52c3af3c87f4f1c64071fd4cbcf273ac4f4670f06d2f17dfc2dfaa493c0eccf3b672d58e97453da4eddc68d3e"]
};
var AGY_SETTINGS = { toolPermission: "strict", permissions: { allow: [], ask: [], deny: ["command(*)", "write_file(*)", "read_url(*)", "execute_url(*)"] } };
var states = {};
var models = /* @__PURE__ */ new Map();
var FRESH = 36e5;
var seeing = (s) => s.models.map((m) => ({ ...m, pictures: s.image }));
function noteModels(id, s) {
  if (s.models.length) models.set(id, { models: seeing(s), default: s.defaultModel, at: Date.now() });
}
var ownDir = () => (0, import_node_path6.join)(facts.dataDir || (0, import_node_path6.join)(HOME, ".nextra"), "runtimes");
var saveFile = () => (0, import_node_path6.join)(facts.dataDir || (0, import_node_path6.join)(HOME, ".nextra"), "connect.json");
var saved = () => {
  try {
    return JSON.parse((0, import_node_fs5.readFileSync)(saveFile(), "utf8"));
  } catch {
    return {};
  }
};
function remember(id, on) {
  const s = saved();
  keep({ ...s, off: { ...s.off, [id]: !on }, checked: { ...s.checked, [id]: on } });
}
function keep(s) {
  (0, import_node_fs5.mkdirSync)((0, import_node_path6.dirname)(saveFile()), { recursive: true });
  (0, import_node_fs5.writeFileSync)(saveFile(), JSON.stringify(s));
}
var older2 = (a, b) => {
  const x = a.split(".").map(Number), y = b.split(".").map(Number);
  for (let i = 0; i < 3; i++) if ((x[i] ?? 0) !== (y[i] ?? 0)) return (x[i] ?? 0) < (y[i] ?? 0);
  return false;
};
var known = (id) => id in PKG;
var ownExe = (id) => (WIN ? [`${id}.exe`, `${id}.cmd`] : [id]).map((n) => (0, import_node_path6.join)(ownDir(), "node_modules", ".bin", n)).find(import_node_fs5.existsSync);
var program = (id) => saved().own?.[id] && ownExe(id) || which(id);
function claudePath() {
  const p = program("claude");
  if (!p) throw new Told("Claude Code is not installed yet. Connect it under AI Connections.");
  return p;
}
function codexExe() {
  const p = program("codex");
  if (!p || /\.exe$/i.test(p) || !WIN) return p;
  const l = launcher(p);
  const script = l.args[0];
  if (!script) return p;
  const arch = process.arch === "arm64" ? ["win32-arm64", "aarch64"] : ["win32-x64", "x86_64"];
  const tail = (0, import_node_path6.join)("@openai", `codex-${arch[0]}`, "vendor", `${arch[1]}-pc-windows-msvc`);
  const root = (0, import_node_path6.dirname)((0, import_node_path6.dirname)(script));
  for (const base of [(0, import_node_path6.join)(root, "node_modules"), (0, import_node_path6.dirname)((0, import_node_path6.dirname)(root))]) for (const sub of ["bin", "codex"]) {
    const f = (0, import_node_path6.join)(base, tail, sub, "codex.exe");
    if ((0, import_node_fs5.existsSync)(f)) return f;
  }
  return p;
}
var adapterMain = () => (0, import_node_path6.join)(ownDir(), "node_modules", ...CODEX_ACP.pkg.split("/"));
function adapterScript() {
  try {
    const j = JSON.parse((0, import_node_fs5.readFileSync)((0, import_node_path6.join)(adapterMain(), "package.json"), "utf8"));
    if (j.version !== CODEX_ACP.version) return void 0;
    const b = typeof j.bin === "string" ? j.bin : j.bin?.["codex-acp"] ?? Object.values(j.bin ?? {})[0];
    return b ? (0, import_node_path6.join)(adapterMain(), b) : void 0;
  } catch {
    return void 0;
  }
}
function codexConfig(toml = readOr((0, import_node_path6.join)(process.env.CODEX_HOME || (0, import_node_path6.join)(HOME, ".codex"), "config.toml"))) {
  const others = [...toml.matchAll(/^\s*\[mcp_servers\.(?:"([^"]+)"|([\w-]+))/gm)].map((m) => m[1] ?? m[2]);
  const off = ["shell_tool", "unified_exec", "plugins", "remote_plugin", "apps", "browser_use", "browser_use_external", "in_app_browser", "computer_use", "image_generation", "hooks", "multi_agent", "goals", "skill_mcp_dependency_install"];
  return { features: Object.fromEntries(off.map((f) => [f, false])), web_search: "disabled", forced_login_method: "chatgpt", model_provider: "openai", ...others.length ? { mcp_servers: Object.fromEntries([...new Set(others)].map((n) => [n, { enabled: false }])) } : {} };
}
var readOr = (p) => {
  try {
    return (0, import_node_fs5.readFileSync)(p, "utf8");
  } catch {
    return "";
  }
};
function dropOthers(start2) {
  for (const n of (0, import_node_fs5.readdirSync)(ownDir())) if (n.startsWith(start2) && n !== `${start2}new`) try {
    (0, import_node_fs5.rmSync)((0, import_node_path6.join)(ownDir(), n), { recursive: true, force: true });
  } catch {
  }
}
var vibeDir = () => (0, import_node_path6.join)(ownDir(), `vibe-${VIBE_VERSION}`);
function vibeExe() {
  const p = (0, import_node_path6.join)(vibeDir(), WIN ? "vibe-acp.exe" : "vibe-acp");
  return (0, import_node_fs5.existsSync)(p) ? p : void 0;
}
function vibeEnv() {
  const home2 = (0, import_node_path6.join)((0, import_node_path6.dirname)(saveFile()), "vibe");
  (0, import_node_fs5.mkdirSync)(home2, { recursive: true });
  return accountEnv({ VIBE_HOME: home2, VIBE_DISABLED_TOOLS: JSON.stringify(VIBE_OFF), VIBE_ENABLE_CONNECTORS: "false", VIBE_ENABLE_TELEMETRY: "false", VIBE_ENABLE_UPDATE_CHECKS: "false" });
}
var agyDir = () => (0, import_node_path6.join)(ownDir(), `agy-${AGY_VERSION}`);
function agyExe() {
  const p = (0, import_node_path6.join)(agyDir(), WIN ? "agy.exe" : "agy");
  return (0, import_node_fs5.existsSync)(p) ? p : void 0;
}
var agyHome = () => (0, import_node_path6.join)((0, import_node_path6.dirname)(saveFile()), "antigravity");
function agyCommand() {
  const at = (0, import_node_path6.join)(agyHome(), "antigravity-cli");
  (0, import_node_fs5.mkdirSync)(at, { recursive: true });
  (0, import_node_fs5.writeFileSync)((0, import_node_path6.join)(at, "settings.json"), JSON.stringify(AGY_SETTINGS));
  for (const d of ["brain", "conversations", "annotations", "implicit", "log", "crashes"]) {
    let names = [];
    try {
      names = (0, import_node_fs5.readdirSync)((0, import_node_path6.join)(at, d));
    } catch {
    }
    for (const n of names) {
      const p = (0, import_node_path6.join)(at, d, n);
      try {
        if (Date.now() - (0, import_node_fs5.statSync)(p).mtimeMs > 7 * 864e5) (0, import_node_fs5.rmSync)(p, { recursive: true, force: true });
      } catch {
      }
    }
  }
  return { name: "Antigravity", file: agyExe(), args: ["acp", "--gemini-dir", agyHome(), "--include-default-customizations=false", "--disable-telemetry"], env: accountEnv({ AGY_CLI_DISABLE_AUTO_UPDATE: "true" }) };
}
async function agyInstall(c) {
  const build = AGY_BUILDS[`${process.platform}-${process.arch}`];
  if (!build) throw new Told("Google has no Antigravity program for this computer.");
  const [file, sha] = build, next2 = (0, import_node_path6.join)(ownDir(), "agy-new"), exe = (0, import_node_path6.join)(next2, WIN ? "agy.exe" : "agy");
  const help = (text) => ({ why: whyFailed(text), program: "Antigravity", folder: agyDir() });
  try {
    (0, import_node_fs5.rmSync)(next2, { recursive: true, force: true });
    (0, import_node_fs5.mkdirSync)(next2, { recursive: true });
  } catch (e) {
    throw new Told(`Nextra could not write to its own folder. "${short(e.message, 200)}"`, help(e.message));
  }
  c.detail("Downloading about 320 MB from Google. This can take a few minutes.");
  const archive = WIN ? exe : (0, import_node_path6.join)(next2, "agy.tar.gz"), sum = (0, import_node_crypto2.createHash)("sha512");
  try {
    const r = await fetch(AGY_AT + file, { signal: c.signal });
    if (!r.ok || !r.body) throw new Error(`HTTP ${r.status}`);
    const all = Number(r.headers.get("content-length")) || 0;
    let had = 0, told = 0;
    await (0, import_promises.pipeline)(import_node_stream.Readable.fromWeb(r.body), async function* (parts) {
      for await (const p of parts) {
        sum.update(p);
        had += p.length;
        const pc = all ? Math.floor(had / all * 100) : 0;
        if (pc >= told + 5) {
          told = pc;
          c.detail(`Downloading from Google: ${pc}%`);
        }
        yield p;
      }
    }, (0, import_node_fs5.createWriteStream)(archive), { signal: c.signal });
  } catch (e) {
    (0, import_node_fs5.rmSync)(next2, { recursive: true, force: true });
    const why = String(e.cause?.code ?? e.code ?? "") + " " + e.message;
    throw new Told(`The download did not finish. "${short(e.message, 160)}"`, help(/fetch failed|HTTP/.test(why) ? `network ${why}` : why));
  }
  if (sum.digest("hex") !== sha) {
    (0, import_node_fs5.rmSync)(next2, { recursive: true, force: true });
    throw new Told("The download is not the file Google published, so it was not installed. Try again.");
  }
  if (!WIN) {
    const x = await run("/usr/bin/tar", ["-xf", archive, "-C", next2], { ms: 10 * 6e4, signal: c.signal });
    const from = ["agy", "antigravity"].map((n) => (0, import_node_path6.join)(next2, n)).find(import_node_fs5.existsSync);
    if (x.code !== 0 || !from) throw new Told(`Antigravity could not be unpacked. "${short(x.err || x.out, 200)}"`);
    if (from !== exe) (0, import_node_fs5.renameSync)(from, exe);
    (0, import_node_fs5.chmodSync)(exe, 493);
    (0, import_node_fs5.rmSync)(archive, { force: true });
  }
  dropOthers("agy-");
  (0, import_node_fs5.renameSync)(next2, agyDir());
}
async function vibeInstall(c) {
  const build = VIBE_BUILDS[`${process.platform}-${process.arch}`];
  if (!build) throw new Told("Mistral has no Vibe program for this computer.");
  const [file, sha] = build, next2 = (0, import_node_path6.join)(ownDir(), "vibe-new"), archive = (0, import_node_path6.join)(next2, file);
  (0, import_node_fs5.rmSync)(next2, { recursive: true, force: true });
  (0, import_node_fs5.mkdirSync)(next2, { recursive: true });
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
  (0, import_node_fs5.writeFileSync)(archive, data);
  const tar = WIN ? (0, import_node_path6.join)(process.env.SystemRoot || "C:\\Windows", "System32", "tar.exe") : "/usr/bin/tar";
  const x = await run(tar, ["-xf", archive, "-C", next2], { ms: 10 * 6e4, signal: c.signal });
  if (x.code !== 0 || !(0, import_node_fs5.existsSync)((0, import_node_path6.join)(next2, WIN ? "vibe-acp.exe" : "vibe-acp"))) throw new Told(`Mistral Vibe could not be unpacked. "${short(x.err || x.out, 200)}"`);
  (0, import_node_fs5.rmSync)(archive, { force: true });
  dropOthers("vibe-");
  (0, import_node_fs5.renameSync)(next2, vibeDir());
}
async function browserLogin(id, c) {
  const dir = (0, import_node_path6.dirname)(saveFile()), a = acpCommand(id, dir), rpc = new Rpc(a.name, a.file, a.args, a.env, dir);
  const stop = () => rpc.kill();
  const t0 = Date.now();
  c.signal.addEventListener("abort", stop, { once: true });
  rpc.onNotify = (_m, p) => {
    const u = /https:\/\/[^\s"]+/.exec(JSON.stringify(p))?.[0];
    if (u) c.url(u);
  };
  try {
    await rpc.call("initialize", { protocolVersion: 1, clientInfo: { name: "nextra", title: "Nextra", version: "1" }, clientCapabilities: {} }, 6e4);
    await rpc.call("authenticate", { methodId: id === "gemini" ? "oauth-personal" : "browser-auth" }, 10 * 6e4);
  } catch (e) {
    if (c.signal.aborted) return;
    if (id === "mistral" && Date.now() - t0 > 29e4) throw new Told("The sign-in was not finished within 5 minutes. Press the button again and sign in on the page that opens.");
    throw new Told(`The sign-in was not finished. Try again. "${short(e.message, 200)}"`);
  } finally {
    c.signal.removeEventListener("abort", stop);
    rpc.kill();
  }
}
async function lookOwn(id) {
  const p = id === "gemini" ? agyExe() : vibeExe();
  if (!p) return { installed: false, signedIn: null, connected: false };
  const s = { installed: true, path: p, version: id === "gemini" ? AGY_VERSION : VIBE_VERSION, signedIn: null, connected: false };
  const dir = tempDir("nextra-probe-");
  try {
    const x = await AcpSession.open(id, dir, []);
    noteModels(id, x);
    x.close();
    s.signedIn = true;
  } catch (e) {
    const m = e.message;
    if (/not signed in/i.test(m)) s.signedIn = false;
    else s.problem = m;
  } finally {
    void dropDir(dir);
  }
  s.connected = s.signedIn === true && !saved().off?.[id];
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
  if (id === "gemini") {
    if (!agyExe()) throw new Told("Antigravity is not set up yet. Connect Google under AI Connections.");
    return agyCommand();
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
  if (/no capacity|\b503\b|overloaded/i.test(raw)) return new Told(`${r.provider} has no free capacity for this model right now. Try again in a minute, or pick another model.${said}`);
  if (/rate.?limit|quota|usage limit|\b429\b|limit reached|hit your/i.test(raw)) return new Told(`Your ${r.account} has reached its limit for now. Nextra does not switch to paid use by itself.${said}`);
  return new Told(`${r.runtime} reported a problem.${said}`);
}
var newest2 = /* @__PURE__ */ new Map();
async function newestOf(id, again = false) {
  if (process.env.NEXTRA_NPM_FEED === "off") return void 0;
  const n = newest2.get(id);
  if (!again && n && Date.now() - n.at < 6 * 36e5) return n.version || void 0;
  let version = "";
  try {
    version = String((await (await fetch(`https://registry.npmjs.org/${PKG[id].pkg.replace("/", "%2F")}/latest`, { signal: AbortSignal.timeout(6e3) })).json()).version ?? "");
  } catch {
  }
  if (!/^\d+\.\d+\.\d+$/.test(version)) version = "";
  newest2.set(id, { version, at: version ? Date.now() : Date.now() - 6 * 36e5 + 6e5 });
  return version || void 0;
}
var ours = (p) => p.toLowerCase().startsWith(ownDir().toLowerCase());
async function look(id) {
  if (id === "mistral" || id === "gemini") return lookOwn(id);
  const p = known(id) ? program(id) : void 0;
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
  if (known(id) && s.version) {
    const top = await newestOf(id);
    if (top && older2(s.version, top)) {
      s.newest = top;
      s.update = true;
    }
  }
  if (s.version && known(id) && older2(s.version, PKG[id].min)) {
    s.problem = `This ${runtimeOf(id).runtime} (${s.version}) is too old. Press Try again to update it.`;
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
    return (0, import_node_fs5.statSync)((0, import_node_path6.join)(process.env.CODEX_HOME || (0, import_node_path6.join)(HOME, ".codex"), "auth.json")).mtimeMs;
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
  const p = program("codex"), modules = (0, import_node_path6.join)(ownDir(), "node_modules");
  return !p || p.startsWith(modules) && !(0, import_node_fs5.existsSync)((0, import_node_path6.join)(modules, "@openai", `codex-${process.platform}-${process.arch}`));
}
var byHand = (file, args, win = WIN) => (win ? "& " : "") + [file, ...args].map((a) => /^[\w@%+=:,./-]+$/.test(a) && !(win && a.startsWith("@")) ? a : `'${a.replace(/'/g, win ? "''" : "'\\''")}'`).join(" ");
function whyFailed(text) {
  if (/ENOSPC|no space left|not enough space/i.test(text)) return "space";
  if (/EPERM|EACCES|EBUSY|EROFS|access is denied|permission denied|operation not permitted|blocked by/i.test(text)) return "blocked";
  if (/ENOTFOUND|ETIMEDOUT|ECONN|EAI_AGAIN|ERR_SOCKET|network|proxy|certificate|CERT|E40[37]|E5\d\d|\b(403|407|50\d)\b/i.test(text)) return "network";
  return "other";
}
var npmCli = () => {
  const d = (0, import_node_path6.dirname)(process.execPath);
  return [(0, import_node_path6.join)(d, "node_modules", "npm", "bin", "npm-cli.js"), (0, import_node_path6.join)(d, "..", "lib", "node_modules", "npm", "bin", "npm-cli.js")].find(import_node_fs5.existsSync);
};
function npmPrefix(id, p) {
  const d = (0, import_node_path6.dirname)(p), [prefix, modules] = WIN ? [d, (0, import_node_path6.join)(d, "node_modules")] : [(0, import_node_path6.dirname)(d), (0, import_node_path6.join)((0, import_node_path6.dirname)(d), "lib", "node_modules")];
  return (0, import_node_fs5.existsSync)((0, import_node_path6.join)(modules, PKG[id].pkg, "package.json")) ? prefix : void 0;
}
async function npmInstall(spec, c, scripts, before = NPM_BEFORE) {
  const cli = npmCli();
  if (!cli) throw new Told("npm was not found next to Node.js. Install Node.js again from nodejs.org.");
  const dir = ownDir(), claude = spec.startsWith(PKG.claude.pkg);
  const all = claude ? [spec] : [`${PKG.codex.pkg}@${PKG.codex.version}`, `${CODEX_ACP.pkg}@${CODEX_ACP.version}`];
  const help = (text) => ({
    why: whyFailed(text),
    program: claude ? "Claude Code" : "Codex",
    folder: dir,
    command: byHand(process.execPath, [cli, "install", "--prefix", dir, "--no-audit", "--no-fund", "--save-exact", `--before=${NPM_BEFORE}`, ...claude ? [] : ["--ignore-scripts"], ...all])
  });
  try {
    (0, import_node_fs5.mkdirSync)(dir, { recursive: true });
    if (!(0, import_node_fs5.existsSync)((0, import_node_path6.join)(dir, "package.json"))) (0, import_node_fs5.writeFileSync)((0, import_node_path6.join)(dir, "package.json"), '{"private":true}');
  } catch (e) {
    throw new Told(`Nextra could not write to its own folder. "${short(e.message, 200)}"`, help(e.message));
  }
  c.detail("Downloading. The first time can take a few minutes.");
  const holds = [PKG.codex.pkg, PKG.claude.pkg].some((p) => (0, import_node_fs5.existsSync)((0, import_node_path6.join)(dir, "node_modules", p)));
  const r = await run(process.execPath, [cli, "install", "--no-audit", "--no-fund", "--save-exact", `--before=${before}`, ...scripts ? [] : ["--ignore-scripts", ...holds ? [] : ["--omit=optional"]], spec], { cwd: dir, ms: 15 * 6e4, signal: c.signal });
  if (r.code !== 0) {
    const h = help(r.timedOut ? "ETIMEDOUT" : r.err), said = { network: "The download server could not be reached.", blocked: "This computer did not let Nextra save the files.", space: "The disk is full.", signin: "", other: "The download did not finish." }[h.why];
    throw new Told(`${said} "${short(r.err.split("\n").find((l) => /npm (error|ERR)/i.test(l)) ?? r.err, 220)}"`, h);
  }
}
var installCodex = async (c) => {
  await installNewest("codex", c);
};
async function installNewest(id, c) {
  const { pkg, version } = PKG[id], top = await newestOf(id, true);
  if (top && older2(version, top)) {
    try {
      await npmInstall(`${pkg}@${top}`, c, true, (/* @__PURE__ */ new Date()).toISOString());
      return top;
    } catch (e) {
      if (c.signal.aborted) throw e;
      c.detail("The newest version could not be installed. Taking the one before.");
    }
  }
  await npmInstall(`${pkg}@${version}`, c, true);
  return version;
}
var beforeUpdate = { run: (_id) => {
} };
async function toNewest(id, c) {
  const s = states[id], old = s.version, p = s.path, top = await newestOf(id, true), r = runtimeOf(id);
  if (!old || !p || !top || !older2(old, top)) return "";
  beforeUpdate.run(id);
  if (!ours(p)) {
    c.detail(`Updating your ${r.runtime}. This can take a few minutes.`);
    const prefix = npmPrefix(id, p), npm = prefix && npmCli();
    try {
      await (npm ? run(process.execPath, [npm, "install", "-g", "--prefix", prefix, "--no-audit", "--no-fund", `${PKG[id].pkg}@${top}`], { ms: 10 * 6e4, signal: c.signal }) : run(p, ["update"], { ms: 10 * 6e4, signal: c.signal }));
    } catch {
    }
    if (c.signal.aborted) return "";
    const v = /\d+\.\d+\.\d+/.exec((await run(p, ["--version"], { ms: 3e4 }).catch(() => void 0))?.out ?? "")?.[0];
    if (v && older2(old, v)) return old;
    c.detail(`Your ${r.runtime} did not update itself. Getting a newer copy for Nextra; yours stays as it is.`);
  }
  await npmInstall(`${PKG[id].pkg}@${top}`, c, true, (/* @__PURE__ */ new Date()).toISOString());
  if (!ours(p)) useOwn(id, true);
  return old;
}
function useOwn(id, on) {
  const s = saved();
  keep({ ...s, own: { ...s.own, [id]: on } });
}
async function backTo(id, old, was, c) {
  c.detail("The new version did not answer. Going back to the one before.");
  if (was.path && !ours(was.path) && saved().own?.[id] && !was.own) useOwn(id, false);
  else {
    await npmInstall(`${PKG[id].pkg}@${old}`, { ...c, detail: () => {
    } }, true, (/* @__PURE__ */ new Date()).toISOString());
    if (was.path && !ours(was.path)) useOwn(id, true);
  }
  await refresh(id);
}
function updateRuntime(id) {
  const r = runtimeOf(id);
  if (!r || !known(id)) throw new Told("This account is updated together with Nextra.");
  let old = "", was = { own: false };
  return startJob([
    ["install", `Update ${r.runtime}`, async (c) => {
      await refresh(id);
      was = { path: states[id].path, own: !!saved().own?.[id] };
      old = await toNewest(id, c);
      await refresh(id);
      const v = states[id].version;
      return old ? `${old} to ${v}` : `already the newest${v ? ` (${v})` : ""}`;
    }],
    ["verify", "Check the connection", async (c) => {
      models.delete(id);
      if (states[id].signedIn !== true || !states[id].connected && !old) return "not connected";
      try {
        const m = await probe(id, c.signal);
        return m.models.length ? `${m.models.length} models available` : "works";
      } catch (e) {
        if (!old || c.signal.aborted) throw e;
        await backTo(id, old, was, c);
        throw new Told(`The new version of ${r.runtime} did not work here, so Nextra uses ${old} again. You can go on as before.`);
      }
    }]
  ]);
}
function connectRuntime(id) {
  const r = runtimeOf(id);
  if (!r) throw new Told("Unknown account.");
  if (r.blocked || !known(id) && id !== "mistral" && id !== "gemini") throw new Told(r.blocked ?? "This account cannot be connected yet.");
  const pin = known(id) ? PKG[id] : void 0;
  let old = "", was = { own: false };
  return startJob([
    ["find", `Find ${r.runtime}`, async () => {
      await refresh(id);
      const s = states[id];
      return s.installed ? `found ${s.version ?? ""}`.trim() : "not installed yet";
    }],
    ["install", pin ? `Install ${r.runtime}, or update it` : `Install ${r.runtime} if needed`, async (c) => {
      const s = states[id];
      const did = [];
      if (!pin) {
        if (!s.installed) {
          await (id === "gemini" ? agyInstall : vibeInstall)(c);
          did.push("installed");
          await refresh(id);
        }
        return did.join(", ") || "already there";
      }
      if (!s.installed || id === "codex" && codexMissing()) {
        did.push(`installed ${await installNewest(id, c)}`);
      } else {
        was = { path: s.path, own: !!saved().own?.[id] };
        const tooOld = !!s.version && older2(s.version, pin.min);
        try {
          old = await toNewest(id, c);
        } catch (e) {
          if (tooOld || c.signal.aborted) throw e;
          did.push(`${s.version} stays, the update did not work`);
        }
        if (old) {
          await refresh(id);
          did.push(`updated ${old} to ${states[id].version}`);
        } else if (tooOld && !did.length) throw new Told(`This ${r.runtime} (${s.version}) is too old, and its newest version could not be asked for. Check the internet connection and try again.`);
      }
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
      if (id === "mistral" || id === "gemini") {
        await browserLogin(id, c);
        if (c.signal.aborted) return;
        await refresh(id);
        if (!states[id].signedIn) throw new Told(states[id].problem ?? "The sign-in was not finished. Try again.");
        return "signed in";
      }
      const p = known(id) ? program(id) : void 0;
      if (!p) throw new Told(`${r.runtime} was installed but cannot be found.`);
      const login = id === "claude" ? ["auth", "login", "--claudeai"] : ["login"];
      const x = await run(p, login, { ms: 10 * 6e4, signal: c.signal, onLine: (l) => {
        const u = /https:\/\/\S+/.exec(l)?.[0];
        if (u) c.url(u);
      } });
      if (c.signal.aborted) return;
      await refresh(id);
      if (!states[id].signedIn) throw new Told(x.timedOut ? "The sign-in was not finished within 10 minutes. Try again." : states[id].problem ?? `The sign-in was not finished. Try again. "${short(x.err || x.out, 200)}"`, { why: "signin", program: r.runtime, command: byHand(p, login) });
      return "signed in";
    }],
    ["verify", "Check the connection and the Nextra tools", async (c) => {
      let m;
      try {
        m = await probe(id, c.signal);
      } catch (e) {
        if (!old || c.signal.aborted || older2(old, pin.min)) throw e;
        await backTo(id, old, was, c);
        m = await probe(id, c.signal);
      }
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

// service/apps.ts
var states2 = {};
var reading2 = /* @__PURE__ */ new Set();
var name2 = () => facts.servers[0]?.name ?? "nextra";
var repo = () => `nextra-studio/${name2()}`;
var isDir = (p) => {
  try {
    return (0, import_node_fs6.statSync)(p).isDirectory();
  } catch {
    return false;
  }
};
function skillsRoot(d = facts.pluginDir) {
  if (!d) return void 0;
  if (isDir((0, import_node_path7.join)(d, "skills"))) return (0, import_node_path7.join)(d, "skills");
  return (0, import_node_fs6.existsSync)((0, import_node_path7.join)(d, name2(), "SKILL.md")) || (0, import_node_fs6.existsSync)((0, import_node_path7.join)(d, "SKILL.md")) ? d : void 0;
}
function skills(d = pluginDir()) {
  const r = skillsRoot(d);
  if (!r) return [];
  const many = (0, import_node_fs6.readdirSync)(r).filter((n) => (0, import_node_fs6.existsSync)((0, import_node_path7.join)(r, n, "SKILL.md"))).map((n) => [n, (0, import_node_path7.join)(r, n)]);
  return many.length || !(0, import_node_fs6.existsSync)((0, import_node_path7.join)(r, "SKILL.md")) ? many : [[name2(), r]];
}
function guides() {
  const all = skills(facts.pluginDir).sort(([a], [b]) => Number(b === name2()) - Number(a === name2()));
  return all.map(([, d]) => (0, import_node_fs6.readFileSync)((0, import_node_path7.join)(d, "SKILL.md"), "utf8").replace(/^\uFEFF?---[\s\S]*?\n---\s*/, "").trim()).join("\n\n---\n\n");
}
var skillFile = () => {
  const r = skillsRoot();
  const p = [r && (0, import_node_path7.join)(r, name2(), "SKILL.md"), facts.pluginDir && (0, import_node_path7.join)(facts.pluginDir, "SKILL.md")].find((x) => x && (0, import_node_fs6.existsSync)(x));
  return p || void 0;
};
var VIBE = () => process.env.VIBE_HOME || (0, import_node_path7.join)(HOME, ".vibe");
var slash = (p) => p.replace(/\\/g, "/");
var GOOGLE = () => (0, import_node_path7.join)(HOME, ".gemini", "config");
function antigravity() {
  const local = process.env.LOCALAPPDATA || (0, import_node_path7.join)(HOME, "AppData", "Local");
  const apps = ["Antigravity.app", "Antigravity IDE.app"].flatMap((a) => [(0, import_node_path7.join)("/Applications", a), (0, import_node_path7.join)(HOME, "Applications", a)]);
  return !!which("agy") || [(0, import_node_path7.join)(local, "agy", "bin", "agy.exe"), (0, import_node_path7.join)(local, "Programs", "antigravity"), (0, import_node_path7.join)(local, "Programs", "Antigravity IDE"), ...process.platform === "darwin" ? apps : []].some((p) => (0, import_node_fs6.existsSync)(p));
}
var googleFile = () => (0, import_node_path7.join)(GOOGLE(), "mcp_config.json");
var googleConfig = () => serverList(googleFile(), "Antigravity");
function serverList(f, app) {
  const text = (0, import_node_fs6.existsSync)(f) ? (0, import_node_fs6.readFileSync)(f, "utf8").replace(/^\uFEFF/, "").trim() : "";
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
function writeServer(f, app) {
  const j = serverList(f, app), { disabled: _, ...old } = j.mcpServers?.[name2()] ?? {};
  (0, import_node_fs6.mkdirSync)((0, import_node_path7.dirname)(f), { recursive: true });
  if ((0, import_node_fs6.existsSync)(f) && !(0, import_node_fs6.existsSync)(`${f}.before-nextra`)) (0, import_node_fs6.copyFileSync)(f, `${f}.before-nextra`);
  (0, import_node_fs6.writeFileSync)(f, JSON.stringify({ ...j, mcpServers: { ...j.mcpServers, [name2()]: { ...old, command: process.platform === "darwin" && which("node") || "node", args: [slash(facts.bridge)] } } }, null, 2) + "\n");
}
function claudeDesktopFile() {
  if (process.platform === "darwin") {
    const d = (0, import_node_path7.join)(HOME, "Library", "Application Support", "Claude");
    return isDir(d) ? (0, import_node_path7.join)(d, "claude_desktop_config.json") : void 0;
  }
  const roaming = (0, import_node_path7.join)(process.env.APPDATA || (0, import_node_path7.join)(HOME, "AppData", "Roaming"), "Claude");
  const store = (0, import_node_path7.join)(process.env.LOCALAPPDATA || (0, import_node_path7.join)(HOME, "AppData", "Local"), "Packages");
  try {
    for (const n of (0, import_node_fs6.readdirSync)(store)) {
      const f = (0, import_node_path7.join)(store, n, "LocalCache", "Roaming", "Claude", "claude_desktop_config.json");
      if (n.startsWith("Claude_") && (0, import_node_fs6.existsSync)(f)) return f;
    }
  } catch {
  }
  return isDir(roaming) ? (0, import_node_path7.join)(roaming, "claude_desktop_config.json") : void 0;
}
var desktopEntry = () => {
  const f = claudeDesktopFile();
  try {
    return f ? serverList(f, "Claude").mcpServers?.[name2()] : void 0;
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
  if (process.platform === "darwin") return ["ChatGPT.app", "Codex.app"].some((a) => (0, import_node_fs6.existsSync)((0, import_node_path7.join)("/Applications", a)) || (0, import_node_fs6.existsSync)((0, import_node_path7.join)(HOME, "Applications", a)));
  const store = (0, import_node_path7.join)(process.env.LOCALAPPDATA || (0, import_node_path7.join)(HOME, "AppData", "Local"), "Packages");
  try {
    return (0, import_node_fs6.readdirSync)(store).some((n) => n.startsWith("OpenAI.Codex_"));
  } catch {
    return false;
  }
}
function vibeDesktop() {
  if (process.platform === "darwin") return ["Vibe.app", "Le Chat.app"].some((a) => (0, import_node_fs6.existsSync)((0, import_node_path7.join)("/Applications", a)) || (0, import_node_fs6.existsSync)((0, import_node_path7.join)(HOME, "Applications", a)));
  return isDir((0, import_node_path7.join)(process.env.LOCALAPPDATA || (0, import_node_path7.join)(HOME, "AppData", "Local"), "Programs", "le-chat-desktop"));
}
var pluginRoot = (id) => (0, import_node_path7.join)(id === "google" ? GOOGLE() : VIBE(), "plugins", name2());
var hasPlugin = (id) => (id === "google" || id === "mistral") && (0, import_node_fs6.existsSync)((0, import_node_path7.join)(pluginRoot(id), "plugin.json"));
var mcpName = (id) => id === "google" ? "mcp_config.json" : "mcp.json";
var SCHEMA = "https://agent-plugins.org/schemas/1.0.0";
function manifests(id) {
  const n = name2(), v = wanted(".claude-plugin"), mac = process.platform === "darwin";
  const about = { name: n, ...v ? { version: v } : {}, description: `${facts.product} tools and skills` };
  const own = ownServer();
  const server = { command: id === "google" && mac && which("node") || "node", args: [slash(own ? (0, import_node_path7.join)(pluginRoot(id), own) : facts.bridge)] };
  const plugin = id === "google" ? about : { $schema: `${SCHEMA}/plugin.schema.json`, ...about };
  const mcp = id === "google" ? { mcpServers: { [n]: server } } : { $schema: `${SCHEMA}/mcp.schema.json`, mcpServers: { [n]: { type: "stdio", ...server } } };
  return [["plugin.json", JSON.stringify(plugin, null, 2) + "\n"], [mcpName(id), JSON.stringify(mcp, null, 2) + "\n"]];
}
function ownServer() {
  const d = pluginDir(), at = /^\$\{CLAUDE_PLUGIN_ROOT\}\/(.+)$/.exec(String((d && readJson2((0, import_node_path7.join)(d, ".mcp.json"))?.mcpServers?.[name2()]?.args?.[0]) ?? ""))?.[1];
  return at && !at.includes("..") && at.includes("/") && (0, import_node_fs6.existsSync)((0, import_node_path7.join)(d, at)) ? at : void 0;
}
var serverFolder = () => ownServer()?.split("/")[0];
var sameFiles = (from, to) => filesIn(from).every((f) => {
  try {
    return (0, import_node_fs6.readFileSync)(f).equals((0, import_node_fs6.readFileSync)((0, import_node_path7.join)(to, (0, import_node_path7.relative)(from, f))));
  } catch {
    return false;
  }
});
function samePlugin(id) {
  const d = pluginRoot(id), sf = serverFolder();
  if (sf && !sameFiles((0, import_node_path7.join)(pluginDir(), sf), (0, import_node_path7.join)(d, sf))) return false;
  return manifests(id).every(([f, text]) => {
    try {
      return (0, import_node_fs6.readFileSync)((0, import_node_path7.join)(d, f), "utf8") === text;
    } catch {
      return false;
    }
  }) && (!skills().length || sameSkills((0, import_node_path7.join)(d, "skills")));
}
function writePlugin(id) {
  if (!skills().length) copySkills("");
  const d = pluginRoot(id), side = (0, import_node_path7.join)((0, import_node_path7.dirname)((0, import_node_path7.dirname)(d)), `${name2()}-plugin`), next2 = `${side}.new`, last = `${side}.old`, sf = serverFolder();
  for (const x of [next2, last]) (0, import_node_fs6.rmSync)(x, { recursive: true, force: true });
  (0, import_node_fs6.mkdirSync)(next2, { recursive: true });
  copySkills((0, import_node_path7.join)(next2, "skills"));
  if (sf) (0, import_node_fs6.cpSync)((0, import_node_path7.join)(pluginDir(), sf), (0, import_node_path7.join)(next2, sf), { recursive: true });
  for (const [f, text] of manifests(id)) (0, import_node_fs6.writeFileSync)((0, import_node_path7.join)(next2, f), text);
  (0, import_node_fs6.mkdirSync)((0, import_node_path7.dirname)(d), { recursive: true });
  try {
    if ((0, import_node_fs6.existsSync)(d)) (0, import_node_fs6.renameSync)(d, last);
  } catch {
    (0, import_node_fs6.rmSync)(next2, { recursive: true, force: true });
    throw new Told(`${id === "google" ? "Antigravity" : "Vibe"} is still using the old version. Close it completely, then press Update again.`);
  }
  (0, import_node_fs6.renameSync)(next2, d);
  try {
    (0, import_node_fs6.rmSync)(last, { recursive: true, force: true });
  } catch {
  }
}
function oldEntry(id) {
  if (id === "google") {
    const e = googleConfig().mcpServers?.[name2()];
    return e ? Object.keys(e).every((k) => ["command", "args", "disabled"].includes(k)) ? "plain" : "changed" : void 0;
  }
  let toml = "";
  try {
    toml = (0, import_node_fs6.readFileSync)((0, import_node_path7.join)(VIBE(), "config.toml"), "utf8");
  } catch {
    return void 0;
  }
  const block = vibeBlock(toml);
  if (!block) return void 0;
  const next2 = toml.slice(toml.indexOf(block) + block.length);
  const ours2 = block.split("\n").slice(1).every((l) => /^\s*(#.*)?$|^[ \t]*(name|transport|command|args)[ \t]*=.*$/.test(l.trimEnd()));
  return ours2 && !/^\s*\[\[?mcp_servers\./.test(next2) ? "plain" : "changed";
}
function dropServer(f, app) {
  const j = serverList(f, app);
  if (!j.mcpServers?.[name2()]) return;
  const { [name2()]: _, ...rest3 } = j.mcpServers;
  if (!(0, import_node_fs6.existsSync)(`${f}.before-nextra`)) (0, import_node_fs6.copyFileSync)(f, `${f}.before-nextra`);
  (0, import_node_fs6.writeFileSync)(f, JSON.stringify({ ...j, mcpServers: rest3 }, null, 2) + "\n");
}
function dropOld(id) {
  if (id === "google") dropServer(googleFile(), "Antigravity");
  else {
    const f = (0, import_node_path7.join)(VIBE(), "config.toml");
    const toml = (0, import_node_fs6.existsSync)(f) ? (0, import_node_fs6.readFileSync)(f, "utf8") : "";
    const block = vibeBlock(toml);
    if (block) {
      (0, import_node_fs6.copyFileSync)(f, `${f}.before-nextra`);
      (0, import_node_fs6.writeFileSync)(f, toml.replace(block, () => ""));
    }
  }
  const at = (0, import_node_path7.join)(id === "google" ? GOOGLE() : VIBE(), "skills");
  for (const [n, from] of skills()) {
    const to = (0, import_node_path7.join)(at, n);
    if (isDir(to) && filesIn(to).every((f) => {
      try {
        return (0, import_node_fs6.readFileSync)(f).equals((0, import_node_fs6.readFileSync)((0, import_node_path7.join)(from, (0, import_node_path7.relative)(to, f))));
      } catch {
        return false;
      }
    })) (0, import_node_fs6.rmSync)(to, { recursive: true, force: true });
  }
}
function installPlugin(id) {
  if (id === "google") googleConfig();
  if (oldEntry(id) === "changed") {
    writeServer(googleFile(), "Antigravity");
    return copySkills((0, import_node_path7.join)(GOOGLE(), "skills"));
  }
  writePlugin(id);
  dropOld(id);
}
function vibeOff() {
  let toml = "";
  try {
    toml = (0, import_node_fs6.readFileSync)((0, import_node_path7.join)(VIBE(), "config.toml"), "utf8");
  } catch {
    return false;
  }
  const list2 = /^[ \t]*disabled_plugins[ \t]*=[ \t]*\[([^\]]*)\]/m.exec(toml)?.[1] ?? "";
  return list2.includes(`"${name2()}"`) || list2.includes(`'${name2()}'`);
}
async function listed(id) {
  if (id === "mistral") {
    if (!which("vibe") && !isDir(VIBE()) && !vibeDesktop()) return void 0;
    if (hasPlugin(id)) {
      if (vibeOff()) throw new Told(`Nextra is switched off in Vibe: take "${name2()}" out of disabled_plugins in ${(0, import_node_path7.join)(VIBE(), "config.toml")}.`);
      return true;
    }
    return !!oldEntry(id);
  }
  if (id === "google") {
    if (!antigravity()) return void 0;
    if (hasPlugin(id)) return true;
    const e = googleConfig().mcpServers?.[name2()];
    return !!e && !e.disabled;
  }
  const p = which(id === "openai" ? "codex" : "claude");
  if (id === "anthropic" && !p && claudeDesktopFile()) return !!desktopEntry();
  if (!p && !(id === "openai" && chatgptDesktop())) return void 0;
  if (id === "openai") {
    const home2 = process.env.CODEX_HOME || (0, import_node_path7.join)(HOME, ".codex");
    let toml = "";
    try {
      toml = (0, import_node_fs6.readFileSync)((0, import_node_path7.join)(home2, "config.toml"), "utf8");
    } catch {
      return false;
    }
    return codexHas(toml, name2(), (market) => isDir((0, import_node_path7.join)(home2, "plugins", "cache", market, name2())));
  }
  const all = await claudePlugins(p);
  syncedVersion = String(all.find((x) => idOf(x) === `${name2()}@synced`)?.version ?? "");
  return all.some((x) => !oldSynced(x));
}
async function claudePlugins(p) {
  const r = await run(p, ["plugin", "list", "--json"], { ms: 45e3 });
  if (r.timedOut) throw new Told("The app did not answer in time. Check again.");
  if (r.code !== 0) {
    const why = short(r.err || r.out, 160);
    throw new Told(`The app could not list its plugins.${why ? ` "${why}"` : " Check again."}`);
  }
  const j = JSON.parse(r.out.slice(Math.max(0, r.out.search(/[[{]/))));
  const all = Array.isArray(j) ? j : j.installed ?? j.plugins ?? [];
  return all.filter((x) => {
    const n = idOf(x);
    return (n === name2() || n.startsWith(`${name2()}@`)) && x.enabled !== false && x.installed !== false;
  });
}
var idOf = (x) => String(x.id ?? x.pluginId ?? x.name ?? "");
var syncedVersion = "";
var oldSynced = (x) => idOf(x) === `${name2()}@synced` && older(String(x.version ?? "0"), wanted(".claude-plugin"));
async function look2(id) {
  if (reading2.has(id)) return;
  reading2.add(id);
  try {
    let c = await listed(id);
    if (c) await newest();
    if (c && id === "anthropic" && claudeDesktopFile() && !desktopEntry()) c = false;
    const at = c ? configured(id) : void 0;
    const version = c ? versionOf(id) : "", top = knownNewest();
    states2[id] = c === void 0 ? { installed: false, connected: false } : at && !(0, import_node_fs6.existsSync)(at) ? { installed: true, connected: false, problem: "Nextra here needs an update: press Connect." } : { installed: true, connected: c, ...version ? { version, newest: top, update: older(version, top) } : {} };
  } catch (e) {
    states2[id] = { installed: true, connected: null, problem: short(e.message, 240) };
  } finally {
    reading2.delete(id);
  }
}
function appStates(again) {
  for (const a of APPS) if (again || !states2[a.id]) void look2(a.id);
  return Object.fromEntries(APPS.map((a) => [a.id, { ...states2[a.id] ?? { installed: false, connected: null }, ...waiting.get(a.id), ...a.id === "anthropic" && claudeDesktopFile() ? { page: true } : {}, ...reading2.has(a.id) ? { checking: true } : {} }]));
}
var WHERE = {
  openai: "The Codex part of ChatGPT desktop was not found on this computer. Install ChatGPT desktop with Codex, then try again.",
  anthropic: "Claude was not found on this computer. Install Claude desktop from claude.ai/download, then try again.",
  google: "Antigravity was not found on this computer. Install it from antigravity.google, then try again.",
  mistral: "Mistral Vibe was not found on this computer. Install it, then try again."
};
function source() {
  for (const d of [facts.pluginDir && (0, import_node_path7.join)(facts.pluginDir, "..", "..")]) if (d && (0, import_node_fs6.existsSync)((0, import_node_path7.join)(d, ".claude-plugin", "marketplace.json")) && (0, import_node_fs6.existsSync)((0, import_node_path7.join)(d, ".agents", "plugins", "marketplace.json"))) return d;
  return ownMarket() ?? repo();
}
function hasGit() {
  const g = which("git");
  return !!g && (process.platform !== "darwin" || g !== "/usr/bin/git" || ["/Library/Developer/CommandLineTools/usr/bin/git", "/Applications/Xcode.app"].some((p) => (0, import_node_fs6.existsSync)(p)));
}
function ownMarket() {
  const from = pluginDir(), n = name2();
  if (!facts.dataDir || !from || ![".claude-plugin", ".codex-plugin"].every((k) => (0, import_node_fs6.existsSync)((0, import_node_path7.join)(from, k, "plugin.json")))) return void 0;
  const d = (0, import_node_path7.join)(facts.dataDir, "marketplace");
  if (hasGit() && !(0, import_node_fs6.existsSync)(d)) return void 0;
  const put = (f, o) => {
    (0, import_node_fs6.mkdirSync)((0, import_node_path7.dirname)(f), { recursive: true });
    (0, import_node_fs6.writeFileSync)(f, JSON.stringify(o, null, 2) + "\n");
  };
  (0, import_node_fs6.rmSync)((0, import_node_path7.join)(d, "plugin"), { recursive: true, force: true });
  (0, import_node_fs6.cpSync)(from, (0, import_node_path7.join)(d, "plugin"), { recursive: true });
  put((0, import_node_path7.join)(d, ".claude-plugin", "marketplace.json"), { name: n, owner: { name: "Nextra" }, plugins: [{ name: n, source: "./plugin", version: wanted(".claude-plugin") }] });
  put((0, import_node_path7.join)(d, ".agents", "plugins", "marketplace.json"), { name: n, plugins: [{ name: n, source: { source: "local", path: "./plugin" }, policy: { installation: "AVAILABLE", authentication: "ON_INSTALL" }, category: "Design" }] });
  return d;
}
function copySkills(to) {
  const all = skills();
  if (!all.length) throw new Told(`The Nextra tools were added, but the skill is not part of this installation. Reinstall ${facts.product}, then press Connect again.`);
  for (const [n, from] of all) (0, import_node_fs6.cpSync)(from, (0, import_node_path7.join)(to, n), { recursive: true });
}
var filesIn = (d) => (0, import_node_fs6.readdirSync)(d, { withFileTypes: true }).flatMap((e) => e.isDirectory() ? filesIn((0, import_node_path7.join)(d, e.name)) : [(0, import_node_path7.join)(d, e.name)]);
function sameSkills(to) {
  const all = skills();
  return all.length > 0 && all.every(([n, from]) => filesIn(from).every((f) => {
    try {
      return (0, import_node_fs6.readFileSync)(f).equals((0, import_node_fs6.readFileSync)((0, import_node_path7.join)(to, n, (0, import_node_path7.relative)(from, f))));
    } catch {
      return false;
    }
  }));
}
var readJson2 = (p) => {
  try {
    return JSON.parse((0, import_node_fs6.readFileSync)(p, "utf8"));
  } catch {
    return void 0;
  }
};
var CODEX = () => process.env.CODEX_HOME || (0, import_node_path7.join)(HOME, ".codex");
var CLAUDE = () => process.env.CLAUDE_CONFIG_DIR || (0, import_node_path7.join)(HOME, ".claude");
var claudeVersion = () => {
  const have = readJson2((0, import_node_path7.join)(CLAUDE(), "plugins", "installed_plugins.json"))?.plugins?.[`${name2()}@${name2()}`];
  return String((Array.isArray(have) ? have.find((x) => x.scope === "user") ?? have[0] : have)?.version ?? "");
};
var versionsIn = (d) => {
  try {
    return (0, import_node_fs6.readdirSync)(d).filter((v) => /^\d+\.\d+/.test(v)).sort((a, b) => older(a, b) ? -1 : 1);
  } catch {
    return [];
  }
};
var cache = (id) => (0, import_node_path7.join)(id === "openai" ? CODEX() : CLAUDE(), "plugins", "cache", name2(), name2());
var versionOf = (id) => id === "anthropic" ? claudeVersion() || syncedVersion : id === "openai" ? versionsIn(cache(id)).pop() ?? "" : String(readJson2((0, import_node_path7.join)(pluginRoot(id), "plugin.json"))?.version ?? "");
function dropOldVersions(id) {
  if (id !== "anthropic" && id !== "openai") return;
  const at = cache(id), now = id === "anthropic" ? claudeVersion() : versionOf(id);
  if (!now || !(0, import_node_fs6.existsSync)((0, import_node_path7.join)(at, now))) return;
  const used = (v) => {
    try {
      return (0, import_node_fs6.readdirSync)((0, import_node_path7.join)(at, v, ".in_use")).some((pid) => {
        try {
          process.kill(Number(pid), 0);
          return true;
        } catch (e) {
          return e.code === "EPERM";
        }
      });
    } catch {
      return false;
    }
  };
  for (const v of versionsIn(at)) if (v !== now && !used(v)) try {
    (0, import_node_fs6.rmSync)((0, import_node_path7.join)(at, v), { recursive: true, force: true });
  } catch {
  }
}
var vibeBlock = (toml) => toml.split(/^(?=[ \t]*\[)/m).find((p) => /^[ \t]*\[\[mcp_servers\]\]/.test(p) && new RegExp(`^[ 	]*name[ 	]*=[ 	]*"${name2()}"`, "m").test(p));
function configured(id) {
  if (hasPlugin(id)) return readJson2((0, import_node_path7.join)(pluginRoot(id), mcpName(id)))?.mcpServers?.[name2()]?.args?.[0];
  if (id === "google") {
    try {
      return googleConfig().mcpServers?.[name2()]?.args?.[0];
    } catch {
      return void 0;
    }
  }
  if (id === "anthropic") return desktopEntry()?.args?.[0];
  if (id !== "mistral") return void 0;
  let toml = "";
  try {
    toml = (0, import_node_fs6.readFileSync)((0, import_node_path7.join)(VIBE(), "config.toml"), "utf8");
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
  const n = name2(), ours2 = `${n}@${n}`;
  const result = (now, want) => older(now, want) ? `version ${now} is installed; ${want} is not available from the plugin's source yet` : "updated";
  if (id === "anthropic") {
    const installed = claudeVersion;
    const want = wanted(".claude-plugin");
    if (!installed() || !older(installed(), want)) return void 0;
    return async () => {
      const src = source(), known3 = readJson2((0, import_node_path7.join)(CLAUDE(), "plugins", "known_marketplaces.json"))?.[n]?.source?.path;
      if (known3 && (!(0, import_node_fs6.existsSync)(known3) || src !== repo() && (0, import_node_path7.resolve)(known3) !== (0, import_node_path7.resolve)(src))) {
        await cli(["plugin", "marketplace", "remove", n]);
        await cli(["plugin", "marketplace", "add", src]);
        await cli(["plugin", "install", ours2, "--scope", "user"]);
      } else {
        await cli(["plugin", "marketplace", "update", n]);
        await cli(["plugin", "update", ours2, "--scope", "user"]);
      }
      return result(installed(), want);
    };
  }
  if (id === "openai") {
    const installed = () => versionOf("openai");
    const want = wanted(".codex-plugin");
    if (!installed() || !older(installed(), want)) return void 0;
    return async () => {
      const src = source();
      let toml = "";
      try {
        toml = (0, import_node_fs6.readFileSync)((0, import_node_path7.join)(CODEX(), "config.toml"), "utf8");
      } catch {
      }
      if (src === repo() && new RegExp(`^\\[marketplaces\\.(?:${n}|"${n}")\\][^\\[]*?^source_type[ \\t]*=[ \\t]*"git"`, "m").test(toml)) {
        await cli(["plugin", "marketplace", "upgrade", n]);
        await cli(["plugin", "add", ours2]);
      } else {
        await cli(["plugin", "marketplace", "remove", n], /not (found|configured|added)/i);
        try {
          await cli(["plugin", "marketplace", "add", src]);
          await cli(["plugin", "add", ours2]);
        } catch (e) {
          throw new Told(`The old Nextra plugin was removed, but the new one could not be added. Check the internet connection, then press Connect again. ${e.message}`);
        }
      }
      return result(installed(), want);
    };
  }
  const old = hasPlugin(id) ? void 0 : oldEntry(id);
  if (old !== "changed") {
    if (hasPlugin(id) && !oldEntry(id) && samePlugin(id)) return void 0;
    return async () => {
      installPlugin(id);
      return "updated";
    };
  }
  const to = (0, import_node_path7.join)(id === "google" ? GOOGLE() : VIBE(), "skills");
  const moved = elsewhere(id);
  if (!moved && (!skills().length || sameSkills(to))) return void 0;
  return async () => {
    if (moved && id === "google") writeServer(googleFile(), "Antigravity");
    else if (moved) {
      const f = (0, import_node_path7.join)(VIBE(), "config.toml"), old2 = (0, import_node_fs6.readFileSync)(f, "utf8"), block = vibeBlock(old2);
      (0, import_node_fs6.copyFileSync)(f, `${f}.before-nextra`);
      (0, import_node_fs6.writeFileSync)(f, old2.replace(block, () => block.replace(/^([ \t]*args[ \t]*=[ \t]*\[[ \t]*)("(?:\\.|[^"\\])*"|'[^']*')/m, (_, a) => a + JSON.stringify(slash(facts.bridge)))));
    }
    copySkills(to);
    return "updated";
  };
}
var waiting = /* @__PURE__ */ new Map();
function appRestart(id, how) {
  const did = () => {
    waiting.delete(id);
    if (states2[id]) states2[id].step = void 0;
  };
  if (how === "done") {
    did();
    return {};
  }
  return { job: restartApp(id, did) };
}
function appRemove(id) {
  const app = APPS.find((a) => a.id === id), n = name2(), none = /not (found|installed|configured|added)|no (such|plugin|marketplace)|unknown/i;
  if (!app) throw new Told("Unknown app.");
  return startJob([
    ["remove", `Take Nextra out of ${app.target}`, async (c) => {
      c.detail("This can take a minute.");
      const file = id === "anthropic" ? claudeDesktopFile() : void 0;
      if (id === "openai" || id === "anthropic") {
        const p = which(id === "openai" ? "codex" : "claude");
        if (!p && id === "openai") throw new Told("The Codex program that manages the plugins was not found. In ChatGPT, open Plugins, choose Nextra and remove it there.");
        for (const args of p ? [["plugin", id === "openai" ? "remove" : "uninstall", `${n}@${n}`], ["plugin", "marketplace", "remove", n]] : []) {
          const r = await run(p, args, { ms: 2 * 6e4, signal: c.signal });
          if (r.code !== 0 && !none.test(r.out + r.err)) throw new Told(`Nextra could not be removed. Close ${app.target}, then try again. "${short(r.err || r.out, 200)}"`);
        }
        if (file) dropServer(file, "Claude");
      } else {
        try {
          (0, import_node_fs6.rmSync)(pluginRoot(id), { recursive: true, force: true });
        } catch {
          throw new Told(`${app.target} is still using Nextra. Close it completely, then try again.`);
        }
        dropOld(id);
      }
      await look2(id);
      if (states2[id]?.connected) throw new Told(`${app.target} still lists Nextra. Close it completely, then try again.`);
      const desk = id === "anthropic" ? !!file : id === "mistral" ? vibeDesktop() : true;
      if (desk && canRestart(id)) waiting.set(id, { restart: DESK[id].name, gone: true });
      else waiting.delete(id);
      return "removed";
    }]
  ]);
}
async function appPage(id) {
  if (id !== "anthropic" || !claudeDesktopFile()) throw new Told("Claude desktop was not found on this computer.");
  const url = `claude://claude.ai/customize/plugins/new?marketplace=${repo()}&plugin=${name2()}`;
  await run(process.platform === "win32" ? (0, import_node_path7.join)(process.env.SystemRoot ?? "C:\\Windows", "explorer.exe") : "/usr/bin/open", [url], { ms: 15e3 });
  return {};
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
  const n = name2();
  const install = {
    anthropic: async () => {
      const code = !!which("claude"), file = claudeDesktopFile();
      if (code) {
        await cli(["plugin", "marketplace", "add", source()]);
        await cli(["plugin", "install", `${n}@${n}`, "--scope", "user"]);
      }
      if (file) writeServer(file, "Claude");
      if (code && (await claudePlugins(which("claude"))).some(oldSynced)) await cli(["plugin", "disable", `${n}@synced`]);
      return code && file ? "plugin installed, tools added to Claude desktop" : code ? "plugin installed" : "tools added to Claude desktop";
    },
    openai: async () => {
      (0, import_node_fs6.mkdirSync)(CODEX(), { recursive: true });
      await cli(["plugin", "marketplace", "add", source()]);
      await cli(["plugin", "add", `${n}@${n}`]);
      return "plugin installed";
    },
    google: async () => {
      installPlugin("google");
      return "plugin installed";
    },
    mistral: async () => {
      installPlugin("mistral");
      return "plugin installed";
    }
  };
  let had = false, same = false;
  const steps = [
    ["find", `Find ${app.target}`, async (j) => {
      let c = await listed(id);
      if (c === void 0) throw new Told(WHERE[id]);
      if (await fetchNewest(j.signal)) c = await listed(id);
      had = !!c;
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
        same = true;
        return "already added";
      }
      c.detail("This can take a minute.");
      return install[id]();
    }],
    ["tools", "Check the Nextra tools", async () => (await appTest()).text],
    ["verify", `Check in ${app.target}`, async () => {
      await look2(id);
      if (!states2[id]?.connected) throw new Told(states2[id]?.problem ?? `${app.target} does not list Nextra yet. Restart it and check again.`);
      dropOldVersions(id);
      if (same) return "up to date";
      const left = { openai: "Restart ChatGPT desktop and start a new chat.", anthropic: claudeDesktopFile() ? process.platform === "darwin" ? "Quit Claude completely (Cmd+Q) and open it again." : "Quit Claude completely (its icon by the clock, Quit) and open it again." : "Start a new chat in Claude Code.", google: "Restart Antigravity and start a new chat.", mistral: vibeDesktop() ? "Start a new Vibe session. In the Vibe desktop app, choose Code, not Work." : "Start a new Vibe session." }[id];
      states2[id].step = left;
      const desk = id === "anthropic" ? !!claudeDesktopFile() : id === "mistral" ? !!vibeDesktop() : true;
      if (desk && canRestart(id)) waiting.set(id, { restart: DESK[id].name, ...id === "mistral" ? { then: "In Vibe, choose Code at the top left, not Work. Mistral has not opened Work for programs on this computer yet." } : {} });
      return left;
    }]
  ];
  return startJob(steps);
}
async function appTest() {
  if (!facts.bridge || !(0, import_node_fs6.existsSync)(facts.bridge)) throw new Told(`The ${facts.product} tools were not found. Reinstall ${facts.product}.`);
  const m = await Mcp.open({ name: name2(), command: "node", args: [facts.bridge], env: facts.servers[0]?.env }, accountEnv(), 3e4);
  try {
    const tools = m.tools.map((t) => t.name);
    if (!tools.length) throw new Told("The Nextra tools started but offered no tool.");
    return { text: `${tools.length} tools answer: ${tools.join(", ")}`, tools };
  } finally {
    m.close();
  }
}
function universal(what) {
  const b = slash(facts.bridge), n = name2();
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
      return { text: (0, import_node_fs6.readFileSync)(f, "utf8"), path: f };
    }
    case "plugin": {
      const d = pluginDir();
      if (!d || !isDir(d)) throw new Told("The plugin package is not part of this installation.");
      return { path: d };
    }
    default:
      throw new Told("Unknown item.");
  }
}

// service/chat.ts
var import_node_fs8 = require("node:fs");
var import_node_os2 = require("node:os");
var import_node_path9 = require("node:path");

// service/litellm.ts
var import_node_crypto3 = require("node:crypto");
var import_node_readline2 = require("node:readline");
var import_node_fs7 = require("node:fs");
var import_promises2 = require("node:fs/promises");
var import_node_path8 = require("node:path");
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
var home = () => (0, import_node_path8.join)(WIN ? process.env.LOCALAPPDATA ?? (0, import_node_path8.join)(HOME, "AppData", "Local") : MAC ? (0, import_node_path8.join)(HOME, "Library", "Application Support") : (0, import_node_path8.join)(HOME, ".local", "share"), "NextraConnect");
var envDir = () => process.env.NEXTRA_LITELLM_ENV || (0, import_node_path8.join)(home(), `litellm-${VERSION}`);
var python = () => (0, import_node_path8.join)(envDir(), WIN ? "Scripts" : "bin", WIN ? "python.exe" : "python");
var ready = () => (0, import_node_fs7.existsSync)(python()) && (!!process.env.NEXTRA_LITELLM_ENV || (0, import_node_fs7.existsSync)((0, import_node_path8.join)(envDir(), "nextra-ok")));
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
    const dir = (0, import_node_path8.join)(home(), "run"), file = (0, import_node_path8.join)(dir, "gateway.py");
    (0, import_node_fs7.mkdirSync)(dir, { recursive: true });
    (0, import_node_fs7.writeFileSync)(file, `# The model gateway for bring-your-own-key: LiteLLM's library behind stdin / stdout, one JSON object per line. No web server and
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


def spent(model, u):
    """tokens of one request, and dollars where LiteLLM's own price list has this model"""
    d = u.model_dump() if hasattr(u, "model_dump") else dict(u)
    n = lambda k: int(d.get(k) or 0)
    kept = int((d.get("prompt_tokens_details") or {}).get("cached_tokens") or 0) or n("cache_read_input_tokens")
    o = {"in": n("prompt_tokens"), "out": n("completion_tokens"), "cached": kept}
    try:
        if (litellm.get_model_info(model).get("input_cost_per_token") or 0) > 0:
            a, b = litellm.cost_per_token(model=model, prompt_tokens=o["in"], completion_tokens=o["out"], usage_object=u)
            o["usd"] = a + b
    except Exception:
        pass                            # no price known: tokens only
    return o


def work(i, body, key, base):
    try:
        kw = dict(body, stream=True, timeout=600, num_retries=0)
        if base:
            kw["api_base"] = base
        if key:
            kw["api_key"] = key
        if not base:                    # a server of the person's own may refuse a field it does not know
            kw["stream_options"] = {"include_usage": True}
        used = None
        for c in litellm.completion(**kw):
            if i not in live:
                return
            used = getattr(c, "usage", None) or used
            say({"id": i, "chunk": c.model_dump(exclude_none=True)})
        if used:
            say({"id": i, "chunk": {"spent": spent(body["model"], used)}})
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
  const open2 = /* @__PURE__ */ new Map();
  let dead = "", idle;
  const rest3 = () => {
    clearTimeout(idle);
    if (dead || open2.size) return;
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
      for (const w of open2.values()) w.push({ dead: m });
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
      open2.set(id, { push });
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
        open2.delete(id);
        signal.removeEventListener("abort", stop);
        rest3();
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
        rest3();
        res(raw);
      } else open2.get(o.id)?.push(o);
    });
  });
}
async function getUv(c) {
  const own = (0, import_node_path8.join)(home(), "bin", WIN ? "uv.exe" : "uv");
  const p = which("uv") ?? ((0, import_node_fs7.existsSync)(own) ? own : void 0);
  if (p) return p;
  const f = UV_FILE[`${process.platform}-${process.arch}`];
  if (!f) throw new Told("Your own API key is not supported on this kind of computer yet.");
  c.detail("Downloading the installer.");
  const r = await fetch(`https://github.com/astral-sh/uv/releases/download/${UV}/${f[0]}`, { signal: c.signal });
  if (!r.ok) throw new Told(`The download did not finish (${r.status}). Try again.`);
  const b = Buffer.from(await r.arrayBuffer());
  if ((0, import_node_crypto3.createHash)("sha256").update(b).digest("hex") !== f[1]) throw new Told("The download was not what was expected, so it was not used. Try again later.");
  const tmp = (0, import_node_path8.join)(home(), "uv-unpack");
  (0, import_node_fs7.rmSync)(tmp, { recursive: true, force: true });
  (0, import_node_fs7.mkdirSync)(tmp, { recursive: true });
  (0, import_node_fs7.mkdirSync)((0, import_node_path8.join)(home(), "bin"), { recursive: true });
  (0, import_node_fs7.writeFileSync)((0, import_node_path8.join)(tmp, f[0]), b);
  const x = await run(WIN ? (0, import_node_path8.join)(process.env.SystemRoot ?? "C:\\Windows", "System32", "tar.exe") : "/usr/bin/tar", ["-xf", f[0]], { cwd: tmp, ms: 6e4 });
  const found = [tmp, ...(0, import_node_fs7.readdirSync)(tmp).map((n) => (0, import_node_path8.join)(tmp, n)).filter((d) => (0, import_node_fs7.statSync)(d).isDirectory())].map((d) => (0, import_node_path8.join)(d, WIN ? "uv.exe" : "uv")).find(import_node_fs7.existsSync);
  if (x.code !== 0 || !found) throw new Told(`The installer could not be unpacked. "${short(x.err)}"`);
  (0, import_node_fs7.copyFileSync)(found, own);
  if (!WIN) (0, import_node_fs7.chmodSync)(own, 493);
  (0, import_node_fs7.rmSync)(tmp, { recursive: true, force: true });
  return own;
}
function dropUnused() {
  try {
    for (const n of (0, import_node_fs7.readdirSync)(home())) {
      const d = (0, import_node_path8.join)(home(), n), mark = (0, import_node_path8.join)(d, "nextra-ok");
      if (/^litellm-[\d.]+$/.test(n) && d !== envDir() && (!(0, import_node_fs7.existsSync)(mark) || Date.now() - (0, import_node_fs7.statSync)(mark).mtimeMs > 30 * 864e5)) void (0, import_promises2.rm)(d, { recursive: true, force: true }).catch(() => {
      });
    }
  } catch {
  }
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
  const root = (0, import_node_path8.dirname)(envDir()), old = `${envDir()}.old-`;
  try {
    if ((0, import_node_fs7.existsSync)(envDir())) (0, import_node_fs7.renameSync)(envDir(), `${old}${Date.now()}`);
  } catch {
  }
  try {
    for (const n of (0, import_node_fs7.readdirSync)(root)) if ((0, import_node_path8.join)(root, n).startsWith(old)) void (0, import_promises2.rm)((0, import_node_path8.join)(root, n), { recursive: true, force: true }).catch(() => {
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
        (0, import_node_fs7.writeFileSync)((0, import_node_path8.join)(envDir(), "nextra-ok"), VERSION);
        dropUnused();
        installing = "";
      })]
    ]);
  },
  running: () => !!starting,
  /** the running gateway, set for this provider, key and address */
  async ensure(p, key, baseUrl) {
    if (!p.noKey && !key && p.id !== "custom") throw new Told(`Save your ${p.label} key under AI Connections first.`);
    if (p.needsUrl) checkUrl(baseUrl);
    if (ready()) try {
      const t = /* @__PURE__ */ new Date();
      (0, import_node_fs7.utimesSync)((0, import_node_path8.join)(envDir(), "nextra-ok"), t, t);
    } catch {
    }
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
    const q2 = at[id];
    if (!q2 || !key && !p.noKey && !p.needsUrl) return { models: [] };
    const none = (why) => new Told(`The model list of ${p.label} could not be read${why}. Type the name of a model.`);
    let j;
    try {
      const r = await fetch(q2[0], { headers: q2[1], signal: AbortSignal.timeout(15e3), redirect: "error" });
      if (!r.ok) throw r.status === 401 || r.status === 403 || /api.key.not.valid|invalid.api.key/i.test(await r.text().catch(() => "")) ? new Told(problem(401, "")) : none(` (${r.status})`);
      j = await r.json();
    } catch (e) {
      throw e instanceof Told ? e : none("");
    }
    const out = listed2(j, p.prefer);
    await addSight(p, out.models, q2[1], baseUrl);
    listedAt.set(whose(p, baseUrl), Date.now());
    return out;
  }
};

// service/chat.ts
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
    let name3 = (0, import_node_path9.basename)((f.name ?? "").replace(/\\/g, "/")).replace(/[^\p{L}\p{N}_.\- ]/gu, "_").trim().replace(/\.+$/, "").slice(-120);
    if (!name3 || name3.startsWith(".")) name3 = `file${out.length + 1}${name3}`;
    (0, import_node_fs8.mkdirSync)(dir, { recursive: true });
    let p = (0, import_node_path9.join)(dir, name3);
    for (let i = 2; (0, import_node_fs8.existsSync)(p); i++) p = (0, import_node_path9.join)(dir, `${i}_${name3}`);
    (0, import_node_fs8.writeFileSync)(p, bytes);
    out.push(p);
  }
  return out;
}
var PREFIX = "nextra-chat-";
function cleanOld() {
  try {
    for (const n of (0, import_node_fs8.readdirSync)((0, import_node_os2.tmpdir)())) if (n.startsWith(PREFIX) || n.startsWith("nextra-probe-")) {
      const p = (0, import_node_path9.join)((0, import_node_os2.tmpdir)(), n);
      const age = Date.now() - (0, import_node_fs8.statSync)(p).mtimeMs;
      try {
        if (age > 2 * 864e5) (0, import_node_fs8.rmSync)(p, { recursive: true, force: true });
        else if (age > 36e5 && !(0, import_node_fs8.readdirSync)(p).length) (0, import_node_fs8.rmdirSync)(p);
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
    const t = guides();
    return t && `How to work with the tools:

${t}`;
  } catch {
    return "";
  }
};
var inline = (files) => files.filter((f) => /\.(txt|csv|tsv|json|md|xml|ya?ml|log|py|cs)$/i.test(f)).map((f) => `--- ${(0, import_node_path9.basename)(f)}
${(0, import_node_fs8.readFileSync)(f, "utf8").slice(0, 4e4)}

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
    rest2(c);
  });
  return id;
}
function rest2(c) {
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
    (0, import_node_fs8.mkdirSync)(c.dir, { recursive: true });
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
  const files = writeFiles((0, import_node_path9.join)(c.dir, "attached"), a.files);
  let earlier = fresh ? writeFiles((0, import_node_path9.join)(c.dir, "earlier"), a.earlier) : [];
  if (fresh && c.slept && !earlier.length) earlier = c.files.filter((f) => (0, import_node_fs8.existsSync)(f));
  c.slept = false;
  c.files.push(...files);
  const text = (fresh ? `${ROLE()}

${skillText()}

---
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
  const files = writeFiles((0, import_node_path9.join)(c.dir, "attached"), a.files);
  const prompt = (!c.past.length && a.history?.trim() ? `Earlier in this chat (oldest first):
${a.history.trim()}

---
` : "") + list("The person attached (full paths):", files) + inline(files) + a.prompt;
  const past = c.past;
  c.past = [];
  const key = a.keys?.[p.id];
  const r = await nativeTurn({ spent: (s) => addSpent(run2, s), pictures: () => litellm.sees(p, model, key, a.baseUrl), refused: () => litellm.refusedPictures(p, model, a.baseUrl), chat: gate.chat, model: baseModel(p, model), system: `${ROLE()}

${skillText()}`, prompt, images: a.images ?? [], servers, past, emit, signal: run2.abort.signal, steer: run2.steer });
  c.past = r.messages;
  return r.final;
}
function spentText(s) {
  const n = s.in + s.out, tokens = n < 1e3 ? `${n}` : n < 1e6 ? `${(n / 1e3).toFixed(n < 1e4 ? 1 : 0)}k` : `${(n / 1e6).toFixed(1)}M`;
  return `${tokens} tokens${s.usd === void 0 ? "" : s.usd < 0.01 ? ", under $0.01" : `, about $${s.usd.toFixed(2)}`}`;
}
function addSpent(r, s) {
  const h = r.spent;
  r.spent = { in: (h?.in ?? 0) + s.in, out: (h?.out ?? 0) + s.out, cached: (h?.cached ?? 0) + s.cached, usd: s.usd === void 0 || h && h.usd === void 0 ? void 0 : (h?.usd ?? 0) + s.usd };
}
var pollChat = (id, n) => pollRun(runs.get(id), n);
function pollRun(r, n) {
  if (!r) return { events: [], done: true, error: "This request is no longer running." };
  const events = n !== void 0 && r.sent?.n === n ? r.sent.events : r.events.splice(0);
  if (n !== void 0) r.sent = { n, events };
  return { events, done: r.done && !r.events.length, final: r.final, error: r.error, model: r.model, ...r.spent ? { usage: spentText(r.spent) } : {} };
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

// service/main.ts
var ops = {
  hello: (a) => {
    Object.assign(facts, a);
    cleanOld();
    return {};
  },
  status: (a) => ({ runtimes: runtimeStates(!!a.refresh), apps: appStates(!!a.refresh), byok: litellm.state(), product: productState(), node: { version: process.version } }),
  connect: (a) => {
    return { job: a.update ? updateRuntime(a.runtime) : connectRuntime(a.runtime) };
  },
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
  "app.connect": (a) => a.restart ? appRestart(a.app, a.restart) : a.page ? appPage(a.app) : a.remove ? { job: appRemove(a.app) } : { job: appConnect(a.app) },
  // one name for both: the hosts pass on only the names they know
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
beforeUpdate.run = dropRuntime;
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
