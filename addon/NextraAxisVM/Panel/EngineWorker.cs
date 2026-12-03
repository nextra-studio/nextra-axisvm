using System;
using System.Collections.Concurrent;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Text;
using System.Threading;
using System.Threading.Tasks;
using System.Web.Script.Serialization;

namespace NextraAxisVM.Assistant
{
    /// <summary>
    /// The panel's own NextraAxisVM engine: engine/worker.py started with NEXTRA_AXISVM_PID = this AxisVM, so it can only
    /// ever work on the window the panel belongs to. Same JSON-lines protocol as the MCP bridge
    /// ({id, tool, args} in, {id, ok, text, images} out).
    ///
    /// Threading (the hard rule): the worker's COM calls are marshalled onto AxisVM's UI thread, so the UI thread must
    /// never wait for a reply, or AxisVM deadlocks. Call() returns a Task that completes on a reader thread; the panel
    /// awaits it off the UI thread and marshals only the reply back (BeginInvoke).
    ///
    /// Where things are: %LOCALAPPDATA%\NextraAxisVM\bridge.json (written by the bridge each time an AI app starts it:
    /// {bridge, engine}); python: config.json "python" or the setup's venv.
    ///
    /// Note: this is a second engine next to the AI app's bridge, on the same model. Each keeps its own undo checkpoints;
    /// undo refuses to roll back over changes it did not make (it asks for force).
    /// </summary>
    internal sealed class EngineWorker : IDisposable
    {
        static readonly JavaScriptSerializer Json = new JavaScriptSerializer { MaxJsonLength = 64 * 1024 * 1024 };
        readonly object _lock = new object();
        readonly ConcurrentDictionary<int, TaskCompletionSource<Dictionary<string, object>>> _pending =
            new ConcurrentDictionary<int, TaskCompletionSource<Dictionary<string, object>>>();
        Process _p;
        int _next;
        string _errTail = "";
        public string LastError { get; private set; }

        public static string LocalDir { get { return Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "NextraAxisVM"); } }
        static string RoamingDir { get { return Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData), "NextraAxisVM"); } }

        /// <summary>{bridge, engine} as the bridge last wrote them, or nulls.</summary>
        public static Tuple<string, string> BridgeAndEngine()
        {
            try
            {
                var d = Json.Deserialize<Dictionary<string, object>>(File.ReadAllText(Path.Combine(LocalDir, "bridge.json")));
                object b, e;
                d.TryGetValue("bridge", out b);
                d.TryGetValue("engine", out e);
                return Tuple.Create(b as string, e as string);
            }
            catch { return Tuple.Create<string, string>(null, null); }
        }

        public static string PythonPath()
        {
            try
            {
                var cfg = Json.Deserialize<Dictionary<string, object>>(File.ReadAllText(Path.Combine(RoamingDir, "config.json")).TrimStart('﻿'));
                object py;
                if (cfg.TryGetValue("python", out py) && py is string && File.Exists((string)py)) return (string)py;
            }
            catch { }
            return Path.Combine(LocalDir, "venv", "Scripts", "python.exe");
        }

        public bool Running { get { lock (_lock) return _p != null && !_p.HasExited; } }

        /// <summary>Starts the worker if it is not running. Never throws: false + LastError when it cannot.</summary>
        public bool Ensure()
        {
            lock (_lock)
            {
                if (_p != null && !_p.HasExited) return true;
                var engine = BridgeAndEngine().Item2;
                var py = PythonPath();
                if (string.IsNullOrEmpty(engine) || !File.Exists(Path.Combine(engine, "worker.py")))
                { LastError = "The NextraAxisVM engine was not found. Start your AI app with the NextraAxisVM plugin once (it records where the engine is), then try again."; return false; }
                if (!File.Exists(py))
                { LastError = "Python for NextraAxisVM is not set up yet (" + py + "). Run Setup.bat from the plugin, then try again."; return false; }
                var psi = new ProcessStartInfo(py, "-X utf8 -u \"" + Path.Combine(engine, "worker.py") + "\"")
                {
                    UseShellExecute = false, CreateNoWindow = true, RedirectStandardInput = true, RedirectStandardOutput = true,
                    RedirectStandardError = true, StandardOutputEncoding = Encoding.UTF8, StandardErrorEncoding = Encoding.UTF8,
                    WorkingDirectory = engine
                };
                psi.EnvironmentVariables["PYTHONIOENCODING"] = "utf-8";
                // this AxisVM (a test harness outside AxisVM sets NEXTRA_AXISVM_PID itself)
                psi.EnvironmentVariables["NEXTRA_AXISVM_PID"] = Environment.GetEnvironmentVariable("NEXTRA_AXISVM_PID") ?? Process.GetCurrentProcess().Id.ToString();
                psi.EnvironmentVariables["NEXTRA_OPS"] = "1";
                psi.EnvironmentVariables["NEXTRA_CLIENT"] = "axisvm-panel";
                try { _p = Process.Start(psi); }
                catch (Exception ex) { LastError = "Could not start the engine: " + ex.Message; return false; }
                _errTail = "";
                var p = _p;
                p.ErrorDataReceived += (s, e) => { if (e.Data != null) { var t = _errTail + e.Data + "\n"; _errTail = t.Length > 4000 ? t.Substring(t.Length - 4000) : t; } };
                p.BeginErrorReadLine();
                var reader = new Thread(() => Read(p)) { IsBackground = true, Name = "NextraAxisVM engine reader" };
                reader.Start();
                return true;
            }
        }

        void Read(Process p)
        {
            try
            {
                string line;
                while ((line = p.StandardOutput.ReadLine()) != null)
                {
                    Dictionary<string, object> msg;
                    try { msg = Json.Deserialize<Dictionary<string, object>>(line); } catch { continue; }
                    object idObj;
                    if (msg == null || !msg.TryGetValue("id", out idObj)) continue;
                    int id = Convert.ToInt32(idObj);
                    TaskCompletionSource<Dictionary<string, object>> tcs;
                    if (id != 0 && _pending.TryRemove(id, out tcs)) tcs.TrySetResult(msg);
                }
            }
            catch { }
            // the worker is gone: every waiting call gets an answer (never left hanging)
            foreach (var kv in _pending)
            {
                TaskCompletionSource<Dictionary<string, object>> tcs;
                if (_pending.TryRemove(kv.Key, out tcs))
                    tcs.TrySetResult(Reply(false, "The engine stopped. " + Tail()));
            }
        }

        string Tail()
        {
            var t = (_errTail ?? "").Trim();
            return t.Length == 0 ? "" : "Last output: " + (t.Length > 600 ? t.Substring(t.Length - 600) : t);
        }

        public static Dictionary<string, object> Reply(bool ok, string text)
        {
            return new Dictionary<string, object> { { "ok", ok }, { "text", text }, { "images", new object[0] } };
        }

        /// <summary>One tool call (view, query, edit, run, undo, memory, ops). Completes off the UI thread; never throws.
        /// timeoutS: the reply is given up after this many seconds (the worker keeps going; a late reply is dropped).</summary>
        public Task<Dictionary<string, object>> Call(string tool, object args, int timeoutS = 900)
        {
            // Nexiy acts the call out while it runs, and parties or cries when the burst of work ends (NexiyFigure)
            NexiyFigure.ToolStarted(tool);
            return CallCore(tool, args, timeoutS).ContinueWith(t =>
            {
                object ok;
                NexiyFigure.ToolEnded(t.Status == TaskStatus.RanToCompletion && t.Result != null && t.Result.TryGetValue("ok", out ok) && ok is bool && (bool)ok);
                return t.Result;
            }, TaskScheduler.Default);
        }

        Task<Dictionary<string, object>> CallCore(string tool, object args, int timeoutS)
        {
            if (!Ensure()) return Task.FromResult(Reply(false, LastError));
            int id = Interlocked.Increment(ref _next);
            var tcs = new TaskCompletionSource<Dictionary<string, object>>(TaskCreationOptions.RunContinuationsAsynchronously);
            _pending[id] = tcs;
            string line = Json.Serialize(new Dictionary<string, object> { { "id", id }, { "tool", tool }, { "args", args ?? new Dictionary<string, object>() } });
            try
            {
                lock (_lock)
                {
                    _p.StandardInput.WriteLine(line);
                    _p.StandardInput.Flush();
                }
            }
            catch (Exception ex)
            {
                _pending.TryRemove(id, out tcs);
                return Task.FromResult(Reply(false, "Could not reach the engine: " + ex.Message));
            }
            var timeout = Task.Delay(TimeSpan.FromSeconds(Math.Max(5, timeoutS)));
            return Task.WhenAny(tcs.Task, timeout).ContinueWith(t =>
            {
                if (t.Result == tcs.Task) return tcs.Task.Result;
                TaskCompletionSource<Dictionary<string, object>> gone;
                _pending.TryRemove(id, out gone);
                return Reply(false, "No answer after " + timeoutS + " s. AxisVM may be busy or showing a dialog (query {scope:'status'}).");
            }, TaskScheduler.Default);
        }

        public void Dispose()
        {
            lock (_lock)
            {
                try { if (_p != null && !_p.HasExited) { _p.StandardInput.Close(); if (!_p.WaitForExit(1500)) _p.Kill(); } } catch { }
                _p = null;
            }
        }
    }
}
