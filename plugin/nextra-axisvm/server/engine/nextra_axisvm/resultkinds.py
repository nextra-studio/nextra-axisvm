"""Result kinds from one table (phase F2, 2026-12-16): edge connections (edge hinges), line and surface support reactions,
member stresses (von Mises) and surface stresses (top / middle / bottom, von Mises).

Each kind is a row: the COM read for a case or a combination, the components, the unit, and how a record becomes
(element, component) -> (min, max). The single-combination path (`results_query`) and the envelope over combinations
(`envelope_query`) both use the same extractor, and the docs and the `kind` hint are built from KINDS, so a hint can
never list a kind that the code rejects.

Older kinds (displacements, reactions at nodes, member forces, surface forces) stay in results.py.
"""
import re

from .comkit import code as _code

SANE = 1e9          # AxisVM fills unused records with 1e31-like values


def _ok(v):
    return v == v and abs(v) < SANE


def _clean(v):
    return 0.0 if abs(v) < 1e-6 else v


def _put(out, key, comp, v):
    if not _ok(v):
        return
    v = _clean(v)
    e = out.get((key, comp))
    if e is None:
        out[(key, comp)] = [v, v]
    else:
        if v < e[0]:
            e[0] = v
        if v > e[1]:
            e[1] = v


def _centre(snap, ids):
    pts = [snap.nodes[i] for i in ids if 0 < i < len(snap.nodes)]
    if not pts:
        return None
    return tuple(sum(p[k] for p in pts) / len(pts) for k in range(3))


def _in_box(p, box):
    return p is not None and all(box[0][k] - 1e-6 <= p[k] <= box[1][k] + 1e-6 for k in range(3))


def _dom_box(snap, D):
    """axis-aligned box around the chosen domains: surface results are kept when their element centre lies inside"""
    pts = [snap.nodes[n] for d in D for n in snap.domains[d]["poly"] if 0 < n < len(snap.nodes)]
    if not pts:
        return None
    return (tuple(min(p[k] for p in pts) for k in range(3)), tuple(max(p[k] for p in pts) for k in range(3)))


# ------------------------------------------------------------------ extractors: (R, by, cid, lvl, at, sel, snap) -> {(key, comp): [min, max]}
def edges(R, by, cid, lvl, at, sel, snap):
    """edge connections (edge hinges between surfaces or a surface and a line): forces per unit length, 3 sections"""
    res = getattr(R.Forces, "GetAllEdgeConnectionForcesBy" + by)(cid, lvl, at)
    out = {}
    if _code(res) <= 0 or not res[0]:
        return out
    for i, rec in enumerate(res[0], 1):
        for sec in (rec.ecfSection1, rec.ecfSection2, rec.ecfSection3):
            for comp in ("Nx", "Vy", "Vz", "Tx", "My", "Mz"):
                _put(out, "ec%d" % i, comp, getattr(sec, "ecfv" + comp))
    return out


def line_supports(R, by, cid, lvl, at, sel, snap):
    """line supports: reactions per unit length along each support line (kN/m, kNm/m), keyed by its line"""
    res = getattr(R.Forces, "GetAllLineSupportForcesBy" + by)(cid, lvl, at)
    out = {}
    if _code(res) <= 0 or not res[0]:
        return out
    owner = {sid: lid for lid, sids in snap.lsup.items() for sid in sids}
    counts, vals, k = res[0], res[1], 0
    for sid, c in enumerate(counts, 1):
        seg = vals[k:k + c]
        k += c
        lid = owner.get(sid, 0)
        if sel is not None and lid not in sel["l"]:
            continue
        key = "ls%d l%d" % (sid, lid)
        for p in seg:
            for comp in ("Rx", "Ry", "Rz", "Rxx", "Ryy", "Rzz"):
                _put(out, key, comp, getattr(p, comp))
    return out


def surface_supports(R, by, cid, lvl, at, sel, snap):
    """surface supports (elastic foundation): contact pressure at element centres (kN/m2); one entry per component
    over the chosen area, with the element whose value is largest"""
    res = getattr(R.Forces, "GetAllSurfaceSupportForcesBy" + by)(cid, lvl, at)
    out = {}
    if _code(res) <= 0 or not res[0]:
        return out
    box = sel.get("box") if sel else None
    for rec in res[0]:
        ids = [rec.ContourPoint1Id, rec.ContourPoint2Id, rec.ContourPoint3Id, rec.ContourPoint4Id][:max(3, rec.ContourPointCount)]
        c = _centre(snap, ids)
        if box and not _in_box(c, box):
            continue
        v = rec.ssfvCenterPoint
        for comp in ("Rx", "Ry", "Rz"):
            _put(out, "surface supports", comp, getattr(v, comp))
    return out


def stresses(R, by, cid, lvl, at, sel, snap):
    """member stresses: normal S, shear V, von Mises (lsvSo) over the section's stress points (N/mm2)"""
    res = getattr(R.Stresses, "GetAllLineStressesBy" + by)(cid, lvl, at)
    out = {}
    if _code(res) <= 0 or not res[0]:
        return out
    counts, vals, k = res[0], res[1], 0
    for lid, c in enumerate(counts, 1):
        seg = vals[k:k + c]
        k += c
        if not seg or (sel is not None and lid not in sel["l"]):
            continue
        key = "l%d" % lid
        for p in seg:
            n = max(1, min(9, int(p.lsvPointCount or 9)))
            for j in range(1, n + 1):
                sx, tv = getattr(p, "lsvS%d" % j), getattr(p, "lsvV%d" % j)
                if not (_ok(sx) and _ok(tv)):
                    continue
                _put(out, key, "S", sx / 1000.0)
                _put(out, key, "V", tv / 1000.0)
                # von Mises is lsvSo (AxisVM COM reference; lsvSeff is the NONLINEAR effective stress, 0 after a linear
                # analysis). Checked on X8 2026-12-16: lsvSo = sqrt(S² + 3 V²) at every point, 80.76 = M/Wel by hand
                so = getattr(p, "lsvSo%d" % j, None)
                _put(out, key, "vonMises", (so if so is not None and _ok(so) else (sx * sx + 3 * tv * tv) ** 0.5) / 1000.0)
    return out


def surface_stresses(R, by, cid, lvl, at, sel, snap):
    """surface stresses at element centres, top / middle / bottom fibre: Sxx Syy Sxy, von Mises (N/mm2)"""
    res = getattr(R.Stresses, "GetAllSurfaceStressesBy" + by)(cid, lvl, at)
    out = {}
    if _code(res) <= 0 or not res[0]:
        return out
    box = sel.get("box") if sel else None
    for rec in res[0]:
        ids = [rec.ContourPoint1Id, rec.ContourPoint2Id, rec.ContourPoint3Id, rec.ContourPoint4Id][:max(3, rec.ContourPointCount)]
        if box and not _in_box(_centre(snap, ids), box):
            continue
        tmb = rec.ssvtmbCenterPoint
        for face, v in (("top", tmb.ssvTop), ("mid", tmb.ssvMiddle), ("bottom", tmb.ssvBottom)):
            for comp, f in (("Sxx", "ssvSxx"), ("Syy", "ssvSyy"), ("Sxy", "ssvSxy"), ("vonMises", "ssvSVM")):
                _put(out, "surfaces " + face, comp, getattr(v, f) / 1000.0)
    return out


SURF = ("Nx", "Ny", "Nxy", "Mx", "My", "Mxy", "Vxz", "Vyz")


def _sane_surf(c):
    for f in SURF:
        v = getattr(c, "sfv" + f)
        if not (v == v) or abs(v) >= SANE or 0 < abs(v) < 1e-30:
            return False
    return True


class _Sparse(dict):
    """surface force records read one by one: element id -> record"""


def domain_elements(snap, d):
    """[(surface element id, area m2)] of domain d, from Domain.MeshSurfaceIds and Surface.Area; read once per query
    (the envelope calls the extractor once per combination). GetAll*SurfaceForces record i is element i + 1 (checked
    on X8 2026-12-16 against GetSurfaceForcesBy… per id)."""
    cache = snap.__dict__.setdefault("_dom_elems", {})
    if d not in cache:
        m = snap.model
        ids = list(m.Domains.Item[d].MeshSurfaceIds or ())
        S = m.Surfaces
        cache[d] = [(s, float(S.Item[s].Area)) for s in ids]
    return cache[d]


def surface_forces(R, by, cid, lvl, at, sel, snap):
    """surface (shell) forces at element centres: Nx Ny Nxy (kN/m), Mx My Mxy (kNm/m), Vxz Vyz (kN/m). With domains in
    the filter: per domain the extremes over its elements and the area-weighted average (sum A·v / sum A, key 'dN avg');
    without: the extremes over every element."""
    out = {}
    doms = sorted(sel["d"]) if sel and sel.get("d") else []
    vals = None
    if doms:
        # a few domains: element by element (X8, 28 489 elements: one domain's 1 252 in 0.31 s, the whole model 0.91 s)
        want = [sid for d in doms for sid, _ in domain_elements(snap, d)]
        total = snap.__dict__.get("_surf_count") or snap.__dict__.setdefault("_surf_count", int(snap.model.Surfaces.Count))
        if want and len(want) * 3 < total:
            one = getattr(R.Forces, "GetSurfaceForcesBy" + by)
            got = {}
            for sid in want:
                res = one(sid, cid, lvl, at)
                if _code(res) > 0:
                    got[sid] = res[0]
            if not got:
                return out
            vals = _Sparse(got)
    if vals is None:
        res = getattr(R.Forces, "GetAllSurfaceForcesBy" + by)(cid, lvl, at)
        if _code(res) <= 0 or not res[0]:
            return out
        vals = res[0]
    if not doms:
        for rec in vals:
            c = rec.sfvCenterPoint
            if _sane_surf(c):
                for comp in SURF:
                    _put(out, "surfaces", comp, getattr(c, "sfv" + comp))
        return out
    for d in doms:
        sums, area, n = dict.fromkeys(SURF, 0.0), 0.0, 0
        for sid, a in domain_elements(snap, d):
            rec = vals.get(sid) if isinstance(vals, _Sparse) else (vals[sid - 1] if 0 < sid <= len(vals) else None)
            if rec is None:
                continue
            c = rec.sfvCenterPoint
            if not _sane_surf(c):
                continue
            n += 1
            area += a
            for comp in SURF:
                v = getattr(c, "sfv" + comp)
                _put(out, "d%d" % d, comp, v)
                sums[comp] += a * v
        if area > 0:
            for comp in SURF:
                v = _clean(sums[comp] / area)
                out[("d%d avg" % d, comp)] = [v, v]
            snap.__dict__.setdefault("_dom_area", {})[d] = (area, n)
    return out


# name -> (extractor, unit, what, aliases)
KINDS = {
    "surface_forces": (surface_forces, "kN/m, kNm/m", "surface forces Nx Ny Nxy Mx My Mxy Vxz Vyz (element centres, domain local axes); "
                       "'dN avg' = area-weighted average over the domain", ("surface_average", "domain_average", "average", "nxy", "shell_forces")),
    "edges": (edges, "kN/m, kNm/m", "edge connection (edge hinge) forces Nx Vy Vz Tx My Mz", ("edge", "edge_hinges", "hinges", "edge_connections")),
    "line_supports": (line_supports, "kN/m, kNm/m", "line support reactions Rx Ry Rz Rxx Ryy Rzz per support line", ("line_reactions", "lsup")),
    "surface_supports": (surface_supports, "kN/m2", "surface support (elastic foundation) pressure Rx Ry Rz", ("foundation", "soil")),
    "stresses": (stresses, "N/mm2", "member stresses: normal S, shear V, von Mises", ("member_stresses", "vonmises", "von_mises")),
    "surface_stresses": (surface_stresses, "N/mm2", "surface stresses top/mid/bottom: Sxx Syy Sxy von Mises", ("plate_stresses", "shell_stresses")),
}
ALIAS = {al: k for k, (_, _, _, als) in KINDS.items() for al in als}


def resolve(kind):
    kind = (kind or "").lower()
    return kind if kind in KINDS else ALIAS.get(kind)


def sel_for(snap, filt, N, L, D):
    """what an extractor keeps: None = everything; else the chosen lines and a box around the chosen domains"""
    if not filt:
        return None
    return {"l": set(L), "d": set(D), "box": _dom_box(snap, D) if D else None}


def report(r, kind, ext, label_of=None, limit=40, per_element=False, envelope=False, snap=None):
    """the extremes per component (largest + and largest -, with the element), then optionally per element.
    ext: {(key, comp): [min, max]} or, for envelopes, [min, cmin, max, cmax] with the governing combination names."""
    _, unit, what, _ = KINDS[kind]
    avg = {k: v for k, v in ext.items() if k[0].endswith(" avg")}
    if avg:
        ext = {k: v for k, v in ext.items() if k not in avg}
        areas = {"d%d avg" % d: v for d, v in (getattr(snap, "_dom_area", None) or {}).items()}
        r.line("  area-weighted average over each domain, sum(A·v) / sum(A) (%s)%s:" % (
            unit, " · max [governing] · min [governing]" if envelope else ""))
        for dk in sorted({k[0] for k in avg}, key=lambda s: int(re.sub(r"\D", "", s) or 0)):
            an = areas.get(dk)
            head = "  %s%s:" % (dk, " (A %s m2, %d elements)" % (_n(an[0]), an[1]) if an else "")
            if envelope:
                r.line(head)
                for comp in SURF:
                    v = avg.get((dk, comp))
                    if v:
                        g = (v[0], v[1]) if abs(v[0]) > abs(v[2]) else (v[2], v[3])
                        r.line("    %s: max %s [%s] · min %s [%s] · governing |avg| %s [%s]" % (
                            comp, _n(v[2]), label_of(v[3]), _n(v[0]), label_of(v[1]), _n(abs(g[0])), label_of(g[1])))
            else:
                r.line(head + " " + " · ".join("%s %s" % (c, _n(avg[(dk, c)][0])) for c in SURF if (dk, c) in avg))
        if not ext:
            return
        r.line("  extremes over the elements:")
    comps = []
    for _, c in ext:
        if c not in comps:
            comps.append(c)
    r.line("  %s (%s)" % (what, unit))
    for comp in comps:
        keys = [k for k in ext if k[1] == comp]
        hi = max(keys, key=lambda k: ext[k][-2] if envelope else ext[k][1])
        lo = min(keys, key=lambda k: ext[k][0])
        if envelope:
            r.line("  %s: max %s %s [%s] · min %s %s [%s]" % (
                comp, hi[0], _n(ext[hi][2]), label_of(ext[hi][3]), lo[0], _n(ext[lo][0]), label_of(ext[lo][1])))
        else:
            r.line("  %s: max %s at %s · min %s at %s" % (comp, _n(ext[hi][1]), hi[0], _n(ext[lo][0]), lo[0]))
    if per_element:
        elems = []
        for k, _ in ext:
            if k not in elems:
                elems.append(k)
        for e in elems[:limit]:
            parts = []
            for comp in comps:
                v = ext.get((e, comp))
                if v:
                    parts.append("%s %s…%s" % (comp, _n(v[0]), _n(v[-2] if envelope else v[1])))
            r.line("  %s: %s" % (e, " · ".join(parts)))
        if len(elems) > limit:
            r.line("  … %d more (limit, or a narrower filter)" % (len(elems) - limit))


def _n(v):
    return "%.3g" % v if abs(v) < 0.01 and v != 0 else "%.2f" % v


def hint():
    return " | ".join(["summary", "displacements", "reactions", "forces", "surface", "design"] + list(KINDS))
