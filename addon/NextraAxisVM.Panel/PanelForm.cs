using System;
using System.Collections;
using System.Collections.Generic;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

namespace NextraAxisVM.Assistant
{
    /// <summary>
    /// Nexiy's panel inside AxisVM: a WebView2 window owned by AxisVM's main window. This is the only code that touches
    /// WebView2, so it lives in its own assembly (AddOns\NextraAxisVM.deps\NextraAxisVM.Panel.dll): AxisVM reads every
    /// type of every DLL in AddOns at start-up and skips an add-on whose types do not all load, and the WebView2
    /// assemblies only resolve after WebViewDeps has hooked AssemblyResolve. PanelHost (in the add-on) loads this
    /// assembly by reflection and talks to the form through IPanelWindow.
    /// The page talks to this host with NextraRhinoGh's assistant protocol, so the assistant page built for AxisVM can
    /// replace the built-in one as a file (AddOns\NextraAxisVM.deps\assistant\assistant.html when it exists):
    ///   the page queues messages; this window drains the queue every 50 ms (window.__nxDrain(), URL-encoded JSON array of
    ///   JSON strings) and answers each one by id (window.__nxReply(id, json)).
    ///   kinds: tool {tool, args} · cliDetect · cliModels {cli} · cliStart {cli, prompt, model, files, chat, history} · cliReset {chat} · frameDrag {edge} · cliPoll {run} · cliCancel {run} · state ·
    ///          close · status · settings · assistantSet {mode, decider, chat, cli, cli_model, transcribe, transcribe_model} ·
    ///          keySet {provider, key} · keyRemove {provider} · ai {provider, method, path, body, beta} ·
    ///          transcribe {audio (base64), mime, provider?, model?}. The voice and key kinds are NextraRhinoGh's, unchanged.
    ///          Anything else is answered "not in this build" (never dropped: the page would wait forever).
    ///   Keys: the page sends a key once (keySet) and only ever gets back "…abcd" (KeyStore.Hint); AiProxy adds it to requests.
    /// Threading: tool calls go to the panel's engine (EngineWorker) and are awaited OFF the UI thread; only the reply is
    /// marshalled back (BeginInvoke). AxisVM's UI thread never waits for the engine (the engine's COM calls need it).
    /// </summary>
    internal sealed class PanelForm : Form, IPanelWindow
    {
        [System.Runtime.InteropServices.DllImport("user32.dll")] static extern IntPtr GetForegroundWindow();
        [System.Runtime.InteropServices.DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr h, out uint pid);
        [System.Runtime.InteropServices.DllImport("user32.dll")] static extern bool SetForegroundWindow(IntPtr h);
        [System.Runtime.InteropServices.DllImport("user32.dll")] static extern bool ReleaseCapture();
        [System.Runtime.InteropServices.DllImport("user32.dll")] static extern IntPtr SendMessage(IntPtr h, int msg, IntPtr w, IntPtr l);
        NotifyIcon _tray;

        /// Windows shows the balloon as a toast (Action Center). Skipped when AxisVM (this process) is the window in front, or
        /// when the person turned it off (Settings > Nexiy).
        void Notify(string title, string text)
        {
            if (AssistantSettings.Get("notify", "on") != "on") return;
            uint pid;
            GetWindowThreadProcessId(GetForegroundWindow(), out pid);
            if (pid == (uint)System.Diagnostics.Process.GetCurrentProcess().Id) return;
            try
            {
                if (_tray == null)
                {
                    Icon icon = null;
                    try { icon = Icon.ExtractAssociatedIcon(System.Diagnostics.Process.GetCurrentProcess().MainModule.FileName); } catch { }
                    _tray = new NotifyIcon { Icon = icon ?? SystemIcons.Information, Text = "Nexiy (AxisVM)" };
                    _tray.BalloonTipClicked += (s, e) => { try { SetForegroundWindow(_owner.Handle); Show(); Activate(); } catch { } };
                    FormClosed += (s, e) => { try { _tray.Visible = false; _tray.Dispose(); } catch { } };
                }
                _tray.Visible = true;
                text = (text ?? "").Trim();
                _tray.ShowBalloonTip(8000, string.IsNullOrEmpty(title) ? "Nexiy" : title, text.Length == 0 ? " " : text.Length > 200 ? text.Substring(0, 200) + "…" : text, ToolTipIcon.None);
            }
            catch { }
        }

        internal static PanelForm Instance;
        static readonly JavaScriptSerializer Json = new JavaScriptSerializer { MaxJsonLength = 64 * 1024 * 1024 };
        static readonly HashSet<string> Tools = new HashSet<string> { "view", "query", "edit", "run", "undo", "memory", "ops" };

        readonly WebView2 _web = new WebView2 { Dock = DockStyle.Fill };
        readonly System.Windows.Forms.Timer _poll = new System.Windows.Forms.Timer { Interval = 50 };
        readonly IWin32Window _owner;
        bool _draining, _loaded;
        DateTime _drainStart;

        /// <summary>Called by WebViewDeps.CreatePanel (reflection): makes and shows the panel.</summary>
        public static object Open(IntPtr axisMain)
        {
            try { CoreWebView2Environment.SetLoaderDllFolderPath(WebViewDeps.Folder); }
            catch (InvalidOperationException) { /* already set, or an environment exists: the first setting stays */ }
            Instance = new PanelForm(new OwnerHandle(axisMain));
            Instance.Show(Instance._owner);
            return Instance;
        }

        public Form Window { get { return this; } }
        public IWin32Window OwnerWindow { get { return _owner; } }

        sealed class OwnerHandle : IWin32Window { public OwnerHandle(IntPtr h) { Handle = h; } public IntPtr Handle { get; private set; } }

        PanelForm(IWin32Window owner)
        {
            _owner = owner;
            Text = "Nexiy · Nextra AI";
            // borderless, as NextraRhinoGh's panel: the page's header moves it (frameDrag); a thin frame of the form's own
            // around the page sizes it, each edge on its own or a corner for both (WM_NCHITTEST below: Windows' own sizing)
            FormBorderStyle = FormBorderStyle.None;
            Padding = new Padding(Edge);
            BackColor = Color.FromArgb(0xc9, 0xd3, 0xc5);
            ShowInTaskbar = false;
            StartPosition = FormStartPosition.Manual;
            MinimumSize = new Size(340, 360);
            var wa = Screen.FromHandle(owner.Handle).WorkingArea;
            Bounds = new Rectangle(wa.Right - 440, wa.Bottom - 640, 420, 600);
            Icon = null;
            Controls.Add(_web);
            _poll.Tick += (s, e) => { var _ = Drain(); };
            FormClosing += (s, e) => { if (e.CloseReason == CloseReason.UserClosing) { e.Cancel = true; Hide(); } };
            Load += (s, e) => { var _ = Init(); };
        }

        async Task Init()
        {
            try
            {
                var data = Path.Combine(EngineWorker.LocalDir, "webview2");
                Directory.CreateDirectory(data);
                var env = await CoreWebView2Environment.CreateAsync(null, data);
                await _web.EnsureCoreWebView2Async(env);
                var s = _web.CoreWebView2.Settings;
                s.AreDevToolsEnabled = false;
                s.IsStatusBarEnabled = false;
                s.AreDefaultContextMenusEnabled = true;
                _web.CoreWebView2.NavigationCompleted += (o, a) => { _loaded = true; };
                _web.CoreWebView2.PermissionRequested += (o, a) =>
                {
                    if (a.PermissionKind == CoreWebView2PermissionKind.Microphone) a.State = CoreWebView2PermissionState.Allow;
                };
                var page = Path.Combine(WebViewDeps.Folder, "assistant", "assistant.html");
                if (File.Exists(page)) _web.CoreWebView2.Navigate(new Uri(page).AbsoluteUri);
                else
                {
                    // the built-in page from a folder under a private https name: a secure context, so the microphone is
                    // allowed (a page from NavigateToString has no navigator.mediaDevices)
                    var dir = Path.Combine(EngineWorker.LocalDir, "panel");
                    Directory.CreateDirectory(dir);
                    File.WriteAllText(Path.Combine(dir, "panel.html"), BuiltInPage());
                    // Quick (the decision loop) when this install has it: deps\assistant\quick.js, built by the private
                    // nextra-assistant-axisvm repo; the page loads it when it is there. No bundle = Quick says "not in this build"
                    var quick = Path.Combine(WebViewDeps.Folder, "assistant", "quick.js");
                    var quickHere = Path.Combine(dir, "quick.js");
                    try { if (File.Exists(quick)) File.Copy(quick, quickHere, true); else if (File.Exists(quickHere)) File.Delete(quickHere); }
                    catch { }
                    _web.CoreWebView2.SetVirtualHostNameToFolderMapping("nexiy.axisvm.local", dir, CoreWebView2HostResourceAccessKind.Deny);
                    _web.CoreWebView2.Navigate("https://nexiy.axisvm.local/panel.html");
                }
                _poll.Start();
            }
            catch (Exception ex)
            {
                Publisher.Log("panel webview: " + ex);
                Controls.Clear();
                Controls.Add(new Label
                {
                    Dock = DockStyle.Fill, Padding = new Padding(16), Font = new Font("Segoe UI", 9.5f),
                    Text = "The panel needs the Microsoft Edge WebView2 Runtime (part of Windows 11; for Windows 10: "
                         + "https://go.microsoft.com/fwlink/p/?LinkId=2124703).\r\n\r\n" + ex.Message
                });
            }
        }

        static string BuiltInPage()
        {
            using (var s = typeof(PanelForm).Assembly.GetManifestResourceStream("NextraAxisVM.Panel.panel.html"))
            using (var r = new StreamReader(s)) return r.ReadToEnd();
        }

        async Task Drain()
        {
            // a script call made while the page navigates may never return: give up on it after 3 s
            if (_draining && (DateTime.Now - _drainStart).TotalSeconds > 3) _draining = false;
            if (_draining || !_loaded || _web.CoreWebView2 == null) return;
            _draining = true;
            _drainStart = DateTime.Now;
            try
            {
                var task = _web.CoreWebView2.ExecuteScriptAsync("window.__nxDrain ? window.__nxDrain() : ''");
                if (await Task.WhenAny(task, Task.Delay(3000)) != task) return;
                var raw = Json.Deserialize<string>(task.Result ?? "\"\"") ?? "";     // the script result is a JSON string
                if (raw.Length == 0) return;
                var list = Json.Deserialize<ArrayList>(Uri.UnescapeDataString(raw));
                if (list == null) return;
                foreach (var item in list)
                {
                    Dictionary<string, object> msg;
                    try { msg = Json.Deserialize<Dictionary<string, object>>(item as string ?? ""); } catch { continue; }
                    if (msg == null) continue;
                    int id = 0;
                    object v;
                    if (msg.TryGetValue("id", out v)) try { id = Convert.ToInt32(v); } catch { }
                    try { HandleMessage(id, msg); }
                    catch (Exception e) { Reply(id, EngineWorker.Reply(false, "the add-on could not handle " + Str(msg, "kind") + ": " + e.Message)); }
                }
            }
            catch { /* the page is (re)loading */ }
            finally { _draining = false; }
        }

        static string Str(Dictionary<string, object> m, string k) { object v; return m.TryGetValue(k, out v) ? v as string : null; }

        void HandleMessage(int id, Dictionary<string, object> m)
        {
            switch (Str(m, "kind"))
            {
                case "tool":
                {
                    var tool = Str(m, "tool");
                    object args;
                    m.TryGetValue("args", out args);
                    if (tool == null || !Tools.Contains(tool)) { Reply(id, EngineWorker.Reply(false, "not a NextraAxisVM tool: " + tool)); break; }
                    PanelHost.Enter();
                    // awaited on a pool thread: the UI thread goes straight back to AxisVM's message loop
                    Task.Run(async () =>
                    {
                        Dictionary<string, object> res;
                        try { res = await PanelHost.Engine.Call(tool, args).ConfigureAwait(false); }
                        catch (Exception e) { res = EngineWorker.Reply(false, "tool failed: " + e.Message); }
                        finally { PanelHost.Leave(); }
                        Reply(id, res);
                    });
                    break;
                }
                case "cliDetect":
                    Task.Run(() => Reply(id, new Dictionary<string, object> { { "clis", CliRunner.Detect(true).Keys.Select(k => (object)new Dictionary<string, object> { { "id", k }, { "label", CliRunner.Label(k) } }).ToArray() } }));
                    break;
                case "cliModels":
                    Task.Run(async () =>
                    {
                        // the CLI's own list first, then the provider's API list when a key is saved (Claude Code: Anthropic; Gemini CLI: Gemini)
                        string cli = Str(m, "cli");
                        var own = CliRunner.Models(cli);
                        var from = new List<string>();
                        if (own.Count > 0) from.Add(cli == "codex" ? "Codex's own list" : "Claude Code's aliases");
                        var api = cli == "claude" ? "anthropic" : cli == "gemini" ? "gemini" : null;
                        var extra = api == null ? new List<string[]>() : await AiProxy.ModelList(api).ConfigureAwait(false);
                        if (extra.Count > 0) from.Add(KeyStore.Label(api) + " API");
                        var seen = new HashSet<string>();
                        var models = own.Concat(extra).Where(x => seen.Add(x[0]))
                            .Select(x => (object)new Dictionary<string, object> { { "id", x[0] }, { "label", x[1] } }).ToArray();
                        string used, def = CliRunner.DefaultModel(cli);
                        CliRunner.UsedModels().TryGetValue(cli ?? "", out used);
                        var reply = new Dictionary<string, object> { { "models", models }, { "from", string.Join(" + ", from) } };
                        if (used != null) reply["used"] = used;        // what the CLI itself reported on its last run
                        if (def != null) reply["default"] = def;       // what its own settings name as the default
                        Reply(id, reply);
                    });
                    break;
                case "cliStart":
                    try
                    {
                        PanelHost.CliBusy = true;
                        object files;
                        m.TryGetValue("files", out files);
                        Reply(id, new Dictionary<string, object> { { "id", CliRunner.Start(Str(m, "cli"), Str(m, "prompt"), Str(m, "model"), (files as System.Collections.IEnumerable)?.Cast<object>(), Str(m, "chat"), Str(m, "history")) } });
                    }
                    catch (Exception e) { PanelHost.CliBusy = false; Reply(id, new Dictionary<string, object> { { "error", e.Message } }); }
                    break;
                case "cliPoll":
                {
                    var r = CliRunner.Poll(Str(m, "run"));
                    if (r.ContainsKey("done") && (bool)r["done"]) PanelHost.CliBusy = false;
                    Reply(id, r);
                    break;
                }
                case "frameDrag":
                {
                    // the system's own move / size loop, started while the mouse button is held on the page's header or an edge:
                    // edge l, r, t, b or a corner tl, tr, bl, br; none = move
                    var edge = Str(m, "edge") ?? "";
                    int hit = edge == "l" ? 10 : edge == "r" ? 11 : edge == "t" ? 12 : edge == "tl" ? 13 : edge == "tr" ? 14
                            : edge == "b" ? 15 : edge == "bl" ? 16 : edge == "br" ? 17 : 2;
                    Reply(id, new Dictionary<string, object>());
                    BeginInvoke((Action)(() => { ReleaseCapture(); SendMessage(Handle, 0xA1, (IntPtr)hit, IntPtr.Zero); }));
                    break;
                }
                case "cliReset":
                    CliRunner.ResetChat(Str(m, "chat"));
                    Reply(id, new Dictionary<string, object>());
                    break;
                case "cliCancel":
                    CliRunner.Cancel(Str(m, "run"));
                    PanelHost.CliBusy = false;
                    Reply(id, new Dictionary<string, object>());
                    break;
                case "settings":
                    Reply(id, new Dictionary<string, object>
                    {
                        { "mode", AssistantSettings.Get("mode", "llm") },
                        { "decider", AssistantSettings.Get("decider", "") },
                        { "chat", AssistantSettings.Get("chat", "") },
                        { "cli", AssistantSettings.Get("cli", "") },
                        { "cliModel", AssistantSettings.Get("cli_model", "") },
                        { "transcribe", AssistantSettings.Get("transcribe", "off") },
                        { "transcribeModel", AssistantSettings.Get("transcribe_model", "") },
                        { "notify", AssistantSettings.Get("notify", "on") },
                        { "nexiyLevel", NexiyFigure.Level }, { "nexiySize", NexiyFigure.SizeIndex }, { "nexiySpeed", NexiyFigure.SpeedIndex },
                        { "keys", KeyStore.Saved() },
                        { "hints", KeyStore.Hints() },
                        { "providers", KeyStore.Providers.Select(p => (object)new Dictionary<string, object> { { "id", p }, { "label", KeyStore.Label(p) } }).ToArray() },
                    });
                    break;
                case "notify":
                    // a Windows notification when a run is done or Nexiy asks back, only while the person is in another window
                    Notify(Str(m, "title"), Str(m, "text"));
                    Reply(id, new Dictionary<string, object>());
                    break;
                case "nexiySet":
                {
                    // Nexiy's liveliness / size / speed (Settings > Nexiy); on the UI thread, a new size rebuilds the figure
                    object lv, sz, sp;
                    m.TryGetValue("level", out lv); m.TryGetValue("size", out sz); m.TryGetValue("speed", out sp);
                    BeginInvoke((Action)(() =>
                    {
                        try
                        {
                            if (lv != null) NexiyFigure.SetLevel(Convert.ToInt32(lv));
                            if (sp != null) NexiyFigure.SetSpeed(Convert.ToInt32(sp));
                            if (sz != null) NexiyFigure.SetSize(Convert.ToInt32(sz));
                        }
                        catch { }
                    }));
                    Reply(id, new Dictionary<string, object>());
                    break;
                }
                case "assistantSet":
                    foreach (var k in AssistantSettings.Keys)
                        if (m.ContainsKey(k) && m[k] is string) AssistantSettings.Set(k, (string)m[k]);
                    Reply(id, new Dictionary<string, object>());
                    break;
                case "keySet":
                {
                    string provider = Str(m, "provider"), key = Str(m, "key");
                    m.Remove("key");
                    Task.Run(async () =>
                    {
                        Dictionary<string, object> r;
                        try
                        {
                            KeyStore.Set(provider, key);
                            var check = await AiProxy.Check(provider).ConfigureAwait(false);
                            r = new Dictionary<string, object> { { "ok", check == "works" }, { "text", check }, { "hint", KeyStore.Hint(provider) } };
                        }
                        catch (Exception e) { r = new Dictionary<string, object> { { "ok", false }, { "text", e.Message } }; }
                        Reply(id, r);
                    });
                    break;
                }
                case "keyRemove":
                    KeyStore.Clear(Str(m, "provider"));
                    Reply(id, new Dictionary<string, object> { { "hints", KeyStore.Hints() } });
                    break;
                case "ai":
                {
                    string provider = Str(m, "provider"), method = Str(m, "method"), path = Str(m, "path"), body = Str(m, "body"), beta = Str(m, "beta");
                    Task.Run(async () =>
                    {
                        var r = await AiProxy.Forward(provider, method, path, body, default(System.Threading.CancellationToken), beta).ConfigureAwait(false);
                        Reply(id, new Dictionary<string, object> { { "status", r.Status }, { "body", r.Body }, { "contentType", r.ContentType }, { "retryAfter", r.RetryAfter } });
                    });
                    break;
                }
                case "transcribe":
                {
                    // the microphone's recording (base64) to text, with the provider chosen in the settings
                    string provider = Str(m, "provider") ?? AssistantSettings.Get("transcribe", "off");
                    string model = Str(m, "model") ?? AssistantSettings.Get("transcribe_model", "");
                    string mime = Str(m, "mime"), b64 = Str(m, "audio") ?? "";
                    Task.Run(async () =>
                    {
                        Dictionary<string, object> r;
                        try { r = new Dictionary<string, object> { { "ok", true }, { "text", await AiProxy.Transcribe(provider, model, Convert.FromBase64String(b64), mime).ConfigureAwait(false) } }; }
                        catch (Exception e) { r = new Dictionary<string, object> { { "ok", false }, { "text", e.Message } }; }
                        Reply(id, r);
                    });
                    break;
                }
                case "state":
                    Reply(id, new Dictionary<string, object>
                    {
                        { "host", "axisvm" }, { "pid", Publisher.Pid }, { "addon", Host.AddonVersion },
                        { "engine", PanelHost.Engine.Running }, { "bridge", EngineWorker.BridgeAndEngine().Item1 ?? "" },
                        { "avatar", Avatar() }
                    });
                    break;
                case "status":
                    BeginInvoke((Action)(() => NextraAxisVMAddon.ShowStatusDialog()));
                    Reply(id, new Dictionary<string, object>());
                    break;
                case "close":
                    Hide();
                    Reply(id, new Dictionary<string, object>());
                    break;
                default:
                    Reply(id, EngineWorker.Reply(false, "not in this build of the AxisVM panel: " + Str(m, "kind")));
                    break;
            }
        }

        static string _avatar;
        /// <summary>Nexiy's figure for the page's header, as a PNG data URL (the same drawing as the figure on AxisVM's window).</summary>
        static string Avatar()
        {
            if (_avatar != null) return _avatar;
            try
            {
                using (var bmp = NexiyIcon.Figure(96))
                using (var ms = new MemoryStream())
                {
                    bmp.Save(ms, System.Drawing.Imaging.ImageFormat.Png);
                    _avatar = "data:image/png;base64," + Convert.ToBase64String(ms.ToArray());
                }
            }
            catch { _avatar = ""; }
            return _avatar;
        }

        /// <summary>Runs a script in the page (UI thread; for the test harness).</summary>
        public Task<string> Eval(string js) { return _web.CoreWebView2 == null ? Task.FromResult("null") : _web.CoreWebView2.ExecuteScriptAsync(js); }

        /// <summary>The answer to message id (any thread): runs window.__nxReply on the UI thread.</summary>
        void Reply(int id, object value)
        {
            string json;
            try { json = Json.Serialize(value); } catch (Exception e) { json = Json.Serialize(EngineWorker.Reply(false, "reply could not be encoded: " + e.Message)); }
            try
            {
                if (IsDisposed || !IsHandleCreated) return;
                BeginInvoke((Action)(() =>
                {
                    try { if (_web.CoreWebView2 != null) { var _ = _web.CoreWebView2.ExecuteScriptAsync("window.__nxReply && window.__nxReply(" + id + ", " + json + ")"); } }
                    catch { }
                }));
            }
            catch { }
        }

        const int Edge = 5;

        protected override void WndProc(ref Message m)
        {
            base.WndProc(ref m);
            if (m.Msg != 0x84 || (int)m.Result != 1) return;           // WM_NCHITTEST on the frame (HTCLIENT): which edge
            var p = PointToClient(new Point(unchecked((short)(long)m.LParam), unchecked((short)((long)m.LParam >> 16))));
            int c = Edge * 3;                                           // corners a little larger than the edges
            bool l = p.X < Edge, r = p.X >= ClientSize.Width - Edge, t = p.Y < Edge, b = p.Y >= ClientSize.Height - Edge;
            bool lc = p.X < c, rc = p.X >= ClientSize.Width - c, tc = p.Y < c, bc = p.Y >= ClientSize.Height - c;
            int hit = (t || l) && tc && lc ? 13 : (t || r) && tc && rc ? 14 : (b || l) && bc && lc ? 16 : (b || r) && bc && rc ? 17
                    : l ? 10 : r ? 11 : t ? 12 : b ? 15 : 1;
            m.Result = (IntPtr)hit;
        }

        protected override void Dispose(bool disposing)
        {
            if (disposing) { try { _poll.Stop(); _poll.Dispose(); } catch { } try { _web.Dispose(); } catch { } }
            if (Instance == this) Instance = null;
            base.Dispose(disposing);
        }
    }
}
