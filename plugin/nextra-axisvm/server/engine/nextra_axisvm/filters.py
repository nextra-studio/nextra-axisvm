"""filters: the element filter language shared by query, view, ops targets and run's q(): handles 'l3 d1 n5 l4-l9',
type:/section:/material:/member: tokens, vertical|horizontal|inclined, bbox:, sel (AxisVM's selection), and the
nodes|lines|domains|supports kind words. Tokens AND together."""
from .core import NxError, like, parse_handle


def select(snap, filt, model=None):
    """Filter tokens AND together. Returns (nodes, lines, domains) id lists."""
    toks = filt.split()
    ids = {"n": [], "l": [], "d": []}
    rest = []
    for t in toks:
        h = parse_handle(t)
        if h:
            ids[h[0]] += h[1]
        else:
            rest.append(t.lower())
    explicit = any(ids.values())
    N = ids["n"] if explicit else list(range(1, len(snap.nodes)))
    L = ids["l"] if explicit else list(range(1, len(snap.lines)))
    D = ids["d"] if explicit else list(range(1, len(snap.domains)))
    N = [i for i in N if 0 < i < len(snap.nodes)]
    L = [i for i in L if 0 < i < len(snap.lines)]
    D = [i for i in D if 0 < i < len(snap.domains)]
    want = set()
    for t in rest:
        if t in ("nodes", "lines", "domains", "supports"):
            want.add(t)
            continue
        if t.startswith("type:"):
            v = t[5:]
            L = [i for i in L if like(snap.lines[i]["type"], v) or (v == "column" and snap.line_info(i)[1] == "vertical")]
            D = [i for i in D if like(snap.domains[i]["type"], v) or v in ("slab", "wall") and dom_kind(snap, i) == v]
            if not want:
                want.add("lines" if L and not D else "domains" if D and not L else "both")
        elif t.startswith(("section:", "sec:")):
            v = t.split(":", 1)[1]
            L = [i for i in L if 0 < snap.lines[i]["sec"] < len(snap.secs) and like(snap.secs[snap.lines[i]["sec"]], v)]
            D, N = [], []
        elif t.startswith(("material:", "mat:")):
            v = t.split(":", 1)[1]
            L = [i for i in L if 0 < snap.lines[i]["mat"] < len(snap.mats) and like(snap.mats[snap.lines[i]["mat"]], v)]
            D = [i for i in D if 0 < snap.domains[i]["mat"] < len(snap.mats) and like(snap.mats[snap.domains[i]["mat"]], v)]
            N = []
        elif t in ("vertical", "horizontal", "inclined"):
            L = [i for i in L if snap.line_info(i)[1].startswith(t)]
            D = [i for i in D if dom_kind(snap, i) == {"vertical": "wall", "horizontal": "slab"}.get(t, "inclined")]
            N = []
        elif t.startswith("bbox:"):
            v = [float(x) for x in t[5:].split(",")]
            lo, hi = v[:3], v[3:]
            inside = lambda p: all(lo[k] - 1e-9 <= p[k] <= hi[k] + 1e-9 for k in range(3))
            N = [i for i in N if inside(snap.nodes[i])]
            L = [i for i in L if all(inside(p) for p in snap.line_pts(i))]
            D = [i for i in D if all(inside(snap.nodes[n]) for n in snap.domains[i]["poly"])]
        elif t == "sel" and model is not None:
            N = _sel(model.Nodes, N)
            L = _sel(model.Lines, L)
            D = _sel(model.Domains, D)
        elif t.startswith("member:"):
            v = int(t.split(":")[1].lstrip("m"))
            L = [i for i in L if snap.lines[i].get("member") == v]
            N, D = [], []
        else:
            raise NxError("filter token '%s' unknown" % t,
                          "handles 'l3 d1 n5 l4-l9' · type:beam|rib|truss|plate|shell|column|slab|wall · section:IPE* · material:S* · vertical · horizontal · sel · bbox:x0,y0,z0,x1,y1,z1 · member:m5 · nodes|lines|domains|supports")
    if not explicit and not any(t.startswith("type:") for t in rest):
        L = [i for i in L if snap.lines[i]["type"] != "edge"]     # finite-element surface edges after meshing
    if "supports" in want:
        N = [i for i in N if i in snap.nsup]
        L = [i for i in L if i in snap.lsup]
        D = []
    elif want:
        if "nodes" not in want:
            N = [] if not explicit or not ids["n"] else N
        if "lines" not in want and "both" not in want:
            L = [] if not explicit or not ids["l"] else L
        if "domains" not in want and "both" not in want:
            D = [] if not explicit or not ids["d"] else D
    elif not explicit:
        N = []     # nodes only on request: lines/domains carry their node numbers
    return N, L, D


def _sel(coll, cand):
    try:
        got = coll.GetSelectedItemIds()
        got = set(got[0] if isinstance(got, tuple) else got or ())
    except Exception:
        got = set()
    return [i for i in cand if i in got]


def dom_kind(snap, i):
    area, c, nn, pts = snap.domain_info(i)
    if area <= 0:
        return "?"
    nz = abs(nn[2]) / (2 * area)
    return "slab" if nz > 0.99 else "wall" if nz < 0.01 else "inclined"
