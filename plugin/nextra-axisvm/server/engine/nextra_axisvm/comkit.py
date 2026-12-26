"""Verified building blocks on top of the raw AxisVM COM API (units: m, kN, kNm; ids are 1-based AxisVM numbers).

Used by the `edit` shorthand and available in `run` as `kit`. Every function raises NxError with the AxisVM error
name when AxisVM rejects something, so callers never continue with an id <= 0.
"""
import math
import re

from .conn import ax, error_name
from .core import NxError

RIGID = 1e10          # kN/m or kNm/rad: AxisVM's usual "rigid" support stiffness


def code(r):
    """The AxisVM return code of a COM call: the last element of a tuple/list result, or the result itself."""
    return r[-1] if isinstance(r, (tuple, list)) else r


def check(r, what):
    c = code(r)
    if c is None or (isinstance(c, (int, float)) and c <= 0):
        raise NxError("AxisVM rejected %s (%s)" % (what, error_name(c) if isinstance(c, int) else c))
    return c


def rec(name, **fields):
    r = getattr(ax(), name)()
    for k, v in fields.items():
        setattr(r, k, v)
    return r


# ------------------------------------------------------------------ nodes / lines
class NodeIndex:
    """Coordinate lookup so the same point always becomes the same AxisVM node (tolerance in m)."""

    def __init__(self, model, tol=1e-3):
        self.model, self.tol, self.grid, self.coord = model, tol, {}, {}
        n = model.Nodes.Count
        if n:
            coords = model.Nodes.BulkGetCoord(list(range(1, n + 1)))[0]
            for i, p in enumerate(coords, 1):
                self._put(i, (p.x, p.y, p.z))
        self.created = []

    def _key(self, p):
        return tuple(int(math.floor(c / self.tol)) for c in p)

    def _put(self, i, p):
        self.grid.setdefault(self._key(p), []).append((i, p))
        self.coord[i] = p

    def on_segment(self, a, b, among=None):
        """Existing nodes (or only those in `among`) strictly between nodes a and b on the straight segment,
        ordered from a to b."""
        p, q = self.coord.get(a), self.coord.get(b)
        if p is None or q is None:
            return []
        d = [q[k] - p[k] for k in range(3)]
        L2 = sum(c * c for c in d)
        if L2 <= 0:
            return []
        out = []
        cand = self.coord.items() if among is None else ((i, self.coord[i]) for i in among if i in self.coord)
        for i, r in cand:
            if i in (a, b):
                continue
            t = sum((r[k] - p[k]) * d[k] for k in range(3)) / L2
            if t <= 1e-9 or t >= 1 - 1e-9:
                continue
            if max(abs(p[k] + t * d[k] - r[k]) for k in range(3)) <= self.tol:
                out.append((t, i))
        return [i for _, i in sorted(out)]

    def find(self, p):
        k = self._key(p)
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for dz in (-1, 0, 1):
                    for i, q in self.grid.get((k[0] + dx, k[1] + dy, k[2] + dz), ()):
                        if max(abs(a - b) for a, b in zip(p, q)) <= self.tol:
                            return i
        return 0

    def get(self, p):
        p = tuple(float(c) for c in p)
        i = self.find(p)
        if i:
            return i
        i = check(self.model.Nodes.Add(*p), "node %s" % (p,))
        self._put(i, p)
        self.created.append(i)
        return i

    def add_many(self, points):
        """Create every missing point with ONE Nodes.BulkAdd (instead of one COM call per node)."""
        new = []
        seen = NodeIndex.__new__(NodeIndex)
        seen.tol, seen.grid, seen.coord = self.tol, {}, {}
        for p in points:
            p = tuple(float(c) for c in p)
            if not self.find(p) and not seen.find(p):
                seen._put(len(new) + 1, p)
                new.append(p)
        if not new:
            return
        res = self.model.Nodes.BulkAdd([rec("RPoint3d", x=p[0], y=p[1], z=p[2]) for p in new])
        ids = list(res[0]) if isinstance(res, tuple) else []
        if code(res) is None or code(res) <= 0 or len(ids) != len(new) or any(i <= 0 for i in ids):
            for p in new:                      # bulk refused: one by one, with per-node errors
                if not self.find(p):
                    self.get(p)
            return
        for i, p in zip(ids, new):
            self._put(i, p)
            self.created.append(i)


def chain(model, ni, n1, n2, split=True):
    """Lines from n1 to n2, split at every existing node lying on the segment (so members connect and slab edges
    reuse beam lines instead of overlapping them). Returns [(line id, created?)]."""
    seq = [n1] + (ni.on_segment(n1, n2) if split else []) + [n2]
    return [line_between(model, a, b) for a, b in zip(seq, seq[1:])]


def line_between(model, n1, n2):
    """Existing straight line n1-n2 (either direction) or a new one."""
    try:
        for lid in model.Nodes.GetConnectedLines(n1)[0] or ():
            ln = model.Lines.Item[lid]
            if {ln.StartNode, ln.EndNode} == {n1, n2}:
                return lid, False
    except Exception:
        pass
    a = ax()
    lid = check(model.Lines.Add(n1, n2, a.lgtStraightLine, a.RLineGeomData()), "line n%d-n%d" % (n1, n2))
    if isinstance(lid, tuple):
        lid = lid[-1]
    return lid, True


# ------------------------------------------------------------------ materials / sections
def names(coll):
    """[None, name1, name2, …] of an AxisVM collection (materials, sections): index = AxisVM id; '?' if unreadable."""
    out = [None]
    for i in range(1, coll.Count + 1):
        try:
            out.append(coll.Item[i].Name)
        except Exception:
            out.append("?")
    return out


def _names(coll):
    """name -> id (the first id of a name)."""
    out = {}
    for i, n in enumerate(names(coll)):
        if i and n != "?" and n not in out:
            out[n] = i
    return out


def _compact(s):
    return re.sub(r"[\s_\-]", "", s).lower()


def index_of(coll, name):
    """Id of the item with exactly this name (one COM call, ~3 ms), else 0. Reading the names one by one costs
    0.2-0.3 s per cross-section (AxisVM builds the whole section object for .Item[i]): a 640-beam edit spent 96 % of
    its time there (stadium, 2026-12-16)."""
    try:
        r = code(coll.IndexOf(name))
    except Exception:
        return 0
    return r if isinstance(r, int) and 0 < r <= coll.Count else 0


def _lookup(coll, name, known):
    """Existing id by exact name, else by name ignoring case/spaces/dashes. `known` (compact name -> id, kept for one
    edit call) is filled from one read of all names, so a call reads them at most once."""
    i = index_of(coll, name)
    if i:
        return i
    if known is not None:
        if "\0read" not in known:
            for n, j in _names(coll).items():
                known.setdefault(_compact(n), j)
            known["\0read"] = True
        return known.get(_compact(name), 0)
    want = _compact(name)
    for n, j in _names(coll).items():
        if _compact(n) == want:
            return j
    return 0


def material(model, name, known=None):
    """Existing material by name, else from the AxisVM catalog (model's design code first, then Eurocode)."""
    i = _lookup(model.Materials, name, known)
    if i:
        return i
    a = ax()
    codes = []
    try:
        codes.append(model.Settings.NationalDesignCode)
    except Exception:
        pass
    codes.append(a.ndcEuroCode)
    variants = [name, re.sub(r"^([A-Za-z]+)\s*(\d)", r"\1 \2", name), name.replace(" ", "")]
    for c in codes:
        for v in dict.fromkeys(variants):
            try:
                r = model.Materials.AddFromCatalog(c, v)
            except Exception:
                r = 0
            if code(r) and code(r) > 0:
                return code(r)
    raise NxError("material '%s' not in the AxisVM catalog" % name,
                  "search it: query {scope:'catalog', filter:'material %s'}" % name.split()[0])


SHAPES = ("csseI", "csseU", "csseL", "csseT", "cssePipe", "csseBox", "csseRectangleHollow", "csseCircleHollow", "csseC", "csseZ")
PARAM = re.compile(r"^(rect|rhs|shs|pipe|chs|circle|round)\s+([\d.]+)(?:\s*[x*/ ]\s*([\d.]+))?(?:\s*[x*/ ]\s*([\d.]+))?(?:\s*[x*/ ]\s*([\d.]+))?$", re.I)


def section(model, spec, unit=0.001, known=None):
    """Existing section by name; parametric 'rect 300x500' / 'rhs 200x100x8' / 'pipe 168.3x8' / 'circle 400'
    (dimensions in mm unless unit says otherwise); else a catalog profile ('IPE 300', 'HEB200', 'SHS 100x100x5').
    known: see _lookup (one edit call's name cache)."""
    spec = spec.strip()
    i = _lookup(model.CrossSections, spec, known)
    if i:
        return i
    a = ax()
    cs = model.CrossSections
    m = PARAM.match(spec)
    if m:
        kind = m.group(1).lower()
        d = [float(x) * unit for x in m.groups()[1:] if x]
        try:
            if kind == "rect" and len(d) == 2:
                return check(cs.AddRectangular(spec, d[0], d[1], a.cspOther), "section " + spec)
            if kind in ("rhs", "shs") and (len(d) == 3 or (kind == "shs" and len(d) == 2)):
                b, h, t = d if len(d) == 3 else (d[0], d[0], d[1])      # SHS 120x120x6 and SHS 120x6
                return check(cs.AddRectangularHollow(spec, b, h, t, t), "section " + spec)
            if kind in ("pipe", "chs") and len(d) == 2:
                # a pipe refuses cspOther and cspWelded (cseNotAllowedProcessForShape, X8 2026-12-16): rolled, else cold-formed
                r = cs.AddPipe(spec, d[0], d[1], a.cspRolled)
                if not (code(r) and code(r) > 0):
                    r = cs.AddPipe(spec, d[0], d[1], a.cspColdFormed)
                return check(r, "section " + spec)
            if kind in ("circle", "round") and len(d) == 1:
                return check(cs.AddCircle(spec, d[0]), "section " + spec)
        except NxError:
            raise
        except Exception as e:
            raise NxError("section '%s' failed: %s" % (spec, e))
        raise NxError("parametric section '%s' not understood" % spec, "rect BxH · rhs BxHxT · shs BxT · pipe DxT · circle D (mm)")
    base = re.sub(r"\s+", " ", spec)
    variants = [base, re.sub(r"^([A-Za-z]+)\s*(\d)", r"\1 \2", base), base.replace(" ", ""), base.upper()]
    for v in dict.fromkeys(variants):
        for sh in SHAPES:
            try:
                r = cs.AddFromCatalog_V161(getattr(a, sh), v)
            except Exception:
                r = 0
            if code(r) and code(r) > 0:
                return code(r)
    raise NxError("cross-section '%s' not found in the AxisVM catalog" % spec,
                  "search: query {scope:'catalog', filter:'%s'} · or parametric 'rect 300x500'" % spec.split()[0])


# ------------------------------------------------------------------ elements
def define_line(model, lid, kind, mat, sec, sec_end=None):
    a = ax()
    ln = model.Lines.Item[lid]
    sec_end = sec_end or sec
    if kind == "truss":
        r = ln.DefineAsTruss(mat, sec, a.lnlTensionAndCompression, 0.0)
    elif kind == "rib":
        r = ln.DefineAsRib(mat, sec, sec_end, a.RPoint3d(), a.RPoint3d())
    else:
        r = ln.DefineAsBeam(mat, sec, sec_end, a.RPoint3d(), a.RPoint3d())
    return check(r, "%s on l%d" % (kind, lid))


SURF = {"plate": "stPlate", "slab": "stPlate", "shell": "stShell", "wall": "stShell",
        "membrane": "stMembraneStress", "membrane_strain": "stMembraneStrain"}


def domain(model, line_ids, kind, thickness, mat):
    a = ax()
    attr = a.RSurfaceAttr()
    attr.SurfaceType = getattr(a, SURF.get(kind, "stShell"))
    attr.Thickness = float(thickness)
    attr.MaterialId = mat
    return check(model.Domains.Add(list(line_ids), attr), "%s domain" % kind)


def stiffness(spec):
    """'fixed' | 'pinned' | 'roller' (z only) | 'x,y,z' axes subset like 'xyz' / 'z' | six numbers 'kx,ky,kz,kxx,kyy,kzz'."""
    s = spec.strip().lower()
    if s in ("fixed", "fix", "clamped", "rigid"):
        k = [RIGID] * 6
    elif s in ("pinned", "pin", "hinged"):
        k = [RIGID] * 3 + [0, 0, 0]
    elif s in ("roller", "rollerz", "roller-z"):
        k = [0, 0, RIGID, 0, 0, 0]
    elif re.fullmatch(r"[xyz]+(r[xyz]+)?", s):
        t, _, r = s.partition("r")
        k = [RIGID if c in t else 0 for c in "xyz"] + [RIGID if c in r else 0 for c in "xyz"]
    else:
        try:
            k = [float(v) for v in re.split(r"[,\s]+", s) if v]
        except ValueError:
            k = []
        if len(k) != 6:
            raise NxError("support '%s' not understood" % spec, "fixed | pinned | roller | xyz | xyzrz | k=kx,ky,kz,kxx,kyy,kzz")
    st = ax().RStiffnesses()
    for f, v in zip(("x", "y", "z", "xx", "yy", "zz"), k):
        setattr(st, f, v)
    return st


def nodal_support(model, node, spec):
    a = ax()
    return check(model.NodalSupports.AddNodalGlobal(stiffness(spec), a.RNonLinearity(), a.RResistances(), node),
                 "support at n%d" % node)


def line_support(model, lid, spec, domains=()):
    """Global line support. On a domain edge AxisVM needs the domain id(s) the edge belongs to."""
    a = ax()
    d = list(domains) + [0, 0]
    return check(model.LineSupports.AddEdgeGlobal(stiffness(spec), a.RNonLinearity(), a.RResistances(), lid, 0, 0, d[0], d[1]),
                 "line support on l%d" % lid)


def release_dofs(spec):
    """'hinge'/'pin' -> ('yy','zz') · 'rigid' -> () · 'free:yy,zz' -> ('yy','zz'); anything else raises."""
    s = spec.strip().lower()
    free = {"hinge": ("yy", "zz"), "pin": ("yy", "zz"), "pinned": ("yy", "zz"), "rigid": ()}.get(s)
    if free is None:
        word, _, dofs = s.partition(":")
        free = tuple(x.strip() for x in dofs.split(",") if x.strip())
        if word != "free" or not free or any(x not in ("x", "y", "z", "xx", "yy", "zz") for x in free):
            raise NxError("release '%s' not understood" % spec,
                          "hinge | rigid | free:yy,zz (dofs x y z xx yy zz). Semi-rigid springs: run with SetStartReleases")
    return free


def releases(model, lid, start=None, end=None):
    """start/end: 'hinge' (all rotations free except torsion) | 'pin' (same) | 'free:yy,zz' | 'rigid'."""
    a = ax()
    ln = model.Lines.Item[lid]
    for which, spec in (("Start", start), ("End", end)):
        if not spec:
            continue
        free = release_dofs(spec)
        cur = getattr(ln, "Get%sReleases" % which)()[0]
        for dof in ("x", "y", "z", "xx", "yy", "zz"):
            r = getattr(cur, dof)
            r.ReleaseType = a.rtHinged if dof in free else a.rtRigid
            setattr(cur, dof, r)
        check(getattr(ln, "Set%sReleases" % which)(cur), "%s release on l%d" % (which.lower(), lid))


# ------------------------------------------------------------------ loads
def load_case(model, name, create=True, group=0):
    """The case id (created if missing). group: a load group id for a NEW case (AddWithGroup, as the Rhino import)."""
    lc = model.LoadCases
    for i in range(1, lc.Count + 1):
        if lc.Name[i] == name:
            return i, False
    if not create:
        raise NxError("load case '%s' does not exist" % name)
    if group:
        return check(lc.AddWithGroup(name, ax().lctStandard, group), "load case %s in its group" % name), True
    return check(lc.Add(name, ax().lctStandard), "load case " + name), True


# ------------------------------------------------------------------ load groups (as the Rhino import: CatalogResolver.LoadGroup)
GROUP_TYPES = {"permanent": "lgtPermanent", "incidental": "lgtIncidental", "variable": "lgtIncidental",
               "exceptional": "lgtExceptional", "accidental": "lgtExceptional", "seismic": "lgtSeismic"}
GROUP_FACTORS = {"psi0": "Psi0", "psi1": "Psi1", "psi2": "Psi2", "gamma": "GammaSup", "gamma_inf": "GammaInf"}


def load_group_id(model, name):
    g = model.LoadGroups
    for i in range(1, g.Count + 1):
        if g.Item[i].Name.lower() == name.lower():
            return i
    raise NxError("load group '%s' does not exist" % name, "create it first: group %s incidental psi0=0.7 …" % name)


def load_group(model, name, typ, exclusive=False, factors=None):
    """(id, new). Wind and snow are 'incidental' here: their own group types need AxisVM's load generators."""
    a = ax()
    try:
        gid, new = load_group_id(model, name), False
    except NxError:
        gid = check(model.LoadGroups.Add(name, getattr(a, GROUP_TYPES[typ]), a.lbFalse,
                                         a.gctExclusive if exclusive else a.gctAdditive), "load group " + name)
        new = True
    g = model.LoadGroups.Item[gid]
    for key, v in (factors or {}).items():
        setattr(g, GROUP_FACTORS[key], float(v))
    return gid, new


AUTO_COMBO = {"uls": "ctULS1", "sls": "ctSLS1", "freq": "ctSLS2", "quasi": "ctSLS3", "uls_ab": "ctULSab"}


def auto_combinations(model, kinds):
    """AxisVM's own combination generator over the load groups (the model's design code). Returns the number made."""
    a = ax()
    mask = 0
    for kname in kinds:
        mask |= 1 << (int(getattr(a, AUTO_COMBO[kname])) - 1)     # bit = type - 1 (probed on X8 2026-12-03: 1 SLS char, 2 freq, 4 quasi, 8 ULS, 128 ULS 6.10a/b)
    before = model.LoadCombinations.Count
    p = rec("RLoadCombinationGenParameters", ConsiderImperfections=a.lbFalse, OverwriteGeneratedCombos=a.lbTrue,
            OverWriteDuplComboSameType=a.lbTrue)
    res = model.LoadCombinations.GenerateAutoCombinations(mask, a.lbFalse, p)
    c = code(res)
    if isinstance(c, int) and c < 0:
        raise NxError("AxisVM could not generate combinations (%s)" % c,
                      "put the cases in load groups first (group …, case X group=…)")
    return model.LoadCombinations.Count - before


# ------------------------------------------------------------------ member local axes (as the Rhino import: Ax_LocalAxis)
def parse_axis(spec):
    """'x' | 'y' | 'z' | '-z' | 'vx,vy,vz' -> a direction for the member's local z reference."""
    t = str(spec).strip().lower()
    sign = -1.0 if t.startswith("-") else 1.0
    t = t.lstrip("+-")
    if t in ("x", "y", "z"):
        return tuple(sign * (1.0 if c == t else 0.0) for c in "xyz")
    try:
        v = [float(x) for x in re.split(r"[,\s]+", str(spec).strip()) if x]
    except ValueError:
        v = []
    if len(v) != 3 or not any(abs(x) > 1e-12 for x in v):
        raise NxError("axis=%s: x | y | z | -z | vx,vy,vz (the member's local z points this way)" % spec)
    return tuple(v)


_REFS = {}     # (model id, direction) -> reference id made in this session: one reference per direction


def check_axis(model, lid, d):
    """The local z reference must not be parallel to the member (local x), or AxisVM's local axes are undefined."""
    data = model.Lines.BulkGetLineData([lid])[0][0]
    p1 = model.Nodes.BulkGetCoord([data.NodeId1])[0][0]
    p2 = model.Nodes.BulkGetCoord([data.NodeId2])[0][0]
    x = (p2.x - p1.x, p2.y - p1.y, p2.z - p1.z)
    c = (x[1] * d[2] - x[2] * d[1], x[2] * d[0] - x[0] * d[2], x[0] * d[1] - x[1] * d[0])
    lx = sum(v * v for v in x) ** 0.5
    ld = sum(v * v for v in d) ** 0.5
    if lx and ld and sum(v * v for v in c) ** 0.5 < 1e-3 * lx * ld:
        raise NxError("axis=%s is along l%d itself: the local z must point across the member" %
                      (",".join("%g" % v for v in d), lid),
                      "vertical columns: axis=x or axis=y · horizontal beams: axis=z (default) or axis=y")


def reference_vector(model, d):
    """A reference vector, one per direction per session (as AxisVMHelper.CreateReferenceVector)."""
    key = (id(model), tuple(round(float(v), 9) for v in d), model.References.Count)
    if key in _REFS:
        return _REFS[key]
    a = ax()
    r = a.RReference()
    r.ReferenceType = a.rtVector
    rv = r.ReferenceData.Vector
    rv.P1 = rec("RPoint3d", x=0.0, y=0.0, z=0.0)
    rv.P2 = rec("RPoint3d", x=float(d[0]), y=float(d[1]), z=float(d[2]))
    data = r.ReferenceData
    data.Vector = rv
    r.ReferenceData = data
    rid = check(model.References.Add(r), "reference vector")
    _REFS[(id(model), tuple(round(float(v), 9) for v in d), model.References.Count)] = rid
    return rid


def local_start(model, lid):
    """The node where the member's local x starts: positions along it (at= from= to=) are measured from here. AxisVM
    stores the line as NodeId1 < NodeId2 order-free data plus LocalXOrientation (ij: from NodeId1, ji: from NodeId2);
    a beam drawn from a newer node to an older one starts at NodeId2 (verified 2026-12-03)."""
    a = ax()
    att = model.Lines.BulkGetAttr_V161([lid])[0][0]
    d = model.Lines.BulkGetLineData([lid])[0][0]
    return d.NodeId2 if att.LocalXOrientation == a.mlxo_ji else d.NodeId1


# ------------------------------------------------------------------ member loads (as the Rhino import: AddMemberDistLoad)
def beam_point(model, case, lid, F, pos, local=False):
    """Point force/moment ON a beam or rib at distance pos [m] from its start node."""
    a = ax()
    rib = model.Lines.Item[lid].LineType == a.ltRib
    r = rec("RLoadRibConcentrated" if rib else "RLoadBeamConcentrated", LoadCaseId=case, LineId=lid,
            Fgx=F[0], Fgy=F[1], Fgz=F[2], Mgx=F[3], Mgy=F[4], Mgz=F[5], Position=float(pos),
            SystemGLR=a.sysLocal if local else a.sysGlobal)
    fn = model.Loads.AddRibConcentrated if rib else model.Loads.AddBeamConcentrated
    return check(fn(r), "point load on l%d" % lid)


def beam_thermal(model, case, lid, dt):
    """Uniform temperature change dt [°C] of a beam/rib/truss (no gradient)."""
    a = ax()
    r = rec("RLoadBeamThermal", LoadCaseId=case, LineId=lid, Tref=0.0, Ttop=float(dt), Tbot=float(dt), Axis=a.aZ)
    return check(model.Loads.AddBeamThermal(r), "temperature load on l%d" % lid)


def nodal_force(model, case, node, F):
    r = rec("RLoadNodalForce", LoadCaseId=case, NodeId=node, Fx=F[0], Fy=F[1], Fz=F[2], Mx=F[3], My=F[4], Mz=F[5])
    return check(model.Loads.AddNodalForce(r), "nodal load on n%d" % node)


def beam_load(model, case, lid, q, local=False, projected=False, p1=None, p2=None, q2=None):
    """Distributed load on a beam/rib [kN/m]; q = (qx, qy, qz) at p1, q2 at p2 (default: q, uniform).
    p1/p2: distances from the start node in m (default the whole length). projected: q per m of the length projected
    perpendicular to the load (e.g. snow on a rafter)."""
    a = ax()
    ln = model.Lines.Item[lid]
    rib = ln.LineType == a.ltRib
    q2 = q if q2 is None else q2
    trap = any(abs(x - y) > 1e-12 for x, y in zip(q, q2))
    # Position1/2 are absolute distances from the start node in m (not ratios)
    vals = dict(LoadCaseId=case, LineId=lid, qx1=q[0], qy1=q[1], qz1=q[2], qx2=q2[0], qy2=q2[1], qz2=q2[2],
                SystemGLR=a.sysLocal if local else a.sysGlobal, Position1=float(p1 or 0.0),
                Position2=float(ln.Length if p2 is None else p2),
                DistributionType=a.brdtProjected if projected else a.brdtLength, Trapezoid=a.lbTrue if trap else a.lbFalse)
    r = getattr(a, "RLoadRibDistributed" if rib else "RLoadBeamDistributed")()
    names = {f[0] for f in r._fields_}
    for f, v in vals.items():
        if f in names:
            setattr(r, f, v)
    fn = model.Loads.AddRibDistributed if rib else model.Loads.AddBeamDistributed
    return check(fn(r), "line load on l%d" % lid)


def area_load(model, case, did, q, local=False, projected=False):
    a = ax()
    r = rec("RLoadDomainConstant", LoadCaseId=case, DomainId=did, qx=q[0], qy=q[1], qz=q[2],
            SystemGLR=a.sysLocal if local else a.sysGlobal,
            DistributionType=a.sddtProjected if projected else a.sddtSurface)
    return check(model.Loads.AddDomainConstant(r), "area load on d%d" % did)


def load_panel(model, lids):
    """Two-way load panel on a closed loop of lines (it carries area loads to the members along its edges; no
    stiffness of its own). Returns the panel id. Verified on AxisVM 27: 5 kN/m2 on a 6 x 4 m panel = 120 kN."""
    # a closed loop: every end node shared by exactly two of the lines (AxisVM answers anything else with a
    # "Catastrophic failure" COM error, 2026-12-16 on 27)
    ends = {}
    for lid in lids:
        ln = model.Lines.Item[lid]
        for n in (ln.StartNode, ln.EndNode):
            ends[n] = ends.get(n, 0) + 1
    loose = sorted(n for n, c in ends.items() if c != 2)
    if len(lids) < 3 or loose:
        raise NxError("load panel: %s is not one closed loop of lines%s" % (
            " ".join("l%d" % i for i in lids), " (open or branching at n%s)" % ", n".join(str(n) for n in loose[:6]) if loose else ""),
                      "name the lines around one bay, end to end: panel l1 l2 l3 l4")
    before = model.LoadPanels.Count
    r = model.LoadPanels.AddFromLineIDs(list(lids))
    pid = check(r[-1] if isinstance(r, (list, tuple)) else r, "load panel on %s" % " ".join("l%d" % i for i in lids))
    if pid <= before:        # AxisVM hands back the panel already on these lines instead of making a second one
        raise NxError("load panel p%d is already on these lines: AxisVM allows one panel per outline" % pid,
                      "load onto it: load <case> p%d pz=… (to change it one-way: delete it first)" % pid)
    return pid


def panel_lines(lp, which):
    """a load panel's line ids: 'contour' (its outline) or 'receiving' (the lines that take its load; GetLines).
    GetContourLineIDs has an in/out array: comtypes wants one passed in on some versions."""
    fn = lp.GetContourLineIDs if which == "contour" else lp.GetLines
    try:
        res = fn()
    except TypeError:
        res = fn([])
    ids = res
    if isinstance(res, (list, tuple)) and res and isinstance(res[0], (list, tuple)):
        ids = res[0]
    elif isinstance(res, tuple) and len(res) == 2 and not isinstance(res[0], (int, float)):
        ids = res[0]
    try:
        return [int(x) for x in (ids or ())]
    except TypeError:
        return []


def load_panel_oneway(model, lids, receiving):
    """One-way load panel: only `receiving` (lines of its contour) take the load, as AxisVM's own one-way panels and the
    Rhino import (OneWayPanelBuilder.CreatePanelFromLines): AddFromLineIDs, Auto off, SetLines(receiving), and the
    SelectedEdge flag of each contour edge. A panel that cannot be set up is deleted, never left two-way."""
    a = ax()
    receiving = [int(x) for x in receiving]
    pid = load_panel(model, lids)
    try:
        lp = model.LoadPanels.Item[pid]
        lp.Auto = a.lbFalse
        got = lp.SetLines(receiving)
        n = got[-1] if isinstance(got, (list, tuple)) else got
        if code(n) != len(receiving):
            raise NxError("AxisVM rejected the receiving lines of load panel p%d (code %s)" % (pid, n))
        contour = panel_lines(lp, "contour")
        if not contour:
            raise NxError("AxisVM returned no contour for load panel p%d" % pid)
        want = set(receiving)
        for i, cl in enumerate(contour, 1):
            lp.SelectedEdge[i] = a.lbTrue if cl in want else a.lbFalse
    except Exception:
        try:
            model.LoadPanels.Delete(pid)
        except Exception:
            pass
        raise
    return pid


def panel_load(model, case, pid, q, local=False, projected=False):
    """Uniform area load on a load panel: one AddLoadPanelLinear per non-zero component (a constant distribution
    only uses P1 in the Component direction), as the Rhino import does."""
    a = ax()
    dist = a.dtLocal if local else a.dtProjected if projected else a.dtGlobal
    n = 0
    for comp, v in zip((a.aX, a.aY, a.aZ), q):
        if abs(v) < 1e-12:
            continue
        r = rec("RLoadPanelLinear", LoadCaseId=case, LoadPanelId=pid, DistributionType=dist,
                LoadDistributionType=a.ldtConst, Component=comp, P1=v, P2=v, P3=v)
        check(model.Loads.AddLoadPanelLinear(r), "load on load panel p%d" % pid)
        n += 1
    return n


def rigid_body(model, lids):
    """The lines become one rigid body (their nodes move together, rotations included). Verified on AxisVM 27: two
    3 m fixed HEB 200 columns tied at the top share 10 kN as 5 + 5 kN, base M = 5 x 3 / 2 = 7.5 kNm."""
    return check(model.RigidBodies.Add(list(lids)), "rigid body on %s" % " ".join("l%d" % i for i in lids))


def self_weight(model, case, lines=None, domains=None):
    """Self-weight of the given (default: all) beams/ribs/trusses and domains."""
    a = ax()
    n = 0
    lines = list(range(1, model.Lines.Count + 1) if lines is None else lines)
    domains = range(1, model.Domains.Count + 1) if domains is None else domains
    types = [t.LineType for t in model.Lines.BulkGetAttr_V161(lines)[0]] if lines else []   # one read, not one per line
    adders = {a.ltBeam: model.Loads.AddBeamSelfWeight, a.ltRib: model.Loads.AddRibSelfWeight,
              a.ltTruss: model.Loads.AddTrussSelfWeight}
    for lid, t in zip(lines, types):
        fn = adders.get(t)
        if fn and code(fn(lid, case)) > 0:
            n += 1
    for did in domains:
        if code(model.Loads.AddDomainSelfWeight(did, case)) > 0:
            n += 1
    return n


COMBO = {"uls": "ctULS1", "sls": "ctSLS1", "sls1": "ctSLS1", "char": "ctSLS1", "sls2": "ctSLS2", "freq": "ctSLS2",
         "sls3": "ctSLS3", "quasi": "ctSLS3", "seismic": "ctULS2", "acc": "ctULS3", "other": "ctOther"}


def combination(model, name, factors, case_ids, kind="other"):
    a = ax()
    t = getattr(a, COMBO.get(kind.lower(), "ctOther"))
    return check(model.LoadCombinations.Add(name, t, [float(f) for f in factors], [int(c) for c in case_ids]),
                 "combination " + name)


# ------------------------------------------------------------------ design members (steel EC3 / timber EC5 checks)
def _newest(obj, names):
    for n in names:
        if hasattr(obj, n):
            return n
    raise NxError("this AxisVM has none of %s" % ", ".join(names))


def steel_design(model, lids, ky=1.0, kz=1.0, braced=False):
    """One steel design member per line (EN 1993: cross-section, flexural and lateral-torsional buckling; buckling lengths
    ky*L, kz*L; braced=True checks the cross-section only). Verified 2026-12-03: IPE 300 S 235, L 6 m, 10 kN/m, braced
    -> 0.3047 = 45 / (Wpl fy = 147.7 kNm); pinned HEB 200 S 235, 4 m, 500 kN, buckling -> 0.428 (curve c about z, chi
    0.6365, Nb,Rd 1168 kN). fse (meaning not documented) is set to 1: 2 gave the same results in both checks.
    Returns the design member ids."""
    a = ax()
    SD = model.SteelDesignMembers
    name = _newest(SD, ("Add_V181",))
    p = getattr(a, "RSteelDesignParameters_V181")()
    e = p.EC_SIA_ITA
    e.Ky, e.Kz, e.Kw = float(ky), float(kz), 1.0
    e.C1, e.C2, e.C3, e.kt, e.akr, e.Eta, e.fse = 1.0, 0.0, 1.0, 1.0, 1.0, 1.0, 1.0
    e.McrMethod = a.mcrmAuto
    e.ConsiderN = a.lbTrue
    on = a.lbFalse if braced else a.lbTrue
    e.YBraced = e.ZBraced = a.lbTrue if braced else a.lbFalse
    e.FlexuralBuckling = e.LateralTorsionalBuckling = on
    e.WebShearBuckling = a.lbTrue
    p.EC_SIA_ITA = e
    out = []
    for lid in lids:
        out.append(check(getattr(SD, name)(p, [lid]), "steel design member on l%d" % lid))
    return out


def timber_design(model, lids, ky=1.0, kz=1.0, braced=False):
    """One timber design member per line (EN 1995: bending, axial, shear, buckling, lateral-torsional buckling;
    braced=True checks the cross-section only). Returns the design member ids."""
    a = ax()
    TD = model.TimberDesignMembers
    name = _newest(TD, ("Add_V173", "Add_V172", "Add_V171"))
    p = getattr(a, "RTimberDesignParameters_" + name[4:])()
    e = p.EC
    e.Ky, e.Kz, e.Klt = float(ky), float(kz), 1.0
    e.LoadPosition = a.lptUpper
    e.Grain = a.tgTopEdge
    on = a.lbFalse if braced else a.lbTrue
    e.Buckling = e.LTB = on
    p.EC = e
    p.BreakAtElements = a.lbFalse
    out = []
    for lid in lids:
        e.CrossSectionIndex = int(model.Lines.BulkGetAttr_V161([lid])[0][0].StartCrossSectionIndex)
        p.EC = e
        out.append(check(getattr(TD, name)(p, [lid]), "timber design member on l%d" % lid))
    return out


# ------------------------------------------------------------------ arcs (as the Rhino import: centre, normal, sweep)
def _sub(a, b):
    return [x - y for x, y in zip(a, b)]


def _cross(a, b):
    return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]


def _dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def arc_data(s, m, e):
    """Centre, unit normal and sweep [rad] of the circle arc from s through m to e; None if the points are collinear."""
    ab, ac = _sub(m, s), _sub(e, s)
    n = _cross(ab, ac)
    n2 = _dot(n, n)
    if n2 < 1e-18:
        return None
    t1, t2 = _cross(n, ab), _cross(ac, n)
    ac2, ab2 = _dot(ac, ac), _dot(ab, ab)
    c = [s[i] + (ac2 * t1[i] + ab2 * t2[i]) / (2 * n2) for i in range(3)]
    turn = _cross(_sub(m, s), _sub(e, m))
    ln = _dot(turn, turn) ** 0.5
    if ln < 1e-12:
        return None
    nv = [x / ln for x in turn]
    u, v = _sub(s, c), _sub(e, c)
    sweep = math.atan2(_dot(_cross(u, v), nv), _dot(u, v))
    if sweep <= 0:
        sweep += 2 * math.pi
    return c, nv, sweep


def _arc_geom(c, n, sweep):
    a = ax()
    g = a.RLineGeomData()
    ca = a.RCircleArcGeomData()
    ca.Center = rec("RPoint3d", x=c[0], y=c[1], z=c[2])
    ca.NormalVector = rec("RPoint3d", x=n[0], y=n[1], z=n[2])
    ca.Alfa = float(sweep)
    g.CircleArc = ca
    return g


def on_line(model, lid, p, tol=1e-3):
    """Does the point p lie on line lid? (Lines.PointOnLine: the line's id when it does, 0 when not; verified 2026-12-03
    on an arc for its top, a quarter point and points off it.)"""
    r = model.Lines.PointOnLine([lid], rec("RPoint3d", x=p[0], y=p[1], z=p[2]), max(tol, 1e-4))
    return code(r) == lid


def _rotate(u, n, t):
    """u rotated about the unit axis n by t rad (Rodrigues)."""
    c_, s_ = math.cos(t), math.sin(t)
    k = _dot(n, u) * (1 - c_)
    w = _cross(n, u)
    return [u[i] * c_ + w[i] * s_ + n[i] * k for i in range(3)]


def line_mid(model, lid):
    """A point halfway along a straight line or circle arc (arcs: from AxisVM's stored centre, normal and sweep,
    checked with PointOnLine; GetMidPoint is for mid-side nodes only and fails on plain arcs)."""
    ln = model.Lines.Item[lid]
    P = model.Nodes.BulkGetCoord([ln.StartNode, ln.EndNode])[0]
    s, e = (P[0].x, P[0].y, P[0].z), (P[1].x, P[1].y, P[1].z)
    if ln.GeomType != ax().lgtCircleArc:
        return tuple((x + y) / 2 for x, y in zip(s, e))
    g = ln.GetGeomData(ax().RLineGeomData())
    g = (g[0] if isinstance(g, (tuple, list)) else g).CircleArc
    c = (g.Center.x, g.Center.y, g.Center.z)
    n = [g.NormalVector.x, g.NormalVector.y, g.NormalVector.z]
    nl = _dot(n, n) ** 0.5 or 1.0
    n = [x / nl for x in n]
    for start in (s, e):
        for sign in (1, -1):
            p = [c[i] + v for i, v in enumerate(_rotate(_sub(start, c), n, sign * g.Alfa / 2))]
            if on_line(model, lid, p):
                return tuple(p)
    raise NxError("l%d: cannot find a point on this arc" % lid)


def arc(model, n1, n2, s, m, e, tol=1e-3):
    """A true circle-arc line n1 -> n2 through the point m (all in m). AxisVM's sign convention is checked with
    PointOnLine and flipped when needed (as AxisModelBuilder.ArcLineFor). Returns the line id."""
    d = arc_data(s, m, e)
    if d is None:
        raise NxError("arc: the three points are on one straight line", "arc start mid end: mid is a point ON the arc between them")
    c, nv, sweep = d
    a = ax()
    lid = check(model.Lines.Add(n1, n2, a.lgtCircleArc, _arc_geom(c, nv, sweep)), "arc n%d-n%d" % (n1, n2))
    lid = lid[-1] if isinstance(lid, tuple) else lid
    if on_line(model, lid, m, tol):
        return lid
    for nn in (nv, [-x for x in nv]):
        for sw in (sweep, -sweep):
            model.Lines.Item[lid].SetGeomData(_arc_geom(c, nn, sw))
            if on_line(model, lid, m, tol):
                return lid
    model.Lines.Delete(lid)
    raise NxError("arc n%d-n%d: AxisVM's arc does not pass through the given point; nothing kept" % (n1, n2))
