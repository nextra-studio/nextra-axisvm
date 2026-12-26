"""Shared plumbing: replies, errors, argument access, paths, config, tool dispatch, status."""
import json
import os
import re
import time

VERSION = "0.2.18"
APPDIR = os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), "NextraAxisVM")
LOCALDIR = os.path.join(os.environ.get("LOCALAPPDATA") or APPDIR, "NextraAxisVM")
ENGINE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BUSY = {"tool": None, "since": None}
STATE = {}          # per-session state (binding, last code, last image, checkpoints, ...)

# Stop in the Nexiy panel: the panel starts this bridge with NEXTRA_PANEL_RUN=<token> and on Stop writes
# %LOCALAPPDATA%\NextraAxisVM\stop\<token>. Killing the CLI does not always reach this process (Codex on Windows), so the
# edit loop checks the file between lines (the edit is then reverted) and every later call of the run is refused.
PANEL_RUN = re.sub(r"[^\w]", "", os.environ.get("NEXTRA_PANEL_RUN", ""))[:64]
STOP = {"seen": False}


def stop_dir():
    return os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "NextraAxisVM", "stop")


def stop_requested():
    if STOP["seen"]:
        return True
    if PANEL_RUN and os.path.exists(os.path.join(stop_dir(), PANEL_RUN)):
        STOP["seen"] = True
    return STOP["seen"]


def check_stop(where=""):
    if stop_requested():
        raise NxError("stopped: Stop was pressed in the panel%s" % (" (%s)" % where if where else ""))


def register_panel_run():
    """<token>.pids: this worker and its parent, for the panel to end them if they do not stop by themselves."""
    if not PANEL_RUN:
        return
    try:
        os.makedirs(stop_dir(), exist_ok=True)
        with open(os.path.join(stop_dir(), PANEL_RUN + ".pids"), "a", encoding="utf-8") as f:
            f.write("%d %d\n" % (os.getpid(), os.getppid()))
    except Exception:
        pass


class NxError(Exception):
    """An error the LLM can act on: what went wrong + what to do instead."""

    def __init__(self, msg, hint=None):
        super().__init__(msg)
        self.hint = hint


class Reply:
    def __init__(self):
        self.lines = []
        self.images = []
        self.ok = True
        self.studio = None          # for the Studio window (parametric), not text for the model

    def line(self, s=""):
        self.lines.append(str(s))
        return self

    def text(self):
        return "\n".join(self.lines).rstrip()


class Args:
    """Typed access to tool arguments; remembers which keys were read so unknown ones can be reported."""

    def __init__(self, d):
        self.d = dict(d or {})
        self.used = set()

    def has(self, k):
        return k in self.d and self.d[k] is not None

    def get(self, k, default=None):
        self.used.add(k)
        v = self.d.get(k)
        return default if v is None else v

    def str(self, k, default=None):
        v = self.get(k, default)
        return default if v is None else str(v)

    def int(self, k, default=None):
        v = self.get(k, default)
        try:
            return int(v)
        except (TypeError, ValueError):
            raise NxError("'%s' must be an integer, got %r" % (k, v))

    def float(self, k, default=None):
        v = self.get(k, default)
        try:
            return float(v)
        except (TypeError, ValueError):
            raise NxError("'%s' must be a number, got %r" % (k, v))

    def bool(self, k, default=False):
        v = self.get(k, default)
        if isinstance(v, str):
            return v.strip().lower() in ("1", "true", "yes", "on")
        return bool(v)

    def unused(self):
        return [k for k in self.d if k not in self.used and k not in ("instance", "timeout")]


# ------------------------------------------------------------------ config
def config():
    p = os.path.join(APPDIR, "config.json")
    try:
        with open(p, encoding="utf-8-sig") as f:
            return json.load(f)
    except Exception:
        return {}


def cfg(key, default=None):
    v = config().get(key)
    return default if v is None else v


# ------------------------------------------------------------------ formatting
def num(v, nd=3):
    """Compact number: 6.000 -> 6, 0.12345 -> 0.123, 1e-12 -> 0."""
    if v is None:
        return "?"
    try:
        v = float(v)
    except (TypeError, ValueError):
        return str(v)
    if abs(v) < 10 ** -(nd + 2):
        return "0"
    if abs(v) >= 1e6 or abs(v) < 10 ** -nd:          # small but not zero: significant digits, never '0'
        return "%.*g" % (nd + 1, v)
    s = "%.*f" % (nd, v)
    return s.rstrip("0").rstrip(".") if "." in s else s


def xyz(p, nd=3):
    return "(%s,%s,%s)" % (num(p[0], nd), num(p[1], nd), num(p[2], nd))


def trunc(s, n):
    s = str(s)
    return s if len(s) <= n else s[: n - 1] + "…"


def like(text, pattern):
    """Case-insensitive match: exact unless the pattern has * or ?; then a glob."""
    text, pattern = str(text).lower(), str(pattern).lower()
    if "*" in pattern or "?" in pattern:
        rx = "^" + re.escape(pattern).replace(r"\*", ".*").replace(r"\?", ".") + "$"
        return re.match(rx, text) is not None
    return text == pattern


HANDLE = re.compile(r"([nld])(\d+)(?:-([nld])?(\d+))?")


def parse_handle(t):
    """'l3' -> ('l', [3]) · 'l3-l6' or 'l3-6' -> ('l', [3, 4, 5, 6]) · anything else -> None. The one handle parser
    (edit, query filters, ops targets)."""
    m = HANDLE.fullmatch(t or "")
    if not m or (m.group(3) and m.group(3) != m.group(1)):
        return None
    a, b = int(m.group(2)), int(m.group(4) or m.group(2))
    return m.group(1), list(range(a, b + 1))


def ranges(nums, prefix=""):
    """[1,2,3,7,9,10] -> 'l1-l3 l7 l9-l10'."""
    nums = sorted(set(nums))
    out, i = [], 0
    while i < len(nums):
        j = i
        while j + 1 < len(nums) and nums[j + 1] == nums[j] + 1:
            j += 1
        out.append("%s%d" % (prefix, nums[i]) if i == j else "%s%d-%s%d" % (prefix, nums[i], prefix, nums[j]))
        i = j + 1
    return " ".join(out)


# ------------------------------------------------------------------ dispatch
TOOLS = ("view", "query", "run", "edit", "undo", "memory", "ops", "parametric")


def dispatch(tool, args):
    from . import conn, memory
    r = Reply()
    a = Args(args)
    t0 = time.time()
    conn.ACTIVE.update(tool=tool, pid=0)          # conn.get() marks the AxisVM busy (Nexiy roams) once a tool attaches
    try:
        check_stop("this panel run was stopped; nothing more is done")
        if a.has("instance"):
            conn.bind(str(a.get("instance")))
        if tool == "query":
            from . import query
            query.run(a, r)
        elif tool == "view":
            from . import view
            view.run(a, r)
        elif tool == "edit":
            from . import edit
            edit.run(a, r)
        elif tool == "run":
            from . import runtool
            runtool.run(a, r)
        elif tool == "undo":
            from . import undo
            undo.run(a, r)
        elif tool == "memory":
            memory.run(a, r)
        elif tool == "ops":
            from . import ops
            ops.run(a, r)
        elif tool == "parametric":
            from . import parametric
            parametric.run(a, r)
        else:
            raise NxError("unknown tool '%s'" % tool, "tools: " + ", ".join(TOOLS))
        bad = a.unused()
        if bad:
            r.line("(ignored args: %s)" % ", ".join(bad))
        hint = memory.recurring_hint() if a.d.get("by") != "studio" else None
        if hint:
            r.line(hint)
    except NxError as e:
        r.ok = False
        r.line("ERROR: %s" % e)
        if e.hint:
            r.line("hint: %s" % e.hint)
        memory.autolog(tool, str(e))
    except Exception as e:
        r.ok = False
        msg = conn.explain_com_error(e)
        r.line("ERROR: %s" % msg)
        memory.autolog(tool, msg)
        if conn.is_disconnect(e):
            conn.drop()
            r.line("hint: AxisVM was closed or restarted; the next call reconnects (query {scope:'instances'}).")
    if conn.ACTIVE["pid"]:
        conn.activity(conn.ACTIVE["pid"], False)
    conn.ACTIVE.update(tool=None, pid=0)
    dt = time.time() - t0
    if dt > 20:
        r.line("(%.0fs)" % dt)
    return r



def clear_stale_activity(age_s=300):
    """At worker start: an activity marker still "1" after 5 minutes belongs to a worker that was killed mid-call (the
    end of dispatch never ran), and Nexiy would roam for up to 30 minutes. A live call this long is rare. Never raises."""
    try:
        d = os.path.join(os.environ.get("APPDATA", ""), "NextraAxisVM", "instances")
        for f in os.listdir(d):
            p = os.path.join(d, f)
            if f.startswith("activity-") and time.time() - os.path.getmtime(p) > age_s:
                with open(p) as h:
                    busy = h.read().strip() == "1"
                if busy:
                    with open(p, "w") as h:
                        h.write("0")
    except Exception:
        pass


def status(args=None):
    """Runs on the reader thread: no COM. Busy state, bound instance, AxisVM dialogs (with screenshots);
    args {answer:'Yes'} presses that button in AxisVM's dialog. Returns (text, images)."""
    from . import conn, win
    args = args or {}
    out, imgs = [], []
    if args.get("instance") and "bound" not in STATE:      # state only, no COM: the next real call attaches
        spec = str(args["instance"]).strip()
        STATE["bound"] = {"pid": int(spec)} if spec.isdigit() else {"file": spec}
    if BUSY.get("tool"):
        # this session's OWN call, still running (the worker does one call at a time): not AxisVM being busy
        out.append("busy: this session's own %s call has run %.0fs (one call at a time; the next waits for it). AxisVM itself "
                   "is not busy unless a dialog is listed below. A large model's results can take minutes: wait for it, or "
                   "next time ask for less (kind:'forces', a filter, one combination)." % (BUSY["tool"], time.time() - (BUSY.get("since") or time.time())))
    else:
        out.append("idle")
    pid = (STATE.get("bound") or {}).get("pid")
    if pid:
        out.append("bound: AxisVM pid %s %s" % (pid, os.path.basename((STATE.get("bound") or {}).get("file") or "")))
        if args.get("answer"):
            res = win.click(int(pid), str(args["answer"]))
            out.append(res or "no dialog button '%s' found" % args["answer"])
            time.sleep(1.0)
        dlg = win.dialog_details(int(pid))
        for i, (hwnd, title, cls, buttons, texts) in enumerate(dlg):
            out.append("AxisVM dialog '%s' buttons [%s]%s (screenshot attached)" % (title, ", ".join(buttons),
                                                                                  (" text: " + " / ".join(texts)) if texts else ""))
            try:
                os.makedirs(os.path.join(LOCALDIR, "captures"), exist_ok=True)
                p = win.capture(hwnd, os.path.join(LOCALDIR, "captures", "dialog_%d_%d.png" % (int(time.time()), i)))
                if p:
                    imgs.append(p)
            except Exception as e:
                out.append("(capture failed: %s)" % e)
        if dlg:
            out.append("COM calls wait until it closes. Tell the user what it says. Press a button only when the choice is "
                       "clearly safe or the user agreed: query {scope:'status', answer:'<button>'}.")
    for i in conn.instances(quick=True):
        out.append("instance pid %s (add-on %s)" % (i.get("pid"), i.get("addon")))
    return "\n".join(out), imgs
