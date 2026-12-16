"""ops: a menu of small typed AxisVM functions for the decision-API assistant (and any MCP client that enables it).

Same shape as NextraRhinoGh's `ops`: every function says what it does, what it acts on (targets) and its values as typed
slots (the decision chain's Slot shape), so a decision model can choose and fill them without writing code.
  {action:'list'}                        the menu + the model's units, load cases, combinations, sections, materials
  {action:'elements', limit?, nodes?}    what the assistant may target: handles with type, section, material, selected and
                                         box [[x,y,z lo],[x,y,z hi]] in m; nodes:true lists every node (else one summary)
  {action:'selection'}                   what is selected in AxisVM now: counts + handle ranges (limit); ids:true = raw lists
  {action:'run', fn, args, targets}      check and run one function: one AxisVM undo step + one checkpoint
  {action:'run', calls:[{fn,args,targets}, …], atomic?}
                                         a BATCH: all calls as ONE undo step + one checkpoint. A target '$2' means what
                                         call 2 made (beams, then loads on them). A failing call is reported and the
                                         others are kept ('made 3 of 4'), unless atomic:true (all or nothing).
Targets: handles 'l3' 'd1' 'n5' 'l4-l9', '$k', or a filter as in query: 'sel' (AxisVM's selection), 'type:beam',
'section:IPE*', 'vertical', 'bbox:…'.

Every function is translated to ONE shorthand line and runs through edit's own parser (edit.apply_line), so `ops run`
and `edit {ops}` give exactly the same model; the reply shows the line ('as shorthand: …').
"""
import json
import re

from . import conn, edit, undo
from .core import NxError, num, parse_handle, ranges, trunc
from .modeldata import Snapshot

LIMIT_CALLS = 200
POINT = "point"


def S(kind, name, desc, optional=False, unit=None, values=None, integer=False):
    o = {"kind": kind, "name": name, "description": desc}
    if optional:
        o["optional"] = True
    if unit:
        o["unit"] = unit
    if values:
        o["values"] = list(values)
    if integer:
        o["integer"] = True
    return o


SEC = lambda opt=False: S("section", "sec", "cross-section: a catalogue name (IPE 300, HEB 200, GL 24h is a material) "
                          "or parametric in mm: rect 160x320, rhs 200x100x8, shs 100x5, pipe 168x8, circle 300", opt)
MAT = lambda opt=False: S("material", "mat", "material: a catalogue name (S 235, S 355, C30/37, C24, GL 24h)", opt)
CASE = S("case", "case", "the load case (created if missing)")
RELEASE = ("hinge", "rigid")
LOAD_MODE = ("global", "local", "projected")
COMBO_TYPES = ("uls", "sls", "freq", "quasi", "seismic", "acc", "other")


class Op:
    def __init__(self, name, group, desc, slots=(), target=None, target_optional=False, build=None, special=None,
                 batch=True):
        self.name, self.group, self.desc, self.slots = name, group, desc, list(slots)
        self.target, self.target_optional = target, target_optional
        self.build, self.special, self.batch = build, special, batch


# ------------------------------------------------------------------ args → shorthand
def _f(v, what):
    try:
        return float(v)
    except (TypeError, ValueError):
        raise NxError("'%s' must be a number, got %r" % (what, v))


def _pt(p, what="point"):
    if isinstance(p, str) and re.fullmatch(r"n\d+", p):
        return p
    if not isinstance(p, (list, tuple)) or len(p) != 3:
        raise NxError("'%s' must be [x, y, z] in m (or a node handle 'n5')" % what)
    return ",".join(num(_f(x, what), 4) for x in p)


def _pts(args, key, least):
    P = args.get(key)
    if not isinstance(P, list) or len(P) < least:
        raise NxError("'%s' needs %d or more points [[x,y,z], …] in m" % (key, least))
    return " ".join(_pt(p, key) for p in P)


def _name(v, what):
    v = str(v or "").strip()
    if not v or re.search(r"\s|[=#@+]", v):
        raise NxError("'%s' must be one word without spaces or = # @ + (got %r)" % (what, v))
    return v


def _kv(args, *keys):
    out = []
    for key in keys:
        if args.get(key) not in (None, ""):
            out.append("%s=%s" % (key, args[key]))
    return " ".join(out)


def _rotate(a, t):
    if a.get("angle") in (None, ""):
        raise NxError("'angle' (degrees) is required")
    if not t:
        raise NxError("rotate needs targets (members, surfaces or nodes)")
    kv = ["angle=%s" % num(_f(a["angle"], "angle"), 6)]
    if a.get("about"):
        if str(a["about"]).lower() not in ("x", "y", "z"):
            raise NxError("'about' is x | y | z")
        kv.append("about=%s" % str(a["about"]).lower())
    for c in ("cx", "cy", "cz"):
        if a.get(c) not in (None, ""):
            kv.append("%s=%s" % (c, num(_f(a[c], c), 6)))
    if a.get("n") not in (None, ""):
        kv.append("n=%d" % int(_f(a["n"], "n")))
    return "rotate %s %s" % (t, " ".join(kv))


def _hole(a, t):
    hs = t.split()
    if len(hs) != 1 or not re.fullmatch(r"d\d+", hs[0]):
        raise NxError("hole: one surface as the target (d1)")
    return "hole %s %s" % (hs[0], _pts(a, "corners", 3))


def _members(word):
    def b(a, t):
        rel = []
        for end in ("start", "end"):
            if a.get(end):
                if a[end] not in RELEASE:
                    raise NxError("'%s' is %s" % (end, " | ".join(RELEASE)))
                rel.append("%s=%s" % (end, a[end]))
        geo = t if t else _pts(a, "points", 2)
        return " ".join(x for x in (word, geo, _kv(a, "sec", "mat", "axis"), " ".join(rel)) if x)
    return b


def _surface(word):
    def b(a, t):
        if a.get("t") is None:
            raise NxError("'t' (thickness in m) is required")
        geo = t if t else _pts(a, "corners", 3)
        return "%s %s t=%s%s" % (word, geo, num(_f(a["t"], "t"), 4), (" mat=%s" % a["mat"]) if a.get("mat") else "")
    return b


def _support(a, t):
    kind = a.get("kind", "fixed")
    if kind not in ("fixed", "pinned", "roller"):
        raise NxError("'kind' is fixed | pinned | roller")
    geo = t if t else (_pts(a, "points", 1) if a.get("points") else "")
    if not geo:
        raise NxError("support: give targets (nodes nN or lines lN) or points")
    return "support %s %s" % (geo, kind)


def _release(a, t):
    at, kind = a.get("at", "both"), a.get("kind", "hinge")
    if at not in ("both", "start", "end") or kind not in RELEASE:
        raise NxError("'at' is both | start | end and 'kind' is hinge | rigid")
    return "release %s %s=%s" % (t, at, kind)


def _case(a, t):
    return "case %s%s%s" % (_name(a.get("name"), "name"), " self" if a.get("self_weight") else "",
                            " group=%s" % _name(a["group"], "group") if a.get("group") else "")


def _member_load(a, t):
    pos = a.get("at")
    if pos in (None, ""):
        raise NxError("'at' is the position along the member: a ratio 0..1 (0.5 = midspan) or a length '2.4m'")
    return "load %s %s%s at=%s %s" % (_name(a.get("case"), "case"), t, " local" if a.get("mode") == "local" else "", pos,
                                      _values(a, ("fx", "fy", "fz", "mx", "my", "mz"), "kN, kNm"))


def _partial_load(a, t):
    keys = []
    for k_ in ("qx", "qy", "qz"):
        if a.get(k_) in (None, ""):
            continue
        v1 = num(_f(a[k_], k_), 6)
        k2 = k_ + "_end"
        keys.append("%s=%s" % (k_, v1 if a.get(k2) in (None, "") else "%s..%s" % (v1, num(_f(a[k2], k2), 6))))
    if not keys:
        raise NxError("give qz (and qz_end for a trapezoid), or qx/qy [kN/m]")
    fr, to = a.get("from", 0), a.get("to", 1)
    mode = a.get("mode", "global")
    if mode not in ("global", "local"):
        raise NxError("'mode' is global | local (projected only for uniform full-length loads: line_load)")
    return "load %s %s%s from=%s to=%s %s" % (_name(a.get("case"), "case"), t, " local" if mode == "local" else "", fr, to,
                                              " ".join(keys))


def _group(a, t):
    typ = a.get("type", "incidental")
    if typ not in ("permanent", "incidental", "exceptional", "seismic"):
        raise NxError("'type' is permanent | incidental | exceptional | seismic")
    fac = " ".join("%s=%s" % (k_, num(_f(a[k_], k_), 4)) for k_ in ("psi0", "psi1", "psi2", "gamma", "gamma_inf")
                   if a.get(k_) not in (None, ""))
    return ("group %s %s%s %s" % (_name(a.get("name"), "name"), typ, " exclusive" if a.get("exclusive") else "", fac)).strip()


def _kinds(a):
    k_ = a.get("kinds")
    return k_ if isinstance(k_, str) else " ".join(k_ or [])


def _values(a, keys, what):
    vals = ["%s=%s" % (k, num(_f(a[k], k), 6)) for k in keys if a.get(k) not in (None, "", 0)]
    if not vals:
        raise NxError("give at least one of %s (%s)" % (" ".join(keys), what))
    return " ".join(vals)


def _mode(a):
    m = a.get("mode", "global")
    if m not in LOAD_MODE:
        raise NxError("'mode' is global | local | projected")
    return "" if m == "global" else " " + m


def _load(keys, what, point_ok=False):
    def b(a, t):
        geo = t or (_pt(a["point"]) if point_ok and a.get("point") is not None else "")
        if not geo:
            raise NxError("no target: name the elements (or select them in AxisVM: target 'sel')")
        return "load %s %s%s %s" % (_name(a.get("case"), "case"), geo, "" if point_ok else _mode(a), _values(a, keys, what))
    return b


def _panel(a, t):
    span = a.get("span") or ""
    if (a.get("way") or "two") == "two" and span in ("", "short"):
        return "panel %s" % t
    return "panel %s %s" % (t, "span=%s" % span if span in ("x", "y") else "oneway")


def _panel_load(a, t):
    p = a.get("panel")
    try:
        p = int(p)
    except (TypeError, ValueError):
        p = 0
    if p < 1:
        raise NxError("'panel' is the load panel number (pN from the 'panel' function)")
    return "load %s p%d%s %s" % (_name(a.get("case"), "case"), p, _mode(a), _values(a, ("px", "py", "pz"), "kN/m2"))


def _combo(a, t):
    typ = a.get("type") or "other"
    if typ not in COMBO_TYPES:
        raise NxError("'type' is " + " | ".join(COMBO_TYPES))
    fac = a.get("factors")
    if not isinstance(fac, dict) or not fac:
        raise NxError("'factors' is {case: factor}, e.g. {G: 1.35, Q: 1.5}")
    expr = " + ".join("%s %s" % (num(_f(v, "factor %s" % c), 4), _name(c, "case")) for c, v in fac.items())
    return "combo %s %s = %s" % (_name(a.get("name"), "name"), typ, expr)


def _set(a, t):
    kv = _kv(a, "sec", "mat", "axis")
    if a.get("type"):
        if a["type"] not in ("beam", "rib", "truss"):
            raise NxError("'type' is beam | rib | truss")
        kv = (kv + " type=%s" % a["type"]).strip()
    if not kv:
        raise NxError("nothing to change: give sec, mat or type")
    return "set %s %s" % (t, kv)


def _arc(a, t):
    P = a.get("points")
    if not isinstance(P, list) or len(P) != 3:
        raise NxError("'points' is [start, a point on the arc, end], each [x,y,z] in m")
    typ = a.get("type", "beam")
    if typ not in ("beam", "rib", "truss", "line"):
        raise NxError("'type' is beam | rib | truss | line")
    return " ".join(x for x in ("arc", " ".join(_pt(p, "points") for p in P), _kv(a, "sec", "mat"),
                                "" if typ == "beam" else "type=%s" % typ) if x)


def _shift(word):
    def b(a, t):
        d = " ".join("%s=%s" % (k_, num(_f(a[k_], k_), 6)) for k_ in ("dx", "dy", "dz") if a.get(k_) not in (None, "", 0))
        if not d:
            raise NxError("give dx, dy and/or dz in m")
        n = ""
        if word == "copy" and a.get("copies") not in (None, "", 1):
            n = " n=%d" % int(_f(a["copies"], "copies"))
        return "%s %s %s%s" % (word, t, d, n)
    return b


def _mirror(a, t):
    pl = a.get("plane")
    m_ = re.fullmatch(r"\s*([xyz])\s*=\s*(-?[\d.]+)\s*", str(pl or ""))
    if not m_:
        raise NxError("'plane' is 'x=6', 'y=0' or 'z=3' (m)")
    return "mirror %s %s=%s" % (t, m_.group(1), m_.group(2))


def _design(a, t):
    kind = a.get("material", "steel")
    if kind not in ("steel", "timber"):
        raise NxError("'material' is steel | timber")
    return " ".join(x for x in ("design", kind, t, _kv(a, "ky", "kz"), "braced" if a.get("braced") else "") if x)


# ------------------------------------------------------------------ the menu
PTS = S("points", "points", "two or more points [[x,y,z], …] in m; a polyline gives one member per segment (when no targets)", True, "m")
CORNERS = S("points", "corners", "three or more corner points [[x,y,z], …] in m (when no targets: the contour lines)", True, "m")
AXIS = S("choice", "axis", "where the member's local z points (default automatic: z up for beams); y turns an I-section "
         "onto its weak axis for vertical loads", True, values=("z", "y", "x", "-z", "-y"))
ENDS = [S("choice", "start", "release at the start (default: rigid)", True, values=RELEASE),
        S("choice", "end", "release at the end (default: rigid)", True, values=RELEASE)]


def _menu():
    ops = []
    for w, d in (("beam", "beams (bending members) between points, or define existing lines as beams"),
                 ("column", "columns: beams, usually vertical"),
                 ("rib", "ribs: beams that stiffen a slab or wall edge"),
                 ("truss", "truss members (axial force only)")):
        ops.append(Op(w, "members", d, [PTS, SEC(True), MAT(True), AXIS] + ENDS, target="lines", target_optional=True,
                      build=_members(w)))
    for w, d in (("slab", "a slab (plate in bending) from corner points or contour lines"),
                 ("wall", "a wall (shell) from corner points or contour lines"),
                 ("shell", "a shell (bending and membrane) from corner points or contour lines"),
                 ("membrane", "a membrane (in-plane only) from corner points or contour lines")):
        ops.append(Op(w, "surfaces", d, [CORNERS, S("number", "t", "thickness", unit="m"), MAT(True)],
                      target="lines", target_optional=True, build=_surface(w)))
    ops += [
        Op("support", "supports", "supports at nodes or along lines (targets), or at points",
           [S("choice", "kind", "fixed (default) | pinned | roller (vertical only)", True, values=("fixed", "pinned", "roller")),
            S("points", "points", "points [[x,y,z], …] in m (when no targets)", True, "m")],
           target="nodes lines", target_optional=True, build=_support),
        Op("release", "members", "end releases (hinges) of members",
           [S("choice", "at", "which end (default both)", True, values=("both", "start", "end")),
            S("choice", "kind", "hinge (default) | rigid", True, values=RELEASE)], target="lines", build=_release),
        Op("rigid", "members", "make lines one rigid body: their nodes move together (rotations included), e.g. a rigid "
           "floor tying column heads", [], target="lines", build=lambda a, t: "rigid %s" % t),
        Op("set", "members", "change the section, material or type of members",
           [SEC(True), MAT(True), S("choice", "type", "member type", True, values=("beam", "rib", "truss")), AXIS],
           target="lines", build=_set),
        Op("case", "loads", "create a load case, optionally with the self-weight of all elements",
           [S("text", "name", "case name, one word (G, Q, SNOW)"), S("boolean", "self_weight", "add self-weight", True),
            S("text", "group", "the load group it belongs to (made with load_group), for automatic combinations", True)],
           build=_case),
        Op("self_weight", "loads", "self-weight of all elements into a load case", [CASE],
           build=lambda a, t: "load %s self" % _name(a.get("case"), "case")),
        Op("area_load", "loads", "uniform area load on slabs, walls or shells [kN/m²] (pz < 0 is downward)",
           [CASE, S("number", "pz", "vertical (global z)", True, "kN/m2"), S("number", "px", "x", True, "kN/m2"),
            S("number", "py", "y", True, "kN/m2"), S("choice", "mode", "global (default) | local | projected", True, values=LOAD_MODE)],
           target="domains", build=_load(("px", "py", "pz"), "kN/m2")),
        Op("panel", "loads", "a load panel on a closed loop of lines: it has no stiffness and hands area loads to the "
           "members along its edges (floors and roofs carried by beams). Two-way by default; one-way spans the short way "
           "(the long edges carry it), or along x / y. Reply: its number pN",
           [S("choice", "way", "two (default) | one", True, values=["two", "one"]),
            S("choice", "span", "one-way span direction: short (default) | x | y", True, values=["short", "x", "y"])],
           target="lines", build=_panel),
        Op("panel_load", "loads", "uniform area load on a load panel [kN/m²] (pz < 0 is downward)",
           [CASE, S("number", "panel", "load panel number (pN from 'panel')", integer=True),
            S("number", "pz", "vertical (global z)", True, "kN/m2"), S("number", "px", "x", True, "kN/m2"),
            S("number", "py", "y", True, "kN/m2"), S("choice", "mode", "global (default) | local | projected", True, values=LOAD_MODE)],
           build=_panel_load),
        Op("line_load", "loads", "uniform load along beams or ribs [kN/m] (qz < 0 is downward)",
           [CASE, S("number", "qz", "vertical (global z)", True, "kN/m"), S("number", "qx", "x", True, "kN/m"),
            S("number", "qy", "y", True, "kN/m"),
            S("choice", "mode", "global (default) | local (member axes) | projected (per m of plan length: snow)", True, values=LOAD_MODE)],
           target="lines", build=_load(("qx", "qy", "qz"), "kN/m")),
        Op("point_load", "loads", "force or moment at nodes, or at a point [kN, kNm] (fz < 0 is downward)",
           [CASE] + [S("number", x, x, True, "kNm" if x.startswith("m") else "kN") for x in ("fz", "fx", "fy", "mx", "my", "mz")]
           + [S("point", "point", "a point [x,y,z] in m (when no targets)", True, "m")],
           target="nodes", target_optional=True, build=_load(("fx", "fy", "fz", "mx", "my", "mz"), "kN, kNm", point_ok=True)),
        Op("member_point_load", "loads", "a point force or moment ON beams/ribs at a position along them [kN, kNm]; the "
           "position is measured from the member's start (the reply names that node)",
           [CASE, S("position", "at", "ratio 0..1 of the length (0.5 = midspan) or a length '2.4m'")]
           + [S("number", x, x, True, "kNm" if x.startswith("m") else "kN") for x in ("fz", "fx", "fy", "mx", "my", "mz")]
           + [S("choice", "mode", "global (default) | local (member axes)", True, values=("global", "local"))],
           target="lines", build=_member_load),
        Op("partial_load", "loads", "a distributed load on PART of beams/ribs, or a trapezoid (qz at 'from', qz_end at 'to') [kN/m]",
           [CASE, S("number", "qz", "vertical at the start of the loaded part", True, "kN/m"),
            S("number", "qz_end", "vertical at the end of the loaded part (trapezoid; default = qz)", True, "kN/m"),
            S("number", "qx", "x", True, "kN/m"), S("number", "qy", "y", True, "kN/m"),
            S("position", "from", "start: ratio 0..1 or length '1.2m' (default 0)", True),
            S("position", "to", "end: ratio 0..1 or length '4.8m' (default 1)", True),
            S("choice", "mode", "global (default) | local", True, values=("global", "local"))],
           target="lines", build=_partial_load),
        Op("temperature", "loads", "a uniform temperature change of members [deg C, + = warmer]",
           [CASE, S("number", "dt", "temperature change", unit="C")], target="lines",
           build=lambda a, t: "load %s %s dt=%s" % (_name(a.get("case"), "case"), t, num(_f(a.get("dt"), "dt"), 4))),
        Op("load_group", "loads", "a load group (permanent / variable actions with psi and gamma factors) for automatic combinations",
           [S("text", "name", "group name, one word"),
            S("choice", "type", "permanent | incidental (variable: imposed, snow, wind) | exceptional | seismic",
              values=("permanent", "incidental", "exceptional", "seismic")),
            S("number", "psi0", "combination factor", True), S("number", "psi1", "frequent", True),
            S("number", "psi2", "quasi-permanent", True), S("number", "gamma", "partial factor (unfavourable)", True),
            S("number", "gamma_inf", "partial factor (favourable)", True),
            S("boolean", "exclusive", "its cases never act together (e.g. wind directions)", True)], build=_group),
        Op("auto_combinations", "loads", "AxisVM generates the design-code combinations from the load groups",
           [S("choice", "kinds", "which (default all four)", True, values=("uls", "sls", "freq", "quasi", "uls_ab"))],
           build=lambda a, t: ("combo auto %s" % _kinds(a)).strip()),
        Op("combo", "loads", "a load combination of existing cases",
           [S("text", "name", "combination name, one word (ULS1)"),
            S("choice", "type", "uls | sls (characteristic) | freq | quasi | seismic | acc | other", values=COMBO_TYPES),
            S("factors", "factors", "{case: factor}, e.g. {G: 1.35, Q: 1.5}")], build=_combo),
        Op("arc", "members", "a true circle-arc member (one AxisVM line) from a start point through a point on the arc to an end point",
           [S("points", "points", "[start, a point on the arc, end] in m", unit="m"), SEC(True), MAT(True),
            S("choice", "type", "beam (default) | rib | truss | line (geometry only)", True, values=("beam", "rib", "truss", "line"))],
           build=_arc),
        Op("node", "geometry", "nodes at points, nothing else (a point to build from, support or load later)",
           [S("points", "points", "one or more points [[x,y,z], …] in m", unit="m")],
           build=lambda a, t: "node %s" % _pts(a, "points", 1)),
        Op("line", "geometry", "geometry lines through points (no element yet: make them beams, ribs or trusses later)",
           [S("points", "points", "two or more points [[x,y,z], …] in m: one line per segment", unit="m")],
           build=lambda a, t: "line %s" % _pts(a, "points", 2)),
        Op("split", "geometry", "split lines into equal parts (the parts keep the element type, section and loads)",
           [S("number", "n", "how many parts (default 2)", True, integer=True)], target="lines",
           build=lambda a, t: "split %s n=%d" % (t, int(_f(a.get("n", 2), "n")))),
        Op("move", "geometry", "move members, surfaces or nodes by dx/dy/dz; attached members stretch",
           [S("number", x, x, True, "m") for x in ("dx", "dy", "dz")], target="nodes lines domains", build=_shift("move")),
        Op("copy", "geometry", "copy members and surfaces by dx/dy/dz (several copies, each further); geometry, type, section, "
           "material and thickness are copied, supports and loads are not",
           [S("number", x, x, True, "m") for x in ("dx", "dy", "dz")] + [S("number", "copies", "how many copies (default 1)", True, integer=True)],
           target="lines domains", build=_shift("copy")),
        Op("mirror", "geometry", "a mirrored copy of members and surfaces about a plane x=…, y=… or z=…",
           [S("text", "plane", "the mirror plane: 'x=6' | 'y=0' | 'z=3' (m)")], target="lines domains", build=_mirror),
        Op("design", "design", "make beams steel (EN 1993) or timber (EN 1995) design members, so the analysis also gives "
           "their utilisation (results: of 'design')",
           [S("choice", "material", "steel | timber", values=("steel", "timber")),
            S("number", "ky", "buckling length factor about y (default 1)", True), S("number", "kz", "about z (default 1)", True),
            S("boolean", "braced", "fully braced: cross-section checks only, no (lateral-torsional) buckling", True)],
           target="lines", build=_design),
        Op("rotate", "geometry", "turn members, surfaces or nodes about an axis parallel to x, y or z (default z) through "
           "the middle of the targets (or cx, cy, cz); with n: n turned copies, each turned further (a polar array)",
           [S("number", "angle", "the angle in degrees (+ = counter-clockwise looking down the axis)", unit="deg"),
            S("choice", "about", "the axis: x | y | z (default z)", True, values=("x", "y", "z")),
            S("number", "cx", "centre x (default: the middle of the targets)", True, "m"),
            S("number", "cy", "centre y", True, "m"), S("number", "cz", "centre z", True, "m"),
            S("number", "n", "turned copies (default: none, the targets themselves turn)", True, integer=True)],
           target="nodes lines domains", build=_rotate),
        Op("hole", "surfaces", "an opening in a slab, wall or shell, from its corner points (inside the surface)",
           [S("points", "corners", "three or more corner points [[x,y,z], …] in m", unit="m")], target="domains", build=_hole),
        Op("add_section", "members", "add a cross-section to the model's list without placing it (catalogue or parametric)",
           [SEC()], build=lambda a, t: "sec %s" % a["sec"] if a.get("sec") else _req("sec")),
        Op("add_material", "members", "add a material to the model's list without using it yet", [MAT()],
           build=lambda a, t: "mat %s" % a["mat"] if a.get("mat") else _req("mat")),
        Op("mesh", "analysis", "mesh the surfaces (all, or the targets) with a mesh size; the analysis meshes unmeshed "
           "surfaces itself, so this is for a chosen size (not in a batch)",
           [S("number", "size", "mesh size (default: automatic)", True, "m")], target="domains", target_optional=True,
           special="edit", batch=False),
        Op("structure_check", "analysis", "check the frame from its numbers: member ends that meet nothing or lie on a member "
           "with no node there, columns standing on beams, beams on a level of their own, members placed twice, loose parts "
           "with no support (changes nothing)", [S("number", "tol", "how close counts as touching (default 0.01)", True, "m")],
           special="info", batch=False),
        Op("model", "info", "answer: what the model holds (counts, sections, materials), or one line per element matching "
           "a filter (changes nothing)",
           [S("text", "filter", "handles 'l3 d1', 'type:beam', 'section:IPE*', 'vertical', 'sel', 'bbox:…' (default: the summary)", True)],
           special="info", batch=False),
        Op("loads", "info", "answer: the load cases and combinations, or the loads of one case (changes nothing)",
           [S("text", "case", "a load case name (default: every case and combination)", True)], special="info", batch=False),
        Op("catalog", "info", "answer: search AxisVM's section and material catalogue (changes nothing)",
           [S("text", "filter", "'IPE 3*', 'HEB*', 'material C30*', 'material GL*'")], special="info", batch=False),
        Op("save", "files", "save the model as an AxisVM file (.axs)", [S("text", "path", "the file, e.g. C:/Work/frame.axs")],
           special="edit", batch=False),
        Op("export", "files", "export the model to DXF (.dxf) or IFC (.ifc)", [S("text", "path", "the file, e.g. C:/Work/frame.dxf")],
           special="edit", batch=False),
        Op("import", "files", "import a file into the open model: DXF, IFC, AxisVM (.axs) or Rhino geometry (.json from the "
           "Rhino exporter); one undo step", [S("text", "path", "the file")], special="edit", batch=False),
        Op("select", "selection", "select elements in AxisVM (so the user sees them, or for a later 'sel' target)", [],
           target="nodes lines domains", build=lambda a, t: "select %s" % t),
        Op("delete", "edit", "delete elements; AxisVM renumbers the rest (not in a batch)", [], target="nodes lines domains",
           build=lambda a, t: "delete %s" % t, batch=False),
        Op("intersect", "edit", "intersect lines so crossing members connect (fixes mesh errors; not in a batch)", [],
           target="lines", target_optional=True, build=lambda a, t: ("intersect %s" % t).strip(), batch=False),
        Op("analyze", "analysis", "run an analysis: linear (meshes unmeshed surfaces first), vibration (frequencies) or "
           "buckling (critical load factors); not in a batch",
           [S("choice", "kind", "linear (default) | nonlinear (geometric, one case) | vibration | buckling", True,
              values=("linear", "nonlinear", "vibration", "buckling")),
            S("case", "case", "nonlinear: the case to analyse; vibration: the case whose loads give the masses; buckling: the case whose loads buckle", True),
            S("number", "modes", "how many modes (vibration 6, buckling 3)", True, integer=True),
            S("number", "mesh_size", "mesh size (default: automatic)", True, "m")], special="analyze", batch=False),
        Op("design_check", "design", "steel and timber design check after an analysis: the utilisation of every design "
           "member over the ULS combinations (or a case / combination), and AxisVM opens that design tab on the governing one",
           [S("text", "of", "a case or combination name; default: every ULS combination", True),
            S("choice", "limit", "uls (default) | sls", True, values=("uls", "sls"))], special="design_check", batch=False),
        Op("tab", "display", "open a tab of AxisVM's window (changes nothing in the model)",
           [S("choice", "name", "the tab", values=("geometry", "elements", "loads", "mesh", "static", "buckling", "vibration",
                                                    "dynamic", "steel_design", "timber_design", "rc_design", "masonry", "wind", "stages"))],
           special="ui", batch=False),
        Op("show", "display", "show a result in AxisVM's window: a displacement, member force or slab force of a case or "
           "combination as contours (isosurfaces 2D or 3D), on the solid members (3D), iso-lines or diagrams, on the deformed or "
           "undeformed shape",
           [S("choice", "result", "ez (default) | ex | ey | er | nx | vy | vz | tx | my | mz | slab_mx | slab_my | slab_mxy | slab_nx | slab_ny | slab_vxz | slab_vyz",
              True, values=("ez", "ex", "ey", "er", "nx", "vy", "vz", "tx", "my", "mz", "slab_mx", "slab_my", "slab_mxy",
                            "slab_nx", "slab_ny", "slab_vxz", "slab_vyz")),
            S("text", "of", "a case or combination name (default: the newest loaded case)", True),
            S("choice", "display", "contour (isosurfaces 2D) | contour_3d (isosurfaces 3D) | solid (on the solid members of the "
              "line model, 3D) | isolines | diagram | diagram_filled | section_line | section_filled | diagram_avg | contour_avg "
              "(averaged) | none (default: diagram for member forces, else contour)", True,
              values=("contour", "contour_3d", "solid", "isolines", "diagram", "diagram_filled", "section_line", "section_filled",
                      "diagram_avg", "contour_avg", "none")),
            S("choice", "shape", "deformed (default) | undeformed", True, values=("deformed", "undeformed")),
            S("choice", "analysis", "linear (default) | nonlinear", True, values=("linear", "nonlinear")),
            S("number", "mode", "vibration / buckling: the mode shape to show (with result: vibration or buckling)", True, integer=True)],
           special="ui", batch=False),
        Op("view", "display", "AxisVM's view: the direction (front, top, side, perspective) and how it is drawn "
           "(wireframe = lines only, hidden, rendered = solid sections, textured, solid_result = results on the solid model)",
           [S("choice", "direction", "front | top | side | perspective", True, values=("front", "top", "side", "perspective")),
            S("choice", "render", "wireframe | hidden | rendered | textured | solid_result", True,
              values=("wireframe", "hidden", "rendered", "textured", "solid_result"))],
           special="ui", batch=False),
        Op("show_selected", "display", "show only the selected elements in AxisVM's window, or everything again",
           [S("boolean", "only", "true (default): only the selection · false: every element", True)], special="ui", batch=False),
        Op("results", "analysis", "answer: maximum displacement, reactions and member forces of a case or combination "
           "(changes nothing; not in a batch)", [S("text", "of", "case or combination name, or envelope:uls / envelope:sls (max/min with the governing combination), or design (steel/timber utilisation)")], special="results", batch=False),
    ]
    return ops


MENU = _menu()
BY_NAME = {o.name: o for o in MENU}
TARGET_PREFIX = {"lines": "l", "domains": "d", "nodes": "n"}


# ------------------------------------------------------------------ entry
def run(a, r):
    action = a.str("action", "list")
    if action == "list":
        return list_menu(r)
    s = conn.get()
    if action == "elements":
        return elements(s, a.int("limit", 2000), r, a.bool("nodes"))
    if action == "selection":
        # what is selected in AxisVM now, cheap enough to poll while a command-line step waits for a pick (no snapshot)
        out = {}
        for pre, coll in (("n", s.model.Nodes), ("l", s.model.Lines), ("d", s.model.Domains)):
            try:
                got = coll.GetSelectedItemIds()
                ids = got[0] if isinstance(got, tuple) else got
                out[pre] = sorted(int(i) for i in (ids or ()))
            except Exception:
                out[pre] = []
        if a.bool("ids"):                         # the panel's poll: the raw id lists
            r.line(json.dumps(out))
            return
        # for an AI: counts and handle ranges (use them as a filter: 'sel', or 'l3-l9 d2'), never thousands of ids
        lim = a.int("limit", 0)
        res = {"count": {p_: len(v) for p_, v in out.items()},
               "handles": " ".join(x for x in (ranges(out[p_][:lim] if lim else out[p_], p_) for p_ in "nld") if x)}
        if lim and any(len(v) > lim for v in out.values()):
            res["note"] = "first %d of each kind; in query/results use filter:'sel' for all of them" % lim
        r.line(trunc(json.dumps(res), 4000))
        return
    if action != "run":
        raise NxError("unknown action '%s'" % action, "action: list | elements | selection | run")
    atomic = a.bool("atomic")
    if a.has("calls"):
        calls = a.get("calls")
        if isinstance(calls, str):
            calls = json.loads(calls)
        if not isinstance(calls, list) or not calls:
            raise NxError("calls is [{fn, args, targets}, …]")
        if len(calls) > LIMIT_CALLS:
            raise NxError("at most %d calls in one batch" % LIMIT_CALLS)
        return run_calls(s, calls, r, atomic, a.str("label"))
    fn = a.str("fn")
    if not fn:
        raise NxError("fn missing", "ops {action:'list'} shows the functions")
    call = {"fn": fn, "args": a.get("args") or {}, "targets": a.get("targets") or []}
    op = _op(fn)
    if op.special:
        return _special(s, op, call, r)
    return run_calls(s, [call], r, True, a.str("label"))     # one function: all or nothing


def _op(fn):
    op = BY_NAME.get(fn)
    if not op:
        raise NxError("unknown function '%s'" % fn, "ops {action:'list'}: " + " ".join(BY_NAME))
    return op


def list_menu(r):
    fns = []
    for o in MENU:
        f = {"name": o.name, "group": o.group, "description": o.desc, "slots": o.slots}
        if o.target:
            f["target"] = o.target
            if o.target_optional:
                f["target_optional"] = True
        if not o.batch:
            f["batch"] = False
        fns.append(f)
    ctx = {"units": {"length": "m", "force": "kN", "moment": "kNm", "line_load": "kN/m", "area_load": "kN/m2"}}
    try:
        m = conn.get().model
        ctx.update(_model_lists(m))
    except Exception as e:
        ctx["model"] = "not connected: %s" % trunc(str(e), 120)
    r.line(json.dumps({"functions": fns, "model": ctx,
                       "targets": "handles l3 d1 n5 l4-l9 · $k (made by call k of a batch) · filters sel type:beam section:IPE* vertical bbox:…",
                       "batch": "{action:'run', calls:[{fn,args,targets}, …]}: one undo step"}, ensure_ascii=False))


def _model_lists(m):
    out = {}
    for key, coll in (("cases", m.LoadCases), ("combinations", m.LoadCombinations)):
        try:
            out[key] = [coll.Name[i] for i in range(1, coll.Count + 1)][:200]
        except Exception:
            out[key] = []
    for key, coll in (("sections", m.CrossSections), ("materials", m.Materials)):
        out[key] = [x for x in Snapshot._names(coll)[1:]][:200]
    return out


def _box(pts):
    pts = [p for p in pts if p]
    if not pts:
        return None
    return [[round(min(p[k] for p in pts), 4) for k in range(3)], [round(max(p[k] for p in pts), 4) for k in range(3)]]


def elements(s, limit, r, nodes=False):
    snap = Snapshot(s.model, loads=False)
    sel = {}
    for pre, coll in (("l", s.model.Lines), ("d", s.model.Domains), ("n", s.model.Nodes)):
        try:
            got = coll.GetSelectedItemIds()
            sel[pre] = set(got[0] if isinstance(got, tuple) else got or ())
        except Exception:
            sel[pre] = set()
    out = []
    for i in range(1, len(snap.lines)):
        L = snap.lines[i]
        if L["type"] == "edge":
            continue
        e = {"h": "l%d" % i, "type": L["type"], "orient": snap.line_info(i)[1].split(" az")[0],
             "box": _box([snap.nodes[L["n1"]] if L["n1"] < len(snap.nodes) else None,
                          snap.nodes[L["n2"]] if L["n2"] < len(snap.nodes) else None]),
             "ends": ["n%d" % L["n1"], "n%d" % L["n2"]]}
        if 0 < L["sec"] < len(snap.secs):
            e["sec"] = snap.secs[L["sec"]]
        if 0 < L["mat"] < len(snap.mats):
            e["mat"] = snap.mats[L["mat"]]
        if i in sel["l"]:
            e["selected"] = True
        out.append(e)
    for i in range(1, len(snap.domains)):
        D = snap.domains[i]
        e = {"h": "d%d" % i, "type": D["type"], "t_m": round(D["t"], 4),
             "box": _box([snap.nodes[n] for n in D.get("poly", []) if n < len(snap.nodes)])}
        if nodes and D.get("poly"):
            e["corners"] = ["n%d" % n for n in D["poly"]]   # its own outline nodes (not every node inside its box)
        if 0 < D["mat"] < len(snap.mats):
            e["mat"] = snap.mats[D["mat"]]
        if i in sel["d"]:
            e["selected"] = True
        out.append(e)
    sup = sorted(snap.nsup)
    if nodes:
        for i in range(1, len(snap.nodes)):
            e = {"h": "n%d" % i, "type": "node", "box": _box([snap.nodes[i]])}
            if i in snap.nsup:
                e["supported"] = True
            if i in sel["n"]:
                e["selected"] = True
            out.append(e)
        r.line(json.dumps({"total": len(out), "elements": out[:limit], "model": _model_lists(s.model)}, ensure_ascii=False))
        return
    out.append({"h": ranges(list(range(1, len(snap.nodes))), "n") or "-", "type": "nodes", "count": len(snap.nodes) - 1,
                "supported": ranges(sup, "n") if sup else "", "selected": ranges(sorted(sel["n"]), "n") if sel["n"] else ""})
    r.line(json.dumps({"total": len(out) - 1, "elements": out[:limit], "model": _model_lists(s.model)}, ensure_ascii=False))


# ------------------------------------------------------------------ targets
def _targets(op, raw, made, s, snap_box):
    if isinstance(raw, str):
        raw = raw.split()
    raw = [str(x).strip() for x in raw or [] if str(x).strip()]
    if not raw:
        if op.target and not op.target_optional:
            raise NxError("%s needs targets (%s)" % (op.name, op.target),
                          "handles l3 d1 n5, '$k' from an earlier call, or 'sel' for AxisVM's selection")
        return ""
    allowed = [TARGET_PREFIX[x] for x in (op.target or "").split()]
    if not allowed:
        raise NxError("%s takes no targets" % op.name)
    hs, filt = [], []
    for t in raw:
        mm = re.fullmatch(r"\$(\d+)", t)
        if mm:
            k_ = int(mm.group(1))
            if k_ < 1 or k_ > len(made):
                raise NxError("target %s: there is no earlier call %d" % (t, k_))
            got = [h for h in made[k_ - 1] if h[0] in allowed]
            if not got:
                raise NxError("target %s: call %d made nothing %s can act on (%s)" % (t, k_, op.name, op.target))
            hs += got
        elif parse_handle(t):
            if t[0] not in allowed:
                raise NxError("target %s: %s acts on %s" % (t, op.name, op.target))
            hs.append(t)
        else:
            filt.append(t)
    if filt:
        from .filters import select
        if snap_box[0] is None:
            snap_box[0] = Snapshot(s.model, loads=False)
        N, L, D = select(snap_box[0], " ".join(filt), s.model)
        for pre, ids in (("n", N), ("l", L), ("d", D)):
            if pre in allowed and ids:
                hs.append(ranges(ids, pre))
        if not hs:
            raise NxError("targets '%s' match nothing %s can act on (%s)" % (" ".join(filt), op.name, op.target))
    return " ".join(hs)


def _counts(m):
    return m.Nodes.Count, m.Lines.Count, m.Domains.Count


def _made(before, after):
    out = []
    for pre, b, a_ in zip("nld", before, after):
        out += ["%s%d" % (pre, i) for i in range(b + 1, a_ + 1)]
    return out


# ------------------------------------------------------------------ run
def to_lines(calls):
    """The shorthand line of each call, without running it (used by tests: ops == edit, by construction)."""
    return [_op(c["fn"]).build(c.get("args") or {}, " ".join(c.get("targets") or [])) for c in calls]


def run_calls(s, calls, r, atomic, label=None):
    plan = []
    for i, c in enumerate(calls, 1):
        if not isinstance(c, dict) or not c.get("fn"):
            raise NxError("call %d is not {fn, args, targets}" % i)
        op = _op(c["fn"])
        if len(calls) > 1 and not op.batch:
            raise NxError("%s cannot run in a batch" % op.name, "run it on its own: ops {action:'run', fn:'%s', …}" % op.name)
        if op.special:
            return _special(s, op, c, r)
        args = c.get("args") or {}
        if isinstance(args, str):
            args = json.loads(args)
        plan.append((op, args, c.get("targets")))
    names = ", ".join(dict.fromkeys(p[0].name for p in plan))
    label = label or ("Nextra ops: %s" % names if len(plan) == 1 else "Nextra ops: %d calls (%s)" % (len(plan), trunc(names, 60)))
    out, made = [], []
    ok = [0]
    with undo.step(s, label, r, report=True):
        ctx = edit.Ctx(s, r)
        snap_box = [None]
        for i, (op, args, tg) in enumerate(plan, 1):
            before = _counts(ctx.m)
            line = None
            try:
                line = op.build(args, _targets(op, tg, made, s, snap_box))
                res = edit.apply_line(ctx, line)
                ok[0] += 1
                out.append("%d. %s: %s  [as shorthand: %s]" % (i, op.name, res or "ok", trunc(line, 140)))
            except Exception as e:
                msg = edit._err_text(e)
                if atomic:
                    out.append("%d. %s FAILED: %s%s" % (i, op.name, msg, "  [%s]" % trunc(line, 140) if line else ""))
                    r.lines += out
                    raise NxError("%s: stopped at call %d; everything reverted (0/%d applied)"
                                  % ("atomic" if len(plan) > 1 else op.name, i, len(plan)))
                out.append("%d. %s FAILED: %s%s" % (i, op.name, msg, "  [%s]" % trunc(line, 140) if line else ""))
            after = _counts(ctx.m)
            made.append(_made(before, after))
            snap_box[0] = None                                       # the model changed: filters re-read it
        head = ("made the call" if len(plan) == 1 else "made all %d calls" % ok[0]) if ok[0] == len(plan) else \
            "made %d of %d calls" % (ok[0], len(plan))
        r.lines[:0] = [head] + out
        if ok[0] == 0:
            r.ok = False
    if not r.ok:
        r.lines[0] = "none of the %d calls worked" % len(plan)


def _ui(s, name, args, r):
    """AxisVM's window on request: works also with the preference follow: off"""
    from . import follow
    if name == "tab":
        r.line("AxisVM shows the %s tab" % follow.set_tab(s, args.get("name")))
        return
    if name == "view":
        if not args.get("direction") and not args.get("render"):
            raise NxError("view: give direction (front | top | side | perspective) and/or render (wireframe | hidden | rendered | textured | solid_result)")
        r.line("AxisVM's view: " + follow.set_view(s, args.get("direction"), args.get("render")))
        return
    if name == "show_selected":
        only = args.get("only", True)
        only = only if isinstance(only, bool) else str(only).lower() not in ("false", "no", "off", "0", "all")
        r.line(follow.set_only_selected(s, only))
        return
    # show: a result of a case or combination
    m = s.model
    snap = Snapshot(m, loads=False)
    from .modeldata import case_id
    of = str(args.get("of") or "").strip()
    combo = False
    if of:
        cid = case_id(snap.cases, of)
        if not cid:
            cid, combo = case_id(snap.combos, of), True
        if not cid:
            raise NxError("no case or combination '%s'" % of, "cases: %s · combinations: %s" % (
                ", ".join(c for c in snap.cases if c) or "-", ", ".join(c for c in snap.combos if c) or "-"))
    else:
        try:
            n = m.Loads.Count
            cid = m.Loads.LoadCaseId[n] if n else 1
        except Exception:
            cid = 1
    res = str(args.get("result") or "ez").lower()
    if res in ("vibration", "buckling") or args.get("mode"):
        r.line("AxisVM shows " + follow.set_mode(s, res if res in ("vibration", "buckling") else "vibration", args.get("mode") or 1, cid))
        return
    r.line("AxisVM shows " + follow.set_static(s, cid, combo, res, args.get("display"),
                                               str(args.get("shape") or "deformed").lower() != "undeformed",
                                               str(args.get("analysis") or "").lower().startswith("non")))


def _req(name):
    raise NxError("'%s' is required" % name)


def _info(s, name, args, r):
    from . import query
    from .core import Args
    if name == "structure_check":
        q = {"scope": "structure"}
        if args.get("tol") not in (None, ""):
            q["tol"] = _f(args["tol"], "tol")
    elif name == "model":
        q = {"scope": "model"}
        if args.get("filter"):
            q["filter"] = str(args["filter"])
    elif name == "loads":
        q = {"scope": "loads"}
        if args.get("case"):
            q["filter"] = "case:%s" % args["case"]
    else:
        if not args.get("filter"):
            raise NxError("'filter' is required, e.g. 'IPE 3*' or 'material C30*'")
        q = {"scope": "catalog", "filter": str(args["filter"])}
    query.run(Args(q), r)


def _edit(s, name, args, c, r):
    """mesh and the file functions: the edit tool's own code (same checks, same undo step)"""
    from .core import Args
    if name == "mesh":
        t = c.get("targets") or []
        t = " ".join(t) if isinstance(t, list) else str(t)
        if any(not re.fullmatch(r"d\d+(-d?\d+)?", x) for x in t.split()):
            raise NxError("mesh targets are surfaces: d1 d2 d3-d5")
        spec = (t or "all") + (" size=%s" % num(_f(args["size"], "size"), 4) if args.get("size") not in (None, "") else "")
        return edit.run(Args({"mesh": spec}), r)
    p = str(args.get("path") or "").strip()
    if not p:
        raise NxError("'path' is required (a full file path)")
    return edit.run(Args({name: p}), r)


def _special(s, op, c, r):
    args = c.get("args") or {}
    if op.special == "info":
        return _info(s, op.name, args, r)
    if op.special == "edit":
        return _edit(s, op.name, args, c, r)
    if op.special == "analyze":
        edit.EIGEN.clear()
        edit.EIGEN.update(analysis_case=args.get("case"), modes=args.get("modes"))
        edit.analyze(s, args.get("kind") or "linear", args.get("mesh_size"), r)
        return
    if op.special == "design_check":
        from . import query
        from .core import Args
        of = str(args.get("of") or "").strip()
        q = {"kind": "design"}
        if of:
            q["combo" if of in _model_lists(s.model).get("combinations", []) else "case"] = of
        elif str(args.get("limit") or "uls").lower() == "sls":
            q["combo"] = "envelope:sls"
        query.results_query(Args(q), r)
        return
    if op.special == "ui":
        return _ui(s, op.name, args, r)
    if op.special == "results":
        from . import query
        from .core import Args
        of = str(args.get("of") or "").strip()
        if not of:
            raise NxError("'of' is a case or combination name")
        names = _model_lists(s.model)
        if of.lower() == "design":
            query.results_query(Args({"kind": "design"}), r)
        else:
            key = "combo" if of in names.get("combinations", []) or of.lower().startswith("envelope") else "case"
            query.results_query(Args({key: of}), r)
        return
    raise NxError("unknown special %s" % op.special)
