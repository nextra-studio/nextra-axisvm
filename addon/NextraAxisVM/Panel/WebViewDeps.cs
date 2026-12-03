using System;
using System.IO;
using System.Reflection;

namespace NextraAxisVM.Assistant
{
    /// <summary>
    /// Nexiy's panel and WebView2 live in AddOns\NextraAxisVM.deps\, not in the AddOns folder itself: AxisVM's add-on
    /// finder looks at every DLL in AddOns at start-up and reads all its types. The panel assembly
    /// (NextraAxisVM.Panel.dll) and WebView2's managed DLLs are resolved from there on first use (AssemblyResolve); the
    /// panel points WebView2's native loader there before its first environment is made.
    /// This file must not name a WebView2 type (see PanelHost).
    /// </summary>
    internal static class WebViewDeps
    {
        const string PanelDll = "NextraAxisVM.Panel.dll";
        static bool _hooked;
        /// <summary>The deps folder next to the add-on. AxisVM loads add-ons from memory, so there the assembly has no
        /// Location: then it is &lt;AxisVM folder&gt;\AddOns\NextraAxisVM.deps.</summary>
        public static string Folder
        {
            get
            {
                string dir = null;
                try { var loc = typeof(WebViewDeps).Assembly.Location; if (!string.IsNullOrEmpty(loc)) dir = Path.GetDirectoryName(loc); } catch { }
                if (string.IsNullOrEmpty(dir) || !Directory.Exists(Path.Combine(dir, "NextraAxisVM.deps")))
                {
                    try { dir = Path.Combine(Path.GetDirectoryName(System.Diagnostics.Process.GetCurrentProcess().MainModule.FileName) ?? "", "AddOns"); } catch { }
                }
                return Path.Combine(dir ?? "", "NextraAxisVM.deps");
            }
        }

        /// <summary>Makes and shows the panel window, or returns null with the reason. Never throws.</summary>
        public static IPanelWindow CreatePanel(IntPtr axisMain, out string why)
        {
            why = null;
            try
            {
                foreach (var f in new[] { PanelDll, "Microsoft.Web.WebView2.Core.dll", "Microsoft.Web.WebView2.WinForms.dll", "WebView2Loader.dll" })
                    if (!File.Exists(Path.Combine(Folder, f))) { why = "missing " + Path.Combine(Folder, f) + " (run Setup.bat again)"; return null; }
                if (!_hooked)
                {
                    AppDomain.CurrentDomain.AssemblyResolve += Resolve;
                    _hooked = true;
                }
                var t = Assembly.LoadFrom(Path.Combine(Folder, PanelDll)).GetType("NextraAxisVM.Assistant.PanelForm", true);
                var p = t.GetMethod("Open", BindingFlags.Public | BindingFlags.Static).Invoke(null, new object[] { axisMain }) as IPanelWindow;
                if (p == null) why = PanelDll + " is from another build of the add-on (run Setup.bat again)";
                return p;
            }
            catch (TargetInvocationException ex) { why = (ex.InnerException ?? ex).Message; return null; }
            catch (Exception ex) { why = ex.Message; return null; }
        }

        static Assembly Resolve(object sender, ResolveEventArgs e)
        {
            var name = new AssemblyName(e.Name).Name;
            // the panel assembly refers back to this add-on: hand it the copy AxisVM loaded (one IPanelWindow type)
            if (string.Equals(name, typeof(WebViewDeps).Assembly.GetName().Name, StringComparison.OrdinalIgnoreCase)) return typeof(WebViewDeps).Assembly;
            if (!name.StartsWith("Microsoft.Web.WebView2", StringComparison.OrdinalIgnoreCase)) return null;
            var f = Path.Combine(Folder, name + ".dll");
            return File.Exists(f) ? Assembly.LoadFrom(f) : null;
        }
    }
}
