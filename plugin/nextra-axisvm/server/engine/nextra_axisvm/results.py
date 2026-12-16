"""query {scope:'results'}: displacements, reactions, member and surface forces, steel/timber design, envelopes over
combinations (split out of query.py, phase R)."""
import math
import re
import time

from . import conn, resultkinds
from .comkit import code as _code, rec as _rec
from .core import NxError, num, ranges, xyz
from .filters import select
from .modeldata import Snapshot, case_id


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
    # linear results sit at level 0; nonlinear ones at load levels 1..n: the last one is the full load
    lvl = 0
    if at != A.atLinearStatic:
        _, lvl = nl_levels(m, A, cid)
        if lvl < 1:
            raise NxError("no nonlinear results for %s" % label, "edit {analyze:'nonlinear', analysis_case:'<case>'} first")
    kind = (a.str("kind", "summary") or "summary").lower()
    rk = resultkinds.resolve(kind)
    if kind not in RESULT_KINDS and not rk:
        raise NxError("kind '%s' unknown" % kind, resultkinds.hint() + " (envelope: combo:'envelope:uls')")
    filt = a.str("filter", "") or ""
    N, L, D = select(snap, filt, m) if filt else (list(range(1, len(snap.nodes))), list(range(1, len(snap.lines))), list(range(1, len(snap.domains))))
    if filt and not N and not L and not D:
        raise NxError("filter '%s' selects nothing" % filt)
    if filt and N == [] and (L or D):
        N = sorted({snap.lines[i]["n1"] for i in L} | {snap.lines[i]["n2"] for i in L} | {n for i in D for n in snap.domains[i]["poly"]})
    if not rk and filt and D and (kind in ("surface", "domains") or kind == "summary" and not L):
        rk = "surface_forces"           # the filter's domains: their elements only, with the area-weighted average
    Ns, Ls = set(N), set(L)
    R = m.Results
    if at == A.atLinearStatic:
        from . import follow
        follow.show_case(s_, cid, combo=by == "LoadCombinationId")
    r.line("%s results, %s (m, kN, kNm; displacements mm)" % ("linear" if at == A.atLinearStatic else "nonlinear (load level %d of %d, the full load)" % (lvl, lvl), label))
    if rk:
        try:
            ext = resultkinds.KINDS[rk][0](R, by, cid, lvl, at, resultkinds.sel_for(snap, filt, N, L, D), snap)
        except Exception as e:
            raise NxError("%s unavailable: %s" % (rk, conn.explain_com_error(e)))
        if not ext:
            r.line("no %s results for %s: the model has none of them%s, or it is not analysed (edit {analyze:'linear'})" % (
                rk, label, " in the filter" if filt else ""))
        else:
            resultkinds.report(r, rk, ext, limit=a.int("limit", 40), per_element=bool(filt), snap=snap)
            if rk == "line_supports":
                tot = _line_support_sum(R.Forces, by, cid, at, lvl)
                if tot:
                    r.line("  total of all line supports (integrated along them): Rx %s Ry %s Rz %s kN" % tuple(num(x, 2) for x in tot))
        return
    ok = False
    if kind in ("summary", "displacements", "disp"):
        try:
            vals, okc = nodal_displacements(R.Displacements, A, by, cid, lvl, at, len(snap.nodes) - 1)
            if okc and vals:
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
                res = getattr(R.Forces, "GetAllNodalSupportForcesBy" + by)(cid, lvl, at)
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
                        if not filt or n in Ns:
                            rows.append((sid, n, f))
            except Exception as e:
                r.line("  nodal reactions unavailable: %s" % conn.explain_com_error(e))
        if snap.lsup:
            try:
                line = _line_support_sum(R.Forces, by, cid, at, lvl)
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
            res = getattr(R.Forces, "GetAllLineForcesBy" + by)(cid, lvl, at)
            counts, forces = res[0], res[1]
            if _code(res) > 0 and counts:
                ok = True
                k = 0
                ext = {}
                for lid, c in enumerate(counts, 1):
                    seg = forces[k:k + c]
                    k += c
                    if lid in Ls and seg:
                        ext[lid] = {f: max((getattr(x, "lfv" + f) for x in seg), key=abs) for f in ("Nx", "Vy", "Vz", "Tx", "My", "Mz")}
                if ext:
                    for comp in ("Nx", "Vy", "Vz", "Tx", "My", "Mz"):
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
            res = getattr(R.Forces, "GetAllSurfaceForcesBy" + by)(cid, lvl, at)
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
                    for comp in ("Mx", "My", "Mxy", "Nx", "Ny", "Nxy", "Vxz", "Vyz"):
                        v = max((getattr(c, "sfv" + comp) for c in good), key=abs)
                        r.line("  surface max |%s| = %s (element centres)" % (comp, num(v, 2)))
                    r.line("  one domain, with its area-weighted average: kind:'surface', filter:'d3'")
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
    keep = set(select(snap, filt, m)[1]) if filt else None
    any_members = False
    shown = None                                            # AxisVM shows the most utilised kind's governing combination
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
                        best = (float(res[0]), res[1] or name, by, cid)
            if best is None:
                missing += 1
            else:
                rows.append((best[0], mid, lids, best[1]))
                if shown is None or best[0] > shown[0]:
                    shown = (best[0], kind, best[2], best[3])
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
    if shown:
        from . import follow
        if follow.on():
            try:
                r.line("AxisVM shows " + follow.set_design(conn.get(), shown[1].lower(), shown[3], combo=shown[2] == "LoadCombinationId"))
            except Exception:
                pass
    if not any_members:
        raise NxError("no steel or timber design members in the model",
                      "make them: edit {ops:'design steel l1-l4'} (or design timber …), then analyze")


ENV_TYPES = {"uls": lambda t: t >= 4, "sls": lambda t: 1 <= t <= 3, "all": lambda t: True}


def _envelope_kind(a, r, m, A, snap, which, combos, rk, filt, N, L, D):
    """envelope of a table kind (resultkinds): min / max over the combinations with the governing one"""
    fn = resultkinds.KINDS[rk][0]
    sel = resultkinds.sel_for(snap, filt, N, L, D)
    env, t0, done = {}, time.time(), 0
    per_combo = []                      # area-weighted averages per combination (surface_forces with domains)
    for c in combos:
        if time.time() - t0 > ENV_BUDGET_S:
            break
        done += 1
        try:
            ext = fn(m.Results, "LoadCombinationId", c, 0, A.atLinearStatic, sel, snap)
        except Exception:
            continue
        avg = {k: v[0] for k, v in ext.items() if k[0].endswith(" avg")}
        if avg:
            per_combo.append((c, avg))
        for key, (lo, hi) in ext.items():
            e = env.get(key)
            if e is None:
                env[key] = [lo, c, hi, c]
            else:
                if lo < e[0]:
                    e[0], e[1] = lo, c
                if hi > e[2]:
                    e[2], e[3] = hi, c
    if not env:
        raise NxError("no %s results over the %s combinations" % (rk, which),
                      "the model has none of them%s, or it is not analysed: edit {analyze:'linear'}" % (" in the filter" if filt else ""))
    r.line("envelope over %d %s combination(s) (linear): min [governing] … max [governing]" % (done, which.upper()))
    if done < len(combos):
        r.line("PARTIAL: only %d of %d combinations read in %ds. Narrow the filter." % (done, len(combos), ENV_BUDGET_S))
    resultkinds.report(r, rk, env, label_of=lambda c: snap.combos[c], limit=a.int("limit", 40),
                       per_element=bool(filt), envelope=True, snap=snap)
    if per_combo:
        lim = a.int("limit", 40)
        r.line("  area-weighted average per combination:")
        for c, avg in per_combo[:lim]:
            for dk in sorted({k[0] for k in avg}):
                r.line("    %s %s: %s" % (snap.combos[c], dk, " · ".join(
                    "%s %s" % (comp, resultkinds._n(avg[(dk, comp)])) for comp in resultkinds.SURF if (dk, comp) in avg)))
        if len(per_combo) > lim:
            r.line("    … %d more combinations (limit:%d)" % (len(per_combo) - lim, len(per_combo)))


ENV_BIG = 20000          # lines + nodes: above this an unfiltered envelope is refused
ENV_BUDGET_S = 90        # the envelope stops reading after this (the bridge answers "still running" at 120 s)


def envelope_query(a, r, m, A, snap, which):
    """Max / min over the combinations of one kind, with the governing combination for each extreme (as the native
    agent's C_max / C_min / governing). Built from the per-combination linear results, so the same on X8 and 27."""
    if which not in ENV_TYPES:
        raise NxError("envelope kind '%s' unknown" % which, "combo:'envelope' | 'envelope:uls' | 'envelope:sls'")
    kind = (a.str("kind", "summary") or "summary").lower()
    rk = resultkinds.resolve(kind)
    if kind not in RESULT_KINDS and not rk:
        raise NxError("kind '%s' unknown" % kind, resultkinds.hint())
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
    if not filt and len(snap.lines) + len(snap.nodes) > ENV_BIG:
        raise NxError("this model has %d lines and %d nodes: an envelope of all of it reads the whole model once per "
                      "combination (%d here; minutes, and it has stopped AxisVM before)" % (len(snap.lines) - 1, len(snap.nodes) - 1, len(combos)),
                      "add a filter: 'sel' (selected in AxisVM), 'type:column', 'section:HEB*', 'l3 l7', 'bbox:…'; "
                      "and a kind: forces | reactions | displacements")
    N, L, D = select(snap, filt, m) if filt else (list(range(1, len(snap.nodes))), list(range(1, len(snap.lines))), [])
    if filt and not N and not L and not D:
        raise NxError("filter '%s' selects nothing" % filt)
    if not rk and filt and D and (kind in ("surface", "domains") or kind == "summary" and not L):
        rk = "surface_forces"           # the filter's domains: their elements only, with the area-weighted average
    if rk:
        return _envelope_kind(a, r, m, A, snap, which, combos, rk, filt, N, L, D)
    # only the kind asked for: on a large model each kind is one whole-model COM read per combination (minutes in all)
    want = {"reactions": "R", "supports": "R", "forces": "F", "lines": "F", "members": "F", "surface": "S", "domains": "S",
            "displacements": "D", "disp": "D"}.get(kind, "RFSD")
    Ns, Ls = set(N), set(L)      # membership per record: a list here made a large model take minutes per combination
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
    t_start, done = time.time(), 0
    for c in combos:
        if time.time() - t_start > ENV_BUDGET_S:            # answer before the bridge's 120 s, with what is read so far
            break
        done += 1
        try:
            if "R" not in want:
                raise LookupError
            res = R.Forces.GetAllNodalSupportForcesByLoadCombinationId(c, 0, at)
            if _code(res) > 0 and res[0]:
                got += 1
                for sid, v in enumerate(res[0], 1):
                    n = sup_node.get(sid, 0)
                    if not filt or n in Ns:
                        for f in ("Rx", "Ry", "Rz"):
                            put(("ns%d n%d" % (sid, n), f), getattr(v, f), c)
        except Exception:
            pass
        try:
            if "F" not in want or not L:
                raise LookupError
            res = R.Forces.GetAllLineForcesByLoadCombinationId(c, 0, at)
            counts, forces = res[0], res[1]
            if _code(res) > 0 and counts:
                got += 1
                k = 0
                for lid, cnt in enumerate(counts, 1):
                    seg = forces[k:k + cnt]
                    k += cnt
                    if lid in Ls and seg:
                        for f in ("Nx", "Vy", "Vz", "Tx", "My", "Mz"):
                            vals = [getattr(x, "lfv" + f) for x in seg]
                            put(("l%d" % lid, f), min(vals), c)
                            put(("l%d" % lid, f), max(vals), c)
        except Exception:
            pass
        if "S" in want and len(snap.domains) > 1 and not filt:       # surfaces: element-centre forces, implausible records left out
            try:
                res = R.Forces.GetAllSurfaceForcesByLoadCombinationId(c, 0, at)
                if _code(res) > 0 and res[0]:
                    good = [sf.sfvCenterPoint for sf in res[0] if _sane(sf.sfvCenterPoint)]
                    if good:
                        got += 1
                        for f in ("Mx", "My", "Mxy", "Nx", "Ny", "Nxy", "Vxz", "Vyz"):
                            vals = [getattr(x, "sfv" + f) for x in good]
                            put(("surfaces", f), min(vals), c)
                            put(("surfaces", f), max(vals), c)
            except Exception:
                pass
        try:
            if "D" not in want or not N:
                raise LookupError
            res = R.Displacements.GetAllNodalDisplacementsByLoadCombinationId(c, 0, at, A.lbFalse)
            if _code(res) > 0 and res[0]:
                for i in N:
                    if i - 1 < len(res[0]):
                        put(("n%d" % i, "ez"), res[0][i - 1].ez * 1000, c)
        except Exception:
            pass
    if not got and not env:
        raise NxError("no results for the %s combinations%s" % (which, " and filter '%s'" % filt if filt else ""),
                      "the filter selects no element with results of this kind (domains: kind:'surface')" if filt
                      else "edit {analyze:'linear'} first")
    r.line("envelope over %d %s combination(s) (linear; kN, kNm, mm): min [governing] … max [governing]" % (
        done, which.upper() if which != "all" else "", ))
    if done < len(combos):
        r.line("PARTIAL: only %d of %d combinations read in %ds. Narrow it (filter 'sel' / 'type:column' / handles, "
               "one kind) or ask for one combination; the extremes below may not be the governing ones." % (done, len(combos), ENV_BUDGET_S))
    line = lambda key: "%s %s: %s [%s] … %s [%s]" % (key[0], key[1], num(env[key][0], 2), name(env[key][1]),
                                                       num(env[key][2], 2), name(env[key][3]))
    # the governing extremes first, then the per-element table
    for comp in ("Rz", "My", "Mz", "Nx", "Vy", "Vz", "Tx", "ez"):
        keys = [k for k in env if k[1] == comp and k[0] != "surfaces" and max(abs(env[k][0]), abs(env[k][2])) > 1e-9]
        if keys:
            kmax = max(keys, key=lambda k: max(abs(env[k][0]), abs(env[k][2])))
            r.line("  max |%s|: %s" % (comp, line(kmax)))
            # both ends over all elements: largest + (Nx: tension) and most - (Nx: compression), with the governing combination
            hi, lo = max(keys, key=lambda k: env[k][2]), min(keys, key=lambda k: env[k][0])
            plus, minus = ("tension", "compression") if comp == "Nx" else ("+", "-")
            r.line("    largest %s %s: %s %s [%s] · largest %s: %s %s [%s]" % (
                plus, comp, hi[0], num(env[hi][2], 2), name(env[hi][3]), minus, lo[0], num(env[lo][0], 2), name(env[lo][1])))
    surf = [k for k in env if k[0] == "surfaces" and max(abs(env[k][0]), abs(env[k][2])) > 1e-9]
    if surf:
        r.line("  surfaces (element centres; kNm/m, kN/m): " + " · ".join(
            "%s %s [%s] … %s [%s]" % (k[1], num(env[k][0], 2), name(env[k][1]), num(env[k][2], 2), name(env[k][3])) for k in surf))
    if a.str("kind", "summary") != "summary":
        lim = a.int("limit", 60)
        def order(k):
            mm = re.match(r"([a-z]+)(\d+)", k[0])
            return (mm.group(1), int(mm.group(2)), k[1]) if mm else (k[0], 0, k[1])
        for key in sorted((k for k in env if k[0] != "surfaces"), key=order)[:lim]:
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


def nl_levels(m, A, cid):
    """(result case, load levels) of the nonlinear analysis of load case cid. AxisVM numbers its nonlinear result cases
    1, 2, ... in the order they were run; LoadLevelCount and the result info take that number, not the load case id."""
    R = m.Results
    for rc in range(1, 51):
        try:
            g = R.GetNonLinearAnalysisParameters(rc, _rec("RNonLinearAnalysis"))
        except Exception:
            break
        p = g[0] if isinstance(g, (list, tuple)) else None
        if p is None or _code(g) <= 0:
            break
        if p.LoadCase == cid:
            n = R.LoadLevelCount[A.atNonLinearStatic, rc]
            return rc, n if isinstance(n, int) else 0
    return 0, 0


def nodal_displacements(D, A, by, cid, lvl, at, count):
    """Every node's displacements at one load level. AxisVM 27's GetAllNodalDisplacements* ignores the load level of
    nonlinear results (the same values at every level), so those are read node by node; checked on a cantilever column."""
    if at == A.atLinearStatic:
        res = getattr(D, "GetAllNodalDisplacementsBy" + by)(cid, lvl, at, A.lbFalse)
        return res[0], _code(res) > 0
    get = getattr(D, "GetNodalDisplacementBy" + by)
    vals = []
    for i in range(1, count + 1):
        res = get(i, cid, lvl, at, A.lbFalse)
        if _code(res) <= 0:
            return vals, bool(vals)
        vals.append(res[0])
    return vals, bool(vals)


def _line_support_sum(F, by, cid, at, lvl=0):
    """Total force [kN] of all line supports: the per-section intensities [kN/m] integrated along each section
    (3 points per section: Simpson; otherwise trapezoid). PosX is measured within the section."""
    res = getattr(F, "GetAllLineSupportForcesBy" + by)(cid, lvl, at)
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
