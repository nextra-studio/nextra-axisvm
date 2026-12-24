"""edit {mesh|analyze}: meshing, linear analysis (with the Model.axs guard) and vibration / buckling (split out of edit.py, phase R)."""
import os
import re
import time

from . import comkit as k
from . import conn, undo
from .core import STATE, NxError, num, ranges
from .modeldata import Snapshot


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
    from .edit import check_ids, handles          # edit imports this module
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
        stop, asked = _answer_no_while(s)
        try:
            res = m.Domains.GenerateMeshOnSelectedDomains(p)
        finally:
            stop.set()
    finally:
        _restore_selection(m, keep)
    done = [d for d in ids if m.Domains.Item[d].MeshExists]
    failed = [d for d in ids if d not in done]
    if failed:
        # GenerateMeshOnSelectedDomains -> [params, ErrorCodes, ErrorPoints, ErrorLines, code] (a list on X8)
        seq = list(res) if isinstance(res, (list, tuple)) else []
        bad = sorted({int(x) for x in (seq[-2] if len(seq) > 1 and isinstance(seq[-2], (list, tuple)) else ()) if x})
        rc = seq[-1] if seq else res
        try:
            dup = overlapping_lines(m, bad or None)
        except Exception:                      # the hint is a help; never hide the failure behind it
            dup = []
        msg = "mesh failed for %s (AxisVM %s)" % (ranges(failed, "d"), rc)
        if asked:
            msg += "; AxisVM asked 'Continue meshing?' (overlapping lines without a node) and was answered No"
        if dup:
            msg += ("; lines lying on each other: %s. AxisVM will not mesh across overlapping lines (intersect does "
                    "not merge them): delete one line of each pair and its surfaces, then redraw those surfaces from "
                    "the existing nodes (shell n1 n4 n23 …) so they share one edge line"
                    % ", ".join("l%d/l%d (%s m)" % (x, y, num(o)) for x, y, o in dup[:12]))
        elif bad:
            msg += ": AxisVM names lines %s (overlapping or unconnected; try ops 'intersect')" % " ".join("l%d" % x for x in bad[:30])
        r.line(msg)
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


def _answer_no_while(s):
    """While the mesh call runs, answer AxisVM's Yes/No question ('Domain contains overlapping internal lines without
    intersection node. Continue meshing?') with No: unanswered it blocks AxisVM and the call for ever (seen
    2026-12-16), and Yes meshes across the overlap. Returns (stop event, [answered])."""
    import threading
    from . import win
    stop, asked = threading.Event(), []
    pid = getattr(s, "pid", None)
    if not pid:
        return stop, asked

    def run():
        while not stop.wait(0.5):
            try:
                for hwnd, title, cls, buttons, _ in win.dialog_details(int(pid)):
                    if cls == "TfrmAxMeN" and sorted(b.lower() for b in buttons) == ["no", "yes"]:
                        win.click(int(pid), "No")
                        asked.append(hwnd)
            except Exception:
                pass
    threading.Thread(target=run, daemon=True).start()
    return stop, asked


def overlapping_lines(m, only=None, tol=1e-4):
    """[(line, line, overlap m)] of straight lines lying on each other over a length (the same two nodes, or one
    over part of the other without a node there): AxisVM will not mesh a domain across them. `only`: check these."""
    n = m.Lines.Count
    if not n:
        return []
    data = m.Lines.BulkGetLineData(list(range(1, n + 1)))[0]
    nn = m.Nodes.Count
    P = {i: (c.x, c.y, c.z) for i, c in enumerate(m.Nodes.BulkGetCoord(list(range(1, nn + 1)))[0], 1)} if nn else {}
    segs = [(lid, P.get(L.NodeId1), P.get(L.NodeId2)) for lid, L in enumerate(data, 1) if L.GeomType == 0]
    segs = [(lid, a, b) for lid, a, b in segs if a and b]
    want = set(only) if only else None
    out, seen = [], set()
    for lid, a, b in segs:
        if want is not None and lid not in want:
            continue
        d = [b[i] - a[i] for i in range(3)]
        ln = sum(x * x for x in d) ** 0.5
        if ln < tol:
            continue
        u = [x / ln for x in d]
        for lid2, c, e in segs:
            if lid2 == lid or (min(lid, lid2), max(lid, lid2)) in seen:
                continue
            ts = []
            for q in (c, e):                                  # both ends of the other line on this line's axis
                w = [q[i] - a[i] for i in range(3)]
                t = sum(w[i] * u[i] for i in range(3))
                off = sum((w[i] - t * u[i]) ** 2 for i in range(3)) ** 0.5
                if off > tol:
                    break
                ts.append(t)
            else:
                ov = min(ln, max(ts)) - max(0.0, min(ts))
                if ov > tol:
                    seen.add((min(lid, lid2), max(lid, lid2)))
                    out.append((min(lid, lid2), max(lid, lid2), ov))
    return sorted(out)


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


def nonlinear(s, r):
    """Geometric nonlinear static analysis of one load case (force control; AxisVM subdivides the members itself), then the
    last load level's factor, convergence and largest displacement in the reply. Material nonlinearity stays off (it needs
    nonlinear material laws on the members). Hand-checked on a cantilever column (P-delta amplification 1/(1-P/Pcr))."""
    a = conn.ax()
    m = s.model
    case = EIGEN.get("analysis_case")
    if not case:
        raise NxError("nonlinear needs analysis_case:'<load case>'", "edit {analyze:'nonlinear', analysis_case:'Q', increments:10}")
    cid, _ = k.load_case(m, case, create=False)
    inc = int(EIGEN.get("increments") or 10)
    geo = EIGEN.get("geometric")
    geo = True if geo is None else bool(geo)
    _check_writable(m.FileName)
    undo.analysed()
    p = k.rec("RNonLinearAnalysis", LoadCase=cid, SolutionControl=a.scForce, NodeId=0, Direction=a.aZ, MaxDisplacement=0.0,
              Increments=inc, Iterations=50, DisplacementConvergenceValue=0.001, ForceConvergenceValue=0.001,
              WorkConvergenceValue=1e-5, EnableDisplacementConvergence=a.lbTrue, EnableForceConvergence=a.lbTrue,
              EnableWorkConvergence=a.lbFalse, GeometricNonLinearity=a.lbTrue if geo else a.lbFalse,
              ReinforcementCalculation=a.lbFalse, StoreLastIncrementOnly=a.lbFalse, ContinueWithoutConvergence=a.lbFalse,
              IncrementFunctionId=0, MaterialNonLinearity=a.lbFalse, ConsiderCreep=a.lbFalse, ConsiderShrinkage=a.lbFalse)
    rc = m.Calculation.NonLinearAnalysis(p, a.cuiNoUserInteractionWithAutoCorrectNoShow)
    code = k.code(rc)
    if code != a.lbTrue and code != 1:
        from . import win
        dlg = win.dialogs(s.pid) if s.pid else []
        raise NxError("nonlinear analysis failed (%s)%s" % (conn.error_name(code) if isinstance(code, int) else code,
                                                         "; AxisVM shows: " + "; ".join(t for t, _ in dlg) if dlg else ""),
                      "check supports and loads; a load above the critical load does not converge (edit {analyze:'buckling'})")
    from .results import nl_levels, nodal_displacements
    R = m.Results
    rc_, n = nl_levels(m, a, cid)
    if n < 1:
        raise NxError("nonlinear analysis reported success but left no load levels", "query {scope:'status'}")
    info = k.rec("RNonLinearAnalysisResultInfo")
    got = R.GetNonLinearAnalysisResultInfo(rc_, n, info)
    info = got[0] if isinstance(got, (list, tuple)) else info
    r.line("nonlinear analysis (%s) of case '%s': %d load levels, last load factor %s, %s" % (
        "geometric" if geo else "linear-elastic", case, n, num(info.Lambda, 3),
        "converged" if info.Convergence == a.lbTrue else "NOT converged (the result is not an equilibrium)"))
    try:
        vals, _ = nodal_displacements(R.Displacements, a, "LoadCaseId", cid, n, a.atNonLinearStatic, m.Nodes.Count)
        if vals:
            i, v = max(enumerate(vals, 1), key=lambda t: t[1].ex ** 2 + t[1].ey ** 2 + t[1].ez ** 2)
            r.line("  largest displacement: n%d ex %s ey %s ez %s mm" % (i, num(v.ex * 1000, 2), num(v.ey * 1000, 2), num(v.ez * 1000, 2)))
    except Exception:
        pass
    r.line("results: query {scope:'results', case:'%s', analysis:'nonlinear'} (the last load level)" % case)
    from . import follow
    follow.show_case(s, cid, nonlinear=True)            # the deformed shape of the last load level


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
        return nonlinear(s, r)
    elif kind.startswith(("vib", "buck")):
        out = eigen(s, "vibration" if kind.startswith("vib") else "buckling", r)
        from . import follow
        try:
            ecid = k.load_case(m, EIGEN.get("analysis_case"), create=False)[0]
        except Exception:
            ecid = 1
        if not follow.show_mode(s, kind, 1, ecid):        # the first mode shape, else at least its tab
            follow.tab(s, "vibration" if kind.startswith("vib") else "buckling")
        return out
    else:
        raise NxError("analyze: linear | nonlinear | vibration | buckling")
    code = k.code(rc)
    if code != a.lbTrue and code != 1:
        from . import win
        dlg = win.dialogs(s.pid) if s.pid else []
        raise NxError("linear analysis failed (%s)%s" % (conn.error_name(code) if isinstance(code, int) else code,
                                                      "; AxisVM shows: " + "; ".join(t for t, _ in dlg) if dlg else ""),
                      "check supports (mechanism?), meshes, and AxisVM's messages; query {scope:'status'}")
    r.line("linear analysis done. Results: query {scope:'results', case:'…'|combo:'…'} · picture: view {target:'axisvm'} · undo cannot take back changes made before this analysis")
    from . import follow
    try:   # the case of the newest load: what the person just put on (a default case is often empty)
        n = m.Loads.Count
        shown = m.Loads.LoadCaseId[n] if n else (1 if m.LoadCases.Count else 0)
    except Exception:
        shown = 0
    follow.show_case(s, shown)
