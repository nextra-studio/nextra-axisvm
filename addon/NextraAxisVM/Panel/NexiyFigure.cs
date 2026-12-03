using System;
using System.Drawing;
using System.Drawing.Imaging;
using System.IO;
using System.Runtime.InteropServices;
using System.Windows.Forms;

namespace NextraAxisVM.Assistant
{
    /// <summary>
    /// Nexiy standing on AxisVM's window: a small per-pixel-alpha layered window owned by AxisVM's main window (so it stays
    /// above AxisVM only, never over other programs, and hides with it). Its home is an offset from AxisVM's bottom-right
    /// corner, so it follows the window. While the panel's engine or AI run works, Nexiy bobs. Click: the panel opens or
    /// closes. Drag: a new home (remembered in %APPDATA%\NextraAxisVM\nexiy.txt). It never takes the keyboard focus.
    /// Off by default; the first use of the toolbar button turns it on (nexiy.txt), and it then appears at start-up once
    /// AxisVM's main window is up and no dialog is open (the licence and file-recovery dialogs come first).
    /// </summary>
    internal sealed class NexiyFigure : Form
    {
        static NexiyFigure _instance;
        readonly IntPtr _main;
        readonly Timer _tick = new Timer { Interval = 60 };
        readonly int _size;
        Bitmap _art;
        Point _home;                  // offset of the figure's top-left from AxisVM's bottom-right corner
        bool _down, _dragged;
        Point _downAt, _downLoc;
        double _phase;

        static string HomeFile { get { return Path.Combine(Publisher.AppDir, "nexiy.txt"); } }
        public static bool IsOn { get { try { return File.Exists(HomeFile); } catch { return false; } } }

        /// <summary>Show Nexiy (and remember that it is on). Never throws.</summary>
        public static void ShowOn(IntPtr axisMain)
        {
            try
            {
                if (_instance != null && !_instance.IsDisposed) return;
                if (axisMain == IntPtr.Zero) return;
                _instance = new NexiyFigure(axisMain);
                if (!File.Exists(HomeFile)) _instance.SaveHome();
                _instance.Show(new OwnerHandle(axisMain));
            }
            catch (Exception ex) { Publisher.Log("nexiy: " + ex.Message); }
        }

        /// <summary>At start-up: wait until AxisVM's window is visible and enabled (no modal dialog), then show. Never throws.</summary>
        public static void ShowWhenReady(IntPtr axisMain)
        {
            try
            {
                if (!IsOn || axisMain == IntPtr.Zero) return;
                var wait = new Timer { Interval = 2000 };
                int tries = 0;
                wait.Tick += (s, e) =>
                {
                    tries++;
                    if (tries > 300) { wait.Stop(); wait.Dispose(); return; }          // 10 minutes: give up quietly
                    if (!IsWindowVisible(axisMain) || !IsWindowEnabled(axisMain) || IsIconic(axisMain)) return;
                    wait.Stop(); wait.Dispose();
                    ShowOn(axisMain);
                };
                wait.Start();
            }
            catch (Exception ex) { Publisher.Log("nexiy wait: " + ex.Message); }
        }

        public static void Shutdown() { try { if (_instance != null && !_instance.IsDisposed) _instance.Dispose(); } catch { } }

        sealed class OwnerHandle : IWin32Window { public OwnerHandle(IntPtr h) { Handle = h; } public IntPtr Handle { get; private set; } }

        NexiyFigure(IntPtr main)
        {
            _main = main;
            FormBorderStyle = FormBorderStyle.None;
            ShowInTaskbar = false;
            StartPosition = FormStartPosition.Manual;
            float dpi;
            using (var g = Graphics.FromHwnd(main)) dpi = g.DpiX;
            _size = (int)Math.Round(56 * dpi / 96f);
            Size = new Size(_size, _size);
            _art = NexiyIcon.Figure(_size);
            _home = LoadHome(_size);
            _tick.Tick += (s, e) => Follow();
            MouseDown += (s, e) => { if (e.Button == MouseButtons.Left) { _down = true; _dragged = false; _downAt = Cursor.Position; _downLoc = Location; } };
            MouseMove += (s, e) =>
            {
                if (!_down) return;
                var c = Cursor.Position;
                if (!_dragged && Math.Abs(c.X - _downAt.X) + Math.Abs(c.Y - _downAt.Y) < 5) return;
                _dragged = true;
                Location = new Point(_downLoc.X + c.X - _downAt.X, _downLoc.Y + c.Y - _downAt.Y);
            };
            MouseUp += (s, e) =>
            {
                if (!_down) return;
                _down = false;
                if (_dragged)
                {
                    RECT r;
                    if (GetWindowRect(_main, out r)) { _home = new Point(Location.X - r.Right, Location.Y - r.Bottom); SaveHome(); }
                }
                else PanelHost.Toggle(_main);
            };
            Cursor = Cursors.Hand;
        }

        protected override bool ShowWithoutActivation { get { return true; } }

        protected override CreateParams CreateParams
        {
            get
            {
                var cp = base.CreateParams;
                cp.ExStyle |= WS_EX_LAYERED | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE;
                return cp;
            }
        }

        protected override void OnHandleCreated(EventArgs e)
        {
            base.OnHandleCreated(e);
            Render();
            Follow();
            _tick.Start();
        }

        static Point LoadHome(int size)
        {
            try
            {
                var p = File.ReadAllText(HomeFile).Trim().Split(',');
                if (p.Length == 2) return new Point(int.Parse(p[0]), int.Parse(p[1]));
            }
            catch { }
            return new Point(-size - 28, -size - 44);     // inside the bottom-right corner, above AxisVM's status bar
        }

        void SaveHome()
        {
            try { Directory.CreateDirectory(Publisher.AppDir); File.WriteAllText(HomeFile, _home.X + "," + _home.Y); } catch { }
        }

        void Follow()
        {
            if (_down) return;
            try
            {
                RECT r;
                bool show = IsWindowVisible(_main) && !IsIconic(_main) && GetWindowRect(_main, out r);
                if (!show) { if (Visible) Hide(); return; }
                GetWindowRect(_main, out r);
                if (!Visible) Show(new OwnerHandle(_main));
                int bob = 0;
                if (PanelHost.Busy) { _phase += 0.35; bob = (int)Math.Round(Math.Sin(_phase) * _size * 0.08); }
                else _phase = 0;
                var at = new Point(r.Right + _home.X, r.Bottom + _home.Y + bob);
                // keep it on AxisVM's window even when the window got smaller than the saved offset
                at.X = Math.Max(r.Left, Math.Min(at.X, r.Right - _size));
                at.Y = Math.Max(r.Top, Math.Min(at.Y, r.Bottom - _size));
                if (at != Location) Location = at;
            }
            catch { }
        }

        /// <summary>Puts the ARGB figure on screen with per-pixel alpha (UpdateLayeredWindow).</summary>
        void Render()
        {
            IntPtr screen = GetDC(IntPtr.Zero), mem = CreateCompatibleDC(screen), hbmp = IntPtr.Zero, old = IntPtr.Zero;
            try
            {
                hbmp = _art.GetHbitmap(Color.FromArgb(0));
                old = SelectObject(mem, hbmp);
                var size = new SIZE { cx = _art.Width, cy = _art.Height };
                var src = new POINT();
                var top = new POINT { x = Left, y = Top };
                var blend = new BLENDFUNCTION { BlendOp = 0, BlendFlags = 0, SourceConstantAlpha = 255, AlphaFormat = 1 };
                UpdateLayeredWindow(Handle, screen, ref top, ref size, mem, ref src, 0, ref blend, 2);
            }
            finally
            {
                if (old != IntPtr.Zero) SelectObject(mem, old);
                if (hbmp != IntPtr.Zero) DeleteObject(hbmp);
                DeleteDC(mem);
                ReleaseDC(IntPtr.Zero, screen);
            }
        }

        protected override void Dispose(bool disposing)
        {
            if (disposing) { _tick.Stop(); _tick.Dispose(); if (_art != null) { _art.Dispose(); _art = null; } }
            if (_instance == this) _instance = null;
            base.Dispose(disposing);
        }

        const int WS_EX_LAYERED = 0x80000, WS_EX_TOOLWINDOW = 0x80, WS_EX_NOACTIVATE = 0x8000000;
        [StructLayout(LayoutKind.Sequential)] struct RECT { public int Left, Top, Right, Bottom; }
        [StructLayout(LayoutKind.Sequential)] struct POINT { public int x, y; }
        [StructLayout(LayoutKind.Sequential)] struct SIZE { public int cx, cy; }
        [StructLayout(LayoutKind.Sequential, Pack = 1)] struct BLENDFUNCTION { public byte BlendOp, BlendFlags, SourceConstantAlpha, AlphaFormat; }
        [DllImport("user32.dll")] static extern bool GetWindowRect(IntPtr h, out RECT r);
        [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr h);
        [DllImport("user32.dll")] static extern bool IsWindowEnabled(IntPtr h);
        [DllImport("user32.dll")] static extern bool IsIconic(IntPtr h);
        [DllImport("user32.dll")] static extern IntPtr GetDC(IntPtr h);
        [DllImport("user32.dll")] static extern int ReleaseDC(IntPtr h, IntPtr dc);
        [DllImport("gdi32.dll")] static extern IntPtr CreateCompatibleDC(IntPtr dc);
        [DllImport("gdi32.dll")] static extern bool DeleteDC(IntPtr dc);
        [DllImport("gdi32.dll")] static extern IntPtr SelectObject(IntPtr dc, IntPtr obj);
        [DllImport("gdi32.dll")] static extern bool DeleteObject(IntPtr obj);
        [DllImport("user32.dll")] static extern bool UpdateLayeredWindow(IntPtr h, IntPtr dst, ref POINT pt, ref SIZE sz, IntPtr src, ref POINT srcPt, int key, ref BLENDFUNCTION blend, int flags);
    }
}
