using System;
using System.Threading;
using System.Threading.Tasks;
using System.Windows.Forms;

namespace NextraAxisVM.Assistant
{
    /// <summary>What the add-on needs from Nexiy's panel window. The window itself (PanelForm, WebView2) lives in
    /// NextraAxisVM.deps\NextraAxisVM.Panel.dll and implements this.</summary>
    internal interface IPanelWindow
    {
        Form Window { get; }
        IWin32Window OwnerWindow { get; }
        /// <summary>Runs a script in the page (UI thread).</summary>
        Task<string> Eval(string js);
    }

    /// <summary>
    /// The panel's entry points. No WebView2 type appears in this assembly: AxisVM reads every type of every DLL in
    /// AddOns at start-up and skips the whole add-on (and so the engine's COM host) if one does not load. The window is
    /// made by WebViewDeps.CreatePanel from the panel assembly in the deps folder.
    /// </summary>
    internal static class PanelHost
    {
        internal static readonly EngineWorker Engine = new EngineWorker();
        static int _busy;
        internal static volatile bool CliBusy;
        static IPanelWindow _panel;
        internal static void Enter() { Interlocked.Increment(ref _busy); }
        internal static void Leave() { Interlocked.Decrement(ref _busy); }
        /// <summary>Something is running for the panel (a tool call or a CLI run): Nexiy moves.</summary>
        public static bool Busy { get { return Volatile.Read(ref _busy) > 0 || CliBusy; } }

        static bool Alive { get { return _panel != null && !_panel.Window.IsDisposed; } }
        public static bool IsShown { get { return Alive && _panel.Window.Visible; } }

        /// <summary>Open or close the panel. Never throws; problems go to the add-on log and, unless quiet, a short
        /// message. Returns null, or why the panel could not open (quiet: for a COM caller, whom a modal box would block).</summary>
        public static string Toggle(IntPtr axisMain, bool quiet = false)
        {
            try
            {
                if (Alive)
                {
                    var f = _panel.Window;
                    if (f.Visible) f.Hide();
                    else { f.Show(_panel.OwnerWindow); f.Activate(); }
                    return null;
                }
                // AxisVM's UI thread is a Delphi thread without WinForms' synchronisation context: without one, WebView2's
                // awaits resume on the thread pool and fail (CO_E_NOTINITIALIZED). Install it before the panel is made.
                if (!(SynchronizationContext.Current is WindowsFormsSynchronizationContext))
                    SynchronizationContext.SetSynchronizationContext(new WindowsFormsSynchronizationContext());
                string why;
                var p = WebViewDeps.CreatePanel(axisMain, out why);
                if (p == null)
                {
                    Publisher.Log("panel: " + why);
                    if (!quiet) MessageBox.Show("Nexiy's panel cannot open: " + why, "Nextra AI", MessageBoxButtons.OK, MessageBoxIcon.Information);
                    return why;
                }
                _panel = p;
                return null;
            }
            catch (Exception ex)
            {
                Publisher.Log("panel failed: " + ex);
                if (!quiet) MessageBox.Show("Nexiy's panel could not open: " + ex.Message, "Nextra AI", MessageBoxButtons.OK, MessageBoxIcon.Information);
                return ex.Message;
            }
        }

        /// <summary>Runs a script in the panel's page; "null" when there is no page (for the test harness).</summary>
        public static Task<string> Eval(string js) { return Alive ? _panel.Eval(js) : Task.FromResult("null"); }

        public static void Shutdown()
        {
            try { CliRunner.CancelAll(); } catch { }
            try { if (Alive) _panel.Window.Dispose(); } catch { }
            _panel = null;
            try { Engine.Dispose(); } catch { }
        }
    }
}
