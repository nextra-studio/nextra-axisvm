"""edit: change the model with the NextraAxisVM shorthand, plus file actions and analysis.

One line = one action; lines apply independently (failures are reported per line, the rest stays applied unless
atomic:true). The whole call is ONE AxisVM undo step and one checkpoint. Grammar: skill/nextra-axisvm/shorthand.md.
"""
import math
import os
import re
import time

from . import comkit as k
from . import conn, undo
from .core import STATE, NxError, num, parse_handle, ranges, trunc
from .modeldata import Snapshot

KV = re.compile(r"(?:^|\s)([A-Za-z_][\w]*)=")
ELEMENTS = {"beam": "beam", "column": "beam", "rib": "rib", "truss": "truss", "bar": "truss", "line": None}
SURFACES = {"plate", "slab", "shell", "wall", "membrane"}


def run(a, r):
    did = False
    if a.bool("launch"):
        if not conn.launch_allowed():
            raise NxError("starting a new AxisVM is disabled: the tools work on the AxisVM the user opened",
                          "ask the user to open AxisVM (with the NextraAxisVM add-on) and their model, then query {scope:'instances'}")
        s, note = conn.launch(a.str("open"))
        r.line(note)
        a.used.add("open")
        undo.reset()
        did = True
    s = conn.get()
    m = s.model
    if a.has("open") and not a.bool("launch"):
        conn.open_file(s, a.str("open"))
        STATE.pop("new_over", None)
        r.line("opened %s" % a.str("open"))
        undo.reset()
        did = True
    if a.bool("new"):
        rc = s.app.Models.New()
        c = k.code(rc)
        if not isinstance(c, int) or c <= 0:
            raise NxError("AxisVM could not create a new model (%s); the current model is still open and unchanged"
                          % (conn.error_name(c) if isinstance(c, int) else c), "query {scope:'status'} (a dialog may be open)")
        r.line("new model (%s)" % rc)
        # AxisVM 27 names a new model Model.axs in the last folder used, and the analysis saves the model there: an
        # existing Model.axs of the user would be overwritten (happened 2026-12-02). Remember it; analyze refuses.
        STATE.pop("new_over", None)
        try:
            fn = s.model.FileName
        except Exception:
            fn = ""
        if fn and os.path.isfile(fn):
            STATE["new_over"] = os.path.normcase(os.path.abspath(fn))
            r.line("note: AxisVM named the new model %s, which is an existing file; save it elsewhere before analysis "
                   "(edit {save:'C:/…/name.axs'})" % fn)
        undo.reset()
        did = True
    if a.has("ops") or a.has("import") or a.has("mesh"):
        with undo.step(s, a.str("label") or "Nextra edit", r):
            if a.has("import"):
                do_import(s, a.str("import"), a.get("import_options") or {}, r)
            if a.has("ops"):
                apply_ops(s, a.str("ops"), r, atomic=a.bool("atomic"), dry=a.bool("dry_run"))
            if a.has("mesh"):
                mesh(s, a.get("mesh"), r)
        did = True
    if a.has("analyze"):
        EIGEN.clear()
        EIGEN.update(analysis_case=a.str("analysis_case"), modes=a.get("modes"))
        analyze(s, a.str("analyze"), a.get("mesh_size"), r)
        did = True
    if a.has("export"):
        export(s, a.str("export"), r)
        did = True
    if a.has("save"):
        p = os.path.abspath(a.str("save"))
        try:
            prev = m.FileName
        except Exception:
            prev = ""
        old = os.path.getmtime(p) if os.path.isfile(p) else None
        rc = m.SaveToFile(p, conn.ax().lbTrue if a.bool("save_results", True) else conn.ax().lbFalse)
        if k.code(rc) in (0, None) or (isinstance(k.code(rc), int) and k.code(rc) < 0):
            raise NxError("AxisVM could not save %s (%s)" % (p, rc))
        if not os.path.isfile(p) or os.path.getsize(p) == 0 or os.path.getmtime(p) == old:
            raise NxError("AxisVM reported success but %s is missing, empty or not rewritten" % p,
                          "query {scope:'status'} (File save error dialog?); save to another writable folder")
        s.file = p
        STATE.pop("new_over", None)
        r.line("saved %s" % p)
        from . import memory
        moved = memory.project_follow(prev, p)
        if moved:
            r.line(moved)
        did = True
    if not did:
        raise NxError("nothing to do", "edit {ops:'…'} | {analyze:'linear'} | {open|save|import|export:'path'} | {new:true}")


# ------------------------------------------------------------------ shorthand
class Ctx:
    def __init__(self, s, r):
        self.s, self.m, self.r = s, s.model, r
        self.unit = 1.0
        self.tol = 0.001
        self.alias_mat, self.alias_sec = {}, {}
        self.default = {}
        self.nodes = None
        self.created = {"l": [], "d": [], "n": []}
        self.split_mark = 0
        self.groups = {}                     # load group name -> id (made in this call)
        self.case_groups = {}                # case name -> load group name (case X group=Y)

    def case_group(self, case):
        g = self.case_groups.get(case)
        if not g:
            return 0
        if g not in self.groups:
            self.groups[g] = k.load_group_id(self.m, g)
        return self.groups[g]

    def reset_nodes(self):
        """Node numbers changed behind the index (intersect/delete/tol): rebuild it on next use. New nodes are
        counted from zero again, so a later point still splits the line it lands on."""
        self.nodes = None
        self.split_mark = 0

    @property
    def ni(self):
        if self.nodes is None:
            self.nodes = k.NodeIndex(self.m, self.tol)
        return self.nodes

    def mat(self, name):
        name = name or self.default.get("mat")
        if not name:
            raise NxError("no material given", "add mat=S 235 (or set defaults: use mat=S 235 sec=IPE 300)")
        name = self.alias_mat.get(name, name)
        return k.material(self.m, name)

    def sec(self, name):
        name = name or self.default.get("sec")
        if not name:
            raise NxError("no cross-section given", "add sec=IPE 300 (or set defaults: use sec=IPE 300)")
        name = self.alias_sec.get(name, name)
        return k.section(self.m, name)


def split_kv(rest):
    """'0,0,0 6,0,0 sec=IPE 300 mat=S 235' -> (['0,0,0','6,0,0'], {'sec':'IPE 300','mat':'S 235'})."""
    ms = list(KV.finditer(rest))
    pos = rest[: ms[0].start()] if ms else rest
    kv = {}
    for i, mm in enumerate(ms):
        end = ms[i + 1].start() if i + 1 < len(ms) else len(rest)
        kv[mm.group(1).lower()] = rest[mm.end():end].strip()
    return pos.split(), kv


def parse_list(v):
    """'0,6,12' or '0:6:24' (start:step:end) -> floats."""
    v = v.strip()
    if ":" in v:
        a, st, b = [float(x) for x in v.split(":")]
        n = int(round((b - a) / st)) if st else -1
        if n < 0:
            raise NxError("range '%s': the step must be non-zero and go from start towards end" % v, "x=0:6:24 · x=24:-6:0 · x=0,6,12")
        return [a + i * st for i in range(n + 1)]
    return [float(x) for x in re.split(r"[,\s]+", v) if x]


COUNTED = (("Nodes", "node"), ("Lines", "line"), ("Domains", "domain"), ("NodalSupports", "nodal support"),
           ("LineSupports", "line support"), ("Loads", "load"))


def _counts(m):
    try:
        return [getattr(m, c).Count for c, _ in COUNTED]
    except Exception:
        return None


def _left_over(m, before):
    """What a failed line still created before its error ('+1 line, +2 node'), or ''."""
    after = _counts(m) if before else None
    if not after:
        return ""
    return ", ".join("%+d %s" % (y - x, name) for (_, name), x, y in zip(COUNTED, before, after) if y != x)


def apply_ops(s, text, r, atomic=False, dry=False):
    ctx = Ctx(s, r)
    lines = [l for l in text.replace("\r", "").replace("−", "-").split("\n")]
    ok = fail = residue = 0
    for no, raw in enumerate(lines, 1):
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        before = None if dry or atomic else _counts(ctx.m)
        try:
            res = apply_line(ctx, line, dry)
            ok += 1
            if res:
                r.line("L%d: %s" % (no, res))
        except Exception as e:
            fail += 1
            if atomic:
                r.line("L%d `%s`: %s" % (no, trunc(line, 80), _err_text(e)))
                raise NxError("atomic: stopped at L%d; whole edit reverted (0/%d lines applied)" % (no, ok + fail))
            left = _left_over(ctx.m, before)
            if left:
                residue += 1
            r.line("L%d `%s`: %s%s" % (no, trunc(line, 80), _err_text(e),
                                       " [NOT clean: %s were created before the error]" % left if left else ""))
    r.ok = fail == 0 or ok > 0
    r.lines.insert(0, "%s: %d/%d lines applied%s" % ("ok" if fail == 0 else "partial" if ok else "FAILED", ok, ok + fail,
                                                    "; %d failed line(s) left objects in the model" % residue if residue else ""))
    if residue:
        r.line("failed lines marked NOT clean left objects behind: undo {steps:1} and resend the corrected batch "
               "(resending only the failed line would duplicate them)")
    elif fail and ok:
        r.line("fix only the failed lines (the others are applied)")


def apply_line(ctx, line, dry=False):
    """One shorthand line, then split existing lines at the new nodes it made (so later lines see the parts).
    Shared by edit {ops} and the ops tool, so both give the same model for the same action."""
    res = op(ctx, line, dry)
    if ctx.nodes is not None and len(ctx.nodes.created) > ctx.split_mark and not dry:
        n = split_existing(ctx)
        ctx.split_mark = len(ctx.nodes.created)
        if n:
            res = (res + "; " if res else "") + "split %d existing line(s) at new node(s)" % n
    return res


def _err_text(e):
    if isinstance(e, NxError):
        return "%s%s" % (e, (" — " + e.hint) if e.hint else "")
    return conn.explain_com_error(e)


def _only(kv, word, allowed):
    """Reject keys this action does not use, instead of silently ignoring them."""
    bad = [x for x in kv if x not in allowed]
    if bad:
        raise NxError("%s: unknown %s" % (word, " ".join("@ repeat" if x == "@" else x + "=" for x in bad)),
                      "%s takes %s. Other properties (beta angle, eccentricity, partial/trapezoidal loads, spring releases, "
                      "local supports): run" % (word, " ".join(x + "=" for x in allowed if x != "@") or "no key=value"))


HANDLE = r"%s\d+(-%s?\d+)?"


def _is(t, prefix):
    return re.fullmatch(HANDLE % (prefix, prefix), t) is not None


def split_existing(ctx):
    """New nodes that lie inside an existing line: split that line there, so the structure is connected."""
    m, ni = ctx.m, ctx.nodes
    new = set(ni.created[ctx.split_mark:])
    count = 0
    for _ in range(50):                        # one split per line per pass; ids are re-read every pass
        n_lines = m.Lines.Count                # one bulk read, not a full snapshot: this runs after every line
        data = m.Lines.BulkGetLineData(list(range(1, n_lines + 1)))[0] if n_lines else []
        done = 0
        for lid in range(n_lines, 0, -1):
            L = data[lid - 1]
            if L.GeomType != 0:                # straight lines only
                continue
            inner = ni.on_segment(L.NodeId1, L.NodeId2, among=new)
            if inner:
                try:
                    res = m.Lines.Item[lid].SplitByNode(inner[0])
                    if k.code(res) and k.code(res) > 0:
                        done += 1
                except Exception:
                    pass
        count += done
        if not done:
            break
    return count


def pts(ctx, toks, kv):
    out = []
    for t in toks:
        if re.fullmatch(r"n\d+", t):
            out.append(int(t[1:]))
            continue
        try:
            c = [float(x) * ctx.unit for x in t.split(",")]
        except ValueError:
            raise NxError("'%s' is not a point x,y,z or node handle nN" % t)
        if len(c) == 2:
            c.append(0.0)
        if len(c) != 3:
            raise NxError("point '%s' needs x,y,z" % t)
        out.append(tuple(c))
    return out


def repeats(kv, unit):
    """@ suffix (kv keys dx/dy/dz or x/y/z after '@'): list of offsets."""
    if "@" not in kv:
        return [(0.0, 0.0, 0.0)]
    spec = kv.pop("@")
    xs = ys = zs = [0.0]
    for part in re.findall(r"([xyz])=([^\s]+)", spec):
        vals = [v * unit for v in parse_list(part[1])]
        if part[0] == "x":
            xs = vals
        elif part[0] == "y":
            ys = vals
        else:
            zs = vals
    return [(x, y, z) for z in zs for y in ys for x in xs]


def _bulk_nodes(ctx, P, offs):
    """All coordinate points of an op (× its @ repeats) created in one COM call before the lines are drawn."""
    pts = [(p[0] + o[0], p[1] + o[1], p[2] + o[2]) for o in offs for p in P if isinstance(p, tuple)]
    if len(pts) > 2:
        ctx.ni.add_many(pts)


def node_of(ctx, p, off=(0, 0, 0)):
    if isinstance(p, int):
        if off != (0, 0, 0):
            raise NxError("node handles cannot be repeated with @")
        return p
    return ctx.ni.get((p[0] + off[0], p[1] + off[1], p[2] + off[2]))


def check_ids(m, kind, ids):
    """Fail with a clear message when a handle does not exist (instead of a NULL COM pointer)."""
    count = {"l": m.Lines.Count, "d": m.Domains.Count, "n": m.Nodes.Count}[kind]
    bad = [i for i in ids if not 0 < i <= count]
    if bad:
        raise NxError("%s does not exist (the model has %d %s)" % (ranges(bad, kind), count,
                      {"l": "lines", "d": "domains", "n": "nodes"}[kind]), "query {} / query {filter:'…'} for current handles")
    return ids


def handles(toks, prefix):
    """Ids of handles of one kind ('l3 l5-l9'), or None when any token is something else."""
    out = []
    for t in toks:
        h = parse_handle(t)
        if not h or h[0] != prefix:
            return None
        out += h[1]
    return out


def op(ctx, line, dry):
    m = ctx.m
    # pull the repeat suffix "@ x=0:6:24 y=0,5" out before key=value parsing
    at = None
    if " @" in line or line.startswith("@"):
        line, at = line.split("@", 1)
    word, _, rest = line.strip().partition(" ")
    word = word.lower()
    toks, kv = split_kv(rest)
    if at is not None:
        kv["@"] = at
    if dry:
        return "dry-run: %s parsed (%d positional, keys %s)" % (word, len(toks), ",".join(kv) or "-")

    if word == "units":
        u = (toks or ["m"])[0].lower()
        ctx.unit = {"m": 1.0, "cm": 0.01, "mm": 0.001}.get(u)
        if ctx.unit is None:
            raise NxError("units: m | cm | mm")
        return None
    if word == "tol":
        ctx.tol = float(toks[0]) * ctx.unit
        ctx.reset_nodes()
        return None
    if word == "use":
        _only(kv, word, ("mat", "sec", "t"))
        ctx.default.update(kv)
        return None
    if word in ("mat", "sec"):
        mm = re.fullmatch(r"\s*(\S+)\s*=\s*(.+)", rest)
        if not mm:
            name = rest.strip()
            i = ctx.mat(name) if word == "mat" else ctx.sec(name)
            return "%s %s = #%d" % (word, name, i)
        alias, name = mm.group(1), mm.group(2).strip()
        (ctx.alias_mat if word == "mat" else ctx.alias_sec)[alias] = name
        i = ctx.mat(alias) if word == "mat" else ctx.sec(alias)
        return None

    if word in ELEMENTS:
        kind = ELEMENTS[word]
        _only(kv, word, ("mat", "sec", "sec2", "split", "release", "start", "end", "axis", "@"))
        if kv.get("axis"):
            k.parse_axis(kv["axis"])                    # validate before anything is created
        for key in ("release", "start", "end"):
            if kv.get(key):
                k.release_dofs(kv[key])              # validate before anything is created
        lids = handles(toks, "l")
        made = []
        if lids:                                        # define existing lines
            check_ids(m, "l", lids)
            for lid in lids:
                if kind:
                    k.define_line(m, lid, kind, ctx.mat(kv.get("mat")), ctx.sec(kv.get("sec")), ctx.sec(kv["sec2"]) if kv.get("sec2") else None)
                made.append(lid)
            _post_line_opts(ctx, made, kv)
            return "%s %s" % (word, ranges(made, "l"))
        P = pts(ctx, toks, kv)
        if len(P) < 2:
            raise NxError("%s needs two or more points (x,y,z or nN) or line handles" % word)
        for p, q in zip(P, P[1:]):
            if p == q or (isinstance(p, tuple) and isinstance(q, tuple) and max(abs(x - y) for x, y in zip(p, q)) <= ctx.tol):
                raise NxError("zero-length segment (the same point twice); nothing was created")
        if kv.get("axis"):                              # before anything is created: axis across every segment
            d = k.parse_axis(kv["axis"])
            for p_, q_ in zip(P, P[1:]):
                if isinstance(p_, tuple) and isinstance(q_, tuple):
                    x = [b - a for a, b in zip(p_, q_)]
                    c = (x[1] * d[2] - x[2] * d[1], x[2] * d[0] - x[0] * d[2], x[0] * d[1] - x[1] * d[0])
                    if sum(v * v for v in c) ** 0.5 < 1e-3 * (sum(v * v for v in x) ** 0.5) * (sum(v * v for v in d) ** 0.5):
                        raise NxError("axis=%s is along the member itself: the local z must point across it" % kv["axis"],
                                      "vertical columns: axis=x or axis=y · horizontal beams: axis=z (default) or axis=y")
        mat = ctx.mat(kv.get("mat")) if kind else 0
        sec = ctx.sec(kv.get("sec")) if kind else 0
        sec2 = ctx.sec(kv["sec2"]) if kind and kv.get("sec2") else None
        reused = 0
        offs = repeats(kv, ctx.unit)
        _bulk_nodes(ctx, P, offs)
        for off in offs:
            ns = [node_of(ctx, p, off) for p in P]
            for a_, b_ in zip(ns, ns[1:]):
                if a_ == b_:
                    raise NxError("zero-length segment (same node twice)")
                for lid, new in k.chain(m, ctx.ni, a_, b_, kv.get("split", "yes") != "no"):
                    reused += 0 if new else 1
                    if kind:
                        k.define_line(m, lid, kind, mat, sec, sec2)
                    made.append(lid)
                    ctx.created["l"].append(lid)
            if kv.get("release"):
                k.releases(m, made[-1], start=kv["release"], end=kv["release"])
        _post_line_opts(ctx, made, kv)
        return "%s %s%s" % (word, ranges(made, "l"), " (%d existing line(s) reused)" % reused if reused else "")

    if word in SURFACES:
        _only(kv, word, ("t", "mat", "@"))
        t = kv.get("t") or ctx.default.get("t")
        if not t:
            raise NxError("%s needs t=<thickness>" % word, "t in the current units (default m): t=0.2")
        thick = float(t) * ctx.unit
        mat = ctx.mat(kv.get("mat"))
        made = []
        lids = handles(toks, "l")
        if lids:
            made.append(k.domain(m, lids, word, thick, mat))
        else:
            P = pts(ctx, toks, kv)
            if len(P) < 3:
                raise NxError("%s needs 3+ corner points (or contour line handles)" % word)
            offs = repeats(kv, ctx.unit)
            _bulk_nodes(ctx, P, offs)
            for off in offs:
                ns = [node_of(ctx, p, off) for p in P]
                edge = [lid for i in range(len(ns)) for lid, _ in k.chain(m, ctx.ni, ns[i], ns[(i + 1) % len(ns)])]
                made.append(k.domain(m, edge, word, thick, mat))
        ctx.created["d"] += made
        return "%s %s" % (word, ranges(made, "d"))

    if word == "hole":
        _only(kv, word, ())
        did = handles(toks[:1], "d")
        if not did:
            raise NxError("hole d<N> P P P …")
        P = pts(ctx, toks[1:], kv)
        ns = [node_of(ctx, p) for p in P]
        edge = [lid for i in range(len(ns)) for lid, _ in k.chain(m, ctx.ni, ns[i], ns[(i + 1) % len(ns)])]
        k.check(m.Domains.Item[did[0]].AddHole(edge), "hole in d%d" % did[0])
        return "hole in d%d" % did[0]

    if word == "support":
        for key in ("x", "y", "z"):            # 'support z=0 fixed': the plane value is one number, the rest are words
            if key in kv:
                parts = kv[key].split()
                kv[key] = parts[0]
                toks += parts[1:]
        spec = kv.get("k")
        if not spec and toks and re.fullmatch(r"[a-z][a-z\-]*", toks[-1].lower()) and not re.fullmatch(r"[nl]\d+(-[nl]?\d+)?", toks[-1]):
            spec = toks.pop()
        spec = spec or "fixed"
        _only(kv, word, ("k", "x", "y", "z"))
        k.stiffness(spec)                                   # validate before anything is created
        targets = toks
        out = []
        lsup = check_ids(m, "l", handles([t for t in targets if _is(t, "l")], "l") or [])
        nodes = _select_nodes(ctx, [t for t in targets if not _is(t, "l")], kv)
        for n in nodes:
            out.append("ns%d" % k.nodal_support(m, n, spec))
        if lsup:
            snap = Snapshot(m, loads=False)
            for lid in lsup:
                doms = [d for d in range(1, len(snap.domains)) if lid in snap.domains[d]["lines"]]
                out.append("ls%d" % k.line_support(m, lid, spec, doms))
        if not out:
            raise NxError("support: no node/line selected", "support n1 n4 fixed · support 0,0,0 6,0,0 pinned · support z=0 fixed · support l3 pinned")
        return "%s %s ×%d" % (spec, " ".join(out[:6]) + (" …" if len(out) > 6 else ""), len(out))

    if word == "panel":
        # panel l1-l4: a two-way load panel on a closed loop of lines; loads go on it with 'load Q p1 pz=-5'
        lids = handles(toks, "l")
        if not lids or kv:
            raise NxError("panel l1-l4  (a closed loop of lines; then: load Q p1 pz=-5)",
                          "a load panel has no stiffness: it hands area loads to the members along its edges")
        check_ids(m, "l", lids)
        pid = k.load_panel(m, lids)
        return "load panel p%d on %s (load Q p%d pz=…)" % (pid, ranges(lids, "l"), pid)

    if word == "rigid":
        lids = handles(toks, "l")
        if not lids or kv:
            raise NxError("rigid l3 [l4 …]  (the lines' nodes move together as one rigid body)")
        check_ids(m, "l", lids)
        return "rigid body #%d on %s" % (k.rigid_body(m, lids), ranges(lids, "l"))

    if word == "release":
        lids = handles(toks, "l")
        if not lids:
            raise NxError("release l3 l4 start=hinge end=hinge (or both=hinge)")
        check_ids(m, "l", lids)
        _only(kv, word, ("start", "end", "both"))
        b = kv.get("both")
        if not (kv.get("start") or kv.get("end") or b):
            raise NxError("release: give start=, end= or both=", "release l3 both=hinge · start=free:yy,zz · end=rigid")
        for spec in (kv.get("start", b), kv.get("end", b)):
            if spec:
                k.release_dofs(spec)
        for lid in lids:
            k.releases(m, lid, start=kv.get("start", b), end=kv.get("end", b))
        return "released %s" % ranges(lids, "l")

    if word == "case":
        if not toks:
            raise NxError("case <name> [self] [group=<load group>]")
        _only(kv, word, ("group",))
        if kv.get("group"):
            ctx.case_groups[toks[0]] = kv["group"]
        cid, new = k.load_case(m, toks[0], group=ctx.case_group(toks[0]))
        extra = ""
        if len(toks) > 1 and toks[1].lower() in ("self", "selfweight", "sw"):
            extra = ", self-weight on %d element(s)" % k.self_weight(m, cid)
        return "case %s #%d%s%s" % (toks[0], cid, "" if new else " (existing)", extra)

    if word == "load":
        if len(toks) < 2:
            raise NxError("load <case> <targets> fz=… | qz=… | pz=… | dt=… | self")
        FORCE, LINE, AREA = ("fx", "fy", "fz", "mx", "my", "mz"), ("qx", "qy", "qz"), ("px", "py", "pz")
        _only(kv, word, FORCE + LINE + AREA + ("sys", "at", "from", "to", "dt"))
        flags, targets = set(), []
        for key, val in list(kv.items()):                 # 'qz=-2 local': a flag after the last value
            parts = val.split()
            if len(parts) > 1:
                extra = [x.lower() for x in parts[1:]]
                if any(x not in LOAD_FLAGS for x in extra):
                    raise NxError("load: '%s' after %s= not understood" % (" ".join(parts[1:]), key),
                                  "flags: %s · load Q l1 local qz=-2" % " ".join(LOAD_FLAGS))
                flags.update(extra)
                kv[key] = parts[0]
        for t in toks[1:]:
            (flags.add(t.lower()) if t.lower() in LOAD_FLAGS else targets.append(t))
        cid, _ = k.load_case(m, toks[0], group=ctx.case_group(toks[0]))
        if targets == ["self"]:
            return "self-weight on %d element(s)" % k.self_weight(m, cid)
        v = lambda key: float(kv.get(key, 0) or 0)
        local = "local" in flags or kv.get("sys", "").lower().startswith("l")
        projected = "projected" in flags
        panels = [int(t[1:]) for t in targets if re.fullmatch(r"p\d+", t)]      # load panels (word 'panel')
        targets = [t for t in targets if not re.fullmatch(r"p\d+", t)]
        n_l = check_ids(m, "l", handles([t for t in targets if _is(t, "l")], "l") or [])
        n_d = check_ids(m, "d", handles([t for t in targets if _is(t, "d")], "d") or [])
        n_n = _select_nodes(ctx, [t for t in targets if not _is(t, "l") and not _is(t, "d")], {})
        on_member = "at" in kv                              # point load ON a member, at a position along it
        span = "from" in kv or "to" in kv or any(".." in kv.get(x, "") for x in LINE)   # partial / trapezoidal
        if "dt" in kv:                                      # temperature change of members
            if n_n or n_d or not n_l or len(kv) > 1:
                raise NxError("load dt= is a uniform temperature change of members (lines), alone on its line",
                              "load T l3 l4 dt=20  (°C; + = warmer)")
            for lid in n_l:
                k.beam_thermal(m, cid, lid, v("dt"))
            return "%d temperature load(s) in %s" % (len(n_l), toks[0])
        if on_member and (n_n or n_d or not n_l):
            raise NxError("load at= places a point load on members: give line handles lN only",
                          "load Q l3 fz=-10 at=0.5 (ratio of the length) · at=2m (from the start node)")
        if (on_member or span) and projected:
            raise NxError("load: 'projected' is for uniform full-length line loads only")
        for got, keys, what in ((n_n, FORCE, "nodal loads take fx fy fz mx my mz [kN, kNm]"),
                                (n_l, FORCE if on_member else LINE,
                                 "point loads on members (at=) take fx fy fz mx my mz [kN, kNm]" if on_member
                                 else "line loads on lN take qx qy qz [kN/m]"),
                                (n_d, LINE + AREA, "area loads on dN take px py pz [kN/m2]")):
            if got and not any(x in kv for x in keys):
                raise NxError("load: no value for these targets: " + what)
        if n_n and projected:
            raise NxError("load: 'projected' applies to line and area loads, not nodal loads")
        cnt = 0
        for n in n_n:
            k.nodal_force(m, cid, n, (v("fx"), v("fy"), v("fz"), v("mx"), v("my"), v("mz")))
            cnt += 1
        for lid in n_l:
            if on_member:
                L = float(m.Lines.Item[lid].Length)
                k.beam_point(m, cid, lid, (v("fx"), v("fy"), v("fz"), v("mx"), v("my"), v("mz")), _pos(kv["at"], L, "at"), local)
            elif span:
                L = float(m.Lines.Item[lid].Length)
                a_, b_ = _pos(kv.get("from", "0"), L, "from"), _pos(kv.get("to", "1"), L, "to")
                if b_ - a_ <= 1e-9:
                    raise NxError("load: to= must be after from= (got %s .. %s m of %s m)" % (num(a_), num(b_), num(L)))
                q1, q2 = zip(*[_two(kv.get(x, "0"), x) for x in LINE])
                k.beam_load(m, cid, lid, q1, local, False, a_, b_, q2)
            else:
                k.beam_load(m, cid, lid, (v("qx"), v("qy"), v("qz")), local, projected)
            cnt += 1
        for did in n_d:
            q = (v("px") or v("qx"), v("py") or v("qy"), v("pz") or v("qz"))
            k.area_load(m, cid, did, q, local, projected)
            cnt += 1
        if panels and (on_member or span or not any(x in kv for x in AREA)):
            raise NxError("load on a load panel takes px py pz [kN/m2] only", "load Q p1 pz=-5")
        for pid in panels:
            if not 0 < pid <= m.LoadPanels.Count:
                raise NxError("load panel p%d does not exist (%d load panels)" % (pid, m.LoadPanels.Count))
            cnt += k.panel_load(m, cid, pid, (v("px"), v("py"), v("pz")), local, projected)
        if not cnt:
            raise NxError("load: no target", "nodes nN / x,y,z · lines lN (qz=kN/m) · domains dN (pz=kN/m2)")
        if (on_member or span) and n_l:     # say where positions start, so a reversed member is never a surprise
            st = ["%s from n%d" % ("l%d" % lid, k.local_start(m, lid)) for lid in n_l[:6]]
            return "%d load(s) in %s; positions measured %s%s" % (cnt, toks[0], ", ".join(st), " …" if len(n_l) > 6 else "")
        return "%d load(s) in %s" % (cnt, toks[0])

    if word == "group":
        # group SNOW incidental psi0=0.5 psi1=0.2 psi2=0 gamma=1.5 [exclusive]
        if not toks:
            raise NxError("group <name> <type> [psi0= psi1= psi2= gamma= gamma_inf=] [exclusive]",
                          "types: " + " ".join(k.GROUP_TYPES))
        _only(kv, word, ("psi0", "psi1", "psi2", "gamma", "gamma_inf"))
        words = [t.lower() for t in toks[1:]]
        typ = next((w for w in words if w in k.GROUP_TYPES), None)
        bad = [w for w in words if w not in k.GROUP_TYPES and w not in ("exclusive", "additive")]
        if not typ or bad:
            raise NxError("group: type missing or '%s' not understood" % " ".join(bad), "types: " + " ".join(k.GROUP_TYPES))
        try:
            fac = {x: float(y) for x, y in kv.items()}
        except ValueError:
            raise NxError("group: psi0= psi1= psi2= gamma= gamma_inf= take numbers")
        gid, new = k.load_group(m, toks[0], typ, "exclusive" in words, fac)
        ctx.groups[toks[0]] = gid
        return "group %s #%d (%s%s)%s" % (toks[0], gid, typ, ", exclusive" if "exclusive" in words else "",
                                         "" if new else " (existing: factors updated)")

    if word == "combo" and toks[:1] == ["auto"] and "=" not in rest:
        bad = [t for t in toks[1:] if t.lower() not in k.AUTO_COMBO]
        if bad:
            raise NxError("combo auto: '%s' unknown" % " ".join(bad), "combo auto [uls sls freq quasi uls_ab] (default: uls sls freq quasi; uls_ab = EN 1990 6.10a/b)")
        n = k.auto_combinations(m, [t.lower() for t in toks[1:]] or ["uls", "sls", "freq", "quasi"])
        return "AxisVM generated %d combination(s) from the load groups (design code of the model)" % n

    if word == "combo":
        mm = re.fullmatch(r"\s*(\S+)(?:\s+(\w+))?\s*=\s*(.+)", rest)
        if not mm:
            raise NxError("combo <name> [uls|sls|quasi|freq|other] = 1.35 G + 1.5 Q")
        name, kind, expr = mm.group(1), mm.group(2) or ("uls" if "uls" in mm.group(1).lower() else "sls" if "sls" in mm.group(1).lower() else "other"), mm.group(3)
        f, ids = [], []
        for term in re.split(r"\s*\+\s*", expr.strip()):
            tt = term.split()
            fac, cname = (float(tt[0]), " ".join(tt[1:])) if len(tt) > 1 else (1.0, tt[0])
            cid, _ = k.load_case(m, cname, create=False)
            f.append(fac)
            ids.append(cid)
        i = k.combination(m, name, f, ids, kind)
        return "combo %s #%d (%s)" % (name, i, kind)

    if word == "delete":
        _handles_only(toks, word)
        ls_ = check_ids(m, "l", handles([t for t in toks if t.startswith("l")], "l") or [])
        ds = check_ids(m, "d", handles([t for t in toks if t.startswith("d")], "d") or [])
        ns = check_ids(m, "n", handles([t for t in toks if t.startswith("n")], "n") or [])
        for did in sorted(ds, reverse=True):
            k.check(m.Domains.Delete(did), "delete d%d" % did)
        for lid in sorted(ls_, reverse=True):
            k.check(m.Lines.Delete(lid), "delete l%d" % lid)
        for n in sorted(ns, reverse=True):
            k.check(m.Nodes.Delete(n), "delete n%d" % n)
        ctx.reset_nodes()
        return "deleted %d item(s); AxisVM renumbered the rest" % (len(ls_) + len(ds) + len(ns))

    if word == "set":
        lids = handles([t for t in toks if t.startswith("l")], "l") or []
        if not lids:
            raise NxError("set l3 l4 sec=IPE 330 [mat=…] [type=beam|rib|truss]")
        _handles_only(toks, word)
        check_ids(m, "l", lids)
        _only(kv, word, ("sec", "mat", "type", "axis"))
        if not kv:
            raise NxError("set: nothing to change", "set l3 sec=IPE 330 · mat=S 355 · type=beam|rib|truss · axis=y")
        if kv.get("type") and kv["type"] not in ("beam", "rib", "truss"):
            raise NxError("set: type=%s unknown" % kv["type"], "type=beam|rib|truss")
        snap = Snapshot(m, loads=False)
        for lid in lids:
            L = snap.lines[lid]
            kind = kv.get("type") or (L["type"] if L["type"] in ("beam", "rib", "truss") else "beam")
            mat = ctx.mat(kv["mat"]) if kv.get("mat") else L["mat"]
            sec = ctx.sec(kv["sec"]) if kv.get("sec") else L["sec"]
            if kv.get("sec") or kv.get("mat") or kv.get("type"):
                k.define_line(m, lid, kind, mat, sec)
        _post_line_opts(ctx, lids, {"axis": kv.get("axis")})
        return "set %s" % ranges(lids, "l")

    if word == "select":
        _handles_only(toks, word)
        a = conn.ax()
        m.SelectAll(a.lbFalse)
        for pre, coll in (("l", m.Lines), ("d", m.Domains), ("n", m.Nodes)):
            for i in handles([t for t in toks if t.startswith(pre)], pre) or []:
                coll.Selected[i] = a.lbTrue
        m.Refresh()
        return "selected in AxisVM"

    if word == "intersect":
        if toks and not all(_is(t, "l") for t in toks):
            raise NxError("intersect takes line handles only", "intersect · intersect l1 l2 l5")
        lids = check_ids(m, "l", handles(toks, "l")) if toks else list(range(1, m.Lines.Count + 1))
        k.check(m.Lines.CrossLines(lids), "intersect lines")
        ctx.reset_nodes()
        return "intersected %d line(s)" % len(lids)

    if word == "arc":
        # arc 0,0,0 3,0,1.2 6,0,0 [sec= mat= type=beam|rib|truss|line]: a true circle arc from the first point through the
        # second to the third (one AxisVM line, not segments)
        _only(kv, word, ("sec", "mat", "type"))
        kind = ELEMENTS.get(kv.get("type", "beam"), "?")
        if kind == "?":
            raise NxError("arc: type=%s unknown" % kv["type"], "type=beam (default) | rib | truss | line")
        P = pts(ctx, toks, kv)
        if len(P) != 3 or not all(isinstance(p, tuple) for p in P):
            raise NxError("arc needs three points x,y,z: start, a point on the arc, end", "arc 0,0,0 3,0,1.2 6,0,0 sec=IPE 300")
        if k.arc_data(*P) is None:                       # before anything is created
            raise NxError("arc: the three points are on one straight line", "the middle point must lie ON the arc, off the chord")
        mat = ctx.mat(kv.get("mat")) if kind else 0
        sec = ctx.sec(kv.get("sec")) if kind else 0
        a_, b_ = node_of(ctx, P[0]), node_of(ctx, P[2])
        lid = k.arc(m, a_, b_, P[0], P[1], P[2], ctx.tol)
        if kind:
            k.define_line(m, lid, kind, mat, sec)
        ctx.created["l"].append(lid)
        c, _, sweep = k.arc_data(P[0], P[1], P[2])
        R = sum((x - y) ** 2 for x, y in zip(P[0], c)) ** 0.5
        return "arc l%d (%s, R=%s m, %s deg)" % (lid, kind or "line", num(R, 3), num(math.degrees(sweep), 1))

    if word in ("move", "copy", "mirror"):
        return _transform(ctx, word, toks, kv)

    if word == "design":
        # design steel l1-l4 [ky=1 kz=0.7] [braced]   · design timber l5 [braced]
        kind = (toks[:1] or [""])[0].lower()
        if kind not in ("steel", "timber"):
            raise NxError("design steel|timber <lines> [ky= kz=] [braced]",
                          "design steel l1-l4 · design timber l5 braced (cross-section checks only) · ky/kz: buckling length factors")
        _only(kv, word, ("ky", "kz"))
        rest_t = [t for t in toks[1:] if t.lower() != "braced"]
        _handles_only(rest_t, word)
        lids = check_ids(m, "l", handles(rest_t, "l") or [])
        if not lids:
            raise NxError("design: give the member lines (l1 l2 l4-l9)")
        snap = Snapshot(m, loads=False)
        bad = [lid for lid in lids if snap.lines[lid]["type"] not in ("beam", "rib")]
        if bad:
            raise NxError("design: %s are not beams (%s)" % (ranges(bad, "l"), snap.lines[bad[0]]["type"]),
                          "steel and timber design members are beams; define them first: beam l3")
        try:
            ky, kz = float(kv.get("ky", 1)), float(kv.get("kz", 1))
        except ValueError:
            raise NxError("design: ky= kz= take numbers (buckling length / member length)")
        braced = any(t.lower() == "braced" for t in toks[1:])
        fn = k.steel_design if kind == "steel" else k.timber_design
        ids = fn(m, lids, ky, kz, braced)
        return "%s design member(s) on %s (%s)%s; utilisation after analysis: query {scope:'results', kind:'design'}" % (
            kind, ranges(lids, "l"), "cross-section only" if braced else "with buckling, ky=%s kz=%s" % (num(ky), num(kz)),
            "" if len(ids) == len(lids) else " — %d made" % len(ids))

    raise NxError("unknown action '%s'" % word,
                  "units tol use mat sec beam column rib truss line plate slab shell wall membrane hole support release case load combo group delete set select intersect design arc move copy mirror panel rigid")


SURF_KIND = {"plate": "plate", "shell": "shell", "membrane": "membrane", "membrane-strain": "membrane_strain"}


def _transform(ctx, word, toks, kv):
    """move / copy / mirror of members and surfaces (AxisVM's COM API has no transform, so the geometry is rebuilt):
         move l1 l2 d3 n7 dx=0 dy=0 dz=0.5     the nodes move; members attached to them stretch (arcs move whole)
         copy l1-l4 d1 dx=6 [n=3]              n copies, each dx/dy/dz further; type, section, material, thickness kept
         mirror l1-l4 d1 x=6                   a mirrored copy about the plane x=6 (or y=…, z=…)
       Copies carry geometry and element properties only: supports, loads, releases and local axes are not copied."""
    m = ctx.m
    _handles_only(toks, word)
    _only(kv, word, ("dx", "dy", "dz", "n") if word != "mirror" else ("x", "y", "z"))
    lids = check_ids(m, "l", handles([t for t in toks if _is(t, "l")], "l") or [])
    dids = check_ids(m, "d", handles([t for t in toks if _is(t, "d")], "d") or [])
    nids = check_ids(m, "n", handles([t for t in toks if _is(t, "n")], "n") or []) if word == "move" else []
    if word != "move" and any(_is(t, "n") for t in toks):
        raise NxError("%s takes lines lN and domains dN (nodes come with them)" % word)
    if not (lids or dids or nids):
        raise NxError("%s: give the elements (l1 l2 d1%s)" % (word, " n5" if word == "move" else ""),
                      "move l1 dz=0.5 · copy l1-l4 d1 dx=6 n=3 · mirror l1-l4 x=6")
    snap = Snapshot(m, loads=False)
    try:
        if word == "mirror":
            if len(kv) != 1:
                raise ValueError
            ax_, c = next(iter(kv.items()))
            i_, c = "xyz".index(ax_), float(c) * ctx.unit
            Ts = [lambda p, i_=i_, c=c: tuple(2 * c - v if j == i_ else v for j, v in enumerate(p))]
        else:
            d = [float(kv.get(x, 0) or 0) * ctx.unit for x in ("dx", "dy", "dz")]
            if not any(d):
                raise NxError("%s: give dx=, dy= and/or dz= (m)" % word)
            n = int(kv.get("n", 1))
            if word == "move" and "n" in kv or n < 1 or n > 100:
                raise NxError("n= (copies) is for copy only, 1..100")
            Ts = [lambda p, k_=k_: tuple(v + d[j] * k_ for j, v in enumerate(p)) for k_ in range(1, n + 1)]
    except ValueError:
        raise NxError("%s: numbers expected" % word, "mirror l1 x=6 (one plane) · copy l1 dx=6 n=2 · move l1 dz=0.5")
    if word == "move":
        nodes = set(nids)
        for lid in lids:
            nodes |= {snap.lines[lid]["n1"], snap.lines[lid]["n2"]}
        for did in dids:
            for lid in snap.domains[did]["lines"]:
                nodes |= {snap.lines[lid]["n1"], snap.lines[lid]["n2"]}
        arcs = [i for i in range(1, len(snap.lines)) if snap.lines[i]["geom"] == 1 and
                ({snap.lines[i]["n1"], snap.lines[i]["n2"]} & nodes)]
        half = [i for i in arcs if not {snap.lines[i]["n1"], snap.lines[i]["n2"]} <= nodes]
        if half:
            raise NxError("move would bend arc(s) %s (only one end moves)" % ranges(half, "l"), "move the whole arc: add it to the targets")
        geo = {}
        for i in arcs:
            g = m.Lines.Item[i].GetGeomData(conn.ax().RLineGeomData())
            geo[i] = g[0] if isinstance(g, (tuple, list)) else g
        T = Ts[0]
        ns = sorted(nodes)
        k.check(m.Nodes.BulkSetNodeCoord(ns, [k.rec("RPoint3d", x=q[0], y=q[1], z=q[2]) for q in (T(snap.nodes[i]) for i in ns)]),
                "move nodes")
        for i, g in geo.items():
            ca = g.CircleArc
            c = T((ca.Center.x, ca.Center.y, ca.Center.z))
            ca.Center = k.rec("RPoint3d", x=c[0], y=c[1], z=c[2])
            g.CircleArc = ca
            m.Lines.Item[i].SetGeomData(g)
        ctx.reset_nodes()
        return "moved %d node(s)%s; attached members follow" % (len(ns), " and %d arc(s)" % len(arcs) if arcs else "")
    # copy / mirror
    allL = list(dict.fromkeys(lids + [l_ for did in dids for l_ in snap.domains[did]["lines"]]))
    made_l, made_d = [], []
    for T in Ts:
        new = {}
        for lid in allL:
            L = snap.lines[lid]
            p1, p2 = snap.nodes[L["n1"]], snap.nodes[L["n2"]]
            a_, b_ = node_of(ctx, T(p1)), node_of(ctx, T(p2))
            if L["geom"] == 1:
                new[lid] = k.arc(m, a_, b_, T(p1), T(k.line_mid(m, lid)), T(p2), ctx.tol)
            elif L["geom"] == 0:
                new[lid] = k.line_between(m, a_, b_)[0]
            else:
                raise NxError("l%d is an ellipse arc: %s supports straight lines and circle arcs" % (lid, word))
            if L["type"] in ("beam", "rib", "truss"):
                k.define_line(m, new[lid], L["type"], L["mat"], L["sec"], L["sec2"] or None)
            made_l.append(new[lid])
        for did in dids:
            D = snap.domains[did]
            made_d.append(k.domain(m, [new[l_] for l_ in D["lines"]], SURF_KIND.get(D["type"], "shell"), D["t"], D["mat"]))
    ctx.created["l"] += made_l
    ctx.created["d"] += made_d
    return "%s: %s%s%s (geometry and element properties; supports, loads, releases not copied)" % (
        "mirrored" if word == "mirror" else "%d cop%s" % (len(Ts), "y" if len(Ts) == 1 else "ies"),
        ranges(made_l, "l") if made_l else "", " " if made_l and made_d else "", ranges(made_d, "d") if made_d else "")


def _pos(v, L, what):
    """Position along a member from the start of its local x (the first point it was drawn from; the reply names that
    node): a ratio 0..1 of the length, or a length with m: '2.4m'."""
    t = str(v).strip().lower()
    try:
        x = float(t[:-1]) if t.endswith("m") else float(t) * L
    except ValueError:
        raise NxError("%s=%s: a ratio 0..1 of the length, or a length like 2.4m" % (what, v))
    if x < -1e-9 or x > L + 1e-9:
        raise NxError("%s=%s is outside the member (length %s m)" % (what, v, num(L)))
    return min(max(x, 0.0), L)


def _two(v, what):
    """'-5' -> (-5, -5) · '-2..-6' -> (-2, -6): a trapezoidal intensity from 'from' to 'to'."""
    t = str(v).strip()
    try:
        if ".." in t:
            a, b = t.split("..", 1)
            return float(a), float(b)
        return float(t), float(t)
    except ValueError:
        raise NxError("%s=%s: a number, or start..end for a trapezoid (qz=-2..-6)" % (what, v))


def _post_line_opts(ctx, lids, kv):
    if kv.get("axis"):
        d = k.parse_axis(kv["axis"])
        for lid in lids:
            k.check_axis(ctx.m, lid, d)
        ref = k.reference_vector(ctx.m, d)
        for lid in lids:
            ctx.m.Lines.Item[lid].Reference = ref
    if kv.get("start") or kv.get("end"):
        for lid in lids:
            k.releases(ctx.m, lid, start=kv.get("start"), end=kv.get("end"))


def _handles_only(toks, word):
    bad = [t for t in toks if not (_is(t, "l") or _is(t, "d") or _is(t, "n"))]
    if bad:
        raise NxError("%s: '%s' is not a handle" % (word, " ".join(bad)), "handles: l3 d1 n5 l4-l9")


LOAD_FLAGS = ("local", "global", "projected")


def _select_nodes(ctx, toks, kv):
    """Node targets: nN handles, x,y,z points (existing or new node), 'z=0' / 'x=…' plane selectors."""
    out = []
    for t in toks:
        if not (_is(t, "n") or re.fullmatch(r"[xyz]=[-\d.]+", t) or "," in t):
            raise NxError("'%s' is not a target here" % t, "nodes n5 n1-n4 · points x,y,z · planes z=0 · lines l3 · domains d1")
    for t in toks:
        if _is(t, "n"):
            out += check_ids(ctx.m, "n", handles([t], "n"))
        elif re.fullmatch(r"[xyz]=[-\d.]+", t):
            ax_, v = t.split("=")
            v = float(v) * ctx.unit
            snap = Snapshot(ctx.m, loads=False)
            j = "xyz".index(ax_)
            out += [i for i in range(1, len(snap.nodes)) if abs(snap.nodes[i][j] - v) <= ctx.tol]
        elif "," in t:
            out.append(node_of(ctx, pts(ctx, [t], {})[0]))
    for key in ("x", "y", "z"):
        if key in kv and re.fullmatch(r"[-\d.]+", kv[key]):
            snap = Snapshot(ctx.m, loads=False)
            j = "xyz".index(key)
            out += [i for i in range(1, len(snap.nodes)) if abs(snap.nodes[i][j] - float(kv[key]) * ctx.unit) <= ctx.tol]
    return list(dict.fromkeys(out))


# ------------------------------------------------------------------ import / export / mesh / analysis
def do_import(s, path, opt, r):
    path = os.path.abspath(path)
    if not os.path.exists(path):
        raise NxError("file not found: " + path)
    m = s.model
    a = conn.ax()
    ext = os.path.splitext(path)[1].lower()
    add = a.fimAdd if opt.get("mode", "add") == "add" else a.fimOverwrite
    if ext == ".json":
        if not s.host:
            raise NxError("the Rhino import runs inside the NextraAxisVM add-on; this AxisVM has none", "run Setup.bat, restart AxisVM")
        import json
        res = s.host.call("RhinoImport", path, json.dumps(opt))
        d = json.loads(res)
        if not d.get("ok"):
            raise NxError("Rhino import failed: %s" % d.get("error"))
        c = d["created"]
        r.line("Rhino import (%s): read %s → created %s" % (d["units"], d["read"], ", ".join("%s %d" % kv for kv in c.items() if kv[1])))
        if d.get("attribute_errors"):
            r.line("attribute problems: %d" % d["attribute_errors"])
        for n in d.get("notes", [])[:25]:
            r.line("  note: " + n)
        if len(d.get("notes", [])) > 25:
            r.line("  … %d more notes" % (len(d["notes"]) - 25))
        return
    if ext == ".dxf":
        p = a.RDXFimportParameters()
        p.CoordinateUnit = getattr(a, "lu_" + opt.get("unit", "m"))
        p.MaxDeviation = float(opt.get("max_deviation", 0.01))
        p.GeometryCheckTolerance = float(opt.get("tolerance", 0.001))
        p.CoordinateScaleFactor = float(opt.get("scale", 1.0))
        p.ImportAs = a.fiaBackgroundLayer if opt.get("as") == "background" else a.fiaActualNodes
        p.ImportMode = add
        p.BasePlane = {"xy": a.fipPlaneXY, "xz": a.fipPlaneXZ, "yz": a.fipPlaneYZ}.get(opt.get("plane", "xy"), a.fipPlaneXY)
        p.VisibleLayersOnly = a.lbFalse
        p.ImportHatch = a.lbFalse
        p.ActivateDXFonAllDrawings = a.lbFalse
        rc = m.ImportDXF(path, p)
    elif ext == ".ifc":
        p = a.RIFCimportParameters()
        p.ImportMode = add
        p.ImportMethod = a.iimArchitecturalModelObjects if opt.get("method") == "architectural" else a.iimStaticModel
        p.MaxDeviation = float(opt.get("max_deviation", 0.01))
        p.ByAngle = float(opt.get("by_angle", 10))
        p.JoinIfObjectsAreCloserThan = float(opt.get("join", 0.05))
        p.ImportAs = a.fiaBackgroundLayer if opt.get("as") == "background" else a.fiaActualNodes
        rc = m.ImportIFC(path, p)
    elif ext == ".axs":
        p = a.RAXSimportParameters()
        off = opt.get("place", [0, 0, 0])
        p.Place = k.rec("RPoint3d", x=off[0], y=off[1], z=off[2])
        p.CheckTolerance = float(opt.get("tolerance", 0.001))
        p.MergeLoadCases = a.lbTrue
        p.UserInteraction = a.lbFalse
        p.IgnoreDesignCode = a.lbTrue
        p.MergeLayers = a.lbTrue
        rc = m.ImportAXS(path, p)
    elif ext == ".pdf":
        p = a.RPDFimportParameters()
        p.PageNumber = int(opt.get("page", 1))
        p.MaxDeviation = float(opt.get("max_deviation", 0.01))
        p.GeometryCheckTolerance = float(opt.get("tolerance", 0.001))
        p.Scale = float(opt.get("scale", 1.0))
        p.ImportAs = a.fiaBackgroundLayer if opt.get("as", "background") == "background" else a.fiaActualNodes
        p.ImportMode = add
        p.BasePlane = a.fipPlaneXY
        rc = m.ImportPDF(path, p, opt.get("font", "Arial"))
    else:
        raise NxError("import supports .dxf .ifc .axs .pdf and Rhino AxisBridge .json", path)
    k.check(rc, "import of " + os.path.basename(path))
    r.line("imported %s" % path)


def export(s, path, r):
    path = os.path.abspath(path)
    a = conn.ax()
    m = s.model
    ext = os.path.splitext(path)[1].lower()
    if ext == ".dxf":
        rc = m.ExportToDXF(path, a.dxfR2000, a.lu_m, 1.0)
    elif ext == ".ifc":
        rc = m.ExportToIFC(path, a.ifc2x3, a.lbFalse, a.lbFalse, a.lbFalse, a.RIFCExportReinforcementParams())
    else:
        raise NxError("export supports .dxf and .ifc (save .axs with save:'path')")
    k.check(rc, "export to " + path)
    r.line("exported %s" % path)


def mesh(s, spec, r, size=None):
    """Mesh domains in ONE AxisVM call (GenerateMeshOnSelectedDomains), so neighbouring domains are meshed together
    and share the nodes on their common edges. spec 'all' | 'd1 d2' | number (size for all). One size for the call:
    the given one, else the finest default of the domains. Returns meshed ids."""
    a = conn.ax()
    m = s.model
    if isinstance(spec, (int, float)):
        size, spec = float(spec), "all"
    spec = str(spec or "all")
    mm = re.search(r"size=([\d.]+)", spec)
    if mm:
        size = float(mm.group(1))
    ids = handles([t for t in spec.split() if t.startswith("d")], "d") or list(range(1, m.Domains.Count + 1))
    if not ids:
        return []
    check_ids(m, "d", ids)
    size = float(size) if size else min(default_mesh_size(s, d) for d in ids)
    p = a.RDomainMeshParameters()
    p.MeshSize = size
    p.MeshType = a.mtAdaptive
    p.MeshGeometryType = a.mgtMixedQuadTriangle
    p.QuadMeshQuality = 5
    keep = _save_selection(m)                  # AxisVM clears the selection when it meshes; give the user's back
    try:
        m.SelectAll(a.lbFalse)
        for did in ids:
            m.Domains.Selected[did] = a.lbTrue
        res = m.Domains.GenerateMeshOnSelectedDomains(p)
    finally:
        _restore_selection(m, keep)
    done = [d for d in ids if m.Domains.Item[d].MeshExists]
    failed = [d for d in ids if d not in done]
    if failed:
        bad = [x for x in (res[-2] if isinstance(res, tuple) and len(res) > 1 and isinstance(res[-2], (list, tuple)) else ()) if x]
        r.line("mesh failed for %s%s" % (ranges(failed, "d"), ": check lines " + " ".join("l%d" % x for x in bad) +
                                         " (overlapping or unconnected; try ops 'intersect')" if bad else " (%s)" % (res,)))
    if done:
        r.line("meshed %s%s (size %s m)" % (ranges(done, "d"), " together" if len(done) > 1 else "", num(size)))
    return done


def _ids(got):
    return list(got[0] or ()) if isinstance(got, tuple) else list(got or ())


def _save_selection(m):
    """Selected domains and nodes by id, lines by their end nodes (meshing renumbers lines)."""
    sel = {"d": [], "n": [], "l": set()}
    try:
        sel["d"] = _ids(m.Domains.GetSelectedItemIds())
        sel["n"] = _ids(m.Nodes.GetSelectedNodes())
        lids = _ids(m.Lines.GetSelectedItemIds())
        if lids:
            sel["l"] = {frozenset((d.NodeId1, d.NodeId2)) for d in m.Lines.BulkGetLineData(lids)[0]}
    except Exception:
        pass
    return sel


def _restore_selection(m, sel):
    a = conn.ax()
    try:
        m.SelectAll(a.lbFalse)
        for did in sel["d"]:
            m.Domains.Selected[did] = a.lbTrue
        if sel["n"]:
            m.Nodes.BulkSelect(sel["n"], a.lbTrue)
        if sel["l"]:
            n = m.Lines.Count
            for lid, d in enumerate(m.Lines.BulkGetLineData(list(range(1, n + 1)))[0], 1):
                if frozenset((d.NodeId1, d.NodeId2)) in sel["l"]:
                    m.Lines.Selected[lid] = a.lbTrue
        m.Refresh()
    except Exception:
        pass


def default_mesh_size(s, did):
    from .core import cfg
    if cfg("mesh_size"):
        return float(cfg("mesh_size"))
    snap = STATE.get("snap_mesh") or Snapshot(s.model, loads=False)
    STATE["snap_mesh"] = snap
    area, *_ = snap.domain_info(did) if did < len(snap.domains) else (1.0,)
    return max(0.25, min(1.0, (area ** 0.5) / 8 if area else 0.5))


def _check_writable(path):
    """AxisVM writes the model and result files next to the model during analysis. An unwritable folder stops it at a
    modal 'File save error' dialog and the analysis returns only 'failed (0)', so check first."""
    if not path:
        return
    if STATE.get("new_over") == os.path.normcase(os.path.abspath(path)):
        raise NxError("this new model is still named %s, an existing file: the analysis would save over it" % path,
                      "ask the user where to save, then edit {save:'C:/…/model.axs'} and analyze again")
    folder = os.path.dirname(path)
    probe = os.path.join(folder or ".", "~nextra_write_test.tmp")
    try:
        with open(probe, "w") as f:
            f.write("x")
        os.remove(probe)
        if os.path.exists(path) and not os.access(path, os.W_OK):
            raise PermissionError(13, "the file is read-only")
    except OSError as e:
        raise NxError("AxisVM cannot write next to the model file %s (%s); the analysis would stop at a "
                      "'File save error' dialog" % (path, e.strerror or e),
                      "ask the user where to save, then edit {save:'C:/…/model.axs'} and analyze again")


EIGEN = {}          # set by run(): analysis_case, modes (edit args used only by eigen analyses)


def eigen(s, kind, r):
    """Vibration (frequencies, masses from the element self-weight) or buckling (critical load factors of a case),
    then the first results in the reply. Hand-checked: cantilever frequency and Euler load."""
    a = conn.ax()
    m = s.model
    case = EIGEN.get("analysis_case")
    if not case:
        raise NxError("%s needs analysis_case:'<load case>'" % kind,
                      "vibration: the case whose loads/self-weight give the masses · buckling: the case whose loads buckle")
    cid, _ = k.load_case(m, case, create=False)
    n = int(EIGEN.get("modes") or (6 if kind == "vibration" else 3))
    _check_writable(m.FileName)
    undo.analysed()
    ui = a.cuiNoUserInteractionWithAutoCorrectNoShow
    if kind == "vibration":
        p = k.rec("RVibration", LoadCase=cid, Iterations=50, ModeShapes=n, EigenValueConvergence=1e-10,
                  EigenVectorConvergence=1e-5, ConvertLoadsToMasses=a.lbTrue, ConcentratedMasses=a.lbTrue,
                  ElementMasses=a.lbFalse, MassComponentX=a.lbTrue, MassComponentY=a.lbTrue, MassComponentZ=a.lbTrue)
        # masses = the case's loads (self-weight in G) converted: a 3 m IPE 300 cantilever gives 10.72 / 39.89 Hz,
        # hand 10.78 / 40.1. ElementMasses on top counts the mass again (6.19 Hz), so it stays off (2026-12-03).
        rc = m.Calculation.Vibration(p, ui)
        at, unit = a.atLinearVibration, "Hz"
    else:
        p = k.rec("RBuckling", LoadCase=cid, Iterations=50, ModeShapes=n, EigenValueConvergence=1e-10,
                  EigenVectorConvergence=1e-5)
        rc = m.Calculation.Buckling(p, ui)
        at, unit = a.atBuckling, ""
    c = k.code(rc)
    if c != a.lbTrue and c != 1:
        from . import win
        dlg = win.dialogs(s.pid) if s.pid else []
        raise NxError("%s analysis failed (%s)%s" % (kind, c, "; AxisVM shows: " + "; ".join(t for t, _ in dlg) if dlg else ""),
                      "check supports (mechanism?) and that the case has loads or self-weight; query {scope:'status'}")
    R = m.Results
    vals = []
    for rcase in range(int(R.ResultCaseCount[at]), 0, -1):          # the result case of this load case, newest first
        try:
            par = (R.GetVibrationParameters if kind == "vibration" else R.GetBucklingParameters)(rcase, p)
            rec_ = par[0] if isinstance(par, (tuple, list)) else p
            if int(getattr(rec_, "LoadCase", cid)) != cid:
                continue
        except Exception:
            pass
        res = R.GetAllFrequencies(at, rcase) if kind == "vibration" else R.GetAllNcr(rcase)
        if k.code(res) and k.code(res) > 0:
            vals = [float(x) for x in res[0]][:n]
            break
    r.line("%s analysis of case %s done: %s" % (kind, case, ", ".join(
        ("mode %d %s %s" % (i, num(v, 4), unit)).strip() for i, v in enumerate(vals, 1)) or "no modes returned"))
    if kind == "buckling" and vals:
        r.line("factor < 1: the loads of %s exceed the first buckling load (Ncr = factor × load)" % case
               if min(vals) < 1 else "the loads of %s times %s reach the first buckling load" % (case, num(min(vals), 4)))
    r.line("mode shapes: view {target:'axisvm'} after selecting the result in AxisVM")


def analyze(s, kind, mesh_size, r):
    a = conn.ax()
    m = s.model
    kind = (kind or "linear").lower()
    STATE.pop("snap_mesh", None)
    unmeshed = [i for i in range(1, m.Domains.Count + 1) if not m.Domains.Item[i].MeshExists]
    if unmeshed:
        with undo.step(s, "Nextra mesh", r, quiet=True, report=False):
            mesh(s, " ".join("d%d" % i for i in unmeshed) + (" size=%s" % mesh_size if mesh_size else ""), r)
    calc = m.Calculation
    ui = a.cuiNoUserInteractionWithAutoCorrectNoShow
    if kind.startswith("lin"):
        _check_writable(m.FileName)
        undo.analysed()
        try:
            rc = calc.LinearAnalysis(ui)
        except Exception as e:
            # AxisVM 27: the first analysis after start can fail once with E_UNEXPECTED ('Catastrophic failure');
            # the same call succeeds right after (seen 1 of 2 regress runs, 2026-12-02)
            if conn.hresult(e) != -2147418113:
                raise
            time.sleep(1)
            rc = calc.LinearAnalysis(ui)
    elif kind.startswith("non"):
        raise NxError("nonlinear analysis needs parameters", "use run with model.Calculation.NonLinearAnalysis(params, %d); see query {scope:'api', filter:'RNonLinearAnalysis'}" % ui)
    elif kind.startswith(("vib", "buck")):
        return eigen(s, "vibration" if kind.startswith("vib") else "buckling", r)
    else:
        raise NxError("analyze: linear | vibration | buckling (nonlinear through run)")
    code = k.code(rc)
    if code != a.lbTrue and code != 1:
        from . import win
        dlg = win.dialogs(s.pid) if s.pid else []
        raise NxError("linear analysis failed (%s)%s" % (conn.error_name(code) if isinstance(code, int) else code,
                                                      "; AxisVM shows: " + "; ".join(t for t, _ in dlg) if dlg else ""),
                      "check supports (mechanism?), meshes, and AxisVM's messages; query {scope:'status'}")
    r.line("linear analysis done. Results: query {scope:'results', case:'…'|combo:'…'} · picture: view {target:'axisvm'}")
