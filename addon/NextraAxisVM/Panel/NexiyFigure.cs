using System;
using System.Drawing;
using System.Drawing.Imaging;
using System.IO;
using System.Runtime.InteropServices;
using System.Threading;
using System.Windows.Forms;
using Timer = System.Windows.Forms.Timer;

namespace NextraAxisVM.Assistant
{
    /// <summary>
    /// Nexiy standing on AxisVM's window: a small per-pixel-alpha layered window owned by AxisVM's main window (so it stays
    /// above AxisVM only, never over other programs, and hides with it). Its home is an offset from AxisVM's bottom-right
    /// corner, so it follows the window. While something works on this AxisVM (the panel, its CLI, or an AI app through the
    /// tools: the engine's marker file instances\activity-&lt;pid&gt;.txt), Nexiy roams along curved paths near its corner,
    /// dancing as it goes, and walks back home when the work ends, as in NextraRhinoGh (Playful); clicks pass through it
    /// while it roams. The acts are NextraRhinoGh's (StatusDot.cs), drawn by NexiyArt: blinks, snack breaks (onigiri, sushi,
    /// coffee), random routines, a party when the panel's work succeeded and tears when it failed, a hop when it appears,
    /// asleep after two quiet minutes. Frames are drawn only while something plays.
    /// Click: the panel opens or closes. Drag: a new home (remembered in %APPDATA%\NextraAxisVM\nexiy.txt). It never takes
    /// the keyboard focus. Off by default; the first use of the toolbar button turns it on (nexiy.txt), and it then appears
    /// at start-up once AxisVM's main window is up and no dialog is open (the licence and file-recovery dialogs come first).
    /// </summary>
    internal sealed class NexiyFigure : Form
    {
        enum Act { None, Blink, Hop, Shake, Look, Stretch, Eat, Drink, Jump, Flip, Wave, Party, Cry, Moves, Onigiri }

        /// <summary>NextraRhinoGh's settings, chosen in the panel (Settings > Nexiy), kept in %APPDATA%\NextraAxisVM\nexiy-prefs.txt:
        /// liveliness 0 Calm (blinks only, never moves), 1 Lively (little acts in place), 2 Playful (roams and dances while
        /// work runs; the default), 3 Chaos (runs all over AxisVM's window, now and then even when idle); size 0 small,
        /// 1 normal, 2 large; speed 0 slow, 1 normal, 2 lively.</summary>
        public static int Level { get { return Prefs()[0]; } }
        public static int SizeIndex { get { return Prefs()[1]; } }
        public static int SpeedIndex { get { return Prefs()[2]; } }
        static int[] _prefs;
        static string PrefsFile { get { return Path.Combine(Publisher.AppDir, "nexiy-prefs.txt"); } }
        static int[] Prefs()
        {
            if (_prefs != null) return _prefs;
            var p = new[] { 2, 1, 1 };
            try
            {
                if (File.Exists(PrefsFile))
                {
                    var f = File.ReadAllText(PrefsFile).Split(new[] { ' ', '\n', '\r' }, StringSplitOptions.RemoveEmptyEntries);
                    for (int i = 0; i < f.Length && i < 3; i++) { int v; if (int.TryParse(f[i], out v)) p[i] = Math.Max(0, Math.Min(i == 0 ? 3 : 2, v)); }
                }
            }
            catch { }
            return _prefs = p;
        }
        static void SavePrefs(int[] p)
        {
            _prefs = p;
            try { Directory.CreateDirectory(Publisher.AppDir); File.WriteAllText(PrefsFile, p[0] + " " + p[1] + " " + p[2]); } catch { }
        }
        /// <summary>Panel settings (UI thread). A new size rebuilds the figure in place.</summary>
        public static void SetLevel(int v) { var p = (int[])Prefs().Clone(); p[0] = Math.Max(0, Math.Min(3, v)); SavePrefs(p); if (_instance != null && !_instance.IsDisposed) _instance.Play(Act.Hop); }
        public static void SetSpeed(int v) { var p = (int[])Prefs().Clone(); p[2] = Math.Max(0, Math.Min(2, v)); SavePrefs(p); }
        public static void SetSize(int v)
        {
            var p = (int[])Prefs().Clone(); p[1] = Math.Max(0, Math.Min(2, v)); SavePrefs(p);
            var old = _instance;
            if (old == null || old.IsDisposed) return;
            var main = old._main;
            try { old._tick.Stop(); old.Close(); old.Dispose(); } catch { }
            _instance = null;
            ShowOn(main);
        }
        static double SizeScale { get { return new[] { 0.75, 1.0, 1.35 }[SizeIndex]; } }
        static double SpeedScale { get { return new[] { 0.6, 1.0, 1.7 }[SpeedIndex]; } }
        const int IdleMs = 60, AnimMs = 40;     // follow AxisVM's window at 60 ms; ~25 fps only while something plays

        static NexiyFigure _instance;
        static readonly int OwnPid = System.Diagnostics.Process.GetCurrentProcess().Id;
        readonly IntPtr _main;
        readonly Timer _tick = new Timer { Interval = IdleMs };
        readonly int _size;           // the home box (56 px at 96 dpi): nexiy.txt is the offset of its top-left
        readonly int _fig;            // figure width in pixels (the same figure size as before the acts)
        readonly Size _win;           // window: the figure with room for hops, confetti and props
        readonly Point _shift;        // window top-left from the home box's top-left
        Bitmap _frame;
        Point _home;                  // offset of the home box's top-left from AxisVM's bottom-right corner
        bool _down, _dragged;
        Point _downAt, _downLoc;
        // roaming (as NextraRhinoGh's StatusDot): blend 0 = at home, 1 = on the path
        readonly Random _rnd = new Random();
        double _blend, _roamT;
        int _kind;
        double _speed, _ph, _dir, _ra, _rb, _sx, _sy;
        DateTime _pathUntil = DateTime.MinValue, _pathStart, _lastFrame = DateTime.Now, _lastBusy = DateTime.MinValue, _nextFileCheck = DateTime.MinValue;
        bool _fileBusy, _markerInit, _clickThrough, _faceRight, _burst, _wasAnimating, _roaming;
        double _lastX;
        static readonly double[][] Ratios = { new[] { 1.0, 2 }, new[] { 2.0, 3 }, new[] { 3.0, 4 }, new[] { 1.0, 3 }, new[] { 3.0, 5 }, new[] { 2.0, 5 } };
        // acts
        Act _act;
        DateTime _actStart, _nextBlink = DateTime.Now.AddSeconds(4), _nextIdle = DateTime.Now.AddSeconds(20), _nextIdleCheck;
        DateTime _sparksUntil, _lastActivity = DateTime.Now, _markerSeen = DateTime.MinValue, _runUntil = DateTime.MinValue, _nextRun = DateTime.Now.AddSeconds(30);
        Moves _moves, _dance;
        int _lastKey = -1;
        long _lastEndSeen;

        // ---- what the panel's tool calls did (set from any thread by EngineWorker; read on the UI thread) ----
        static volatile string _tool;
        static volatile bool _lastOk;
        static long _lastEnd;         // DateTime ticks of the last tool call that ended
        static int _pending;          // 1 celebrate, 2 fail (Celebrate / Fail from any thread)

        /// <summary>A panel tool call starts (any thread): the dance's prop follows it (glasses for reading, else the laptop).</summary>
        public static void ToolStarted(string tool) { _tool = tool; }

        /// <summary>A panel tool call ended (any thread). When the burst of work ends Nexiy parties (ok) or cries (failed).</summary>
        public static void ToolEnded(bool ok) { _lastOk = ok; Interlocked.Exchange(ref _lastEnd, DateTime.Now.Ticks); }

        /// <summary>A hop with sparks and a party now (any thread), as NextraRhinoGh's StatusDot.Celebrate.</summary>
        public static void Celebrate() { Interlocked.Exchange(ref _pending, 1); }

        /// <summary>Tears now (any thread), as NextraRhinoGh's StatusDot.Fail.</summary>
        public static void Fail() { Interlocked.Exchange(ref _pending, 2); }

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
            _size = (int)Math.Round(56 * dpi / 96f * SizeScale);
            // the figure as large as before (72 art units in the old 78-unit box), now in NexiyArt's 92 x 100 box
            _fig = (int)Math.Round(_size * 72 / 78f);
            _win = NexiyArt.WindowSize(_fig);
            float sOld = _size / 78f, sNew = _fig / 72f;
            _shift = new Point((int)Math.Round(3 * sOld + NexiyArt.Left * sNew), (int)Math.Round(1 * sOld + NexiyArt.Top * sNew));
            Size = _win;
            _frame = new Bitmap(_win.Width, _win.Height, PixelFormat.Format32bppArgb);
            _home = LoadHome(_size);
            _tick.Tick += (s, e) => OnTick();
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
                _lastActivity = DateTime.Now;           // wakes it up
                if (_dragged)
                {
                    RECT r;
                    if (GetWindowRect(_main, out r)) { _home = new Point(Location.X - _shift.X - r.Right, Location.Y - _shift.Y - r.Bottom); SaveHome(); }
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
            Play(Act.Hop);
            OnTick();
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

        /// <summary>Every 60 ms (40 ms while something plays): follow AxisVM, roam while work runs, react, play the acts.</summary>
        void OnTick()
        {
            try
            {
                var now = DateTime.Now;
                double dt = Math.Min(0.1, (now - _lastFrame).TotalSeconds);
                _lastFrame = now;
                RECT r;
                bool show = IsWindowVisible(_main) && !IsIconic(_main) && GetWindowRect(_main, out r);
                if (!show) { if (Visible) Hide(); SetInterval(IdleMs); return; }
                GetWindowRect(_main, out r);
                if (!Visible) { Show(new OwnerHandle(_main)); _lastKey = -1; }

                if (Busy(now)) { _lastBusy = now; _lastActivity = now; _burst = true; }
                // keeps going a moment after the work ends; Calm and Lively stay home; Chaos also takes a run now and then
                if (Level >= 3 && !_down && !Asleep(now) && now > _nextRun && AxisInFront()) { _runUntil = now.AddSeconds(4 + _rnd.NextDouble() * 4); _nextRun = now.AddSeconds(25 + _rnd.NextDouble() * 35); }
                _roaming = Level >= 2 && ((now - _lastBusy).TotalSeconds < 3 || now < _runUntil);
                if (!_roaming && _burst) { _burst = false; React(now); }
                int pending = Interlocked.Exchange(ref _pending, 0);
                if (pending != 0 && Level == 0) { _lastActivity = now; Play(Act.Blink); }                 // Calm: never moves
                else if (pending == 1) { _sparksUntil = now.AddSeconds(2); _lastActivity = now; Play(Act.Party); }
                else if (pending == 2) { _lastActivity = now; Play(Act.Cry); }
                if (_act != Act.None && (now - _actStart).TotalSeconds > ActLength) _act = Act.None;

                _blend = Math.Max(0, Math.Min(1, _blend + (_roaming ? dt : -dt) / 0.7));
                SetClickThrough(_blend > 0);
                if (!_down) Place(r, now, dt);
                if (now >= _nextIdleCheck) { _nextIdleCheck = now.AddMilliseconds(300); Idle(now); }

                bool animating = _act != Act.None || _roaming || _blend > 0;
                int key = (Asleep(now) ? 1 : 0) | (now < _sparksUntil ? 2 : 0);
                if (animating || _wasAnimating || key != _lastKey) Render(now);
                _wasAnimating = animating;
                _lastKey = key;
                SetInterval(animating ? AnimMs : IdleMs);
            }
            catch { }
        }

        void SetInterval(int ms) { if (_tick.Interval != ms) _tick.Interval = ms; }

        /// <summary>Home, or the roaming path blended in and out (window top-left on screen).</summary>
        void Place(RECT r, DateTime now, double dt)
        {
            double hx = r.Right + _home.X, hy = r.Bottom + _home.Y;
            double x = hx, y = hy;
            if (_blend > 0)
            {
                if (now > _pathUntil) NextPath(now);
                _roamT += dt * _speed * SpeedScale * (Level >= 3 ? 1.5 : 1) * Math.PI * 2;
                // a closed curve around a centre pulled from home towards the middle of AxisVM's window
                double w = r.Right - r.Left, h = r.Bottom - r.Top;
                double big = Level >= 3 ? 2.1 : 1;                                     // Chaos: all over AxisVM's window
                double rx = Math.Max(_size, Math.Min(w * 0.22 * big, 360 * big * 1.6)) * _sx, ry = Math.Max(_size, Math.Min(h * 0.22 * big, 260 * big * 1.6)) * _sy;
                double cx = hx - rx * 0.9, cy = hy - ry * 0.9;
                double a = _roamT * _dir + _ph, px, py;
                switch (_kind)
                {
                    case 0: px = Math.Sin(a * _ra); py = Math.Sin(a * _rb); break;                                   // Lissajous
                    case 1: px = Math.Sin(a); py = Math.Sin(2 * a) / 2; break;                                       // figure-eight
                    case 2: px = Math.Cos(a) * (0.7 + 0.3 * Math.Cos(3 * a)); py = Math.Sin(a) * (0.7 + 0.3 * Math.Cos(3 * a)); break;   // flower
                    default: px = Math.Cos(a); py = Math.Sin(a) * Math.Abs(Math.Sin(a * 0.5)); break;                 // swoop
                }
                double e = _blend * _blend * (3 - 2 * _blend);                        // smooth start and stop
                x = hx + (cx + px * rx - hx) * e;
                y = hy + (cy + py * ry - hy) * e;
                if (Math.Abs(x - _lastX) > 0.5) _faceRight = x > _lastX;            // faces the way it goes
            }
            else _roamT = 0;
            _lastX = x;
            var at = new Point((int)Math.Round(x) + _shift.X, (int)Math.Round(y) + _shift.Y);
            // keep it on AxisVM's window even when the window got smaller than the saved offset
            at.X = Math.Max(r.Left, Math.Min(at.X, r.Right - _win.Width));
            at.Y = Math.Max(r.Top, Math.Min(at.Y, r.Bottom - _win.Height));
            if (at != Location) Location = at;
        }

        /// <summary>Busy: the panel's own work, or the engine's marker for this AxisVM (checked twice a second; a marker
        /// older than 30 minutes is a crashed engine, not work).</summary>
        bool Busy(DateTime now)
        {
            if (PanelHost.Busy) return true;
            if (now >= _nextFileCheck)
            {
                _nextFileCheck = now.AddMilliseconds(500);
                try
                {
                    var f = Path.Combine(Publisher.AppDir, "instances", "activity-" + OwnPid + ".txt");
                    var mt = File.Exists(f) ? File.GetLastWriteTime(f) : DateTime.MinValue;
                    _fileBusy = mt != DateTime.MinValue && (now - mt).TotalMinutes < 30 && File.ReadAllText(f).Trim() == "1";
                    // a call shorter than one check (a quick query) still counts: the marker was written since the last look
                    if (!_fileBusy && _markerInit && mt > _markerSeen && (now - mt).TotalSeconds < 5) _fileBusy = true;
                    _markerSeen = mt; _markerInit = true;
                }
                catch { }
            }
            return _fileBusy;
        }

        /// <summary>A burst of work just ended: party if the panel's last tool call worked, tears if it failed. Work that
        /// came only through the engine's marker (an AI app, the CLI) has no result here: a hop with sparks.</summary>
        void React(DateTime now)
        {
            if (Level == 0) { Play(Act.Blink); return; }
            long end = Interlocked.Read(ref _lastEnd);
            if (end > _lastEndSeen)
            {
                _lastEndSeen = end;
                if (_lastOk) { _sparksUntil = now.AddSeconds(1.5); Play(Act.Party); }
                else Play(Act.Cry);
            }
            else { _sparksUntil = now.AddSeconds(1.5); Play(Act.Hop); }
        }

        /// <summary>A random route (4 families, each with its own size, pace, direction and phase), for 7 to 14 s, and a new
        /// dance for it.</summary>
        void NextPath(DateTime now)
        {
            _kind = _rnd.Next(4);
            var q = Ratios[_rnd.Next(Ratios.Length)];
            _ra = q[0]; _rb = q[1];
            _speed = 0.12 + _rnd.NextDouble() * 0.18;
            _ph = _rnd.NextDouble() * Math.PI * 2;
            _dir = _rnd.Next(2) == 0 ? 1 : -1;
            _sx = 0.6 + _rnd.NextDouble() * 0.4; _sy = 0.6 + _rnd.NextDouble() * 0.4;
            _pathUntil = now.AddSeconds(7 + _rnd.NextDouble() * 7);
            _pathStart = now;
            _dance = NewMoves(true);
        }

        void SetClickThrough(bool on)
        {
            if (on == _clickThrough || !IsHandleCreated) return;
            _clickThrough = on;
            var ex = GetWindowLong(Handle, GWL_EXSTYLE);
            SetWindowLong(Handle, GWL_EXSTYLE, on ? ex | WS_EX_TRANSPARENT : ex & ~WS_EX_TRANSPARENT);
        }

        // ---- acts (NextraRhinoGh's StatusDot, by liveliness) -----------------------------------------------------------------

        bool Asleep(DateTime now) { return !_roaming && _blend <= 0 && (now - _lastActivity).TotalSeconds > 120; }

        /// <summary>AxisVM (or its panel) is the program in front: idle acts only then, never for a window nobody looks at.</summary>
        static bool AxisInFront()
        {
            uint pid;
            var fg = GetForegroundWindow();
            return fg != IntPtr.Zero && GetWindowThreadProcessId(fg, out pid) != 0 && pid == OwnPid;
        }

        /// <summary>Blinks, and now and then an idle act: a snack break (onigiri, sushi, coffee), a look around, a stretch,
        /// a wave or a random routine.</summary>
        void Idle(DateTime now)
        {
            bool calm = _act == Act.None && !_roaming && _blend <= 0 && !_down && !Asleep(now) && AxisInFront();
            if (!calm) return;
            if (now > _nextBlink) { _nextBlink = now.AddSeconds(3 + _rnd.NextDouble() * 4); Play(Act.Blink); }
            else if (now > _nextIdle && Level >= 1)
            {
                // Lively: one act every 20 to 40 s; Playful 10 to 20 s; Chaos 6 to 12 s
                _nextIdle = Level == 1 ? now.AddSeconds(20 + _rnd.NextDouble() * 20) : Level >= 3 ? now.AddSeconds(6 + _rnd.NextDouble() * 6) : now.AddSeconds(10 + _rnd.NextDouble() * 10);
                double pick = _rnd.NextDouble();
                if (pick < 0.15) Play(Act.Onigiri);
                else if (pick < 0.27) Play(Act.Eat);
                else if (pick < 0.35) Play(Act.Drink);
                else if (pick < 0.42) Play(Act.Look);
                else if (pick < 0.48) Play(Act.Stretch);
                else if (pick < 0.52) Play(Act.Wave);
                else { _moves = NewMoves(false); Play(Act.Moves); }
            }
        }

        void Play(Act act)
        {
            _act = act;
            _actStart = DateTime.Now;
            SetInterval(AnimMs);
        }

        double ActLength
        {
            get
            {
                switch (_act)
                {
                    case Act.Blink: return 0.14;
                    case Act.Hop: return 0.5;
                    case Act.Shake: return 0.6;
                    case Act.Look: return 2.4;
                    case Act.Stretch: return 1.8;
                    case Act.Eat: return 2.6;
                    case Act.Drink: return 2.8;
                    case Act.Jump: return 0.9;
                    case Act.Flip: return 0.8;
                    case Act.Wave: return 1.6;
                    case Act.Party: return 2.0;
                    case Act.Cry: return 2.4;
                    case Act.Moves: return _moves != null ? _moves.Len : 2;
                    case Act.Onigiri: return 4.2;
                    default: return 0;
                }
            }
        }

        sealed class Moves { public NexiyProp Prop; public int Arms, Legs, Body, Face; public double Tempo, Len; }

        /// <summary>A random routine: a prop, what the arms, legs, body and face do, a tempo and a length.</summary>
        Moves NewMoves(bool dancing)
        {
            var r = _rnd;
            bool wild = Level >= 2;
            var props = new[] { NexiyProp.None, NexiyProp.None, NexiyProp.None, NexiyProp.Cup, NexiyProp.Snack, NexiyProp.Glasses, NexiyProp.Sunglasses, NexiyProp.Laptop, NexiyProp.Confetti };
            var m = new Moves
            {
                Prop = props[r.Next(wild ? props.Length : props.Length - 2)],
                Arms = r.Next(7),                          // 0 still, 1 both up, 2 alternate, 3 wave right, 4 wave left, 5 flap, 6 one up
                Legs = dancing ? 1 + r.Next(3) : r.Next(4), // 0 still, 1 march, 2 tap, 3 hop
                Body = wild ? r.Next(9) : new[] { 0, 1, 6, 7 }[r.Next(4)],   // 0 still, 1 bob, 2 jump, 3 spin, 4 flip, 5 shake, 6 sway, 7 tilt, 8 squat
                Face = r.Next(4),                          // 0 normal, 1 look around, 2 blinks, 3 eat (with the snack)
                Tempo = 0.45 + r.NextDouble() * 0.5,
                Len = 1.6 + r.NextDouble() * 2.4,
            };
            if (m.Prop == NexiyProp.Snack) m.Face = 3; else if (m.Face == 3) m.Face = 0;
            if (m.Prop == NexiyProp.Laptop) m.Arms = 2;
            return m;
        }

        /// <summary>Apply a routine at time `sec` (seconds into it).</summary>
        static void Apply(NexiyLook k, Moves m, double sec, double len)
        {
            double w = sec * m.Tempo * Math.PI * 2;
            double t = len > 0 ? Math.Min(1, sec / len) : 0;
            if (m.Prop != NexiyProp.None) k.Prop = m.Prop;
            k.Phase = sec;
            switch (m.Arms)
            {
                case 1: k.ArmL = k.ArmR = 13; break;
                case 2: k.ArmL = (float)(Math.Max(0, Math.Sin(w * 2)) * 10); k.ArmR = (float)(Math.Max(0, -Math.Sin(w * 2)) * 10); break;
                case 3: k.ArmR = (float)(10 + 4 * Math.Sin(w * 3)); break;
                case 4: k.ArmL = (float)(10 + 4 * Math.Sin(w * 3)); break;
                case 5: k.ArmL = k.ArmR = (float)(Math.Abs(Math.Sin(w * 2)) * 12); break;
                case 6: k.ArmR = 13; break;
            }
            switch (m.Legs)
            {
                case 1: k.LegL = (float)(Math.Max(0, Math.Sin(w * 2)) * 4); k.LegR = (float)(Math.Max(0, -Math.Sin(w * 2)) * 4); break;
                case 2: k.LegR = (float)(Math.Max(0, Math.Sin(w * 3)) * 3); break;
                case 3: k.LegL = k.LegR = (float)(Math.Abs(Math.Sin(w)) * 3); break;
            }
            switch (m.Body)
            {
                case 1: k.Dy = -(float)Math.Abs(Math.Sin(w * 2)) * 4; break;
                case 2: k.Dy = -(float)Math.Abs(Math.Sin(w)) * 14; break;
                case 3: k.Spin = (float)(360 * t); k.Dy = -(float)(Math.Sin(Math.PI * t) * 8); break;
                case 4: k.Spin = -(float)(360 * Math.Min(1, t * 1.6)); k.Dy = -(float)(Math.Sin(Math.PI * Math.Min(1, t * 1.6)) * 16); break;
                case 5: k.Dx = (float)(2.5 * Math.Sin(w * 6)); break;
                case 6: k.Dx = (float)(5 * Math.Sin(w)); break;
                case 7: k.Spin = (float)(14 * Math.Sin(w)); break;
                case 8: k.Dy = (float)(Math.Abs(Math.Sin(w * 2)) * 4); break;
            }
            switch (m.Face)
            {
                case 1: k.EyesDx = (float)(3 * Math.Sign(Math.Sin(w * .7))); k.Flip = Math.Sin(w * .35) < 0; break;
                case 2: if ((sec * 2.2) % 1 < .12) k.Face = NexiyFace.Blink; break;
                case 3: k.Face = NexiyFace.Eat; break;
            }
        }

        /// <summary>This frame's look (NextraRhinoGh's StatusDot.Look, at Level 2, body always lime).</summary>
        NexiyLook Look(DateTime now)
        {
            var k = new NexiyLook();
            bool asleep = Asleep(now);
            k.Face = asleep ? NexiyFace.Asleep : NexiyFace.Normal;
            k.Zzz = asleep;
            k.Sparks = now < _sparksUntil;
            double sec = (now - _actStart).TotalSeconds;
            double len = ActLength;
            double t = Math.Min(1, sec / Math.Max(0.01, len));
            k.Phase = sec;

            // dancing along the path while work runs: the work's prop (glasses for reading, else the laptop), this path's
            // random routine, facing the way it goes
            if (_roaming && _act == Act.None)
            {
                k.Phase = (now - DateTime.Today).TotalSeconds;
                var tool = _tool;
                k.Prop = tool == "query" || tool == "view" || tool == "memory" ? NexiyProp.Glasses : NexiyProp.Laptop;
                if (_dance != null)
                {
                    var keepProp = k.Prop;
                    Apply(k, _dance, (now - _pathStart).TotalSeconds, 0);
                    k.Prop = keepProp;                                // Playful keeps the work's prop
                    if (_dance.Face != 1) k.Flip = _faceRight;
                }
            }

            switch (_act)
            {
                case Act.Blink: if (k.Face == NexiyFace.Normal) k.Face = NexiyFace.Blink; break;
                case Act.Hop: k.Dy = (float)(-8 * Math.Sin(Math.PI * t)); break;
                case Act.Shake: k.Dx = (float)(3 * Math.Sin(t * Math.PI * 6)); break;
                case Act.Look: k.EyesDx = sec % 1.6 < 0.8 ? 3 : -3; k.Flip = sec % 1.6 >= 0.8; break;
                case Act.Stretch: k.ArmL = k.ArmR = (float)(Math.Sin(Math.PI * t) * 14); k.Dy = -(float)(Math.Sin(Math.PI * t) * 2); break;
                case Act.Eat: k.Prop = NexiyProp.Snack; k.Face = NexiyFace.Eat; k.Phase = sec / 1.3; k.Dy = -(float)Math.Abs(Math.Sin(sec * 9)) * 1.5f; break;
                case Act.Onigiri: k.Prop = NexiyProp.Onigiri; k.Phase = t; if (t >= .55) k.Face = NexiyFace.Eat; else k.Dy = (float)(Math.Abs(Math.Sin(t / .55 * Math.PI * 3)) * 1.2); break;
                case Act.Drink: k.Prop = NexiyProp.Cup; k.Phase = sec / 1.4; break;
                case Act.Jump: k.Dy = (float)(-14 * Math.Abs(Math.Sin(Math.PI * t * 2))); k.ArmL = k.ArmR = 8; break;
                case Act.Flip: k.Dy = (float)(-14 * Math.Sin(Math.PI * t)); k.Spin = (float)(360 * t); break;
                case Act.Wave: k.ArmR = 14; k.EyesDx = 2; k.Phase = sec; if ((sec * 4) % 1 < .5) k.ArmR = 10; break;
                case Act.Party: k.Prop = NexiyProp.Confetti; k.Dy = (float)(-12 * Math.Abs(Math.Sin(Math.PI * t * 3))); k.ArmL = k.ArmR = 12; k.Phase = sec; break;
                case Act.Cry: k.Face = NexiyFace.Cry; k.Dx = (float)(1.5 * Math.Sin(sec * 30)); k.Phase = sec; break;
                case Act.Moves: if (_moves != null) Apply(k, _moves, sec, len); break;
            }
            return k;
        }

        /// <summary>Draws this frame and puts it on screen with per-pixel alpha (UpdateLayeredWindow).</summary>
        void Render(DateTime now)
        {
            if (!IsHandleCreated || _frame == null) return;
            using (var g = Graphics.FromImage(_frame))
            {
                g.Clear(Color.Transparent);
                NexiyArt.Draw(g, _fig, Look(now));
            }
            IntPtr screen = GetDC(IntPtr.Zero), mem = CreateCompatibleDC(screen), hbmp = IntPtr.Zero, old = IntPtr.Zero;
            try
            {
                hbmp = _frame.GetHbitmap(Color.FromArgb(0));
                old = SelectObject(mem, hbmp);
                var size = new SIZE { cx = _frame.Width, cy = _frame.Height };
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
            if (disposing) { _tick.Stop(); _tick.Dispose(); if (_frame != null) { _frame.Dispose(); _frame = null; } }
            if (_instance == this) _instance = null;
            base.Dispose(disposing);
        }

        const int WS_EX_LAYERED = 0x80000, WS_EX_TOOLWINDOW = 0x80, WS_EX_NOACTIVATE = 0x8000000, WS_EX_TRANSPARENT = 0x20, GWL_EXSTYLE = -20;
        [DllImport("user32.dll")] static extern int GetWindowLong(IntPtr h, int i);
        [DllImport("user32.dll")] static extern int SetWindowLong(IntPtr h, int i, int v);
        [StructLayout(LayoutKind.Sequential)] struct RECT { public int Left, Top, Right, Bottom; }
        [StructLayout(LayoutKind.Sequential)] struct POINT { public int x, y; }
        [StructLayout(LayoutKind.Sequential)] struct SIZE { public int cx, cy; }
        [StructLayout(LayoutKind.Sequential, Pack = 1)] struct BLENDFUNCTION { public byte BlendOp, BlendFlags, SourceConstantAlpha, AlphaFormat; }
        [DllImport("user32.dll")] static extern bool GetWindowRect(IntPtr h, out RECT r);
        [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr h);
        [DllImport("user32.dll")] static extern bool IsWindowEnabled(IntPtr h);
        [DllImport("user32.dll")] static extern bool IsIconic(IntPtr h);
        [DllImport("user32.dll")] static extern IntPtr GetForegroundWindow();
        [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr h, out uint pid);
        [DllImport("user32.dll")] static extern IntPtr GetDC(IntPtr h);
        [DllImport("user32.dll")] static extern int ReleaseDC(IntPtr h, IntPtr dc);
        [DllImport("gdi32.dll")] static extern IntPtr CreateCompatibleDC(IntPtr dc);
        [DllImport("gdi32.dll")] static extern bool DeleteDC(IntPtr dc);
        [DllImport("gdi32.dll")] static extern IntPtr SelectObject(IntPtr dc, IntPtr obj);
        [DllImport("gdi32.dll")] static extern bool DeleteObject(IntPtr obj);
        [DllImport("user32.dll")] static extern bool UpdateLayeredWindow(IntPtr h, IntPtr dst, ref POINT pt, ref SIZE sz, IntPtr src, ref POINT srcPt, int key, ref BLENDFUNCTION blend, int flags);
    }
}
