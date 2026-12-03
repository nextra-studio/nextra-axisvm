"""query: text answers, cheapest first.

scope model (default)  level summary → list → detail; filter 'l3 d1 n5' 'type:beam' 'section:IPE*' 'material:S*' 'vertical'
                       'horizontal' 'sel' 'bbox:x0,y0,z0,x1,y1,z1' 'nodes' 'lines' 'domains' 'supports'
scope loads            load cases (with load counts by type), combinations with factors; filter 'case:G' lists its loads
scope results          case:'G' | combo:'ULS' (name or number); kind summary|displacements|reactions|forces|surface; filter handles
scope catalog          materials / cross-sections in the AxisVM catalog: 'IPE' 'HEB 2*' 'material C30*' 'tables'
scope api | docs | library | status | instances
"""
import math
import re

from . import conn, memory
from .comkit import code as _code
from .core import STATE, NxError, num, xyz, like, trunc, ranges
from .filters import select, dom_kind
from .modeldata import Snapshot, case_id, describe_line, describe_domain, describe_node

LOAD_TYPES = None


def run(a, r):
    scope = (a.str("scope", "model") or "model").lower()
    if scope in ("model", "axisvm", "rhino"):
        model_query(a, r)
    elif scope == "loads":
        loads_query(a, r)
    elif scope == "results":
        results_query(a, r)
    elif scope == "catalog":
        catalog_query(a, r)
    elif scope == "api":
        from . import apidocs
        f = a.str("filter") or a.str("name")
        if not f:
            raise NxError("api needs filter", "free words 'line load' · 'IAxisVMLoads.AddBeamDistributed' · 'RSurfaceAttr' · 'ELineType'")
        r.line(apidocs.search(f, a.int("limit", 12)))
    elif scope == "docs":
        memory.docs(a.str("filter") or a.str("topic"), r)
    elif scope == "context":
        r.line(memory.context(a.str("filter") or a.str("task"), a.int("max_bytes", 4000)))
    elif scope == "library":
        name = a.str("name")
        if name:
            p = memory.lib_find(name)
            r.line(p)
            r.line(open(p, encoding="utf-8").read())
        else:
            r.line("library dirs: " + "; ".join(memory.lib_dirs()))
            r.line(memory.lib_index(a.str("filter"), a.int("limit", 60)))
            r.line("run one: run {lib:'name', args:{…}} · read: query {scope:'library', name}")
    elif scope == "status":
        from .core import status
        text, imgs = status({"answer": a.str("answer"), "instance": a.str("instance")})
        r.line(text)
        r.images += imgs
    elif scope == "instances":
        cs = conn.instances()
        r.line(conn.describe(cs) if cs else "no AxisVM with the NextraAxisVM add-on is running. " + conn.not_found_message())
        b = STATE.get("bound")
        r.line("bound: %s" % (b if b else "not yet (binds automatically when exactly one instance is open)"))
    else:
        raise NxError("scope '%s' unknown" % scope, "model | loads | results | catalog | api | docs | library | status | instances")


# ------------------------------------------------------------------ model
def model_query(a, r):
    s_ = conn.get()
    m = s_.model
    level = (a.str("level") or ("list" if a.has("filter") else "summary")).lower()
    filt = a.str("filter", "") or ""
    snap = Snapshot(m, loads=(level == "summary"))
    STATE["snap"] = snap
    if level == "summary":
        summary(s_, snap, r)
        return
    nodes, lines, doms = select(snap, filt, m)
    limit, offset = a.int("limit", 60), a.int("offset", 0)
    if limit < 1 or offset < 0:
        raise NxError("limit must be ≥ 1 and offset ≥ 0")
    rows = [("n", i) for i in nodes] + [("l", i) for i in lines] + [("d", i) for i in doms]
    total = len(rows)
    if total == 0:
        r.line("nothing matches '%s'. Try query {} (summary) or filter 'type:beam' 'l3' 'section:IPE*'." % filt)
        return
    if level == "list" and total > limit and not any(t in filt for t in ("n", "l", "d")) and offset == 0 and total > 3 * limit:
        aggregate(snap, nodes, lines, doms, r)
        r.line("(%d items aggregated; narrow the filter or page with limit/offset)" % total)
        return
    for kind, i in rows[offset:offset + limit]:
        if level == "detail":
            detail(m, snap, kind, i, r)
        else:
            r.line(describe_node(snap, i) if kind == "n" else describe_line(snap, i) if kind == "l" else describe_domain(snap, i))
    if total > offset + limit:
        r.line("… %d more (offset:%d)" % (total - offset - limit, offset + limit))


def summary(s_, snap, r):
    m = s_.model
    c = snap.counts()
    try:
        modified = bool(m.Modified)
    except Exception:
        modified = False
    r.line("AxisVM pid %s · file '%s'%s · units m, kN" % (s_.pid, m.FileName or "untitled", " (unsaved changes)" if modified else ""))
    types = {}
    for L in snap.lines[1:]:
        types[L["type"]] = types.get(L["type"], 0) + 1
    dtypes = {}
    for D in snap.domains[1:]:
        dtypes[D["type"]] = dtypes.get(D["type"], 0) + 1
    if types.get("edge"):
        types["edge (mesh, hidden in lists)"] = types.pop("edge")
    r.line("nodes %d · lines %d (%s) · domains %d (%s)" % (c["nodes"], c["lines"], ", ".join("%s %d" % kv for kv in sorted(types.items())) or "-",
                                                           c["domains"], ", ".join("%s %d" % kv for kv in sorted(dtypes.items())) or "-"))
    r.line("supports: nodal %d, line %d · loads %d in %d case(s) · combinations %d" % (
        c["nodal supports"], c["line supports"], c["loads"], c["load cases"], c["combinations"]))
    if snap.mats[1:]:
        r.line("materials: " + ", ".join("%d %s" % (i, n) for i, n in enumerate(snap.mats) if n))
    if snap.secs[1:]:
        r.line("sections: " + trunc(", ".join("%d %s" % (i, n) for i, n in enumerate(snap.secs) if n), 400))
    bb = snap.bbox()
    if bb:
        r.line("extents x %s..%s y %s..%s z %s..%s m" % (num(bb[0][0]), num(bb[1][0]), num(bb[0][1]), num(bb[1][1]), num(bb[0][2]), num(bb[1][2])))
    if snap.cases[1:]:
        r.line("load cases: " + trunc(", ".join("%d %s" % (i, n) for i, n in enumerate(snap.cases) if n), 300))
    if snap.combos[1:]:
        r.line("combinations: " + trunc(", ".join("%d %s" % (i, n) for i, n in enumerate(snap.combos) if n), 300))
    state = results_state(m)
    r.line("results: " + state)
    r.line("next: query {filter:'type:beam'} (list) → level:'detail' · view {} for a picture · query {scope:'results', case:'…'}")


def results_state(m):
    a = conn.ax()
    valid = []
    try:
        for i in range(1, m.LoadCases.Count + 1):
            v = m.Results.GetResultsValid(a.atLinearStatic, i)
            if (v[0] if isinstance(v, tuple) else v) == a.lbTrue:
                valid.append(i)
    except Exception:
        pass
    if valid:
        return "linear static results valid for case(s) %s" % ranges(valid)
    return "none (run edit {analyze:'linear'})"


def aggregate(snap, nodes, lines, doms, r):
    g = {}
    for i in lines:
        L = snap.lines[i]
        key = ("l", L["type"], snap.secs[L["sec"]] if 0 < L["sec"] < len(snap.secs) else "", snap.line_info(i)[1].split(" az")[0])
        g.setdefault(key, []).append(i)
    for i in doms:
        D = snap.domains[i]
        key = ("d", D["type"], "t=%smm" % num(D["t"] * 1000, 1), dom_kind(snap, i))
        g.setdefault(key, []).append(i)
    for (k, t, extra, orient), ids in sorted(g.items(), key=lambda kv: -len(kv[1])):
        r.line("%s ×%d %s %s %s" % (trunc(ranges(ids, k), 80), len(ids), t, extra, orient))
    if nodes:
        r.line("nodes ×%d %s" % (len(nodes), trunc(ranges(nodes, "n"), 80)))


def detail(m, snap, kind, i, r):
    a = conn.ax()
    if kind == "n":
        r.line(describe_node(snap, i))
        try:
            ls = m.Nodes.GetConnectedLines(i)
            r.line("  connected lines: " + " ".join("l%d" % x for x in (ls[0] or ())))
        except Exception:
            pass
        return
    if kind == "l":
        r.line(describe_line(snap, i))
        ln = m.Lines.Item[i]
        try:
            r.line("  local x: start n%d → end n%d" % (ln.StartNode, ln.EndNode))
            for which in ("Start", "End"):
                rel = getattr(ln, "Get%sReleases" % which)()[0]
                free = [d for d in ("x", "y", "z", "xx", "yy", "zz") if getattr(rel, d).ReleaseType != a.rtRigid]
                r.line("  %s release: %s" % (which.lower(), ",".join(free) if free else "rigid"))
        except Exception:
            pass
        _loads_on(snap, ("beam", "rib", "truss"), i, r)
        return
    D = snap.domains[kind == "d" and i]
    r.line(describe_domain(snap, i))
    r.line("  contour lines: %s · nodes: %s" % (" ".join("l%d" % x for x in D["lines"]), " ".join("n%d" % x for x in D["poly"])))
    try:
        dm = m.Domains.Item[i]
        if dm.HoleCount:
            r.line("  holes: %d" % dm.HoleCount)
    except Exception:
        pass
    _loads_on(snap, ("domain",), i, r)


def _load_type_names():
    global LOAD_TYPES
    if LOAD_TYPES is None:
        from . import apidocs
        LOAD_TYPES = {v: n[2:] for n, v in dict(apidocs.index()["enums"]).get("ELoadType", [])}
    return LOAD_TYPES


def _loads_on(snap, prefixes, i, r):
    if snap.load_rows is None:
        snap.load_rows = [(snap.model.Loads.LoadType[k], snap.model.Loads.ElementId[k], snap.model.Loads.LoadCaseId[k])
                          for k in range(1, snap.model.Loads.Count + 1)]
    names = _load_type_names()
    hits = []
    for k, (t, el, lc) in enumerate(snap.load_rows, 1):
        nm = names.get(t, str(t))
        if el == i and any(nm.lower().startswith(p) for p in prefixes):
            hits.append("%s[%s]" % (nm, snap.cases[lc] if lc < len(snap.cases) else lc))
    if hits:
        r.line("  loads: " + ", ".join(hits))


# ------------------------------------------------------------------ loads
def loads_query(a, r):
    m = conn.get().model
    snap = Snapshot(m, loads=True)
    names = _load_type_names()
    filt = a.str("filter", "") or ""
    by = {}
    for k, (t, el, lc) in enumerate(snap.load_rows or [], 1):
        by.setdefault(lc, []).append((k, names.get(t, str(t)), el))
    want = None
    mm = re.search(r"case:(\S+)", filt)
    if mm:
        want = case_id(snap.cases, mm.group(1))
    for i in range(1, len(snap.cases)):
        if want and i != want:
            continue
        items = by.get(i, [])
        cnt = {}
        for _, t, _ in items:
            cnt[t] = cnt.get(t, 0) + 1
        r.line("case %d '%s': %d load(s)%s" % (i, snap.cases[i], len(items), (" — " + ", ".join("%s %d" % kv for kv in cnt.items())) if cnt else ""))
        if want:
            for k, t, el in items[: a.int("limit", 80)]:
                pre = "n" if t.startswith("Nodal") else "d" if t.startswith("Domain") else "l" if t.startswith(("Beam", "Rib", "Truss")) else "#"
                r.line("  load %d %s on %s%d" % (k, t, pre, el))
    for i in range(1, len(snap.combos)):
        try:
            f, ids, _ = m.LoadCombinations.GetCombination(i)
            terms = " + ".join("%s %s" % (num(x), snap.cases[c] if c < len(snap.cases) else c) for x, c in zip(f, ids) if x)
        except Exception:
            terms = "?"
        r.line("combo %d '%s' = %s" % (i, snap.combos[i], terms))
    if snap.load_rows is None:
        r.line("(%d loads: too many to list per case)" % snap.nloads)


# ------------------------------------------------------------------ results
def results_query(a, r):
    s_ = conn.get()
    m = s_.model
    A = conn.ax()
    snap = Snapshot(m, loads=False)
    case, combo = a.str("case"), a.str("combo")
    if (a.str("kind", "") or "").lower() == "design":
        return design_query(a, r, m, A, snap, case, combo)
    if not case and not combo:
        raise NxError("results need case:'<load case>' or combo:'<combination>'", "cases: %s · combos: %s" % (
            ", ".join(c for c in snap.cases if c), ", ".join(c for c in snap.combos if c) or "-"))
    if combo and combo.lower().startswith("envelope"):
        return envelope_query(a, r, m, A, snap, combo.lower().partition(":")[2].strip() or "all")
    if case:
        cid = case_id(snap.cases, case)
        if not cid:
            raise NxError("no load case '%s'" % case, "cases: " + ", ".join(c for c in snap.cases if c))
        label, by = "case '%s'" % snap.cases[cid], "LoadCaseId"
    else:
        cid = case_id(snap.combos, combo)
        if not cid:
            raise NxError("no combination '%s'" % combo, "combos: " + ", ".join(c for c in snap.combos if c))
        label, by = "combo '%s'" % snap.combos[cid], "LoadCombinationId"
    at = A.atLinearStatic if (a.str("analysis", "linear") or "linear").startswith("lin") else A.atNonLinearStatic
    kind = (a.str("kind", "summary") or "summary").lower()
    if kind not in RESULT_KINDS:
        raise NxError("kind '%s' unknown" % kind, "summary | displacements | reactions | forces | surface | design (envelope: combo:'envelope:uls')")
    filt = a.str("filter", "") or ""
    N, L, D = select(snap, filt) if filt else (list(range(1, len(snap.nodes))), list(range(1, len(snap.lines))), list(range(1, len(snap.domains))))
    if filt and not N and not L and not D:
        raise NxError("filter '%s' selects nothing" % filt)
    if filt and N == [] and (L or D):
        N = sorted({snap.lines[i]["n1"] for i in L} | {snap.lines[i]["n2"] for i in L} | {n for i in D for n in snap.domains[i]["poly"]})
    R = m.Results
    r.line("%s results, %s (m, kN, kNm; displacements mm)" % ("linear" if at == A.atLinearStatic else "nonlinear", label))
    ok = False
    if kind in ("summary", "displacements", "disp"):
        try:
            res = getattr(R.Displacements, "GetAllNodalDisplacementsBy" + by)(cid, 0, at, A.lbFalse)
            vals = res[0]
            if _code(res) > 0 and vals:
                ok = True
                sel = [(i, vals[i - 1]) for i in N if i - 1 < len(vals)]
                for comp in ("ex", "ey", "ez", "eR"):
                    if not sel:
                        break
                    i, v = max(sel, key=lambda t: abs(getattr(t[1], comp)))
                    r.line("  max |%s| = %s mm at n%d %s" % (comp, num(getattr(v, comp) * 1000, 2), i, xyz(snap.nodes[i], 2)))
                if kind != "summary":
                    for i, v in sel[: a.int("limit", 40)]:
                        r.line("  n%d ex %s ey %s ez %s mm" % (i, num(v.ex * 1000, 2), num(v.ey * 1000, 2), num(v.ez * 1000, 2)))
        except Exception as e:
            r.line("  displacements unavailable: %s" % conn.explain_com_error(e))
    if kind in ("summary", "reactions", "supports"):
        nodal = line = None
        rows = []
        if snap.nsup:
            try:
                res = getattr(R.Forces, "GetAllNodalSupportForcesBy" + by)(cid, 0, at)
                vals = res[0]
                if _code(res) > 0 and vals:
                    sup_node = {}
                    for n, sids in snap.nsup.items():
                        for sid in sids:
                            sup_node[sid] = n
                    nodal = [0.0] * 3
                    for sid, v in enumerate(vals, 1):
                        f = [v.Rx, v.Ry, v.Rz, v.Rxx, v.Ryy, v.Rzz]
                        nodal = [t + x for t, x in zip(nodal, f)]
                        n = sup_node.get(sid, 0)
                        if not filt or n in N:
                            rows.append((sid, n, f))
            except Exception as e:
                r.line("  nodal reactions unavailable: %s" % conn.explain_com_error(e))
        if snap.lsup:
            try:
                line = _line_support_sum(R.Forces, by, cid, at)
            except Exception as e:
                r.line("  line support reactions unavailable: %s" % conn.explain_com_error(e))
        if nodal or line:
            ok = True
            tot = [sum(x) for x in zip(nodal or [0.0] * 3, line or [0.0] * 3)]
            parts = [p for p in ("nodal %s" % num(nodal[2], 2) if nodal else "", "line %s" % num(line[2], 2) if line else "") if p]
            r.line("  reactions sum: Rx %s Ry %s Rz %s kN%s" % (num(tot[0], 2), num(tot[1], 2), num(tot[2], 2),
                                                                 " (Rz: %s)" % " + ".join(parts) if len(parts) > 1 else ""))
            try:
                if m.DomainSupports.Count:
                    r.line("  note: %d surface support(s) (elastic foundation) are not included in this sum" % m.DomainSupports.Count)
            except Exception:
                pass
            if kind != "summary" or len(rows) <= 8:
                for sid, n, f in rows[: a.int("limit", 40)]:
                    r.line("  ns%d n%d: R %s %s %s kN · M %s %s %s kNm" % (sid, n, *[num(x, 2) for x in f]))
    if kind in ("summary", "forces", "lines", "members"):
        try:
            res = getattr(R.Forces, "GetAllLineForcesBy" + by)(cid, 0, at)
            counts, forces = res[0], res[1]
            if _code(res) > 0 and counts:
                ok = True
                k = 0
                ext = {}
                for lid, c in enumerate(counts, 1):
                    seg = forces[k:k + c]
                    k += c
                    if lid in L and seg:
                        ext[lid] = {f: max((getattr(x, "lfv" + f) for x in seg), key=abs) for f in ("Nx", "Vy", "Vz", "Tx", "My", "Mz")}
                if ext:
                    for comp in ("Nx", "Vz", "My", "Mz"):
                        lid = max(ext, key=lambda i: abs(ext[i][comp]))
                        r.line("  max |%s| = %s at l%d (%s)" % (comp, num(ext[lid][comp], 2), lid, snap.lines[lid]["type"]))
                    if kind != "summary":
                        for lid in sorted(ext)[: a.int("limit", 40)]:
                            e = ext[lid]
                            r.line("  l%d extremes: N %s Vy %s Vz %s T %s My %s Mz %s" % (lid, *[num(e[f], 2) for f in ("Nx", "Vy", "Vz", "Tx", "My", "Mz")]))
        except Exception as e:
            r.line("  line forces unavailable: %s" % conn.explain_com_error(e))
    if kind in ("summary", "surface", "domains") and len(snap.domains) > 1:
        try:
            res = getattr(R.Forces, "GetAllSurfaceForcesBy" + by)(cid, 0, at)
            vals = res[0]
            if _code(res) > 0 and vals:
                ok = True
                good = [sf.sfvCenterPoint for sf in vals if _sane(sf.sfvCenterPoint)]
                bad = len(vals) - len(good)
                if bad:
                    r.line("  WARNING: AxisVM returned invalid surface forces for %d of %d elements (values like 1e31 or "
                           "1e-43); they are left out. Do not use surface results from this query for design: check "
                           "them in AxisVM (view {target:'axisvm'})" % (bad, len(vals)))
                if len(good) > bad:
                    for comp in ("Mx", "My", "Nx", "Ny", "Vxz", "Vyz"):
                        v = max((getattr(c, "sfv" + comp) for c in good), key=abs)
                        r.line("  surface max |%s| = %s (element centres)" % (comp, num(v, 2)))
        except Exception as e:
            r.line("  surface forces unavailable: %s" % conn.explain_com_error(e))
    if not ok:
        r.line("no results for %s. Run edit {analyze:'linear'} first (results are lost after model changes)." % label)


DESIGN = (("steel", "SteelDesignMembers", "SteelDesignResults"), ("timber", "TimberDesignMembers", "TimberDesignResults"))


def design_query(a, r, m, A, snap, case, combo):
    """Steel (EN 1993) and timber (EN 1995) utilisation of the design members (edit: design steel|timber l…): the
    largest ratio of each member over a case, a combination, or by default every ULS combination (else every case),
    with the governing one. Same API on X8 and 27 (GetEfficiencyAndCombinationBy…). Verified 2026-12-03: braced IPE 300
    S 235, 6 m, 10 kN/m -> 0.3047 = M / (Wpl fy)."""
    at = A.atLinearStatic
    if case:
        cid = case_id(snap.cases, case)
        if not cid:
            raise NxError("no load case '%s'" % case, "cases: " + ", ".join(c for c in snap.cases if c))
        over, label = [("LoadCaseId", cid, snap.cases[cid])], "case '%s'" % snap.cases[cid]
    elif combo and not combo.lower().startswith("envelope"):
        cid = case_id(snap.combos, combo)
        if not cid:
            raise NxError("no combination '%s'" % combo, "combos: " + ", ".join(c for c in snap.combos if c))
        over, label = [("LoadCombinationId", cid, snap.combos[cid])], "combo '%s'" % snap.combos[cid]
    else:
        which = (combo or "envelope:uls").lower().partition(":")[2].strip() or "uls"
        if which not in ENV_TYPES:
            raise NxError("envelope kind '%s' unknown" % which, "combo:'envelope:uls' | 'envelope:sls'")
        over = []
        for i in range(1, len(snap.combos)):
            try:
                t = int(m.LoadCombinations.CombinationType[i])
            except Exception:
                t = 0
            if ENV_TYPES[which](t):
                over.append(("LoadCombinationId", i, snap.combos[i]))
        label = "%d %s combination(s)" % (len(over), which.upper())
        if not over:
            over = [("LoadCaseId", i, snap.cases[i]) for i in range(1, len(snap.cases)) if snap.cases[i]]
            label = "every load case (no %s combinations)" % which.upper()
    filt = a.str("filter", "") or ""
    keep = set(select(snap, filt)[1]) if filt else None
    any_members = False
    for kind, members, results in DESIGN:
        try:
            M = getattr(m, members)
            n = int(M.Count)
        except Exception:
            continue
        if not n:
            continue
        any_members = True
        R = getattr(m.Results, results)
        rows, missing = [], 0
        for mid in range(1, n + 1):
            try:
                lids = list(M.GetLineIds(mid)[0])
            except Exception:
                lids = []
            if keep is not None and not keep.intersection(lids):
                continue
            best = None
            for by, cid, name in over:
                try:
                    res = getattr(R, "GetEfficiencyAndCombinationBy" + by)(mid, cid, 0, at)
                except Exception:
                    continue
                if _code(res) > 0 and res[0] is not None and math.isfinite(res[0]):
                    if best is None or res[0] > best[0]:
                        best = (float(res[0]), res[1] or name)
            if best is None:
                missing += 1
            else:
                rows.append((best[0], mid, lids, best[1]))
        r.line("%s design over %s (utilisation = design value / resistance; > 1 fails)" % (kind, label))
        if not rows:
            r.line("  no %s design results: run edit {analyze:'linear'} first (results are lost after model changes)" % kind)
            continue
        rows.sort(key=lambda t: -t[0])
        u, mid, lids, gov = rows[0]
        sec = lambda lids: snap.secs[snap.lines[lids[0]]["sec"]] if lids and lids[0] < len(snap.lines) and 0 < snap.lines[lids[0]]["sec"] < len(snap.secs) else "?"
        fails = sum(1 for t in rows if t[0] > 1.0)
        r.line("  max %s at %s (%s) [%s] · %d member(s), %d over 1.0%s" % (
            num(u, 3), ranges(lids, "l") if lids else "member %d" % mid, sec(lids), gov, len(rows), fails,
            " · %d without results" % missing if missing else ""))
        for u, mid, lids, gov in rows[: a.int("limit", 20)]:
            r.line("  %s %s (%s): %s [%s]%s" % (kind, ranges(lids, "l") if lids else "#%d" % mid, sec(lids), num(u, 3), gov,
                                               "  FAILS" if u > 1.0 else ""))
    if not any_members:
        raise NxError("no steel or timber design members in the model",
                      "make them: edit {ops:'design steel l1-l4'} (or design timber …), then analyze")


ENV_TYPES = {"uls": lambda t: t >= 4, "sls": lambda t: 1 <= t <= 3, "all": lambda t: True}


def envelope_query(a, r, m, A, snap, which):
    """Max / min over the combinations of one kind, with the governing combination for each extreme (as the native
    agent's C_max / C_min / governing). Built from the per-combination linear results, so the same on X8 and 27."""
    if which not in ENV_TYPES:
        raise NxError("envelope kind '%s' unknown" % which, "combo:'envelope' | 'envelope:uls' | 'envelope:sls'")
    combos = []
    for i in range(1, len(snap.combos)):
        try:
            t = int(m.LoadCombinations.CombinationType[i])
        except Exception:
            t = 0
        if ENV_TYPES[which](t):
            combos.append(i)
    if not combos:
        raise NxError("no %s combinations" % which, "combo ULS = …, or combo auto (with load groups)")
    filt = a.str("filter", "") or ""
    N, L, D = select(snap, filt) if filt else (list(range(1, len(snap.nodes))), list(range(1, len(snap.lines))), [])
    at = A.atLinearStatic
    R = m.Results
    name = lambda c: snap.combos[c]
    env = {}            # key -> [min, cmin, max, cmax]

    def put(key, v, c):
        e = env.get(key)
        if e is None:
            env[key] = [v, c, v, c]
        else:
            if v < e[0]:
                e[0], e[1] = v, c
            if v > e[2]:
                e[2], e[3] = v, c
    got = 0
    sup_node = {sid: n for n, sids in snap.nsup.items() for sid in sids}
    for c in combos:
        try:
            res = R.Forces.GetAllNodalSupportForcesByLoadCombinationId(c, 0, at)
            if _code(res) > 0 and res[0]:
                got += 1
                for sid, v in enumerate(res[0], 1):
                    n = sup_node.get(sid, 0)
                    if not filt or n in N:
                        for f in ("Rx", "Ry", "Rz"):
                            put(("ns%d n%d" % (sid, n), f), getattr(v, f), c)
        except Exception:
            pass
        try:
            res = R.Forces.GetAllLineForcesByLoadCombinationId(c, 0, at)
            counts, forces = res[0], res[1]
            if _code(res) > 0 and counts:
                k = 0
                for lid, cnt in enumerate(counts, 1):
                    seg = forces[k:k + cnt]
                    k += cnt
                    if lid in L and seg:
                        for f in ("Nx", "Vz", "My", "Mz"):
                            vals = [getattr(x, "lfv" + f) for x in seg]
                            put(("l%d" % lid, f), min(vals), c)
                            put(("l%d" % lid, f), max(vals), c)
        except Exception:
            pass
        if len(snap.domains) > 1 and not filt:       # surfaces: element-centre forces, implausible records left out
            try:
                res = R.Forces.GetAllSurfaceForcesByLoadCombinationId(c, 0, at)
                if _code(res) > 0 and res[0]:
                    good = [sf.sfvCenterPoint for sf in res[0] if _sane(sf.sfvCenterPoint)]
                    if good:
                        got += 1
                        for f in ("Mx", "My", "Nx", "Ny", "Vxz", "Vyz"):
                            vals = [getattr(x, "sfv" + f) for x in good]
                            put(("surfaces", f), min(vals), c)
                            put(("surfaces", f), max(vals), c)
            except Exception:
                pass
        try:
            res = R.Displacements.GetAllNodalDisplacementsByLoadCombinationId(c, 0, at, A.lbFalse)
            if _code(res) > 0 and res[0]:
                for i in N:
                    if i - 1 < len(res[0]):
                        put(("n%d" % i, "ez"), res[0][i - 1].ez * 1000, c)
        except Exception:
            pass
    if not got and not env:
        raise NxError("no results for the %s combinations" % which, "edit {analyze:'linear'} first")
    r.line("envelope over %d %s combination(s) (linear; kN, kNm, mm): min [governing] … max [governing]" % (
        len(combos), which.upper() if which != "all" else "", ))
    line = lambda key: "%s %s: %s [%s] … %s [%s]" % (key[0], key[1], num(env[key][0], 2), name(env[key][1]),
                                                       num(env[key][2], 2), name(env[key][3]))
    # the governing extremes first, then the per-element table
    for comp in ("Rz", "My", "Nx", "Vz", "ez"):
        keys = [k for k in env if k[1] == comp and k[0] != "surfaces" and max(abs(env[k][0]), abs(env[k][2])) > 1e-9]
        if keys:
            kmax = max(keys, key=lambda k: max(abs(env[k][0]), abs(env[k][2])))
            r.line("  max |%s|: %s" % (comp, line(kmax)))
    surf = [k for k in env if k[0] == "surfaces" and max(abs(env[k][0]), abs(env[k][2])) > 1e-9]
    if surf:
        r.line("  surfaces (element centres; kNm/m, kN/m): " + " · ".join(
            "%s %s [%s] … %s [%s]" % (k[1], num(env[k][0], 2), name(env[k][1]), num(env[k][2], 2), name(env[k][3])) for k in surf))
    if a.str("kind", "summary") != "summary":
        lim = a.int("limit", 60)
        def order(k):
            mm = re.match(r"([a-z]+)(\d+)", k[0])
            return (mm.group(1), int(mm.group(2)), k[1]) if mm else (k[0], 0, k[1])
        for key in sorted(env, key=order)[:lim]:
            r.line("  " + line(key))
    else:
        r.line("  per element: kind:'list' (filter:'l3 l4' or 'type:column')")


RESULT_KINDS = ("summary", "displacements", "disp", "reactions", "supports", "forces", "lines", "members", "surface", "domains")
SANE = 1e9          # kN, kNm(/m): anything larger is not a structural result but an uninitialised value


def _sane(c):
    """Surface force record plausibility: AxisVM sometimes returns uninitialised memory (1e31, denormals 1e-43)."""
    for f in ("Nx", "Ny", "Nxy", "Mx", "My", "Mxy", "Vxz", "Vyz"):
        v = getattr(c, "sfv" + f)
        if not math.isfinite(v) or abs(v) >= SANE or 0 < abs(v) < 1e-30:
            return False
    return True


def _line_support_sum(F, by, cid, at):
    """Total force [kN] of all line supports: the per-section intensities [kN/m] integrated along each section
    (3 points per section: Simpson; otherwise trapezoid). PosX is measured within the section."""
    res = getattr(F, "GetAllLineSupportForcesBy" + by)(cid, 0, at)
    counts, vals, pos = res[0], res[1], res[2]
    if _code(res) <= 0 or not counts:
        return None
    tot = [0.0] * 3
    k = 0
    for c in counts:
        v, x = vals[k:k + c], pos[k:k + c]
        k += c
        for j, comp in enumerate(("Rx", "Ry", "Rz")):
            y = [getattr(p, comp) for p in v]
            if c == 3:
                tot[j] += (x[2] - x[0]) * (y[0] + 4 * y[1] + y[2]) / 6
            else:
                tot[j] += sum((x[i + 1] - x[i]) * (y[i] + y[i + 1]) / 2 for i in range(c - 1))
    return tot


# ------------------------------------------------------------------ catalog
def catalog_query(a, r):
    s_ = conn.get()
    A = conn.ax()
    cat = s_.app.Catalog
    f = (a.str("filter") or "").strip()
    limit = a.int("limit", 60)
    if f.lower().startswith("material"):
        pat = f[8:].strip() or "*"
        try:
            dc = s_.model.Settings.NationalDesignCode
        except Exception:
            dc = A.ndcEuroCode
        names = list(cat.GetMaterialNames(dc)[0] or ())
        if not names:
            names = list(cat.GetMaterialNames(A.ndcEuroCode)[0] or ())
        squash = lambda x: re.sub(r"\s", "", x).lower()          # 'GL24h' finds 'GL 24h'
        pq = squash(pat if "*" in pat else "*%s*" % pat)
        hits = [n for n in names if like(squash(n), pq)]
        if hits:
            r.line("%d material(s): %s" % (len(hits), ", ".join(hits[:limit])))
            return
        fam = {}
        for n in names:                                           # 'material timber' → the families, in one reply
            m = re.match(r"[A-Za-z]+", n)
            if m:
                fam.setdefault(m.group(0), []).append(n)
        r.line("no material matches '%s'. Families: %s" % (pat, "; ".join(
            "%s (%s)" % (k, ", ".join(v) if len(v) <= 3 else "%s … %s, %d" % (v[0], v[-1], len(v)))
            for k, v in sorted(fam.items()))))
        r.line("filter by family, e.g. 'material GL*' (glulam), 'material C*' (softwood or concrete), 'material S*' (steel)")
        return
    idx = section_catalog(s_)
    if not f or f.lower() == "tables":
        tables = sorted({t for _, t in idx})
        r.line("%d section tables: %s" % (len(tables), trunc(", ".join(tables), 2500)))
        r.line("search: query {scope:'catalog', filter:'IPE 3*'} · materials: filter:'material C30*'")
        return
    pc = re.sub(r"\s", "", f if "*" in f else "*%s*" % f).lower()
    hits, seen = [], set()
    for n, t in idx:
        if n not in seen and like(re.sub(r"\s", "", n).lower(), pc):
            seen.add(n)
            hits.append("%s [%s]" % (n, t))
    r.line("%d section(s): %s" % (len(hits), ", ".join(hits[:limit])) if hits else "no catalog section matches '%s'" % f)
    if hits:
        r.line("use the exact name in edit, e.g. sec A = %s" % hits[0].split(" [")[0])


_CAT = {}


def section_catalog(s_):
    """[(section name, table)] over all catalog shapes (cssAll returns nothing, so walk the shapes)."""
    if "idx" in _CAT:
        return _CAT["idx"]
    import json, os
    from .core import LOCALDIR
    try:
        stamp = "%s" % int(os.path.getmtime(s_.app.FullExePath))
    except Exception:
        stamp = "x"
    cache = os.path.join(LOCALDIR, "catalog-%s.json" % stamp)
    if os.path.exists(cache):
        with open(cache, encoding="utf-8") as fh:
            _CAT["idx"] = [tuple(x) for x in json.load(fh)]
        return _CAT["idx"]
    A = conn.ax()
    cat = s_.app.Catalog
    out = []
    for name, val in sorted(vars(A).items()):
        if not name.startswith("csse") or name in ("csseAll", "csseCustom") or not isinstance(val, int):
            continue
        try:
            tables = cat.GetCrossSectionTableNamesEx(val)[0] or ()
        except Exception:
            continue
        for t in tables:
            try:
                for n in cat.GetCrossSectionNamesEx(val, t)[0] or ():
                    out.append((n, t))
            except Exception:
                pass
    _CAT["idx"] = out
    os.makedirs(LOCALDIR, exist_ok=True)
    with open(cache, "w", encoding="utf-8") as fh:
        json.dump(out, fh)
    return out
