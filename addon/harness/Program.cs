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
