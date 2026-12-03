using System;
using System.Diagnostics;
using System.IO;
using System.Threading.Tasks;
using System.Windows.Forms;
using NextraAxisVM.Assistant;

namespace NexiyHarness
{
    /// <summary>
    /// Opens Nexiy's panel and figure on a stand-in "AxisVM" window, then works the AxisVM given by NEXTRA_AXISVM_PID
    /// through the page (window.nexiy.tool, exactly what a click does): new model, a beam, save to argv[0], linear
    /// analysis, reactions. A 20 ms UI heartbeat records the longest gap: the UI thread must never wait for the engine.
    /// Writes a JSON report to argv[1] and exits.
    /// </summary>
    static class Program
    {
        [STAThread]
        static void Main(string[] args)
        {
            var save = args.Length > 0 ? args[0] : Path.GetFullPath("harness-model.axs");
            var report = args.Length > 1 ? args[1] : Path.GetFullPath("harness-report.json");
            Application.EnableVisualStyles();
            var main = new Form { Text = "stand-in AxisVM", Width = 1000, Height = 720, StartPosition = FormStartPosition.CenterScreen };
            var beat = new Timer { Interval = 20 };
            var last = Stopwatch.StartNew();
            double maxGap = 0, analysisGap = 0;
            bool inAnalysis = false;
            beat.Tick += (s, e) =>
            {
                var g = last.Elapsed.TotalMilliseconds;
                last.Restart();
                if (g > maxGap) maxGap = g;
                if (inAnalysis && g > analysisGap) analysisGap = g;
            };
            main.Shown += async (s, e) =>
            {
                beat.Start();
                var log = new System.Text.StringBuilder();
                bool ok = false;
                try
                {
                    PanelHost.Toggle(main.Handle);
                    NexiyFigure.ShowOn(main.Handle);
                    // wait for the page
                    for (int i = 0; i < 200; i++)
                    {
                        await Task.Delay(100);
                        if ((await PanelHost.Eval("typeof window.nexiy")).Contains("object")) break;
                    }
                    Func<string, Task<string>> eval = js => PanelHost.Eval(js);
                    Func<string, string, Task<string>> tool = async (name, argsJson) =>
                    {
                        await eval("window.__h = null; window.nexiy.send('tool', {tool: '" + name + "', args: " + argsJson + "}).then(r => window.__h = r)");
                        for (int i = 0; i < 6000; i++)
                        {
                            await Task.Delay(50);
                            var r = await eval("window.__h ? JSON.stringify(window.__h) : ''");
                            if (r.Length > 2) return r;
                        }
                        return "timeout";
                    };
                    // a page test: NEXIY_HARNESS_JS = a file with the body of an async function(log) run inside the page
                    var jsTest = Environment.GetEnvironmentVariable("NEXIY_HARNESS_JS");
                    if (!string.IsNullOrEmpty(jsTest))
                    {
                        await Task.Delay(3000);
                        var body = File.ReadAllText(jsTest);
                        await eval("window.__t = null; (async () => { const out = []; const log = (x) => out.push(String(x)); try { " + body + " ; } catch (e) { log('ERROR ' + (e && e.stack || e)); } return out.join(String.fromCharCode(10)); })().then(r => window.__t = r)");
                        var shots = Environment.GetEnvironmentVariable("NEXIY_HARNESS_SHOTS");    // a folder: window.__shot = 'name' takes a picture
                        for (int i = 0; i < 3000; i++)
                        {
                            await Task.Delay(100);
                            if (!string.IsNullOrEmpty(shots))
                            {
                                var name = (await eval("window.__shot || ''")).Trim('"');
                                if (name.Length > 0) { await Task.Delay(400); Shot(Path.Combine(shots, name + ".png"), name.EndsWith("-ax")); await eval("window.__shot = ''"); continue; }
                            }
                            var r = await eval("window.__t"); if (r != "null") { log.AppendLine(System.Text.RegularExpressions.Regex.Unescape(r.Trim('"'))); break; }
                        }
                        ok = !log.ToString().Contains("ERROR") && !log.ToString().Contains("FAIL");
                        throw new OperationCanceledException("js test done");
                    }
                    var cliTest = Environment.GetEnvironmentVariable("NEXIY_HARNESS_CLI");
                    if (!string.IsNullOrEmpty(cliTest))
                    {
                        // CLI mode check: the model lists, then one read-only request with the live feed sampled while it runs
                        Func<string, Task<string>> call = async js =>
                        {
                            await eval("window.__h = null; Promise.resolve(" + js + ").then(r => window.__h = JSON.stringify(r === undefined ? null : r), e => window.__h = 'ERR ' + e)");
                            for (int i = 0; i < 6000; i++) { await Task.Delay(50); var r = await eval("window.__h"); if (r != "null") return r; }
                            return "timeout";
                        };
                        await Task.Delay(3000);     // the page's own start (settings, CLI detection)
                        foreach (var c in new[] { "claude", "codex", "gemini" })
                            log.AppendLine("models " + c + ": " + await call("window.nexiy.send('cliModels', {cli: '" + c + "'}).then(r => r.from + ' | ' + (r.models || []).map(m => m.id).join(', '))"));
                        var orig = await call("window.nexiy.send('settings')");
                        log.AppendLine("settings before: " + orig.Substring(0, Math.Min(200, orig.Length)));
                        await call("window.nexiy.send('assistantSet', {cli: '" + cliTest + "', cli_model: ''}).then(() => window.nexiy.loadSettings())");
                        await eval("window.__live = []; new MutationObserver((ms) => { for (const m of ms) for (const n of m.addedNodes) if (n.parentElement && n.parentElement.classList.contains('feed')) setTimeout(() => window.__live.push(n.className + ': ' + n.textContent.slice(0, 160).split(String.fromCharCode(10)).join(' ')), 300); }).observe(document.getElementById('log'), {childList: true, subtree: true})");
                        await eval("window.__done = false; window.nexiy.ask('Read the open AxisVM model with one nextra-axisvm query call (scope model) and tell me in one line how many nodes it has. Do not change anything.').finally(() => window.__done = true)");
                        var seen = new System.Collections.Generic.List<string>();
                        for (int i = 0; i < 1800 && !(await eval("String(window.__done)")).Contains("true"); i++)
                        {
                            await Task.Delay(200);
                            var f = await eval("(() => { const l = document.querySelector('.card.live'); return l ? [...l.querySelectorAll('.feed > div')].map(d => d.className + ': ' + d.textContent.slice(0, 140).replace(/\n/g, ' ')).join(' || ') : ''; })()");
                            foreach (var line in f.Trim('"').Split(new[] { " || " }, StringSplitOptions.RemoveEmptyEntries)) if (!seen.Contains(line)) { seen.Add(line); log.AppendLine("live " + line); }
                        }
                        await Task.Delay(500);
                        var lv = await call("window.__live");
                        log.AppendLine("live feed: " + lv);
                        if (lv.Length > 6) seen.Add(lv);
                        log.AppendLine("final: " + await eval("(() => { const c = [...document.querySelectorAll('.card')].pop(); return c ? c.textContent.slice(0, 600) : ''; })()"));
                        await call("window.nexiy.send('assistantSet', {cli: (" + orig + ").cli || '', cli_model: (" + orig + ").cliModel || ''})");
                        ok = seen.Count > 0;
                        throw new OperationCanceledException("cli check done");
                    }
                    log.AppendLine("new: " + await tool("edit", "{\"new\": true}"));
                    log.AppendLine("ops: " + await tool("edit", "{\"ops\": \"use mat=S 235 sec=IPE 300\\nbeam 0,0,0 6,0,0\\nsupport n1 xyzrx\\nsupport n2 yz\\ncase Q\\nload Q l1 qz=-5\"}"));
                    log.AppendLine("save: " + await tool("edit", "{\"save\": " + Newtonsoft(save) + "}"));
                    inAnalysis = true;
                    var an = await tool("edit", "{\"analyze\": \"linear\"}");
                    inAnalysis = false;
                    log.AppendLine("analyze: " + an);
                    var res = await tool("query", "{\"scope\": \"results\", \"case\": \"Q\", \"kind\": \"reactions\"}");
                    log.AppendLine("results: " + res);
                    var cli = await eval("(async () => JSON.stringify(await window.nexiy.send('cliDetect')))()");
                    await Task.Delay(500);
                    log.AppendLine("figure shown: " + (Application.OpenForms["NexiyFigure"] != null || FigureVisible()));
                    ok = an.Contains("analysis done") && res.Contains("30");
                }
                catch (OperationCanceledException) { }
                catch (Exception ex) { log.AppendLine("ERROR " + ex); }
                var json = "{\"ok\": " + (ok ? "true" : "false") + ", \"max_ui_gap_ms\": " + Math.Round(maxGap) + ", \"ui_gap_during_analysis_ms\": " + Math.Round(analysisGap)
                           + ", \"log\": " + Newtonsoft(log.ToString()) + "}";
                File.WriteAllText(report, json);
                PanelHost.Shutdown();
                NexiyFigure.Shutdown();
                main.Close();
            };
            Application.Run(main);
        }

        [System.Runtime.InteropServices.DllImport("user32.dll")] static extern bool PrintWindow(IntPtr h, IntPtr dc, uint flags);
        [System.Runtime.InteropServices.DllImport("user32.dll")] static extern bool GetWindowRect(IntPtr h, out RECT r);
        struct RECT { public int L, T, R, B; }

        /// <summary>A picture of the panel window, or with ax of AxisVM's main window (NEXTRA_AXISVM_PID), drawn by the
        /// window itself (PrintWindow, full content), so nothing has to be in front.</summary>
        static void Shot(string path, bool ax)
        {
            IntPtr h = IntPtr.Zero;
            if (ax) { try { h = Process.GetProcessById(int.Parse(Environment.GetEnvironmentVariable("NEXTRA_AXISVM_PID"))).MainWindowHandle; } catch { } }
            else
            {
                var f = typeof(PanelHost).GetField("_panel", System.Reflection.BindingFlags.NonPublic | System.Reflection.BindingFlags.Static).GetValue(null);
                h = ((Form)f.GetType().GetProperty("Window").GetValue(f)).Handle;
            }
            if (h == IntPtr.Zero) return;
            RECT r; GetWindowRect(h, out r);
            using (var bmp = new System.Drawing.Bitmap(r.R - r.L, r.B - r.T))
            {
                using (var g = System.Drawing.Graphics.FromImage(bmp)) { var dc = g.GetHdc(); PrintWindow(h, dc, 2); g.ReleaseHdc(dc); }
                bmp.Save(path, System.Drawing.Imaging.ImageFormat.Png);
            }
        }

        static bool FigureVisible()
        {
            foreach (Form f in Application.OpenForms) if (f is NexiyFigure && f.Visible) return true;
            return false;
        }

        static string Newtonsoft(string s)
        {
            return "\"" + (s ?? "").Replace("\\", "\\\\").Replace("\"", "\\\"").Replace("\r", "\\r").Replace("\n", "\\n").Replace("\t", "\\t") + "\"";
        }
    }
}
