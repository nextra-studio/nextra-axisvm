"""query: text answers, cheapest first.

scope model (default)  level summary → list → detail; filter 'l3 d1 n5' 'type:beam' 'section:IPE*' 'material:S*' 'vertical'
                       'horizontal' 'sel' 'bbox:x0,y0,z0,x1,y1,z1' 'nodes' 'lines' 'domains' 'supports'
scope loads            load cases (with load counts by type), combinations with factors; filter 'case:G' lists its loads
scope results          case:'G' | combo:'ULS' (name or number); kind summary|displacements|reactions|forces|surface; filter handles
scope catalog          materials / cross-sections in the AxisVM catalog: 'IPE' 'HEB 2*' 'material C30*' 'tables'
scope context          one call for a task: matching shorthand lines, library scripts, API members (docs.context)
scope api | docs | library | status | instances
The results scope lives in results.py (phase R).
"""
import re

from . import conn, memory
from .core import STATE, NxError, num, like, trunc, ranges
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
    elif scope == "structure":
        from . import structure
        structure.run(a, r)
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
        raise NxError("scope '%s' unknown" % scope, "model | loads | results | structure | catalog | api | docs | library | status | instances")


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
        if "Member" in nm:
            nm, el = nm.replace("Member", "") if nm[0] != "M" else "Beam" + nm[6:], snap.member_line(el)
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
                if "Member" in t:
                    el = snap.member_line(el)
                pre = "n" if t.startswith("Nodal") else "d" if t.startswith("Domain") else "l" if t.startswith(("Beam", "Rib", "Truss", "Member")) else "#"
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
    _panels(m, r, a.int("limit", 80))


def _panels(m, r, limit):
    """load panels: outline, one- or two-way, the lines that take the load (AxisVM's own one-way flag is Auto off)"""
    try:
        n = m.LoadPanels.Count
    except Exception:
        return
    if not n:
        return
    from . import comkit as k
    a = conn.ax()
    r.line("load panels: %d (loads on them: load <case> pN pz=…)" % n)
    for i in range(1, min(n, limit) + 1):
        try:
            lp = m.LoadPanels.Item[i]
            contour = k.panel_lines(lp, "contour")
            two = int(lp.Auto) == int(a.lbTrue)
            rec = [] if two else k.panel_lines(lp, "receiving")
            r.line("  p%d %s on %s%s" % (i, "two-way" if two else "one-way", ranges(contour, "l") or "?",
                                         "" if two else " → load onto %s" % (ranges(rec, "l") or "?")))
        except Exception as e:
            r.line("  p%d: %s" % (i, conn.explain_com_error(e)))


# ------------------------------------------------------------------ results
def results_query(a, r):
    """query {scope:'results'}: in results.py (phase R); kept here for query.run and ops."""
    from . import results
    return results.results_query(a, r)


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
