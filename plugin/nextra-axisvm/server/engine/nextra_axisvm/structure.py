"""query {scope:'structure'}: the frame checked from its numbers (ported from NextraRhinoGh 0.2.18, 2026-12-03; there a
picture of a frame showed a missing column but not a beam 400 mm too high, a duplicate or a beam on the wrong level).

AxisVM has real topology (members share nodes, supports are known), so every check is exact rather than guessed from
shapes. Reported, each with its handle:
- member ends that meet nothing: no other member, no support, no surface (an end ON another member without a node there
  is named: it looks joined in a picture but is not; 'intersect' fixes it)
- columns that stand on beams with no column or support below
- beams on a level of their own next to busy levels
- members placed twice (same two nodes, or one lying along most of another)
- parts not joined to the rest that have no support (a mechanism: the analysis fails or the part flies away)
- a column foot on the ground without a support while the other feet have one

check() is pure (plain lists, no COM) so the unit tests build frames by hand.
"""
import math

from . import conn
from .core import NxError, num
from .modeldata import Snapshot

MEMBERS = ("beam", "rib", "truss")


def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _len(v):
    return math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2])


def _p(p):
    return "(%s,%s,%s)" % (num(p[0], 3), num(p[1], 3), num(p[2], 3))


def _seg_dist(p, a, b):
    """distance of p from segment ab, and the parameter t (0..1) of the closest point"""
    ab = _sub(b, a)
    L2 = ab[0] ** 2 + ab[1] ** 2 + ab[2] ** 2
    if L2 <= 0:
        return _len(_sub(p, a)), 0.0
    t = max(0.0, min(1.0, ((p[0] - a[0]) * ab[0] + (p[1] - a[1]) * ab[1] + (p[2] - a[2]) * ab[2]) / L2))
    q = (a[0] + t * ab[0], a[1] + t * ab[1], a[2] + t * ab[2])
    return _len(_sub(p, q)), t


def _dir(a, b):
    v = _sub(b, a)
    L = _len(v)
    if L <= 1e-9:
        return None, 0
    u = (v[0] / L, v[1] / L, v[2] / L)
    return u, L


def check(nodes, lines, domains=(), supported=(), tol=0.01, limit=40):
    """nodes: {id: (x,y,z)}; lines: [(handle id, n1, n2, type)]; domains: [(id, [node ids])]; supported: node ids
    (nodal supports and the nodes of supported lines). Returns (summary lines, problems)."""
    supported = set(supported)
    ms = []
    for i, n1, n2, typ in lines:
        if typ not in MEMBERS or n1 not in nodes or n2 not in nodes:
            continue
        a, b = nodes[n1], nodes[n2]
        u, L = _dir(a, b)
        if u is None:
            continue
        kind = "column" if abs(u[2]) > 0.999 else "beam" if abs(u[2]) < 1e-3 else "member"
        if kind == "column" and a[2] > b[2]:
            n1, n2, a, b = n2, n1, b, a
        ms.append({"h": "l%d" % i, "n1": n1, "n2": n2, "a": a, "b": b, "u": u, "L": L, "kind": kind})
    if not ms:
        return ["structure check: no members (beams, ribs, trusses) found"], []

    dom_nodes = set()
    dom_boxes = []
    for _, ns in domains:
        ps = [nodes[n] for n in ns if n in nodes]
        dom_nodes.update(n for n in ns if n in nodes)
        if len(ps) >= 3:
            lo = [min(p[k] for p in ps) - tol for k in range(3)]
            hi = [max(p[k] for p in ps) + tol for k in range(3)]
            dom_boxes.append((lo, hi))

    def on_domain(n):
        if n in dom_nodes:
            return True
        p = nodes[n]
        return any(all(lo[k] <= p[k] <= hi[k] for k in range(3)) for lo, hi in dom_boxes)

    deg = {}
    for m in ms:
        for n in (m["n1"], m["n2"]):
            deg[n] = deg.get(n, 0) + 1
    ground = min(min(m["a"][2], m["b"][2]) for m in ms)
    cols = sum(1 for m in ms if m["kind"] == "column")
    beams = sum(1 for m in ms if m["kind"] == "beam")
    out = ["structure check: %d members (%d columns, %d beams, %d inclined), %d surfaces; tolerance %s m; ground z %s" % (
        len(ms), cols, beams, len(ms) - cols - beams, len(domains), num(tol, 4), num(ground, 3))]
    problems = []

    # 1. levels: the z of horizontal members; a level with very few next to busy ones
    levels = []
    for m in sorted((m for m in ms if m["kind"] == "beam"), key=lambda m: m["a"][2]):
        z = m["a"][2]
        if levels and abs(levels[-1][0] - z) <= tol:
            levels[-1][1].append(m)
        else:
            levels.append([z, [m]])
    if levels:
        out.append("levels (z of horizontal members): " + ", ".join("%s (%d)" % (num(z, 3), len(l)) for z, l in levels))
        busiest = max(len(l) for _, l in levels)
        few = max(2, busiest // 10)
        if busiest >= 4:
            for z, l in levels:
                if len(l) <= few:
                    main = sorted((x for x in levels if len(x[1]) > few), key=lambda x: abs(x[0] - z))
                    near = ""
                    if main:
                        mz, ml = main[0]
                        near = ", %s m %s the level at z %s where the other %d are" % (
                            num(abs(z - mz) , 3), "below" if z < mz else "above", num(mz, 3), len(ml))
                    names = " ".join(m["h"] for m in l[:6]) + (" (+%d)" % (len(l) - 6) if len(l) > 6 else "")
                    problems.append("%s: %s at z %s, a level of its own%s" % (
                        names, "beam" if len(l) == 1 else "beams", num(z, 3), near))

    # 2. member ends that meet nothing
    feet_sup, feet_free = 0, []
    for m in ms:
        for n, which in ((m["n1"], "start"), (m["n2"], "end")):
            p = nodes[n]
            meets = deg.get(n, 0) > 1 or n in supported or on_domain(n)
            if abs(p[2] - ground) <= tol:
                if n in supported:
                    feet_sup += 1
                elif not meets and m["kind"] == "column":
                    feet_free.append((m, n))
                continue
            if meets:
                continue
            on, gap, to = None, None, None
            for o in ms:
                if o is m:
                    continue
                d, t = _seg_dist(p, o["a"], o["b"])
                if d <= tol and 0 < t < 1:
                    on = o
                    break
                if gap is None or d < gap:
                    gap, to = d, o
            if on:
                problems.append("%s %s %s %s lies on %s but is not joined to it (no node there: intersect %s %s)" % (
                    m["h"], m["kind"], which, _p(p), on["h"], m["h"], on["h"]))
            else:
                problems.append("%s %s %s %s meets nothing%s" % (
                    m["h"], m["kind"], which, _p(p), " (nearest %s, %s m away)" % (to["h"], num(gap, 3)) if to else ""))
    if feet_sup and feet_free:
        for m, n in feet_free:
            problems.append("%s column foot n%d %s has no support (the other %d feet have one)" % (m["h"], n, _p(nodes[n]), feet_sup))

    # 3. columns standing on beams
    for c in (m for m in ms if m["kind"] == "column"):
        n, p = c["n1"], c["a"]
        if abs(p[2] - ground) <= tol or n in supported or on_domain(n):
            continue
        below = any(o["kind"] == "column" and o is not c and (o["n2"] == n or (
            abs(o["b"][2] - p[2]) <= tol and math.hypot(o["b"][0] - p[0], o["b"][1] - p[1]) <= tol)) for o in ms)
        if not below and deg.get(n, 0) > 1:
            problems.append("%s column at (%s,%s) starts at z %s with no column below (it stands on beams)" % (
                c["h"], num(p[0], 3), num(p[1], 3), num(p[2], 3)))

    # 4. members placed twice
    for i in range(len(ms)):
        for j in range(i + 1, len(ms)):
            p, q = ms[i], ms[j]
            if {p["n1"], p["n2"]} == {q["n1"], q["n2"]}:
                problems.append("%s and %s join the same two nodes (placed twice)" % (p["h"], q["h"]))
                continue
            if abs(abs(p["u"][0] * q["u"][0] + p["u"][1] * q["u"][1] + p["u"][2] * q["u"][2]) - 1) > 1e-6:
                continue
            short, long_ = (p, q) if p["L"] <= q["L"] else (q, p)
            da, ta = _seg_dist(short["a"], long_["a"], long_["b"])
            db, tb = _seg_dist(short["b"], long_["a"], long_["b"])
            if da <= tol and db <= tol:
                share = abs(tb - ta) * long_["L"] / short["L"]
                if share >= 0.3:
                    problems.append("%s and %s overlap %d%% (one lies along the other: a duplicate or a clash)" % (
                        p["h"], q["h"], round(100 * min(1, share))))

    # 5. parts not joined to the rest with no support
    parent = {}

    def find(x):
        while parent.setdefault(x, x) != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def join(a, b):
        parent[find(a)] = find(b)

    for m in ms:
        join(m["n1"], m["n2"])
    for _, ns in domains:
        ns = [n for n in ns if n in nodes]
        for n in ns[1:]:
            join(ns[0], n)
    parts = {}
    for m in ms:
        parts.setdefault(find(m["n1"]), []).append(m)
    if len(parts) > 1:
        out.append("%d separate parts (not joined by a node)" % len(parts))
        for root, pm in parts.items():
            ns = {n for m in pm for n in (m["n1"], m["n2"])}
            if not any(n in supported for n in ns) and not any(find(n) == root and n in supported for n in nodes):
                names = " ".join(m["h"] for m in pm[:6]) + (" (+%d)" % (len(pm) - 6) if len(pm) > 6 else "")
                problems.append("%s: a part not joined to the rest, with no support (the analysis fails or it moves freely)" % names)

    member_roots = set(parts)
    for i, ns in domains:
        ns = [n for n in ns if n in nodes]
        if ns and find(ns[0]) not in member_roots and not any(n in supported for n in ns):
            problems.append("d%d: a surface not joined to any member, with no support (the analysis fails or it moves freely)" % i)

    if not problems:
        out.append("no problems found: every member end meets another member, a surface or a support; no odd levels, "
                   "no members placed twice, no loose parts.")
    else:
        out.append("%d problem(s):" % len(problems))
        out += ["- " + p for p in problems[:limit]]
        if len(problems) > limit:
            out.append("… and %d more" % (len(problems) - limit))
        out.append("Tell the person about each problem you did not fix (in your reply's Check), also those that were "
                   "there before your change.")
    return out, problems


def run(a, r):
    s = conn.get()
    snap = Snapshot(s.model, loads=False)
    tol = float(a.get("tol") or 0.01)
    if not (0 < tol <= 1):
        raise NxError("tol: a distance in m, e.g. 0.01")
    nodes = {i: p for i, p in enumerate(snap.nodes) if p is not None}
    lines = [(i, L["n1"], L["n2"], L["type"]) for i, L in enumerate(snap.lines) if L is not None]
    domains = []
    for i, D in enumerate(snap.domains):
        if D is None:
            continue
        ns = []
        for li in D["lines"]:
            L = snap.lines[abs(li)] if 0 < abs(li) < len(snap.lines) else None
            if L:
                ns += [L["n1"], L["n2"]]
        domains.append((i, sorted(set(ns))))
    supported = set(snap.nsup)
    for li in snap.lsup:
        if 0 < li < len(snap.lines) and snap.lines[li]:
            supported.update((snap.lines[li]["n1"], snap.lines[li]["n2"]))
    out, _ = check(nodes, lines, domains, supported, tol)
    for line in out:
        r.line(line)
