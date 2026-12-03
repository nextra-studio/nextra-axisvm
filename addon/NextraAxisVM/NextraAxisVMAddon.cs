using System;
using System.Drawing;
using System.IO;
using System.Windows.Forms;
using AxisVMDotNetAddonPluginInterface_v1_0;

[assembly: System.Runtime.CompilerServices.InternalsVisibleTo("NexiyHarness")]
[assembly: System.Runtime.CompilerServices.InternalsVisibleTo("NextraAxisVM.Panel")]

namespace NextraAxisVM
{
    /// <summary>
    /// AxisVM add-on entry. AxisVM calls Plugin_Init / Addon_Init when it loads the DLL at start-up: that is where the
    /// running AxisVM is published for the AI tools, so nothing has to be clicked. The menu item "Nextra AI" shows the
    /// connection state and re-publishes on demand; the toolbar button (Nexiy) opens Nexiy's panel: shorthand without AI,
    /// or the person's own AI command-line tool working this AxisVM (..\NextraAxisVM.Panel\PanelForm.cs: its own assembly in NextraAxisVM.deps, see Panel\PanelHost.cs).
    /// </summary>
    public class NextraAxisVMAddon : IAxisVMDotNetAddonPluginInterface_v1_0
    {
        public int Version { get { return 1; } }
        public int SubVersion { get { return 0; } }
        public int AxisVMMainFormHandle { get; set; }
        public int AxisVMApplicationHandle { get; set; }

        // ---- menu (plugin) ----
        public string Plugin_MenuItemText { get { return "Nextra AI"; } }
        public string Plugin_GetTranslatedMenuItemText(int PrgLang) { return "Nextra AI"; }
        public int Plugin_IsMenuItemEnabled(object iAxisVMApp) { return 1; }
        public int Plugin_IsMenuItemVisible(object iAxisVMApp) { return 1; }
        public int Plugin_IsModalWindow { get { return 0; } }
        public void Plugin_Init(object iAxisVMApp) { Init(iAxisVMApp, "Plugin_Init"); StartFigure(); }
        public void Plugin_Deinit(object iAxisVMApp) { Deinit("Plugin_Deinit"); }
        public int Plugin_Execute(object iAxisVMApp) { return ShowStatus(iAxisVMApp); }

        // ---- toolbar (addon) ----
        public string Addon_HintText { get { return "Nexiy: shorthand and AI for this model"; } }
        public string Addon_GetTranslatedHintText(int PrgLang) { return Addon_HintText; }
        public int Addon_IsItemEnabled(object iAxisVMApp) { return 1; }
        public int Addon_IsItemVisible(object iAxisVMApp) { return 1; }
        public int Addon_IsModalWindow { get { return 0; } }
        public int Addon_ButtonPlaceFormId { get { return 0; } }
        public int Addon_ButtonPlaceToolbarId { get { return 1; } }
        public int Addon_FormHandle { get; set; }
        public void Addon_Init(object iAxisVMApp) { Init(iAxisVMApp, "Addon_Init"); StartFigure(); }
        public void Addon_Deinit(object iAxisVMApp) { Deinit("Addon_Deinit"); }
        public int Addon_Execute(object iAxisVMApp) { return OpenPanel(iAxisVMApp); }

        public int Addon_IconBitmapTransparentColor { get { return ColorTranslator.ToWin32(Color.Magenta); } }
        public byte[] Addon_IconBitmap
        {
            get
            {
                // 16x16: Nexiy, the Nextra mascot (as in NextraRhinoGh), magenta = transparent.
                return NexiyIcon.Bmp(16);
            }
        }

        // ---- shared ----
        static int initCount;

        /// <summary>A control made on AxisVM's UI thread at start-up: COM callers (Host.ShowPanel) run window work through it.</summary>
        internal static Control Ui;

        static void Init(object app, string from)
        {
            // AxisVM may call both Plugin_Init and Addon_Init; publishing twice is harmless but once is enough.
            try
            {
                if (Ui == null) { Ui = new Control(); Ui.CreateControl(); var unused = Ui.Handle; }
            }
            catch (Exception ex) { Publisher.Log("ui marshaller: " + ex.Message); }
            try
            {
                lastApp = app;
                if (initCount++ > 0 && Publisher.Published) return;
                Publisher.Log(from);
                Publisher.Publish(app);
            }
            catch (Exception ex) { Publisher.Log(from + " failed: " + ex.Message); }
        }

        static void Deinit(string from)
        {
            try { Assistant.NexiyFigure.Shutdown(); } catch { }
            try { Assistant.PanelHost.Shutdown(); } catch { }
            try { Publisher.Log(from); Publisher.Revoke(); } catch { }
        }

        static object lastApp;
        static bool figureStarted;
        /// <summary>AxisVM's main window, once known (for Host.ShowPanel).</summary>
        internal static IntPtr MainHandle;

        IntPtr MainWindow()
        {
            var h = new IntPtr(AxisVMMainFormHandle);
            if (h == IntPtr.Zero) try { h = System.Diagnostics.Process.GetCurrentProcess().MainWindowHandle; } catch { }
            if (h != IntPtr.Zero) MainHandle = h;
            return h;
        }

        /// <summary>Nexiy on AxisVM's window, when the person turned it on before (never at the first start; never throws).</summary>
        void StartFigure()
        {
            try { if (!figureStarted) { figureStarted = true; Assistant.NexiyFigure.ShowWhenReady(MainWindow()); } } catch { }
        }

        int OpenPanel(object app)
        {
            try
            {
                lastApp = app;
                Publisher.Publish(app);                // the panel's engine connects through the published host
                var main = MainWindow();
                Assistant.PanelHost.Toggle(main);
                Assistant.NexiyFigure.ShowOn(main);
            }
            catch (Exception ex) { Publisher.Log("panel: " + ex.Message); }
            return 1;
        }

        /// <summary>The connection dialog (menu item, and the panel's Connection link).</summary>
        internal static void ShowStatusDialog() { ShowStatus(lastApp); }

        static int ShowStatus(object app)
        {
            if (app != null) lastApp = app;
            bool ok = app != null ? Publisher.Publish(app) : Publisher.Published;   // clicking always (re)connects
            string msg = ok
                ? "This AxisVM is connected to the Nextra AI tools.\r\n\r\n"
                  + "Process id: " + Publisher.Pid + "\r\nAdd-on: " + Host.AddonVersion + "\r\n\r\n"
                  + "Ask your AI app (Claude / ChatGPT) to work on the open model. "
                  + "With several AxisVM windows open, tell it which file to use."
                : "Could not connect this AxisVM to the AI tools:\r\n\r\n" + Publisher.LastError
                  + "\r\n\r\nLog: " + Path.Combine(Publisher.AppDir, "addon.log");
            using (var dialog = new StatusForm(msg, ok)) dialog.ShowDialog();
            return 1;
        }
    }
}
