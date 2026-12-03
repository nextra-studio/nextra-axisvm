using System;
using System.Collections.Concurrent;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Text;
using System.Text.RegularExpressions;
using System.Web.Script.Serialization;

namespace NextraAxisVM.Assistant
{
    /// <summary>
    /// CLI mode of the panel (ported from NextraRhinoGh's CliRunner): the person's own AI command-line tool (Claude Code
    /// `claude`, OpenAI `codex`, Google `gemini`) with their own subscription does the thinking and works THIS AxisVM through
    /// the NextraAxisVM MCP bridge (NEXTRA_AXISVM_PID = this process), exactly as the desktop apps do. Only the NextraAxisVM
    /// tools are pre-approved. The request goes in on stdin (never on a command line); the CLI's JSON event stream comes
    /// back as steps the panel shows (cliPoll).
    /// </summary>
    internal static class CliRunner
    {
        public static readonly string[] Known = { "claude", "codex", "gemini" };
        public static string Label(string id) { return id == "claude" ? "Claude Code" : id == "codex" ? "Codex (OpenAI)" : id == "gemini" ? "Gemini CLI" : id; }
        static readonly JavaScriptSerializer Json = new JavaScriptSerializer { MaxJsonLength = 16 * 1024 * 1024 };

        sealed class Run
        {
            public Process P;
            public readonly ConcurrentQueue<Dictionary<string, object>> Events = new ConcurrentQueue<Dictionary<string, object>>();
            public volatile bool Done;
            public string Final = "", Error;
            public string Cli, Model, Asked;      // Model: what the CLI reports it runs on (live), Asked: the model the panel passed
            public DateTime Started = DateTime.Now;
        }
        static readonly ConcurrentDictionary<string, Run> Runs = new ConcurrentDictionary<string, Run>();
        static int _next;
        static Dictionary<string, string> _found;

        /// <summary>Installed CLIs: id -> path (cached; refresh re-reads).</summary>
        public static Dictionary<string, string> Detect(bool refresh = false)
        {
            if (_found != null && !refresh) return _found;
            var d = new Dictionary<string, string>();
            foreach (var id in Known)
            {
                var p = Which(id);
                if (p != null) d[id] = p;
            }
            return _found = d;
        }

        static string Which(string name)
        {
            try
            {
                var psi = new ProcessStartInfo("where.exe", name) { RedirectStandardOutput = true, RedirectStandardError = true, UseShellExecute = false, CreateNoWindow = true };
                using (var p = Process.Start(psi))
                {
                    var o = p.StandardOutput.ReadToEnd();
                    p.WaitForExit(5000);
                    var lines = o.Split('\n').Select(x => x.Trim()).Where(x => x.Length > 0).ToList();
                    return lines.FirstOrDefault(x => x.EndsWith(".exe", StringComparison.OrdinalIgnoreCase))
                        ?? lines.FirstOrDefault(x => x.EndsWith(".cmd", StringComparison.OrdinalIgnoreCase));
                }
            }
            catch { return null; }
        }

        /// <summary>(file, args) to start a CLI: an npm .cmd shim is resolved to `node script`, so every argument is passed
        /// as its own argument (no shell quoting of paths or config values).</summary>
        static Tuple<string, List<string>> Launcher(string path)
        {
            if (path.EndsWith(".cmd", StringComparison.OrdinalIgnoreCase))
            {
                var text = File.ReadAllText(path);
                var m = Regex.Match(text, @"%(?:~)?dp0%?\\?([^""%]+?\.(?:js|mjs|cjs))", RegexOptions.IgnoreCase);
                if (m.Success)
                {
                    var script = Path.GetFullPath(Path.Combine(Path.GetDirectoryName(path), m.Groups[1].Value.TrimStart('\\')));
                    var node = Path.Combine(Path.GetDirectoryName(path), "node.exe");
                    return Tuple.Create(File.Exists(node) ? node : "node", new List<string> { script });
                }
            }
            return Tuple.Create(path, new List<string>());
        }

        /// <summary>Windows command-line quoting of one argument (CommandLineToArgvW rules).</summary>
        static string Quote(string a)
        {
            if (a.Length > 0 && a.IndexOfAny(new[] { ' ', '\t', '"' }) < 0) return a;
            var sb = new StringBuilder("\"");
            int bs = 0;
            foreach (var c in a)
            {
                if (c == '\\') { bs++; continue; }
                if (c == '"') { sb.Append('\\', bs * 2 + 1); sb.Append('"'); bs = 0; continue; }
                sb.Append('\\', bs); bs = 0; sb.Append(c);
            }
            sb.Append('\\', bs * 2);
            return sb.Append('"').ToString();
        }

        static Dictionary<string, object> ServerJson(string command, List<string> args, Dictionary<string, string> env)
        {
            var j = new Dictionary<string, object> { { "command", command }, { "args", args.ToArray() } };
            if (env.Count > 0) j["env"] = env;
            return j;
        }

        static string Toml(string s) { return "\"" + (s ?? "").Replace("\\", "/").Replace("\"", "\\\"") + "\""; }

        /// the person's attachments as files in the run folder: {name, data} with data a data: URL; at most 6, 8 MB each
        static List<string> WriteFiles(string dir, IEnumerable<object> files)
        {
            var list = new List<string>();
            foreach (var o in files ?? Enumerable.Empty<object>())
            {
                if (list.Count >= 6) break;
                var d = o as Dictionary<string, object>;
                if (d == null) continue;
                object n, u;
                d.TryGetValue("name", out n); d.TryGetValue("data", out u);
                var mt = Regex.Match(u as string ?? "", @"^data:[^;,]*(;[^,]*)?;base64,(.+)$", RegexOptions.Singleline);
                if (!mt.Success) continue;
                byte[] bytes;
                try { bytes = Convert.FromBase64String(mt.Groups[2].Value); } catch { continue; }
                if (bytes.Length > 8 * 1024 * 1024) continue;
                var safe = Regex.Replace(Path.GetFileName(n as string ?? "") ?? "", @"[^\w.\- ]", "_").Trim();
                if (safe.Length == 0 || safe.StartsWith(".")) safe = "file" + (list.Count + 1) + safe;
                var f = Path.Combine(dir, safe);
                if (File.Exists(f) || safe.Equals("mcp.json", StringComparison.OrdinalIgnoreCase)) f = Path.Combine(dir, (list.Count + 1) + "_" + safe);
                File.WriteAllBytes(f, bytes);
                list.Add(f);
            }
            return list;
        }

        static bool IsPicture(string f) { return Regex.IsMatch(f, @"\.(png|jpe?g|webp|gif)$", RegexOptions.IgnoreCase); }

        static string ChatDir(string chat) { return Path.Combine(Path.GetTempPath(), "nexiy-axisvm-chat-" + chat); }

        /// <summary>A new chat in the panel: the old chat's folder and its attached files go.</summary>
        public static void ResetChat(string chat)
        {
            chat = Regex.Replace(chat ?? "", @"[^A-Za-z0-9]", "");
            if (chat.Length == 0) return;
            try { var d = ChatDir(chat); if (Directory.Exists(d)) Directory.Delete(d, true); } catch { }
        }

        /// chat folders untouched for two days (a panel closed without "+")
        static void CleanChats()
        {
            try
            {
                foreach (var d in Directory.GetDirectories(Path.GetTempPath(), "nexiy-axisvm-chat-*"))
                    if (Directory.GetLastWriteTimeUtc(d) < DateTime.UtcNow.AddDays(-2)) try { Directory.Delete(d, true); } catch { }
            }
            catch { }
        }

        /// `files`: what the person attached in the panel (pictures and other files, e.g. a DXF or IFC to import); written into
        /// the run folder, and the CLI is told their full paths.
        /// `chat`: the panel's chat id. Its folder (%TEMP%\nexiy-axisvm-chat-id) is the working folder of every run of that chat
        /// and keeps the files attached earlier, so a later turn can still open them; ResetChat deletes it ("+" new chat).
        /// `history`: the earlier turns as the panel wrote them (recent ones verbatim, older ones summarised), put before the prompt.
        public static string Start(string cli, string prompt, string model, IEnumerable<object> files = null, string chat = null, string history = null)
        {
            string path;
            if (!Detect().TryGetValue(cli ?? "", out path)) throw new InvalidOperationException(Label(cli) + " is not installed (or not on the PATH)");
            var bridge = EngineWorker.BridgeAndEngine().Item1;
            if (string.IsNullOrEmpty(bridge) || !File.Exists(bridge))
                throw new InvalidOperationException("the NextraAxisVM bridge was not found: start your AI app with the NextraAxisVM plugin once, then try again");
            const string name = "nextra-axisvm";
            var env = new Dictionary<string, string> { { "NEXTRA_AXISVM_PID", Environment.GetEnvironmentVariable("NEXTRA_AXISVM_PID") ?? Process.GetCurrentProcess().Id.ToString() } };
            var bargs = new List<string> { bridge.Replace('\\', '/') };
            var launch = Launcher(path);
            var args = new List<string>(launch.Item2);
            chat = Regex.Replace(chat ?? "", @"[^A-Za-z0-9]", "");
            if (chat.Length > 24) chat = chat.Substring(0, 24);
            var keep = chat.Length > 0;
            if (keep) CleanChats();
            var tmp = keep ? ChatDir(chat) : Path.Combine(Path.GetTempPath(), "nexiy-axisvm-cli-" + Guid.NewGuid().ToString("N").Substring(0, 8));
            var attDir = Path.Combine(tmp, "attached");
            Directory.CreateDirectory(attDir);
            var earlier = Directory.GetFiles(attDir).OrderBy(File.GetCreationTimeUtc).ToList();
            var att = WriteFiles(attDir, files);
            var pics = att.Where(IsPicture).ToList();
            var all = earlier.Concat(att).ToList();
            if (att.Count > 0)
                prompt = "The person attached " + att.Count + " file(s); look at them first:\n" + string.Join("\n", att.Select(f => "- " + f)) +
                         (att.Count > pics.Count ? "\n(A DXF, IFC or AXS file can be imported into AxisVM with the edit tool, by its full path.)" : "") + "\n\n" + prompt;
            if (earlier.Count > 0)
                prompt = "Files the person attached earlier in this chat (still there; open one again when the question is about it):\n" +
                         string.Join("\n", earlier.Select(f => "- " + f)) + "\n\n" + prompt;
            if (!string.IsNullOrWhiteSpace(history))
                prompt = "Earlier in this chat (oldest first; the Nexiy lines are your own answers):\n" + history.Trim() + "\n\n---\nThe person now says:\n" + prompt;
            var psi = new ProcessStartInfo(launch.Item1)
            {
                UseShellExecute = false, RedirectStandardInput = true, RedirectStandardOutput = true, RedirectStandardError = true,
                CreateNoWindow = true, WorkingDirectory = tmp, StandardOutputEncoding = Encoding.UTF8, StandardErrorEncoding = Encoding.UTF8
            };
            psi.EnvironmentVariables["NO_COLOR"] = "1";
            if (cli == "claude")
            {
                var cfg = new Dictionary<string, object> { { "mcpServers", new Dictionary<string, object> { { name, ServerJson("node", bargs, env) } } } };
                var cfgPath = Path.Combine(tmp, "mcp.json");
                File.WriteAllText(cfgPath, Json.Serialize(cfg));
                args.AddRange(new[] { "-p", "--output-format", "stream-json", "--verbose", "--mcp-config", cfgPath, "--strict-mcp-config", "--allowedTools", "mcp__" + name });
                if (all.Count > 0) args.Add("Read");     // to read the attachments, this turn's and earlier ones (read-only)
                if (!string.IsNullOrWhiteSpace(model)) { args.Add("--model"); args.Add(model); }
            }
            else if (cli == "codex")
            {
                args.AddRange(new[] { "exec", "--json", "--skip-git-repo-check", "-s", "read-only", "-c", "approval_policy=\"never\"" });
                args.Add("-c"); args.Add("model_reasoning_summary=\"auto\"");     // its thinking, as summaries the panel shows live
                args.Add("-c"); args.Add("mcp_servers." + name + ".command=" + Toml("node"));
                args.Add("-c"); args.Add("mcp_servers." + name + ".args=[" + string.Join(",", bargs.Select(Toml)) + "]");
                args.Add("-c"); args.Add("mcp_servers." + name + ".default_tools_approval_mode=\"approve\"");
                foreach (var kv in env) { args.Add("-c"); args.Add("mcp_servers." + name + ".env." + kv.Key + "=" + Toml(kv.Value)); }
                if (!string.IsNullOrWhiteSpace(model)) { args.Add("-m"); args.Add(model); }
                foreach (var f in pics) { args.Add("-i"); args.Add(f); }     // pictures go along with the prompt
                args.Add("-");
            }
            else if (cli == "gemini")
            {
                Directory.CreateDirectory(Path.Combine(tmp, ".gemini"));
                var srv = ServerJson("node", bargs, env);
                srv["trust"] = true;
                File.WriteAllText(Path.Combine(tmp, ".gemini", "settings.json"),
                    Json.Serialize(new Dictionary<string, object> { { "mcpServers", new Dictionary<string, object> { { name, srv } } } }));
                args.AddRange(new[] { "-o", "stream-json" });
                if (!string.IsNullOrWhiteSpace(model)) { args.Add("-m"); args.Add(model); }
                args.Add("--allowed-mcp-server-names"); args.Add(name);
                if (att.Count > 0) prompt = string.Concat(att.Select(f => "@attached/" + Path.GetFileName(f) + " ")) + "\n" + prompt;
            }
            else throw new InvalidOperationException("unknown CLI " + cli);
            psi.Arguments = string.Join(" ", args.Select(Quote));

            var run = new Run { Cli = cli, Asked = string.IsNullOrWhiteSpace(model) ? null : model.Trim() };
            if (cli == "codex") SetModel(run, run.Asked ?? DefaultModel("codex"));      // Codex's stream does not name it
            var id = "cli" + System.Threading.Interlocked.Increment(ref _next);
            Runs[id] = run;
            var p = Process.Start(psi);
            if (p == null) throw new InvalidOperationException("could not start " + Label(cli));
            run.P = p;
            var stdin = new StreamWriter(p.StandardInput.BaseStream, new UTF8Encoding(false));
            stdin.Write(prompt ?? "");
            stdin.Close();
            var err = new StringBuilder();
            p.ErrorDataReceived += (s, e) => { if (e.Data != null && err.Length < 4000) err.AppendLine(e.Data); };
            p.BeginErrorReadLine();
            System.Threading.Tasks.Task.Run(() =>
            {
                try
                {
                    string line;
                    while ((line = p.StandardOutput.ReadLine()) != null) Parse(cli, line, run);
                    p.WaitForExit();
                    if (p.ExitCode != 0 && string.IsNullOrEmpty(run.Final))
                        run.Error = KeyLine(Regex.Replace(err.ToString(), @"(sk-|AIza)[\w\-]{6,}", "$1…")) ?? (Label(cli) + " stopped (exit " + p.ExitCode + ")");
                }
                catch (Exception e) { run.Error = e.Message; }
                finally { run.Done = true; if (!keep) try { Directory.Delete(tmp, true); } catch { } }
            });
            return id;
        }

        static string KeyLine(string err)
        {
            var key = (err ?? "").Split('\n').Select(l => l.Trim()).FirstOrDefault(l => l.Length > 0 && !l.StartsWith("-") && !l.StartsWith("at ")
                && Regex.IsMatch(l, @"\b(error|not enough arguments|unknown (arguments?|options?)|invalid|unauthori[sz]ed|not logged|log ?in|sign ?in|no longer supported|quota|rate.?limit)\b", RegexOptions.IgnoreCase));
            if (key != null) return Short(key, 400);
            var t = (err ?? "").Trim();
            return t.Length == 0 ? null : t.Length > 400 ? t.Substring(0, 400) : t;
        }

        static string Head(string s, int n) { s = (s ?? "").Trim(); return s.Length > n ? s.Substring(0, n) + "…" : s; }

        /// a tool result's text: a string, or a list of {type:'text', text} parts
        static string ResultText(object o)
        {
            if (o is string) return (string)o;
            var a = o as System.Collections.ArrayList;
            if (a == null) return o == null ? "" : Json.Serialize(o);
            return string.Join("\n", a.Cast<object>().Select(x => Get(x, "text") as string ?? ((Get(x, "type") as string) == "image" ? "[picture]" : "")).Where(x => x.Length > 0));
        }

        /// <summary>The models a CLI offers by itself: Codex's own list (its models cache, as its /model menu), Claude Code's
        /// aliases. (id, label) pairs; the panel adds the provider's API list when a key is saved.</summary>
        public static List<string[]> Models(string cli)
        {
            var list = new List<string[]>();
            if (cli == "codex")
            {
                try
                {
                    var home = Environment.GetEnvironmentVariable("CODEX_HOME");
                    if (string.IsNullOrEmpty(home)) home = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.UserProfile), ".codex");
                    var f = Path.Combine(home, "models_cache.json");
                    if (File.Exists(f))
                    {
                        var ms = Get(Json.Deserialize<Dictionary<string, object>>(File.ReadAllText(f)), "models") as System.Collections.ArrayList;
                        foreach (var m in (ms ?? new System.Collections.ArrayList()).Cast<object>()
                                     .Where(m => (Get(m, "visibility") as string) == "list")
                                     .OrderBy(m => Get(m, "priority") is int ? (int)Get(m, "priority") : 999))
                            if (Get(m, "slug") is string) list.Add(new[] { (string)Get(m, "slug"), Get(m, "display_name") as string ?? (string)Get(m, "slug") });
                    }
                }
                catch { }
            }
            else if (cli == "claude")
            {
                list.Add(new[] { "opus", "Opus (latest)" }); list.Add(new[] { "sonnet", "Sonnet (latest)" }); list.Add(new[] { "haiku", "Haiku (latest)" });
            }
            return list;
        }

        // ---- the model, read live: what each run reports, kept per CLI (%APPDATA%\NextraAxisVM\cli-models.txt: cli=model)
        static readonly string UsedFile = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData), "NextraAxisVM", "cli-models.txt");

        static void SetModel(Run r, string m)
        {
            m = (m ?? "").Trim();
            if (m.Length == 0 || m == r.Model) return;
            r.Model = m;
            Emit(r, "model", m);
            try
            {
                var d = UsedModels();
                d[r.Cli] = m;
                Directory.CreateDirectory(Path.GetDirectoryName(UsedFile));
                File.WriteAllLines(UsedFile, d.Select(kv => kv.Key + "=" + kv.Value));
            }
            catch { }
        }

        /// <summary>The model each CLI last reported it ran on (cli -> model id).</summary>
        public static Dictionary<string, string> UsedModels()
        {
            var d = new Dictionary<string, string>();
            try
            {
                if (File.Exists(UsedFile))
                    foreach (var l in File.ReadAllLines(UsedFile)) { var i = l.IndexOf('='); if (i > 0) d[l.Substring(0, i).Trim()] = l.Substring(i + 1).Trim(); }
            }
            catch { }
            return d;
        }

        /// <summary>The model a CLI uses when none is passed, from its own settings: Codex config.toml "model", Claude Code
        /// settings.json "model", Gemini CLI settings.json model.name. Null when it does not say (then the CLI's built-in default).</summary>
        public static string DefaultModel(string cli)
        {
            try
            {
                var home = Environment.GetFolderPath(Environment.SpecialFolder.UserProfile);
                if (cli == "codex")
                {
                    var dir = Environment.GetEnvironmentVariable("CODEX_HOME");
                    var f = Path.Combine(string.IsNullOrEmpty(dir) ? Path.Combine(home, ".codex") : dir, "config.toml");
                    if (!File.Exists(f)) return null;
                    foreach (var l in File.ReadAllLines(f))
                    {
                        if (l.TrimStart().StartsWith("[")) break;           // only the top-level key, not a profile's
                        var mm = Regex.Match(l, @"^\s*model\s*=\s*""([^""]+)""");
                        if (mm.Success) return mm.Groups[1].Value;
                    }
                }
                else if (cli == "claude" || cli == "gemini")
                {
                    var f = Path.Combine(home, cli == "claude" ? ".claude" : ".gemini", "settings.json");
                    if (!File.Exists(f)) return null;
                    var j = Json.Deserialize<Dictionary<string, object>>(File.ReadAllText(f));
                    var v = Get(j, "model");
                    return (v as string) ?? (Get(v, "name") as string);
                }
            }
            catch { }
            return null;
        }

        static string Short(string s, int n) { s = (s ?? "").Trim(); return s.Length == 0 ? null : s.Length > n ? s.Substring(s.Length - n) : s; }

        static void Emit(Run r, string kind, string text, string tool = null)
        {
            var o = new Dictionary<string, object> { { "kind", kind }, { "text", text ?? "" } };
            if (tool != null) o["tool"] = tool;
            r.Events.Enqueue(o);
        }

        static object Get(object o, params string[] path)
        {
            foreach (var k in path)
            {
                var d = o as Dictionary<string, object>;
                if (d == null || !d.TryGetValue(k, out o)) return null;
            }
            return o;
        }

        static string ToolName(string n) { return Regex.Replace(n ?? "", @"^mcp_{1,2}[\w\-]+?_{1,2}", ""); }

        /// <summary>One line of the CLI's JSON stream -> steps (tool, text) and the final answer.</summary>
        static void Parse(string cli, string line, Run r)
        {
            Dictionary<string, object> j;
            try { j = Json.Deserialize<Dictionary<string, object>>(line); } catch { return; }
            if (j == null) return;
            var type = Get(j, "type") as string;
            if (cli == "claude")
            {
                if (type == "system" && (Get(j, "subtype") as string) == "init") SetModel(r, Get(j, "model") as string);
                if (type == "assistant")
                {
                    if (r.Model == null) SetModel(r, Get(j, "message", "model") as string);
                    var content = Get(j, "message", "content") as System.Collections.ArrayList;
                    if (content != null)
                        foreach (var c in content)
                        {
                            var ct = Get(c, "type") as string;
                            if (ct == "tool_use") Emit(r, "tool", Short(Json.Serialize(Get(c, "input")), 160), ToolName(Get(c, "name") as string));
                            else if (ct == "text") Emit(r, "text", Get(c, "text") as string);
                            else if (ct == "thinking") Emit(r, "thinking", Get(c, "thinking") as string);
                        }
                }
                else if (type == "user")
                {
                    // what each tool answered, so the panel shows what is going on, not only the calls
                    var content = Get(j, "message", "content") as System.Collections.ArrayList;
                    if (content != null)
                        foreach (var c in content)
                            if ((Get(c, "type") as string) == "tool_result") Emit(r, "result", Head(ResultText(Get(c, "content")), 240));
                }
                else if (type == "result")
                {
                    r.Final = (Get(j, "result") as string) ?? r.Final;
                    if (Get(j, "is_error") is bool && (bool)Get(j, "is_error")) r.Error = r.Final;
                }
            }
            else if (cli == "codex")
            {
                var it = Get(j, "item");
                if (type == "item.completed" && it != null)
                {
                    var t = Get(it, "type") as string;
                    if (t == "mcp_tool_call") Emit(r, "tool", Short(Json.Serialize(Get(it, "arguments")), 160), Get(it, "tool") as string);
                    else if (t == "agent_message") { Emit(r, "text", Get(it, "text") as string); r.Final = (Get(it, "text") as string) ?? r.Final; }
                    else if (t == "command_execution") Emit(r, "tool", Short(Get(it, "command") as string, 120), "shell (read-only)");
                    else if (t == "reasoning") Emit(r, "thinking", Get(it, "text") as string);
                }
                else if (type == "turn.failed" || type == "error") r.Error = Short(line, 300);
            }
            else if (cli == "gemini")
            {
                if (type == "init") SetModel(r, Get(j, "model") as string);
                else if (type == "tool_use") Emit(r, "tool", Short(Json.Serialize(Get(j, "parameters")), 160), ToolName(Get(j, "tool_name") as string));
                else if (type == "message" && (Get(j, "role") as string) == "assistant") { r.Final += Get(j, "content") as string; Emit(r, "delta", Get(j, "content") as string); }
                else if (type == "tool_result") Emit(r, "result", Head(ResultText(Get(j, "output")), 240));
                else if (type == "thought" || type == "thinking") Emit(r, "thinking", (Get(j, "content") ?? Get(j, "text") ?? Get(j, "description")) as string);
                else if (type == "result" && (Get(j, "status") as string) != "success") r.Error = Short(line, 300);
            }
        }

        /// <summary>New steps since the last poll, and the answer when finished.</summary>
        public static Dictionary<string, object> Poll(string id)
        {
            Run r;
            if (id == null || !Runs.TryGetValue(id, out r)) return new Dictionary<string, object> { { "done", true }, { "error", "unknown run" } };
            var arr = new List<object>();
            Dictionary<string, object> e;
            while (r.Events.TryDequeue(out e)) arr.Add(e);
            var o = new Dictionary<string, object> { { "events", arr }, { "done", r.Done }, { "seconds", (int)(DateTime.Now - r.Started).TotalSeconds } };
            if (r.Model != null) o["model"] = r.Model;
            if (r.Done)
            {
                o["final"] = r.Final;
                if (r.Error != null) o["error"] = r.Error;
                Run gone;
                Runs.TryRemove(id, out gone);
            }
            return o;
        }

        public static void Cancel(string id)
        {
            Run r;
            if (id != null && Runs.TryGetValue(id, out r)) try { KillTree(r.P); } catch { }
        }

        static void KillTree(Process p)
        {
            if (p == null || p.HasExited) return;
            try { Process.Start(new ProcessStartInfo("taskkill", "/T /F /PID " + p.Id) { CreateNoWindow = true, UseShellExecute = false }).WaitForExit(3000); }
            catch { try { p.Kill(); } catch { } }
        }

        public static void CancelAll() { foreach (var id in Runs.Keys.ToList()) Cancel(id); }
    }
}
