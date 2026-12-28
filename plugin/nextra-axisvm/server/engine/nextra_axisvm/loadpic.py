"""Loads in the slider window's picture (parametric.picture), as an engineer draws them: a line load is a band with arrows along the
bar, a surface load a plate of arrows over the surface, a point load one large arrow where it acts, a moment a curved arrow. The
height follows the value, among loads of the same sort. No AxisVM needed, and quick: it runs for every step of a slider."""
import math

UNITS = {"q": "kN/m", "p": "kN/m²", "f": "kN", "m": "kNm"}
_ring = [(math.cos(i * math.pi / 3), math.sin(i * math.pi / 3)) for i in range(7)]


def _add(a, b, f=1.0): return (a[0] + b[0] * f, a[1] + b[1] * f, a[2] + b[2] * f)
def _dot(a, b): return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
def _cross(a, b): return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])
def _len(a): return math.sqrt(_dot(a, a))
def _unit(a): n = _len(a); return (a[0] / n, a[1] / n, a[2] / n) if n > 1e-12 else (0.0, 0.0, 1.0)
def _mid(pts): return tuple(sum(c) / len(pts) for c in zip(*pts))


def _across(d):
    u = _unit(_cross(d, (0, 0, 1) if abs(d[2]) < 0.9 else (1, 0, 0)))
    return u, _cross(d, u)


def _normal(pts):
    n = (0.0, 0.0, 0.0)
    for a, b in zip(pts, pts[1:] + pts[:1]):
        n = _add(n, _cross(a, b))
    n = _unit(n)
    return n if n[2] > -1e-9 else (-n[0], -n[1], -n[2])


def _axes(pts):
    """local x, y, z of a bar or a surface, as AxisVM sets them when nothing else is asked for"""
    if len(pts) == 2:
        x = _unit(_add(pts[1], pts[0], -1))
        z = (1.0, 0.0, 0.0) if abs(x[2]) > 0.999 else _unit(_add((0, 0, 1), x, -x[2]))
        return x, _cross(z, x), z
    z = _normal(pts)
    x = _unit(_add((1, 0, 0), z, -z[0])) if abs(z[0]) < 0.999 else (0.0, 1.0, 0.0)
    return x, _cross(z, x), z


class Sketch:
    def __init__(self, size):
        self.seg, self.tri, self.band, self.tags = [], [], [], []
        self.s = size * 0.018

    def head(self, tip, d, k=1.0):
        u, v = _across(d)
        c, r = _add(tip, d, -1.5 * k * self.s), 0.42 * k * self.s
        p = [_add(_add(c, u, a * r), v, b * r) for a, b in _ring]
        for a, b in zip(p, p[1:]):
            self.tri += (*tip, *a, *b, *c, *b, *a)

    def arrow(self, tip, d, length, k=1.0):
        self.seg += (*_add(tip, d, -length), *_add(tip, d, -1.2 * k * self.s))
        self.head(tip, d, k)

    def outline(self, pts, closed):
        for a, b in zip(pts, pts[1:] + pts[:1] if closed else pts[1:]):
            self.seg += (*a, *b)

    def fill(self, pts):
        for i in range(1, len(pts) - 1):
            self.band += (*pts[0], *pts[i], *pts[i + 1])


def _inside(p, poly):
    hit = False
    for (x1, y1), (x2, y2) in zip(poly, poly[1:] + poly[:1]):
        if (y1 > p[1]) != (y2 > p[1]) and p[0] < (x2 - x1) * (p[1] - y1) / (y2 - y1) + x1:
            hit = not hit
    return hit


def draw(loads, parts, size, num):
    """Sketch with seg, tri, band (see-through) and tags [[x, y, z, text]]"""
    k, s = Sketch(size), size * 0.018
    rows = []                                              # (kind, value, direction, where, load)
    for l in loads:
        q, on = l["q"], l["on"]
        pts = [tuple(c) for c in parts[on]["pts"]] if isinstance(on, str) else [tuple(on)]
        ax = _axes(pts) if q.get("local") and len(pts) > 1 else None
        for kind in "qpfm":
            v = tuple(0.0 if isinstance(q.get(kind + c), (bool, str)) else float(q.get(kind + c) or 0) for c in "xyz")
            n = _len(v)
            if n:
                rows.append((kind, n, _unit(_add(_add(tuple(c * v[0] for c in ax[0]), ax[1], v[1]), ax[2], v[2]) if ax else v), pts, l))
        if q.get("dt"):
            k.tags.append((*_mid(pts), "%s ΔT %s °C" % (l["case"], num(q["dt"]))))
    most, seen, high = {}, {}, {}
    for kind, n, *_ in rows:
        most[kind] = max(most.get(kind, 0), n)
    run = sum(math.dist(*r[3]) for r in rows if r[0] == "q" and len(r[3]) == 2)
    step = max(size * 0.04, run / 400)                     # a large model gets fewer arrows, not more work
    area = sum(_len(_cross(_add(r[3][1], r[3][0], -1), _add(r[3][-1], r[3][0], -1))) for r in rows if r[0] == "p" and len(r[3]) > 2)
    grid = max(size * 0.07, math.sqrt(area / 400))
    for kind, n, d, pts, l in rows:
        tall = s * {"q": 4.2, "p": 4.2, "f": 7.0, "m": 2.6}[kind] * (0.4 + 0.6 * math.sqrt(n / most[kind]))
        if kind in "qp" and len(pts) > 1:
            axis = _axes(pts)[0]
            flat = abs(_dot(d, axis)) > 0.95 if len(pts) == 2 else abs(_dot(d, _normal(pts))) < 0.3
            key = (str(l["on"]), tuple(round(c, 2) for c in d))
            low = high.get(key, 0.0)                       # two cases on one bar stand on each other
            high[key] = low + tall + 0.6 * s
        if kind == "q" and len(pts) == 2:
            L, m = math.dist(*pts), max(1, round(math.dist(*pts) / step))
            at = [_add(pts[0], axis, L * i / m) for i in range(m + 1)]
            if flat:                                       # along the bar: a row of arrows beside it
                side = _across(axis)[1]
                for a in at[1:] if _dot(d, axis) > 0 else at[:-1]:
                    k.arrow(_add(a, side, 1.2 * s + low), d, min(L / m, 3 * s) * 0.85, 0.8)
                top = [_add(p, side, 1.2 * s + low) for p in pts]
            else:
                foot, top = [_add(p, d, -low) for p in pts], [_add(p, d, -low - tall) for p in pts]
                k.fill([foot[0], foot[1], top[1], top[0]])
                k.outline(top, False)
                for a in at:
                    k.arrow(_add(a, d, -low), d, tall, 0.8)
            tag = _mid(top)
        elif kind == "p" and len(pts) > 2:
            x, y, z = _axes(pts)
            o, up = pts[0], (0.0, 0.0, 0.0) if not flat else tuple(c * 1.2 * s for c in z)
            poly = [(_dot(_add(p, o, -1), x), _dot(_add(p, o, -1), y)) for p in pts]
            top = [_add(_add(p, up), d, 0.0 if flat else -low - tall) for p in pts]
            k.fill(top)
            k.outline(top, True)
            (x0, x1), (y0, y1) = ((min(c), max(c)) for c in zip(*poly))
            nx, ny = max(1, round((x1 - x0) / grid)), max(1, round((y1 - y0) / grid))
            for i in range(nx):
                for j in range(ny):
                    c = (x0 + (x1 - x0) * (i + 0.5) / nx, y0 + (y1 - y0) * (j + 0.5) / ny)
                    if _inside(c, poly):
                        a = _add(_add(_add(o, x, c[0]), y, c[1]), up)
                        k.arrow(_add(a, d, 0.0 if flat else -low), d, grid * 0.6 if flat else tall, 0.8)
            if not flat:
                for p, t in zip(pts, top):
                    k.seg += (*_add(p, d, -low), *t)
            tag = _mid(top)
        else:
            a = pts[0]
            if len(pts) == 2:
                w = l["q"].get("at")
                a = _add(pts[0], _add(pts[1], pts[0], -1), min(max(float(0.5 if w is None else w), 0.0), 1.0))
            elif len(pts) > 2:
                a = _mid(pts)
            if kind == "m":                                # turns about d, by the right hand
                u, v = _across(d)
                arc = [_add(_add(a, u, tall * math.cos(t)), v, tall * math.sin(t)) for t in (i * math.pi / 10 for i in range(16))]
                k.outline(arc[:-1], False)
                k.head(arc[-1], _unit(_add(arc[-1], arc[-3], -1)), 1.1)
                tag = _add(a, v, 1.3 * tall)
            else:
                k.arrow(a, d, tall, 1.5)
                tag = _add(a, d, -tall)
        what = (l["case"], kind, round(n, 4), tuple(round(c, 1) for c in d))
        seen.setdefault(what, []).append(tag)
    for (case, kind, n, _), at in seen.items():            # the same value many times is written once, near the middle
        c = _mid(at)
        k.tags.append((*min(at, key=lambda p: math.dist(p, c)), "%s %s %s" % (case, num(n), UNITS[kind])))
    return k
