"""run: Python in the NextraAxisVM worker, on the bound AxisVM, as one undo step with a model delta.

Names available in the code:
  app, model      raw COM IAxisVMApplication / IAxisVMModel (comtypes; out-params come back as return values)
  ax              the AxisVM type library: enums (ax.ltBeam, ax.lbTrue) and records (ax.RStiffnesses())
  pyax            PyAxisVM wrapper of the same app (pyax.model.Nodes …, PyAxisVM helpers)
  kit             verified helpers: kit.NodeIndex, kit.chain, kit.material, kit.section, kit.define_line,
                  kit.domain, kit.nodal_support, kit.line_support, kit.releases, kit.load_case, kit.nodal_force,
                  kit.beam_load, kit.area_load, kit.self_weight, kit.combination, kit.check, kit.rec
  h('l3')         COM object of line 3 / domain 'd2' (node 'n5' -> (x,y,z))
  q('type:beam')  (node ids, line ids, domain ids) with the same filter language as query
  snap()          fresh modeldata.Snapshot (nodes, lines, domains, supports, names)
  args            dict passed with run {args:{…}}
"""
import contextlib
import io
import os
import re
import traceback

from . import comkit, conn, memory, undo
from .core import STATE, NxError, trunc
from .modeldata import Snapshot


def run(a, r):
    s = conn.get()
    code = None
    if a.has("lib"):
        p = memory.lib_find(a.str("lib"))
        code = open(p, encoding="utf-8").read()
        src = "lib:" + os.path.basename(p)
    elif a.has("file"):
        p = a.str("file")
        if not os.path.exists(p):
            raise NxError("file not found: " + p)
        code = open(p, encoding="utf-8").read()
        src = p
    elif a.has("patch"):
        prev = STATE.get("last_code")
        if not prev:
            raise NxError("no previous code to patch in this session", "send code first")
        code = prev
        for i, pt in enumerate(a.get("patch") or []):
            f, rep = pt.get("find", ""), pt.get("replace", "")
            n = code.count(f)
            if n != 1:
                near = _closest(code, f)
                raise NxError("patch %d: 'find' matches %d times (must be exactly 1)" % (i + 1, n),
                              ("closest text: %r" % near) if near else "copy the exact text from the previous code")
            code = code.replace(f, rep)
        src = "patched"
    elif a.has("code"):
        code = a.str("code")
        src = "code"
    else:
        raise NxError("run needs code, patch, lib or file")
    STATE["last_code"] = code
    warns, block = lint(code, define_arity())
    if block:
        raise NxError("run refused before it started: " + block[0], block[1])
    for w in warns:
        r.line("check: " + w)
    out = io.StringIO()
    ns = namespace(s, a.get("args") or {})
    ok = True
    with undo.step(s, a.str("label") or "Nextra run", r):
        try:
            with contextlib.redirect_stdout(out):
                exec(compile(code, "<run>", "exec"), ns)
        except NxError:
            ok = False
            raise
        except Exception as e:
            ok = False
            err = _error_report(code, e)
            text = out.getvalue()
            if text:
                r.line("stdout:\n" + trunc(text, 4000))
            r.line(err)
            r.ok = False
            from . import memory as mem
            mem.autolog("run", err.splitlines()[0])
    if ok:
        text = out.getvalue()
        r.lines.insert(0, "ok (%s)" % src)
        if text:
            r.lines.insert(1, "stdout:\n" + trunc(text, 6000))
        if a.has("save_as"):
            r.line(memory.lib_save(a.str("save_as"), code, a.str("doc")))


# ---- pre-run checks (phase G5): only calls whose names are verified in this engine; warnings never block, the two unsafe
# calls do (another AxisVM, or a new model that would replace the bound one outside the checkpoints)
_ATTACH = {"CreateObject", "GetActiveObject", "Dispatch", "DispatchEx", "EnsureDispatch"}
_ANALYSIS = {"LinearAnalysis", "NonLinearAnalysis"}
_CALC = {"Vibration", "Buckling"}
# calls that wait for the person: nobody sees the question, and every later call waits behind it. input() would even read the
# bridge's own messages, which come in on the same stdin
_WAITS = {"input", "MessageBox", "MessageBoxW", "MessageBoxA", "MessageBoxEx", "mainloop", "getch", "getwch", "askstring", "askinteger",
          "askfloat", "askokcancel", "askyesno", "askquestion", "askretrycancel", "askopenfilename", "asksaveasfilename", "askdirectory",
          "showinfo", "showwarning", "showerror", "set_trace", "breakpoint"}


def _waits(tree):
    """the call in this code that would wait for a person, or None; a function of the code's own with that name is not one"""
    import ast
    own = {n.name for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.ClassDef))}
    for n in ast.walk(tree):
        if isinstance(n, ast.Call):
            f = n.func
            name = f.id if isinstance(f, ast.Name) else f.attr if isinstance(f, ast.Attribute) else ""
            if name in _WAITS and name not in own:
                return name
            if name == "read" or name == "readline":
                v = getattr(f, "value", None)
                if isinstance(v, ast.Attribute) and v.attr == "stdin":
                    return "stdin." + name
    return None


def define_arity():
    """{'DefineAsTimberBeam': {7: 'IAxisVMLine.DefineAsTimberBeam(…)'}, …}: how many arguments each Define* method of the bound
    AxisVM's type library takes from Python (out-parameters come back as return values, so they are not passed). {} when the
    type library cannot be read."""
    try:
        from . import apidocs
        idx = apidocs.index()
    except Exception:
        return {}
    out = {}
    for iname, members in idx.get("interfaces", {}).items():
        for m, sigs in members.items():
            if not m.startswith("Define"):
                continue
            for sig in sigs:
                mm = re.match(r"\w+\((.*)\) ->", sig)
                if not mm:
                    continue
                ps = [x for x in mm.group(1).split(", ") if x and not x.startswith("out ")]
                out.setdefault(m, {}).setdefault(len(ps), "%s.%s" % (iname, sig))
    return out


def lint(code, arity=None):
    """(warnings, block) for run code; block = (reason, hint) or None. Code that does not parse is left to exec.
    arity: define_arity(), to check the argument count of Define* calls (verified against the type library itself)."""
    import ast
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return [], None
    w = _waits(tree)
    if w:
        return [], ("%s waits for an answer nobody can give here, and AxisVM's tools stand still until then" % w,
                    "take the value from args or from the model (query, h('l3'), q('type:beam')); print() what the person should know")
    warns, n_an, in_loop = [], 0, 0

    def name(f):
        return f.attr if isinstance(f, ast.Attribute) else f.id if isinstance(f, ast.Name) else ""

    def walk(node, loop):
        nonlocal n_an, in_loop
        for ch in ast.iter_child_nodes(node):
            lp = loop or isinstance(ch, (ast.For, ast.While, ast.AsyncFor, ast.ListComp, ast.GeneratorExp))
            if isinstance(ch, ast.Call):
                nm = name(ch.func)
                if nm in _ATTACH:
                    return ("%s() inside run" % nm, "run already works on the bound AxisVM (app, model); to pick another one use "
                            "query {scope:'instances'}, for a new model edit {new:true}")
                if nm == "New" and isinstance(ch.func, ast.Attribute) and name(ch.func.value) == "Models":
                    return ("Models.New() inside run", "use edit {new:true}: it starts the new model with fresh checkpoints")
                if arity and nm in arity and not ch.keywords and not any(isinstance(x, ast.Starred) for x in ch.args) \
                        and len(ch.args) not in arity[nm]:
                    n, sig = next(iter(arity[nm].items()))
                    warns.append("%s(…) with %d argument%s; the type library wants %d: %s" % (nm, len(ch.args), "" if len(ch.args) == 1 else "s", n, trunc(sig, 220)))
                if nm in _ANALYSIS or (nm in _CALC and isinstance(ch.func, ast.Attribute) and name(ch.func.value) == "Calculation"):
                    n_an += 1
                    in_loop += 1 if lp else 0
            b = walk(ch, lp)
            if b:
                return b
        return None

    block = walk(tree, False)
    if block:
        return [], block
    if n_an > 1:
        warns.append("%d analysis calls: each recomputes the whole model; one analysis, then read every result" % n_an)
    if in_loop:
        warns.append("an analysis inside a loop: every pass recomputes the whole model (slow on a large one)")
    return warns, None


def namespace(s, args):
    from . import filters
    model = s.model

    def h(handle):
        m = re.fullmatch(r"([nld])(\d+)", handle.strip())
        if not m:
            raise NxError("handle '%s' not understood" % handle, "n5 · l3 · d2")
        k, i = m.group(1), int(m.group(2))
        if k == "l":
            return model.Lines.Item[i]
        if k == "d":
            return model.Domains.Item[i]
        r = model.Nodes.GetNodeCoord(i)              # (RPoint3d, code): the docs promise (x, y, z)
        if comkit.code(r) is None or comkit.code(r) <= 0:
            raise NxError("no node n%d" % i, "nodes: 1..%d" % model.Nodes.Count)
        p = r[0]
        return (p.x, p.y, p.z)

    def q(filt=""):
        return filters.select(Snapshot(model, loads=False), filt, model)

    class _LazyPyAx:            # PyAxisVM imports numba/sigmaepsilon (~30 s cold): load only when used
        def __getattr__(self, name):
            return getattr(s.pyapp, name)

    from . import comapi
    return {"__name__": "__nextra_run__", "app": s.app, "model": model, "ax": conn.ax(), "kit": comkit,
            "api": comapi.Root(s.app, model),
            "pyax": _LazyPyAx(), "h": h, "q": q, "snap": lambda: Snapshot(model), "args": args, "print": print}


def _error_report(code, e):
    tb = traceback.extract_tb(e.__traceback__)
    frames = [f for f in tb if f.filename == "<run>"]
    lines = code.splitlines()
    msg = conn.explain_com_error(e) if not isinstance(e, (SyntaxError,)) else "%s: %s" % (type(e).__name__, e)
    out = ["ERROR %s" % msg]
    ln = frames[-1].lineno if frames else getattr(e, "lineno", None)
    if ln:
        for i in range(max(1, ln - 2), min(len(lines), ln + 1) + 1):
            out.append("%s%4d| %s" % (">" if i == ln else " ", i, lines[i - 1]))
    out.append("fix with run {patch:[{find, replace}]} (no full resend). API: query {scope:'api', filter:'…'}")
    return "\n".join(out)


def _closest(code, f):
    f = f.strip().splitlines()[0] if f.strip() else ""
    if not f:
        return None
    for l in code.splitlines():
        if f[:20] and f[:20] in l:
            return l.strip()
    return None
