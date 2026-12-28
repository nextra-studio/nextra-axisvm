"""parametric: a structure with sliders. The model writes the logic once (parameters + `def generate(p)`), the person moves the
sliders in Nextra Studio's window without any AI call.

A module is a folder in %APPDATA%/NextraAxisVM/user/modules/<id>: module.json, generator.py, page.html (optional), thumb.jpg.
While a slider moves AxisVM is not touched at all: `preview` only runs the generator and returns a picture. `commit` (Send, or Live)
writes once, one AxisVM undo step, and only what differs. Elements are found by AxisVM's own UIDs (they survive moves, deletes,
undo and saving; the numbers l3/n5 do not), kept per part key in the model file itself (SetAPIGlobalData):
 - same part, other place: its nodes move, so its loads, supports and releases stay, also those the person added;
 - other section, material or releases: changed in place; gone: deleted; new: added.
"""
import base64
import ctypes
import json
import math
import os
import re
import shutil
import struct
import threading
import time
import traceback
import zlib

from .core import STATE, NxError, num
from .modeldata import line_members

TOL = 0.001
MAX_PARTS = 5000
TYPES = ("number", "integer", "bool", "choice", "text")
KINDS = ("beam", "column", "rib", "truss", "line")
PLATES = ("slab", "plate", "wall", "shell", "membrane")
COLOURS = {"column": "#b3322b", "beam": "#1c6a8c", "rib": "#7854a0", "truss": "#c47820", "line": "#56645c", "plate": "#9db8a6",
           "support": "#23724a", "load": "#d14a8b"}
DATA = "NextraParametric"


# ------------------------------------------------------------------ modules on disk
def root():
    from .store import user_dir
    return os.path.join(user_dir(), "modules")


class Module:
    def __init__(self, id, j, code, page=None):
        self.id, self.j, self.code, self.page = id, j, code, page

    @property
    def dir(self): return os.path.join(root(), self.id)

    @property
    def name(self): return self.j.get("name") or self.id

    @property
    def params(self): return self.j.get("parameters") or []

    def write(self):
        os.makedirs(self.dir, exist_ok=True)
        for f, t in (("module.json", json.dumps(self.j, indent=1, ensure_ascii=False)), ("generator.py", self.code), ("page.html", self.page)):
            p = os.path.join(self.dir, f)
            if t is None:
                if os.path.exists(p):
                    os.remove(p)
                continue
            with open(p + ".tmp", "w", encoding="utf-8", newline="\n") as fh:
                fh.write(t)
            os.replace(p + ".tmp", p)


def _read(d):
    def get(f):
        with open(os.path.join(d, f), encoding="utf-8-sig") as fh:
            return fh.read()
    try:
        page = get("page.html") if os.path.exists(os.path.join(d, "page.html")) else None
        return Module(os.path.basename(d), json.loads(get("module.json")), get("generator.py"), page)
    except (OSError, ValueError):
        return None                     # a half-copied folder is not a module


def modules():
    try:
        ds = [os.path.join(root(), x) for x in os.listdir(root())]
    except OSError:
        return []
    ms = [m for m in (_read(d) for d in ds if os.path.isdir(d)) if m]
    return sorted(ms, key=lambda m: m.j.get("updated") or "", reverse=True)


def find(a):
    k = (a.str("module") or "").strip()
    if not k:
        raise NxError("which module?", "module:'<id or name>'; parametric {action:'list'} shows them")
    if re.fullmatch(r"[a-z0-9\-]+", k):
        m = _read(os.path.join(root(), k))
        if m:
            return m
    hit = [m for m in modules() if m.name.lower() == k.lower()]
    if len(hit) == 1:
        return hit[0]
    raise NxError("several modules are called '%s': %s" % (k, ", ".join(m.id for m in hit)) if hit else "no module '%s'" % k,
                  "parametric {action:'list'} shows them")


def slug(name):
    s = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:40].strip("-") or "module"
    out, i = s, 2
    while os.path.isdir(os.path.join(root(), out)):
        out, i = "%s-%d" % (s, i), i + 1
    return out


# ------------------------------------------------------------------ parameters
def _f(v, d=None):
    try:
        x = float(v)
        return x if math.isfinite(x) else d
    except (TypeError, ValueError):
        return d


def _true(v):
    return v is True or str(v).lower() in ("true", "1", "yes", "on")


def checked(ps):
    """the parameters as the window needs them: a slider always has ends and a step"""
    if isinstance(ps, str):
        try:
            ps = json.loads(ps)
        except ValueError:
            raise NxError("parameters is not valid JSON")
    if not isinstance(ps, list) or not ps:
        raise NxError("no parameters", "parameters:[{id:'span', type:'number', value:24, min:10, max:60, step:0.5, unit:'m', label:'Span'}, …]")
    out, seen = [], set()
    for p in ps:
        if not isinstance(p, dict):
            raise NxError("each parameter is an object {id, type, value, min, max, step, unit, label}")
        i = str(p.get("id") or "")
        if not re.fullmatch(r"[A-Za-z_]\w*", i, re.A):
            raise NxError("parameter id '%s' must be a Python name (letters, digits, _)" % i)
        if i in seen:
            raise NxError("two parameters are called '%s'" % i)
        seen.add(i)
        v = p.get("value")
        t = p.get("type") or ("choice" if p.get("options") else "bool" if isinstance(v, bool) else "text" if isinstance(v, str) else "number")
        t = {"float": "number", "slider": "number", "int": "integer", "boolean": "bool", "toggle": "bool", "select": "choice", "enum": "choice", "string": "text"}.get(t, t)
        if t not in TYPES:
            raise NxError("parameter '%s': type '%s' unknown" % (i, t), "types: " + ", ".join(TYPES))
        o = {"id": i, "label": str(p.get("label") or i.replace("_", " ")), "type": t}
        if t in ("number", "integer"):
            x = _f(v)
            if x is None:
                raise NxError("parameter '%s' needs a value" % i)
            lo, hi = _f(p.get("min"), min(0, x * 3)), _f(p.get("max"), 10 if x == 0 else max(x * 3, 0))
            if hi <= lo:
                raise NxError("parameter '%s': max %s is not above min %s" % (i, num(hi), num(lo)))
            if not lo <= x <= hi:
                raise NxError("parameter '%s': value %s is outside %s..%s" % (i, num(x), num(lo), num(hi)))
            st = _f(p.get("step"), 1 if t == "integer" else 10 ** math.floor(math.log10((hi - lo) / 50)))
            if st <= 0:
                raise NxError("parameter '%s': step must be above 0" % i)
            if t == "integer":
                x, lo, hi, st = round(x), math.ceil(lo), math.floor(hi), max(1, round(st))
            o.update(value=x, min=lo, max=hi, step=st)
        elif t == "bool":
            o["value"] = _true(v)
        elif t == "choice":
            opts = [str(x) for x in p.get("options") or [] if str(x)]
            if not opts:
                raise NxError("parameter '%s' (choice) needs options:['a','b']" % i)
            o.update(value=str(v if v is not None else opts[0]), options=opts)
            if o["value"] not in opts:
                raise NxError("parameter '%s': '%s' is not one of its options" % (i, o["value"]))
        else:
            o["value"] = "" if v is None else str(v)
        for k in ("unit", "group", "hint"):
            if str(p.get(k) or "").strip():
                o[k] = str(p[k])
        out.append(o)
    return out


def values(m, given, last=None, notes=None):
    """what is given, else what the last run had, else the defaults; always inside the ends"""
    given, last, out = given or {}, last or {}, {}
    for p in m.params:
        i, v = p["id"], given.get(p["id"], last.get(p["id"], p["value"]))
        if p["type"] in ("number", "integer"):
            x = _f(v, p["value"])
            y = min(max(x, p["min"]), p["max"])
            y = int(round(y)) if p["type"] == "integer" else y
            if i in given and abs(x - y) > 1e-9 and notes is not None:
                notes.append("%s %s → %s (its range is %s..%s)" % (i, num(x), num(y), num(p["min"]), num(p["max"])))
            out[i] = y
        elif p["type"] == "bool":
            out[i] = _true(v)
        elif p["type"] == "choice":
            out[i] = str(v) if str(v) in p["options"] else p["value"]
        else:
            out[i] = "" if v is None else str(v)
    if notes is not None:
        notes += ["no parameter '%s'" % k for k in given if k not in out]
    return out


# ------------------------------------------------------------------ the generator
class P(dict):
    def __getattr__(self, k):
        try:
            return self[k]
        except KeyError:
            raise AttributeError("no parameter '%s'; there are: %s" % (k, ", ".join(self)))


class Made:
    def __init__(self):
        self.parts, self.supports, self.loads = {}, {}, {}
        self.cases, self.combos, self.info, self.notes = {}, {}, [], []
        self.error, self.trace, self.ms = None, "", 0


def _pt(v, what):
    if hasattr(v, "X"):
        v = (v.X, v.Y, v.Z)
    try:
        q = [float(c) for c in v]
    except (TypeError, ValueError):
        raise ValueError("%s: a point is (x, y, z) in metres, got %r" % (what, v))
    if len(q) == 2:
        q.append(0.0)
    if len(q) != 3 or not all(math.isfinite(c) for c in q):
        raise ValueError("%s: a point is (x, y, z) in metres, got %r" % (what, v))
    return tuple(round(c, 6) + 0.0 for c in q)


def _api(made):
    """what a generator can call; everything is only collected here"""
    def new(key):
        key = str(key)
        if key in made.parts or key in made.supports or key in made.loads:
            raise ValueError("two parts have the key '%s': each needs its own, one that stays the same when a parameter changes, e.g. 'top-3'" % key)
        if len(made.parts) + len(made.supports) + len(made.loads) >= MAX_PARTS:
            raise ValueError("more than %d parts" % MAX_PARTS)
        return key

    def bar(kind):
        def f(key, a, b, sec=None, mat="S 235", start="", end="", axis=""):
            key = new(key)
            a, b = _pt(a, key), _pt(b, key)
            if math.dist(a, b) <= TOL:
                made.notes.append("%s left out: zero length" % key)
                return
            if kind != "line" and not sec:
                raise ValueError("%s: give its section, e.g. sec='IPE 300'" % key)
            made.parts[key] = {"kind": kind, "pts": [a, b], "sec": str(sec or ""), "mat": str(mat or ""), "start": str(start or ""), "end": str(end or ""), "axis": str(axis or "")}
        f.__name__ = kind
        return f

    def plate(kind):
        def f(key, points, t, mat="C30/37"):
            key = new(key)
            q = [_pt(x, key) for x in points]
            if len(q) > 3 and math.dist(q[0], q[-1]) <= TOL:
                q.pop()
            if len(q) < 3:
                raise ValueError("%s: a surface needs 3 or more corner points" % key)
            made.parts[key] = {"kind": kind, "pts": q, "t": float(t), "mat": str(mat)}
        f.__name__ = kind
        return f

    def support(key, point, spec="pinned"):
        made.supports[new(key)] = {"pt": _pt(point, key), "spec": str(spec)}

    def load(key, case, on, **q):
        key = new(key)
        ok = ("fx", "fy", "fz", "mx", "my", "mz", "qx", "qy", "qz", "px", "py", "pz", "at", "dt", "local", "projected")
        bad = [k for k in q if k not in ok]
        if bad or not any(q.get(k) for k in ok[:12] + ("dt",)):
            raise ValueError("load '%s': %s" % (key, "unknown " + ", ".join(bad) if bad else "no value (fz= at a point, qz= on a bar, pz= on a surface)"))
        made.cases.setdefault(str(case), False)
        made.loads[key] = {"case": str(case), "on": on if isinstance(on, str) else _pt(on, key), "q": {k: (v if isinstance(v, (bool, str)) else round(float(v), 6)) for k, v in q.items()}}

    def case(name, self_weight=False):
        made.cases[str(name)] = bool(self_weight) or made.cases.get(str(name), False)

    def combo(name, formula):
        made.combos[str(name)] = str(formula)

    def info(label, value, unit=""):
        if len(made.info) < 12:
            made.info.append({"label": str(label), "value": "%.4g" % value if isinstance(value, float) else str(value), "unit": str(unit or "")})

    api = {k: bar(k) for k in KINDS}
    api.update({k: plate(k) for k in PLATES})
    api.update(support=support, load=load, case=case, combo=combo, info=info, math=math)
    return api


FORBIDDEN = re.compile(r"\b(?:axisvm|comtypes|win32com|nextra_axisvm|subprocess|socket|urllib|requests)\b|\b(?:input|open|exec|eval|__import__)\s*\(")
_code = {}


def check_code(code):
    if not (code or "").strip():
        raise NxError("no code", "code: Python with  def generate(p): …  calling beam(key, a, b, sec=…), support(key, point, 'pinned'), load(key, case, on, qz=…); docs: parametric")
    if not re.search(r"(?m)^def\s+generate\s*\(", code):
        raise NxError("the code has no  def generate(p):", "p.span is the parameter 'span'")
    w = FORBIDDEN.search(re.sub(r"#[^\n]*", "", code))
    if w:
        raise NxError("a generator only computes the structure: '%s' is not allowed in it" % w.group(0).rstrip("( "), "return the parts with beam(), slab(), support(), load(); NextraAxisVM writes them")


def limit():
    from .core import cfg
    return max(1.0, _f(cfg("parametric_limit_s"), 20))


def generate(m, vals):
    made, t0 = Made(), time.time()
    me, over = threading.get_ident(), []

    def stop():
        over.append(1)
        ctypes.pythonapi.PyThreadState_SetAsyncExc(ctypes.c_ulong(me), ctypes.py_object(TimeoutError))
    timer = threading.Timer(limit(), stop)
    timer.daemon = True
    try:
        c = _code.get(m.code)
        if c is None:
            if len(_code) > 24:
                _code.clear()
            c = _code[m.code] = compile(m.code, "generator", "exec")
        g = _api(made)
        timer.start()
        try:
            exec(c, g)
            g["generate"](P(vals))
        finally:
            timer.cancel()
        for k, l in made.loads.items():
            if isinstance(l["on"], str) and l["on"] not in made.parts:
                raise ValueError("load '%s' is on '%s', and there is no such part" % (k, l["on"]))
        for n, f in made.combos.items():
            for _, c_ in terms(f):
                if c_ not in made.cases:
                    raise ValueError("combination '%s' uses the case '%s', and there is none" % (n, c_))
        if not made.parts:
            made.error = "the generator returned no parts"
    except TimeoutError if over else () as e:                                    # noqa: B030
        made.error = "stopped after %.0f s: the generator is too slow for these values or never ends" % limit()
    except SyntaxError as e:
        made.error = "%s (line %s)" % (e.msg, e.lineno)
    except Exception as e:
        ln = [f.lineno for f in traceback.extract_tb(e.__traceback__) if f.filename == "generator"]
        made.error = "%s: %s" % (type(e).__name__, e)
        if ln:
            src = m.code.split("\n")
            made.trace = "\n".join("%s%4d| %s" % (">" if i + 1 == ln[-1] else " ", i + 1, src[i]) for i in range(max(0, ln[-1] - 3), min(len(src), ln[-1] + 1)))
    made.ms = int((time.time() - t0) * 1000)
    if len(made.notes) > 4:
        made.notes = made.notes[:3] + ["… and %d more" % (len(made.notes) - 3)]
    return made


def terms(formula):
    out = []
    for t in re.split(r"\s*\+\s*", formula.strip()):
        w = t.replace("*", " ").split()
        f = _f(w[0]) if len(w) > 1 else None
        out.append((f, " ".join(w[1:])) if f is not None else (1.0, " ".join(w)))
    return out


# ------------------------------------------------------------------ the picture (no AxisVM needed)
def picture(made):
    seg, tri = {}, {}
    add = lambda d, c, *pts: [d.setdefault(c, []).extend(p) for p in pts]
    pts = [q for p in made.parts.values() for q in p["pts"]]
    size = max(max(q[i] for q in pts) - min(q[i] for q in pts) for i in range(3)) or 1.0
    s = size * 0.018
    for p in made.parts.values():
        q = p["pts"]
        if p["kind"] in PLATES:
            for i in range(1, len(q) - 1):
                add(tri, COLOURS["plate"], q[0], q[i], q[i + 1])
            for a, b in zip(q, q[1:] + q[:1]):
                add(seg, COLOURS["line"], a, b)
        else:
            add(seg, COLOURS[p["kind"]], *q)
    for x in made.supports.values():
        a = x["pt"]
        c = [(a[0] + dx * s, a[1] + dy * s, a[2] - 1.6 * s) for dx, dy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
        for i in range(4):
            add(tri, COLOURS["support"], a, c[i], c[(i + 1) % 4])
    from . import loadpic
    k = loadpic.draw(made.loads.values(), made.parts, size, num)
    if k.seg or k.tri:
        seg[COLOURS["load"]], tri[COLOURS["load"]] = k.seg, k.tri
    f = lambda v: base64.b64encode(struct.pack("<%df" % len(v), *v)).decode("ascii")
    out = [{"color": c, "seg": f(seg.get(c, [])), "tri": f(tri.get(c, []))} for c in dict.fromkeys(list(tri) + list(seg))]
    if k.band or k.tags:
        out.append({"color": COLOURS["load"], "seg": "", "tri": f(k.band), "alpha": 0.2, "tags": k.tags})
    return out


# ------------------------------------------------------------------ the state in the model file
def _load_state(model):
    try:
        r = model.GetAPIGlobalData(DATA)
        raw = r[0] if isinstance(r, tuple) else r
        return json.loads(zlib.decompress(bytes(x & 0xFF for x in raw)).decode("utf-8")) if raw else {}
    except Exception:
        return {}


def _save_state(model, st):
    raw = zlib.compress(json.dumps(st, separators=(",", ":")).encode("utf-8"))
    if model.GetAPIGlobalData(DATA):
        model.DeleteAPIGlobalData(DATA)          # AxisVM does not write over an entry (-100024)
    n = model.SetAPIGlobalData(DATA, list(raw))
    n = n[0] if isinstance(n, tuple) else n
    if n != len(raw):
        raise NxError("AxisVM did not keep the module's data (%s of %d bytes)" % (n, len(raw)))


class Now:
    """the model as it is, with UIDs"""
    def __init__(self, model, snap=None):
        from .modeldata import Snapshot
        self.m, self.s = model, snap or Snapshot(model, loads=False)
        ids = lambda c, n: {int(u): i for i, u in enumerate(c.BulkGetUIDs(list(range(1, n)))[0], 1)} if n > 1 else {}
        self.node, self.line = ids(model.Nodes, len(self.s.nodes)), ids(model.Lines, len(self.s.lines))
        self.dom = ids(model.Domains, len(self.s.domains))
        self.nuid, self.luid, self.duid = ({i: u for u, i in d.items()} for d in (self.node, self.line, self.dom))
        self.at = {}
        for i, p in enumerate(self.s.nodes):
            if p:
                self.at.setdefault(_cell(p), []).append(i)

    def find(self, p):
        c = _cell(p)
        for dx in (0, -1, 1):
            for dy in (0, -1, 1):
                for dz in (0, -1, 1):
                    for i in self.at.get((c[0] + dx, c[1] + dy, c[2] + dz), ()):
                        if math.dist(self.s.nodes[i], p) <= TOL * 1.01:
                            return i
        return 0

    def between(self, a, b):
        """the lines from a to b, also when nodes on the way have split them; [] when it is not complete"""
        i, j = self.find(a), self.find(b)
        if not i or not j:
            return []
        if not hasattr(self, "of"):
            self.of = {}
            for l in range(1, len(self.s.lines)):
                L = self.s.lines[l]
                self.of.setdefault(L["n1"], []).append((l, L["n2"]))
                self.of.setdefault(L["n2"], []).append((l, L["n1"]))
        out, d = [], [q - p for p, q in zip(a, b)]
        n = math.sqrt(sum(x * x for x in d))
        while i != j and len(out) < 200:
            here, step = self.s.nodes[i], None
            for l, k in self.of.get(i, ()):
                v = [q - p for p, q in zip(here, self.s.nodes[k])]
                t = sum(x * y for x, y in zip(v, d)) / n
                if t > TOL and math.sqrt(max(0.0, sum(x * x for x in v) - t * t)) <= 2 * TOL and math.dist(self.s.nodes[k], a) <= n + TOL:
                    step = (l, k)
                    break
            if step is None:
                return []
            out.append(step[0])
            i = step[1]
        return out


def _cell(p):
    return tuple(int(round(c / 0.002)) for c in p)


def _same_place(now, uids, table):
    return bool(uids) and all(u in table for u in uids)


def mine(st, now):
    """the newest remembered run that fits the model: after an undo in AxisVM that is an earlier one"""
    best, score = None, -1.0
    for run in reversed(st.get("runs") or []):
        us = [(u, now.line) for p in run["parts"].values() for u in p.get("l", ())] + [(p["d"], now.dom) for p in run["parts"].values() if p.get("d")]
        ns = run.get("nodes") or {}
        if not us:
            continue
        have = sum(1 for u, t in us if u in t) + sum(1 for u, q in ns.items() if int(u) in now.node and math.dist(now.s.nodes[now.node[int(u)]], q) <= TOL * 2)
        s = have / (len(us) + len(ns))
        if s > score + 1e-9:
            best, score = run, s
    return best if score > 0 else None


# ------------------------------------------------------------------ write
def commit(s, m, made, vals, r, slider, drag=None):
    """drag: the name of the slider movement this write belongs to (undo.step): one undo step and one remembered run for all of it"""
    from . import comkit as k, edit, undo
    model = s.model
    if s.model.Nodes.Count < 0:
        raise NxError("no model is open")
    st = _load_state(model)
    mods = st.setdefault("modules", {})
    stats = {"added": 0, "moved": 0, "changed": 0, "removed": 0}
    warn = []
    with undo.step(s, "Nextra %s" % m.name, r, quiet=True, report=not slider, drag=drag) as cid:
        now = Now(model, STATE.pop("before", None))
        old = mine(mods.get(m.id) or {}, now) or {"parts": {}, "supports": {}, "loads": {}, "nodes": {}, "combos": {}, "sw": {}}
        was = old["parts"]
        # 1. which parts are the same ones: their nodes can move
        keep, move, clash = {}, {}, True
        for key, p in made.parts.items():
            o = was.get(key)
            if not o or len(o["pts"]) != len(p["pts"]) or (o["kind"] in PLATES) != (p["kind"] in PLATES):
                continue
            if o["kind"] in PLATES:
                if o.get("d") in now.dom and all(o.get(x) == p.get(x) for x in ("kind", "t", "mat")):
                    keep[key] = o
            elif _same_place(now, o.get("l"), now.line) and (len(o["l"]) == 1 or o["pts"] == [list(q) for q in p["pts"]]):
                if (o["kind"] == p["kind"] or "line" not in (o["kind"], p["kind"])) and (o.get("axis") or "") == (p["axis"] or ""):
                    keep[key] = o
        at = {}
        for u, q in old["nodes"].items():
            if int(u) in now.node:
                at[_cell(q)] = int(u)
        while clash:
            clash, move, back = False, {}, {}
            for key in list(keep):
                for a, b in zip(keep[key]["pts"], made.parts[key]["pts"]):
                    u = at.get(_cell(a))
                    if u is None or (u in move and math.dist(move[u], b) > TOL) or back.get(_cell(b), u) != u:
                        del keep[key]                      # one node cannot go two ways: this part is made anew
                        clash = True
                        break
                    move[u] = b
                    back[_cell(b)] = u
        # a node that stands where another part's node goes must not be left there
        gone = [key for key in was if key not in keep]
        # 2. what goes
        dl, dd = set(), set()
        for key in gone:
            dl |= {now.line[u] for u in was[key].get("l", ()) if u in now.line}
            if was[key].get("d") in now.dom:
                dd.add(now.dom[was[key]["d"]])
        kept_lines = {now.line[u] for key in keep for u in keep[key].get("l", ())}
        dl -= kept_lines
        edges = {l for i in range(1, len(now.s.domains)) if i not in dd for l in now.s.domains[i]["lines"]}
        # edge lines of removed surfaces that nobody else uses
        for i in dd:
            dl |= {l for l in now.s.domains[i]["lines"] if now.s.lines[l]["type"] in ("edge", "line")}
        dl -= edges
        extra = foreign(model, now, dl, dd, old)
        if extra:
            warn.append("%d load(s) you added on members that are gone went with them (Undo brings them back)" % extra)
        # loads of the module whose value or target changed, before the numbers shift
        want = {key: {"case": l["case"], "on": l["on"] if isinstance(l["on"], str) else list(l["on"]), "q": l["q"]} for key, l in made.loads.items()}
        stay = {key for key, l in want.items() if key in old["loads"] and {x: old["loads"][key][x] for x in ("case", "q")} == {x: l[x] for x in ("case", "q")}
                and ((isinstance(l["on"], str) and l["on"] == old["loads"][key]["on"] and l["on"] in keep) or
                     (not isinstance(l["on"], str) and not isinstance(old["loads"][key]["on"], str) and _goes(at, move, old["loads"][key]["on"], l["on"])))}
        drop_loads(model, now, [old["loads"][key] for key in old["loads"] if key not in stay], dl, dd)
        sup_stay = {key for key, x in made.supports.items() if key in old["supports"] and old["supports"][key]["spec"] == x["spec"]
                    and _goes(at, move, old["supports"][key]["pt"], x["pt"])}
        drop_supports(model, now, [x["pt"] for key, x in old["supports"].items() if key not in sup_stay], at)
        for i in sorted(dd, reverse=True):
            k.check(model.Domains.Delete(i), "delete d%d" % i)
        # nodes that only held these lines take them along, in one call; what is left goes one by one
        of = {}
        for i, L in enumerate(now.s.lines):
            if i:
                of.setdefault(L["n1"], set()).add(i)
                of.setdefault(L["n2"], set()).add(i)
        own = {now.node[int(u)] for u in old["nodes"] if int(u) in now.node and int(u) not in move}
        alone = sorted(i for i in own if of.get(i) and of[i] <= dl and i not in now.s.nsup)
        if len(alone) > 3:
            rest = {now.luid[l] for l in dl}
            model.Nodes.BulkDelete(alone)
            now = Now(model)
            dl = {now.line[u] for u in rest if u in now.line}
        for i in sorted(dl, reverse=True):
            k.check(model.Lines.Delete(i), "delete l%d" % i)
        stats["removed"] = len([key for key in gone if key not in made.parts])
        left = [c for u, c in ((int(u), q) for u, q in old["nodes"].items()) if u not in move]
        if dl or dd or left:              # nodes of the module that hold nothing any more
            now = Now(model)
            used = {n for L in now.s.lines[1:] for n in (L["n1"], L["n2"])}
            sup = set(now.s.nsup)
            for i in sorted({now.node[int(u)] for u in old["nodes"] if int(u) in now.node and int(u) not in move} - used - sup, reverse=True):
                model.Nodes.Delete(i)
            now = Now(model)
        # 3. the nodes that move, all at once
        go = [(now.node[u], q) for u, q in move.items() if u in now.node and math.dist(now.s.nodes[now.node[u]], q) > 1e-7]
        if go:
            k.check(model.Nodes.BulkSetNodeCoord([i for i, _ in go], [k.rec("RPoint3d", x=q[0], y=q[1], z=q[2]) for _, q in go]), "move the nodes")
        moved = {i for i, _ in go}
        stats["moved"] = sum(1 for key in keep if any(now.s.lines[now.line[u]][e] in moved for u in keep[key].get("l", ()) if u in now.line for e in ("n1", "n2")))
        # 4. changed in place
        ctx = edit.Ctx(s, r)
        ctx.tol = TOL
        ends = []
        rows = []
        for key, o in keep.items():
            p = made.parts[key]
            if p["kind"] in PLATES:
                continue
            ls = [now.line[u] for u in o["l"]]
            if any(o.get(x) != p[x] for x in ("sec", "mat", "kind")) and p["kind"] != "line":
                rows += [(l, edit.ELEMENTS[p["kind"]], ctx.mat(p["mat"]), ctx.sec(p["sec"])) for l in ls]
                stats["changed"] += 1
            if (o.get("start"), o.get("end")) != (p["start"], p["end"]):
                ends.append((ls, p))
                stats["changed"] += 1
        define(k, model, rows, False)
        for ls, p in ends:
            _ends(k, model, ls, now, p, True)
        # 5. new parts: every node first, then the lines (a beam on an existing node chain reuses it)
        new = [key for key in made.parts if key not in keep]
        fresh, rows, axes = {}, [], []
        if new or made.supports or made.loads:
            ctx.reset_nodes()
            ctx.ni.add_many([q for key in new for q in made.parts[key]["pts"]] + [x["pt"] for x in made.supports.values()] + [l["on"] for l in made.loads.values() if not isinstance(l["on"], str)])
            if ctx.ni.created:
                edit.split_existing(ctx)
                ctx.split_mark = len(ctx.ni.created)
            line = lines_for(k, model, ctx.ni, [made.parts[key] for key in new])
            for key in new:
                p = made.parts[key]
                try:
                    if p["kind"] in PLATES:
                        ns = [ctx.ni.get(q) for q in p["pts"]]
                        edge = [l for i in range(len(ns)) for l in line(ns[i], ns[(i + 1) % len(ns)])]
                        fresh[key] = k.domain(model, edge, p["kind"], p["t"], ctx.mat(p["mat"]))
                    else:
                        ls = line(ctx.ni.get(p["pts"][0]), ctx.ni.get(p["pts"][1]))
                        kind = edit.ELEMENTS[p["kind"]]
                        if kind:
                            mat, sec = ctx.mat(p["mat"]), ctx.sec(p["sec"])
                            rows += [(l, kind, mat, sec) for l in ls]
                            if p["axis"]:
                                axes.append((ls, p["axis"]))
                        fresh[key] = ls
                except NxError as e:
                    raise NxError("%s: %s" % (key, e), e.hint)
                stats["added"] += key not in was
                stats["changed"] += key in was
            define(k, model, rows, True)
            for ls, ax in axes:
                edit._post_line_opts(ctx, ls, {"axis": ax})
        now = Now(model)
        for key in new:
            p = made.parts[key]
            if p["kind"] not in PLATES and (p["start"] or p["end"]):
                _ends(k, model, now.between(*p["pts"]), now, p, False)
        # 6. supports, cases, loads, combinations
        for key, x in made.supports.items():
            i = now.find(x["pt"])
            if not i:
                raise NxError("support '%s': there is no part at (%s)" % (key, ", ".join(num(c) for c in x["pt"])))
            if key not in sup_stay or i not in now.s.nsup:
                k.nodal_support(model, i, x["spec"])
        parts = {}
        for key, p in made.parts.items():
            q = {x: p[x] for x in p if x != "pts"}
            q["pts"] = [list(c) for c in p["pts"]]
            if p["kind"] in PLATES:
                q["d"] = keep[key]["d"] if key in keep else now.duid.get(fresh[key])
            else:
                q["l"] = [now.luid[l] for l in now.between(*p["pts"])]
                if not q["l"]:
                    raise NxError("part '%s' is not complete in the model" % key, "another line in the model may lie over it")
            parts[key] = q
        cases = {}
        for c, own in made.cases.items():
            cases[c], _ = k.load_case(model, c)
            if own:
                sw = set(old.get("sw", {}).get(c) or ())
                ls = [now.line[u] for q in parts.values() if q["kind"] != "line" for u in q.get("l", ()) if u not in sw]
                ds = [now.dom[q["d"]] for q in parts.values() if q.get("d") and -q["d"] not in sw]
                if ls or ds:
                    k.self_weight(model, cases[c], ls, ds)
        loads = {}
        for key, l in want.items():
            if key in stay:
                loads[key] = dict(old["loads"][key], on=l["on"])
                continue
            loads[key] = dict(l, made=add_load(k, model, now, cases[l["case"]], l, parts, key))
        for n, f in made.combos.items():
            t = terms(f)
            if (old.get("combos") or {}).get(n) == f and combo_index(model, n):
                continue
            i = combo_index(model, n)
            if i:
                k.check(model.LoadCombinations.Delete(i), "combination " + n)
            low = n.lower()
            k.combination(model, n, [x for x, _ in t], [cases[c] for _, c in t], "uls" if "uls" in low else "sls" if "sls" in low else "other")
        nodes = {}
        for q in [q for p in parts.values() for q in p["pts"]]:
            i = now.find(q)
            if i:
                nodes[now.nuid[i]] = list(q)
        run = {"values": vals, "parts": parts, "supports": {key: {"pt": list(x["pt"]), "spec": x["spec"]} for key, x in made.supports.items()}, "loads": loads,
               "nodes": nodes, "combos": made.combos, "sw": {c: [u for q in parts.values() if q["kind"] != "line" for u in q.get("l", ())] + [-q["d"] for q in parts.values() if q.get("d")]
                                                             for c, own in made.cases.items() if own}}
        runs = (mods.get(m.id) or {}).get("runs") or []
        if drag:
            run["drag"] = drag
            if runs and runs[-1].get("drag") == drag:        # else one drag would push out the runs an undo goes back to
                runs = runs[:-1]
        mods[m.id] = {"runs": (runs + [run])[-6:]}
        _save_state(model, st)
        stats["checkpoint"] = cid
    return stats, warn


def lines_for(k, model, ni, parts):
    """every line the new parts need, made in one call (one by one costs 30 ms each); returns f(node, node) -> its lines"""
    n = model.Lines.Count
    have = {}
    for i, d in enumerate(model.Lines.BulkGetLineData(list(range(1, n + 1)))[0] if n else (), 1):
        if d.GeomType == k.ax().lgtStraightLine:
            have.setdefault(frozenset((d.NodeId1, d.NodeId2)), i)
    chains, miss = {}, {}
    for p in parts:
        q = [ni.get(x) for x in p["pts"]]
        for a, b in zip(q, q[1:] + q[:1]) if p["kind"] in PLATES else [q]:
            seq = [a] + ni.on_segment(a, b) + [b]
            chains[a, b] = [frozenset(x) for x in zip(seq, seq[1:])]
            for x, y in zip(seq, seq[1:]):
                if frozenset((x, y)) not in have:
                    miss.setdefault(frozenset((x, y)), (x, y))
    if miss:
        rows = []
        for x, y in miss.values():
            d = k.ax().RLineData()
            d.NodeId1, d.NodeId2, d.GeomType = x, y, k.ax().lgtStraightLine
            rows.append(d)
        r = model.Lines.BulkAdd(rows)
        ids = list(r[0]) if isinstance(r, tuple) else []
        if len(ids) != len(rows) or any(i <= 0 for i in ids):
            raise NxError("AxisVM did not add %d lines (%s)" % (len(rows), k.code(r)))
        have.update(zip(miss, ids))
    return lambda a, b: [have[x] for x in chains[a, b]]


def _set_attrs(k, model, ids, attrs):
    """AxisVM 27 now and then refuses this call (-105, an exception inside it) for all new lines from some line on; waiting,
    portions and repeats help only sometimes. The single call (DefineAsBeam …) always works: new lines go that way then.
    Lines that were a member already keep what the person set, so they only go with this call. Read back at the end."""
    ax = k.ax()
    kinds = {ax.ltBeam: "beam", ax.ltRib: "rib", ax.ltTruss: "truss"}
    taken = lambda i, a: not i or k.code(model.Lines.BulkSetAttr_V161(i, a)) == len(i)
    if not taken(ids, attrs):
        rest = []
        for i, a, now in zip(ids, attrs, model.Lines.BulkGetAttr_V161(ids)[0]):
            if now.LineType in kinds:
                rest.append((i, a))
            else:
                k.define_line(model, i, kinds[a.LineType], a.MaterialIndex, a.StartCrossSectionIndex)
        if not taken([i for i, _ in rest], [a for _, a in rest]):
            k.check(-105, "sections of %d lines" % len(rest))
    four = lambda a: (a.LineType, a.MaterialIndex, a.StartCrossSectionIndex, a.EndCrossSectionIndex)
    off = [i for i, a, b in zip(ids, attrs, model.Lines.BulkGetAttr_V161(ids)[0]) if four(a) != four(b)]
    if off:
        raise NxError("AxisVM did not take the section of %d lines (first: l%d)" % (len(off), off[0]))


def define(k, model, rows, fresh):
    """[(line, kind, material, section)] in one call. New lines get the attributes AxisVM gives the first one of their sort;
    lines that stay keep their own (releases, eccentricity, what the person set) and only change these four."""
    groups = {}
    for l, *what in rows:
        groups.setdefault(tuple(what), []).append(l)
    ids, attrs = [], []
    for (kind, mat, sec), ls in groups.items():
        if fresh or kind == "truss":
            k.define_line(model, ls[0], kind, mat, sec)
            a = model.Lines.BulkGetAttr_V161([ls[0]])[0][0]
            ids += ls[1:]
            attrs += [a] * (len(ls) - 1)
            continue
        t = {"beam": k.ax().ltBeam, "rib": k.ax().ltRib}[kind]
        for l, a in zip(ls, model.Lines.BulkGetAttr_V161(ls)[0]):
            if a.LineType not in (k.ax().ltBeam, k.ax().ltRib):
                k.define_line(model, l, kind, mat, sec)
                continue
            a.LineType, a.MaterialIndex, a.StartCrossSectionIndex, a.EndCrossSectionIndex = t, mat, sec, sec
            ids.append(l)
            attrs.append(a)
    if ids:
        _set_attrs(k, model, ids, attrs)


def _goes(at, move, a, b):
    """the node that was at a is the one that is now at b"""
    u = at.get(_cell(a))
    return u is not None and u in move and math.dist(move[u], b) <= TOL


def _ends(k, model, ls, now, p, reset):
    """releases at the part's own ends (a line can run the other way)"""
    if not ls:
        return
    a, b = p["pts"]
    for spec, q, l in ((p["start"], a, ls[0]), (p["end"], b, ls[-1])):
        if not spec and not reset:
            continue
        n = k.local_start(model, l)
        first = math.dist(tuple(model.Nodes.BulkGetCoord([n])[0][0].__getattribute__(c) for c in "xyz"), q) <= 2 * TOL
        k.releases(model, l, **{"start" if first else "end": spec or "rigid"})


def _rows(model):
    L = model.Loads
    return [(int(L.LoadType[i]), int(L.ElementId[i]), int(L.LoadCaseId[i])) for i in range(1, L.Count + 1)]


def _kind(name):
    """what a load is, whatever AxisVM calls it: saving a model turns BeamDistributed on a line into MemberDistributed on its member"""
    return "line " + re.sub(r"^(Beam|Rib|Truss|Line)?(Member)?", "", name) if on_line(name) else name


class _Where:
    """a load's key (kind, element, case) that is the same before and after the model was saved. Lines of one member count as one place"""
    def __init__(self, model, now):
        self.model, self.now = model, now
        self.of = line_members(model)                                      # line -> member
        self.first = {}
        for i, k in self.of.items():
            self.first.setdefault(k, i)

    def line(self, uid):
        i = self.now.line.get(uid)
        return None if i is None else self.now.luid.get(self.first.get(self.of.get(i), i))

    def row(self, t, e, c):
        name, now = load_type_name(t), self.now
        if "Member" in name:
            u = now.luid.get(self.first.get(e))
        elif on_line(name):
            u = self.line(now.luid.get(e))
        else:
            u = now.duid.get(e) if on_domain(name) else now.nuid.get(e)
        return _kind(name), u, int(self.model.LoadCases.UID[c])

    def made(self, t):
        name = load_type_name(t[0])
        return _kind(name), self.line(t[1]) if on_line(name) else t[1], t[2]


def foreign(model, now, dl, dd, old):
    """loads on what is about to go that the module did not put there (self-weight aside)"""
    if not (dl or dd) or not model.Loads.Count:
        return 0
    own, at = {}, _Where(model, now)
    for l in old["loads"].values():
        for t in l.get("made") or ():
            key = at.made(t)
            own[key] = own.get(key, 0) + 1
    n = 0
    lines, doms = {at.line(now.luid[i]) for i in dl}, {now.duid[i] for i in dd}
    for t, e, c in _rows(model):
        name = load_type_name(t)
        if "SelfWeight" in name or not (on_line(name) or on_domain(name)):
            continue
        key = at.row(t, e, c)
        if key[1] is None or key[1] not in (lines if on_line(name) else doms):
            continue
        if own.get(key):
            own[key] -= 1
        else:
            n += 1
    return n


_types = {}


def load_type_name(t):
    if not _types:
        from . import apidocs
        _types.update({v: n[2:] for n, v in dict(apidocs.index()["enums"]).get("ELoadType", [])})
    return _types.get(t, str(t))


def combo_index(model, name):
    c = model.LoadCombinations
    return next((i for i in range(1, c.Count + 1) if c.Name[i] == name), 0)


def on_line(name):
    return name.startswith(("Beam", "Rib", "Truss", "Line", "Member"))


def on_domain(name):
    return name.startswith(("Domain", "Surface"))


def _bytes(model, i):
    try:
        b = model.Loads.GetLoad(i)
        return bytes(x & 0xFF for x in (b[0] if isinstance(b, tuple) else b))
    except Exception:
        return b""


def drop_loads(model, now, ls, dl, dd):
    """The module's own loads. A load has no UID: found by type, element and case, and by its value when the person has
    put one of the same type there too."""
    where = _Where(model, now)
    want = [(where.made(t), [struct.pack("<d", v) for v in l["q"].values() if not isinstance(v, (bool, str)) and v]) for l in ls for t in l.get("made") or ()]
    if not want:
        return
    at = {}
    for i, (t, e, c) in enumerate(_rows(model), 1):
        at.setdefault(where.row(t, e, c), []).append(i)
    hit = []
    for key, vs in want:
        ids = at.get(key)
        if ids:
            i = max(ids, key=lambda x: sum(v in _bytes(model, x) for v in vs)) if len(ids) > 1 else ids[0]
            ids.remove(i)
            hit.append(i)
    for i in sorted(hit, reverse=True):
        model.Loads.Delete(i)


def drop_supports(model, now, pts, at):
    ids = []
    for q in pts:
        u = at.get(_cell(q))
        i = now.node.get(u) if u is not None else now.find(q)
        ids += (now.s.nsup.get(i) or [])[:1]
    for i in sorted(set(ids), reverse=True):
        model.NodalSupports.Delete(i)


def add_load(k, model, now, cid, l, parts, key):
    """one load of the module; returns [[type, element uid, case uid], …] of what it made"""
    q, on = l["q"], l["on"]
    v = lambda *ks: tuple(_f(q.get(x), 0.0) for x in ks)
    F, local, projected = ("fx", "fy", "fz", "mx", "my", "mz"), bool(q.get("local")), bool(q.get("projected"))
    n0 = model.Loads.Count
    if not isinstance(on, str):
        i = now.find(on)
        if not i:
            raise NxError("load '%s': there is no part at (%s)" % (key, ", ".join(num(c) for c in on)))
        if not any(v(*F)):
            raise NxError("load '%s' at a point takes fx fy fz mx my mz" % key)
        k.nodal_force(model, cid, i, v(*F))
    elif parts[on].get("d"):
        if not any(v("px", "py", "pz")):
            raise NxError("load '%s' on the surface '%s' takes px py pz [kN/m²]" % (key, on))
        k.area_load(model, cid, now.dom[parts[on]["d"]], v("px", "py", "pz"), local, projected)
    else:
        ls = [now.line[u] for u in parts[on]["l"]]
        if q.get("dt"):
            for i in ls:
                k.beam_thermal(model, cid, i, float(q["dt"]))
        elif any(v("qx", "qy", "qz")):
            for i in ls:
                k.beam_load(model, cid, i, v("qx", "qy", "qz"), local, projected)
        elif any(v(*F)):
            pts = parts[on]["pts"]
            pos = min(max(_f(q.get("at"), 0.5), 0.0), 1.0) * math.dist(*pts)
            for i in ls:
                n = float(model.Lines.Item[i].Length)
                if pos <= n + TOL or i == ls[-1]:
                    c = model.Nodes.BulkGetCoord([k.local_start(model, i)])[0][0]
                    here = [now.s.nodes[now.s.lines[i][e]] for e in ("n1", "n2")]
                    a0 = min(here, key=lambda z: math.dist(z, pts[0]))
                    k.beam_point(model, cid, i, v(*F), min(pos, n) if math.dist((c.x, c.y, c.z), a0) <= 2 * TOL else n - min(pos, n), local)
                    break
                pos -= n
        else:
            raise NxError("load '%s' on the bar '%s' takes qx qy qz [kN/m], fx fy fz with at=0.5, or dt" % (key, on))
    out = []
    L = model.Loads
    for i in range(n0 + 1, L.Count + 1):
        t, e = int(L.LoadType[i]), int(L.ElementId[i])
        name = load_type_name(t)
        out.append([t, parts[on]["l"][0] if "Member" in name else now.luid.get(e) if on_line(name) else now.duid.get(e) if on_domain(name) else now.nuid.get(e), int(model.LoadCases.UID[cid])])
    return out


def last_values(model, m, now=None):
    st = (_load_state(model).get("modules") or {}).get(m.id)
    if not st:
        return None, 0
    run = mine(st, now or Now(model))
    return (run["values"], len(run["parts"])) if run else (None, 0)


# ------------------------------------------------------------------ results for the window
def results(s, r):
    """linear analysis, then the few numbers a person compares variants with"""
    from .analysis import analyze
    from .core import Args, Reply
    from .query import run as query
    q = Reply()
    analyze(s, "linear", None, q)
    model = s.model
    combos = [model.LoadCombinations.Name[i] for i in range(1, model.LoadCombinations.Count + 1)]
    cases = [model.LoadCases.Name[i] for i in range(1, model.LoadCases.Count + 1)]
    uls = next((c for c in combos if "uls" in c.lower()), None)
    sls = next((c for c in combos if "sls" in c.lower()), None) or uls
    out = []
    for what, name in (("SLS" if sls and "sls" in sls.lower() else "", sls), ("ULS", uls)):
        a = {"scope": "results"}
        a.update({"combo": name} if name else {"case": cases[-1]})
        t = Reply()
        query(Args(a), t)
        out.append((name or cases[-1], t.text()))
        if not name:
            break
    return out


NUMBER = r"(-?[\d.]+(?:e[+-]?\d+)?)"


def short(res):
    """[{label, value, unit}] out of the results text: the largest total displacement, then N and My of the last (ULS) one"""
    info = []
    for i, (name, t) in enumerate(res):
        rows = [("eR", "Max displacement", "mm")] if i == 0 else []
        if i == len(res) - 1:
            rows += [("Nx", "Max |N|", "kN"), ("My", "Max |My|", "kNm")]
        for key, label, unit in rows:
            g = re.search(r"max \|%s\| = %s" % (key, NUMBER), t)
            if g:
                info.append({"label": "%s (%s)" % (label, name), "value": "%.3g" % abs(float(g.group(1))), "unit": unit})
    return info


# ------------------------------------------------------------------ the tool
def card(m, thumb=False):
    c = {"id": m.id, "name": m.name, "about": m.j.get("about") or "", "saved": bool(m.j.get("saved")), "updated": m.j.get("updated") or "", "count": len(m.params), "kind": "py"}
    p = os.path.join(m.dir, "thumb.jpg")
    if thumb and os.path.exists(p):
        with open(p, "rb") as f:
            c["thumb"] = "data:image/jpeg;base64," + base64.b64encode(f.read()).decode("ascii")
    return c


def announce(s, c):
    """a model made or opened one: the add-on puts a button in the chat or opens the window. An older add-on has no Studio."""
    try:
        return json.loads(s.host.call("Studio", json.dumps(c))).get("ok")
    except Exception:
        return False


def report(r, m, made, vals, stats, warn):
    r.line("%d parts: +%d, %d moved, %d changed, -%d, checkpoint %s" % (len(made.parts), stats["added"], stats["moved"], stats["changed"], stats["removed"], stats["checkpoint"]))
    for p in m.params:
        v = vals[p["id"]]
        r.line("  %s = %s%s%s" % (p["id"], num(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else v, " " + p["unit"] if p.get("unit") else "",
                                  " (%s..%s)" % (num(p["min"]), num(p["max"])) if "min" in p else " (%s)" % " | ".join(p["options"]) if "options" in p else ""))
    for i in made.info:
        r.line(("%s: %s %s" % (i["label"], i["value"], i["unit"])).rstrip())
    for n in made.notes + warn:
        r.line(n)


def failed(r, made):
    r.ok = False
    r.line("ERROR: " + made.error)
    if made.trace:
        r.line(made.trace)
    r.line("AxisVM is unchanged")


def run(a, r):
    from . import conn
    act, studio = (a.str("action") or "list").lower(), a.str("by") == "studio"
    a.get("quiet")
    now = time.strftime("%Y-%m-%dT%H:%M:%S")
    if act == "list":
        words = (a.str("search") or "").lower().split()
        hit = [m for m in modules() if all(w in " ".join([m.name, m.j.get("about") or ""] + [p["label"] for p in m.params]).lower() for w in words)][:200]
        if studio:
            r.studio = {"modules": [card(m, True) for m in hit]}
        elif not hit:
            r.line("no module matches" if words else "no modules yet: parametric {action:'create', …} makes one")
        for m in hit if not studio else ():
            r.line("%s [%s]%s %s: %s" % (m.name, m.id, "" if m.j.get("saved") else " (not saved)", m.j.get("about") or "", ", ".join(p["id"] for p in m.params)))
        return
    if act == "cancel":
        return
    if act in ("create", "update"):
        s = conn.get()
        if act == "update":
            m = find(a)
            if a.has("name"): m.j["name"] = a.str("name").strip()
            if a.has("code"): m.code = a.str("code")
            if a.has("parameters"): m.j["parameters"] = checked(a.get("parameters"))
            if a.has("page"): m.page = a.str("page").strip() or None
        else:
            name = (a.str("name") or "").strip()
            if not name:
                raise NxError("the module needs a name", "name:'Truss girder'")
            m = Module(slug(name), {"name": name, "saved": False, "created": now, "parameters": checked(a.get("parameters"))}, a.str("code") or "", (a.str("page") or "").strip() or None)
        if a.has("about"): m.j["about"] = a.str("about")
        check_code(m.code)
        if m.page and len(m.page) > 400000:
            raise NxError("page is too large (400 kB at most)")
        notes = []
        vals = values(m, a.get("values"), last_values(s.model, m)[0] if act == "update" else None, notes)
        made = generate(m, vals)
        if made.error:
            failed(r, made)
            r.line("nothing was kept: fix the code and send it again")
            return
        stats, warn = commit(s, m, made, vals, r, True)      # a section that does not exist, a load without a target … : nothing is kept
        m.j["updated"] = now
        m.write()
        r.line("%s module %s \"%s\"" % (act + "d", m.id, m.name))
        report(r, m, made, vals, stats, warn + notes)
        c = card(m)
        c["made"] = True
        r.studio = c
        if not studio:
            shown = announce(s, c)
            r.line("The person gets a button (or the window) to change the parameters: no more calls needed for that." if shown
                   else "The window with sliders needs the newer NextraAxisVM add-on (restart AxisVM after the update); `set` changes values without it.")
        for m_ in [x for x in modules() if not x.j.get("saved")][20:]:
            shutil.rmtree(m_.dir, ignore_errors=True)       # what was never saved does not pile up
        return
    m = find(a)
    if act == "get":
        r.line("%s [%s]%s" % (m.name, m.id, "" if m.j.get("saved") else ", not saved in the list yet"))
        r.line("parameters: " + json.dumps(m.params, ensure_ascii=False))
        r.line("code:\n" + m.code)
        if m.page:
            r.line("page:\n" + m.page)
    elif act == "open":
        s = conn.get()
        last, n = last_values(s.model, m)
        c = card(m)
        c.update(units="m", parameters=m.params, values=values(m, a.get("values"), last), inModel=n)
        if m.page: c["page"] = m.page
        r.studio = c
        if not studio:
            c["open"] = True
            r.line("%s opened in the Studio window" % m.name if announce(s, {"id": m.id, "name": m.name, "open": True}) else "the window needs the newer NextraAxisVM add-on")
    elif act in ("preview", "commit", "set", "analyse"):
        notes, s = [], None
        if a.d.get("drag"):
            conn.ACTIVE["tool"] = None            # many small writes: Nexiy does not act each one out
        if act != "preview":
            s = conn.get()
        vals = values(m, a.get("values"), None if studio or act == "preview" else last_values(s.model, m)[0], notes)
        a.get("model")
        seen, drag = a.get("picture") is not False, a.str("drag") or None
        made = generate(m, vals)
        if made.error:
            failed(r, made)
            if studio:
                r.studio = {"error": made.error, "values": vals}
            return
        stats, warn, res = None, [], []
        if act != "preview":
            try:
                stats, warn = commit(s, m, made, vals, r, True, drag)
            except Exception as e:
                if studio:
                    r.studio = {"error": str(e), "values": vals, "undone": True}      # AxisVM is back where the drag began
                raise
        if act == "analyse":
            res = results(s, r)
            made.info += short(res)
        if studio:
            r.studio = {"values": vals, "info": made.info, "notes": made.notes + warn, "parts": len(made.parts), "ms": made.ms, "picture": picture(made) if seen else [], "changed": stats}
            return
        if stats:
            report(r, m, made, vals, stats, warn + notes)
        else:
            r.line("%d parts (AxisVM not changed)" % len(made.parts))
        for n, t in res:
            r.line("results %s:\n%s" % (n, t))
        if act == "set":
            r.studio = {"id": m.id}
            announce(s, {"id": m.id, "name": m.name, "changed": True})
    elif act == "save":
        m.j["saved"] = True
        if (a.str("name") or "").strip(): m.j["name"] = a.str("name").strip()
        if a.get("values"):
            v = values(m, a.get("values"))
            for p in m.params: p["value"] = v[p["id"]]
        t = a.str("thumb") or ""
        m.j["updated"] = now
        m.write()
        if t.startswith("data:image/jpeg;base64,") and len(t) < 2000000:
            with open(os.path.join(m.dir, "thumb.jpg"), "wb") as f:
                f.write(base64.b64decode(t[23:]))
        r.studio = card(m)
        r.line("saved: %s [%s]" % (m.name, m.id))
    elif act == "rename":
        name = (a.str("name") or "").strip()
        if not name:
            raise NxError("the module needs a name")
        m.j["name"] = name
        m.write()
        r.studio = dict(card(m), renamed=True)
        r.line("renamed: %s [%s]" % (m.name, m.id))
    elif act == "detach":
        s = conn.get()
        st = _load_state(s.model)
        n = len(((st.get("modules") or {}).pop(m.id, {}).get("runs") or [{"parts": ()}])[-1]["parts"])
        _save_state(s.model, st)
        r.line("%d parts are ordinary elements now; the module makes new ones next time" % n)
    elif act == "delete":
        shutil.rmtree(m.dir)
        r.studio = {"id": m.id, "gone": True}
        r.line("deleted the module %s; what is in AxisVM stays" % m.name)
    else:
        raise NxError("action '%s' unknown" % act, "action: list | create | update | get | set | open | analyse | save | detach | delete")
