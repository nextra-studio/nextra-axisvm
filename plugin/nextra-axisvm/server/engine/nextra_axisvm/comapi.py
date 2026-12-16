"""`api` in run code (2026-12-16): the whole AxisVM COM API (every interface, as C#'s Interop.AxisVM sees it: the same
type library), with the Python chores done for you. Generic: driven by the type-library index (apidocs) and AxisVM's
COM reference (comdoc), so it covers all ~3500 members without one hand-written wrapper.

    api.model.Nodes.Add(0, 0, 0)                          -> 1 (the new id)
    api.model.Results.Forces.GetAllLineSupportForcesByLoadCaseId(2, 0, 'atLinearStatic')
        -> {'SectionCounts': [..], 'Forces': [{'Rx': .., 'Rz': ..}, ..], 'PosX': [..], 'result': 1}
    api.model.LoadPanels.AddFromLineIDs([1, 2, 3])         -> raises ApiError: lopeInvalidContour (-100004): Contour is
                                                              invalid, e.g. not closed …
    api.model.Lines.Item[3].DefineAsBeam(...)              indexed properties as in COM
    api.help(api.model.LoadPanels) · api.help('IAxisVMLoadPanels.AddFromLineIDs')

What it does on every call:
- results by name: out / in-out parameters and the return value come back as a dict named after the type library
  (one value only: that value);
- a negative return code raises ApiError with the constant's name and AxisVM's meaning of it;
- records (R…) come back as dicts (nested too); a dict is accepted where a record goes ({'x': 1e10, …} or with
  'ax.RStiffnesses' field names);
- enums: the constant name ('atLinearStatic'), a unique part of it ('LinearStatic'), or True/False for ELongBoolean;
- interfaces come back wrapped again, so the whole tree is covered: api.model.Results.Stresses…
The raw objects stay available: `model`, `app` (and .raw on any wrapped object).
"""
import re

from .core import NxError


class ApiError(NxError):
    pass


def _ax():
    from .conn import ax
    return ax()


def _index():
    from . import apidocs
    return apidocs.index()


def _doc():
    from . import apidocs
    return apidocs.comdoc()


def _iface(type_name):
    t = (type_name or "").strip().rstrip("[]")
    if not t:
        return None
    I = _index()["interfaces"]
    for cand in (t, "I" + t if not t.startswith("I") else t):
        if cand in I:
            return cand
    return None


def _parse_sig(sig):
    """'Name(long A, out RX[] B, var RY C) -> long' -> (name, [(mode, type, name)], ret); properties -> None"""
    if sig.startswith("property "):
        return None
    m = re.match(r"(\w+)\((.*)\)\s*->\s*(.+)$", sig)
    if not m:
        return None
    ps = []
    for p in [x.strip() for x in m.group(2).split(",") if x.strip()]:
        mode = "in"
        if p.startswith("out "):
            mode, p = "out", p[4:]
        elif p.startswith("var "):
            mode, p = "var", p[4:]
        parts = p.split()
        ps.append((mode, parts[0] if len(parts) > 1 else "", parts[-1]))
    return m.group(1), ps, m.group(3).strip()


def _prop_type(sig):
    m = re.match(r"property (\w+)(\[[^\]]*\])?: (\S+)", sig)
    return (m.group(3), bool(m.group(2))) if m else (None, False)


# ------------------------------------------------------------------ values in and out
def to_py(v, depth=0):
    """COM values -> plain Python: records to dicts, arrays to lists"""
    if depth > 6 or v is None or isinstance(v, (int, float, str, bool)):
        return v
    if isinstance(v, (list, tuple)):
        return [to_py(x, depth + 1) for x in v]
    fields = getattr(v, "_fields_", None)
    if fields:
        return {f[0]: to_py(getattr(v, f[0]), depth + 1) for f in fields}
    return v


def _enum_value(etype, val):
    if not isinstance(val, str):
        if isinstance(val, bool) and etype == "ELongBoolean":
            return _ax().lbTrue if val else _ax().lbFalse
        return val
    E = _index()["enums"].get(etype) or []
    names = [n for n, _ in E]
    if val in names:
        return getattr(_ax(), val)
    v = val.lower()
    hits = [n for n in names if v == n.lower()] or \
        [n for n in names if v == re.sub(r"^[a-z]+", "", n).lower()] or \
        [n for n in names if n.lower().endswith(v)] or [n for n in names if v in n.lower()]
    if len(hits) == 1:
        return getattr(_ax(), hits[0])
    raise ApiError("'%s' is %s %s" % (val, "ambiguous in" if hits else "not a constant of", etype),
                   "one of: " + ", ".join(hits or names)[:400])


def _record(rtype, val):
    """a dict where a record goes -> the record (enum words and nested dicts inside it too)"""
    if not isinstance(val, dict):
        return val
    rec = getattr(_ax(), rtype)()
    types = dict(_index()["records"].get(rtype) or [])
    for k, v in val.items():
        if k not in types and not hasattr(rec, k):
            raise ApiError("record %s has no field '%s'" % (rtype, k), "fields: " + ", ".join(types)[:400])
        t = types.get(k, "")
        if isinstance(v, dict) and t.startswith("R"):
            v = _record(t, v)
        elif t.startswith("E"):
            v = _enum_value(t, v)
        setattr(rec, k, v)
    return rec


def _arg(ptype, v):
    t = ptype.rstrip("[]")
    if t.startswith("E"):
        return [_enum_value(t, x) for x in v] if ptype.endswith("[]") and isinstance(v, (list, tuple)) else _enum_value(t, v)
    if t.startswith("R"):
        return [_record(t, x) for x in v] if ptype.endswith("[]") and isinstance(v, (list, tuple)) else _record(t, v)
    if isinstance(v, Api):
        return v.raw
    return v


def error_text(code, iface=""):
    """'lopeInvalidContour (-100004): Contour is invalid …' for a negative code, preferring the interface's own enum"""
    stem = re.sub(r"^IAxisVM", "", iface or "").rstrip("s").lower()
    best = []
    for en, vals in _index()["enums"].items():
        for n, v in vals:
            if v == code and ("error" in en.lower() or n.startswith("err")):
                best.append((stem and stem in en.lower(), en == "EErrors" or n.startswith("err"), n))
    if not best:
        return "error code %s" % code
    best.sort(reverse=True)
    name = best[0][2]
    meaning = (_doc().get("consts") or {}).get(name)
    return "%s (%s)%s" % (name, code, ": " + meaning if meaning else "")


def _is_null(e):
    return isinstance(e, ValueError) and "NULL COM pointer" in str(e)


def _com_specs(raw, name):
    """comtypes' (argtypes, paramflags) of a member, from the generated interface class"""
    for k in type(raw).__mro__:
        for m in getattr(k, "_methods_", None) or ():
            if m[1] == name:
                return m[2], m[3]
    return None, None


def _safearray(argtype, values):
    """a list where comtypes wants a SAFEARRAY (in/out arrays of numbers / strings: comtypes neither builds one nor
    takes a list). Arrays of records stay lists: comtypes takes those, and cannot build their SAFEARRAY itself."""
    t = argtype
    for _ in range(4):
        if t is None:
            return values
        if hasattr(t, "create") and "SAFEARRAY" in getattr(t, "__name__", ""):
            try:
                return t.create(list(values))
            except TypeError:               # VT_RECORD without IRecordInfo
                return values
        t = getattr(t, "_type_", None)
    return values


def _lowlevel(raw, verb, name):
    """the raw COM function of a property (verb get / set / put): '_<Iface>__com__set_<name>'"""
    tail = "__com__%s_%s" % (verb, name)
    for a in dir(raw):
        if a.endswith(tail):
            return getattr(raw, a)
    return None


# ------------------------------------------------------------------ the wrapper
class _Indexed:
    def __init__(self, owner, raw_prop, iface_type, name, raw_owner=None):
        self._o, self._p, self._t, self._n, self._raw = owner, raw_prop, iface_type, name, raw_owner

    def __getitem__(self, i):
        try:
            return _wrap(self._p[i], self._t)
        except ValueError as e:
            if _is_null(e):
                raise ApiError("%s.%s[%s]: AxisVM has no object there (NULL)" % (self._o, self._n, i),
                               "check the index: ids are 1..Count")
            raise

    def __setitem__(self, i, v):
        t = self._t or ""
        if t.startswith(("E", "R")) or isinstance(v, Api):
            v = _arg(t, v)                  # enum words, dicts for records, wrapped objects: as the plain setter
        try:
            self._p[i] = v
        except (TypeError, AttributeError):
            # comtypes makes no item setter when the value is passed in/out (e.g. NodesSupports.SpringParams):
            # call the COM setter itself (checked on X8 2026-12-16)
            fn = self._raw is not None and (_lowlevel(self._raw, "set", self._n) or _lowlevel(self._raw, "put", self._n))
            if not fn:
                raise
            idx = list(i) if isinstance(i, tuple) else [i]
            hr = fn(*(idx + [v]))
            if isinstance(hr, int) and hr < 0:
                raise ApiError("%s.%s[%s] = …: HRESULT %s" % (self._o, self._n, i, hex(hr & 0xFFFFFFFF)))

    def __call__(self, *a):
        return self[a[0] if len(a) == 1 else a]

    def __repr__(self):
        return "<indexed %s.%s>" % (self._o, self._n)


def _wrap(v, type_name):
    it = _iface(type_name)
    if it and v is not None and not isinstance(v, (int, float, str)):
        return Api(v, it)
    return to_py(v)


class Api:
    """one AxisVM COM object with its interface name; attributes follow the type library"""

    def __init__(self, raw, iface):
        object.__setattr__(self, "raw", raw)
        object.__setattr__(self, "iface", iface)

    def __repr__(self):
        return "<%s>" % self.iface

    def __dir__(self):
        return sorted(_index()["interfaces"].get(self.iface, {}))

    def __getattr__(self, name):
        mem = _index()["interfaces"].get(self.iface, {})
        sigs = mem.get(name)
        if sigs is None:
            near = [k for k in mem if name.lower() in k.lower()][:12]
            raise AttributeError("%s has no member '%s'%s" % (self.iface, name, ("; similar: " + ", ".join(near)) if near else
                                                                    "; members: api.help(<this object>)"))
        try:
            raw_attr = getattr(self.raw, name)
        except ValueError as e:
            if _is_null(e):
                return None             # AxisVM returned no object (e.g. Model.SpectrumH with no spectrum defined)
            raise
        for sig in sigs:
            if sig.startswith("property "):
                t, indexed = _prop_type(sig)
                return _Indexed(self.iface, raw_attr, t, name, self.raw) if indexed else _wrap(raw_attr, t)
        p = _parse_sig(sigs[-1]) if sigs else None
        if not p:
            return raw_attr
        argtypes, flags = _com_specs(self.raw, name)
        return _Method(self.iface, name, raw_attr, p[1], p[2], argtypes)

    def __setattr__(self, name, value):
        mem = _index()["interfaces"].get(self.iface, {})
        t = next((_prop_type(s)[0] for s in mem.get(name, []) if s.startswith("property ")), None)
        if t and t.startswith("E"):
            value = _enum_value(t, value)
        elif t and t.startswith("R"):
            value = _record(t, value)
        setattr(self.raw, name, value.raw if isinstance(value, Api) else value)


class _Method:
    def __init__(self, iface, name, fn, params, ret, argtypes=None):
        self.iface, self.name, self.fn, self.params, self.ret = iface, name, fn, params, ret
        self.argtypes = argtypes

    def __repr__(self):
        return "<%s.%s(%s) -> %s>" % (self.iface, self.name, ", ".join(
            "%s%s %s" % ("" if m == "in" else m + " ", t, n) for m, t, n in self.params), self.ret)

    def __call__(self, *args, **kw):
        ins = [p for p in self.params if p[0] != "out"]
        if len(args) > len(ins):
            raise ApiError("%s.%s takes %d argument(s), got %d" % (self.iface, self.name, len(ins), len(args)), repr(self))
        vals = list(args)
        rest = ins[len(args):]
        for i, (m, t, n) in enumerate(rest):
            if n in kw:
                vals.append(kw.pop(n))
            elif all(mm == "var" and nn not in kw for mm, _, nn in rest[i:]):
                break                                   # trailing in/out values may be left out (comtypes creates them)
            else:
                raise ApiError("%s.%s needs '%s' (%s)" % (self.iface, self.name, n, t), repr(self))
        if kw:
            raise ApiError("%s.%s has no parameter %s" % (self.iface, self.name, ", ".join(kw)), repr(self))
        given = {n for (m, t, n), _ in zip(ins, vals)}
        vals = [_arg(t, v) for (m, t, n), v in zip(ins, vals)]
        # comtypes counts positional arguments over EVERY parameter, out ones included: a value after an out
        # parameter goes by its name (GetBeamData(StartExcentricity=…), checked on X8 2026-12-16)
        pos, kw = [], {}
        first_out = next((k for k, (m, _, _) in enumerate(self.params) if m != "in"), len(self.params))
        at = {n: k for k, (_, _, n) in enumerate(self.params)}
        for (m, t, n), v in zip(ins, vals):
            k = at[n]
            if m == "var" and t.endswith("[]") and not t.startswith("R") and isinstance(v, (list, tuple)) and self.argtypes and k < len(self.argtypes):
                v = _safearray(self.argtypes[k], v)
            if isinstance(v, str) and self.argtypes and k < len(self.argtypes) and \
                    getattr(self.argtypes[k], "__name__", "") == "LP_BSTR":
                import ctypes
                from comtypes import BSTR
                v = ctypes.pointer(BSTR(v))     # a string the type library passes as BSTR* (RebarSteelGrades.SetData)
            if k < first_out and not kw:
                pos.append(v)
            else:
                kw[n] = v
        for k, (m, t, n) in enumerate(self.params):     # an in/out array left out: comtypes cannot make one itself
            if m == "var" and t.endswith("[]") and not t.startswith("R") and n not in given and self.argtypes and k < len(self.argtypes):
                sa = _safearray(self.argtypes[k], [])
                if sa != []:
                    kw[n] = sa
        try:
            res = self.fn(*pos, **kw)
        except ValueError as e:
            if _is_null(e):
                raise ApiError("%s.%s: AxisVM returned no object (NULL) for these arguments" % (self.iface, self.name),
                               "nothing exists there: check the id / name; api.help('%s.%s')" % (self.iface, self.name))
            raise
        outs = [(t, n) for m, t, n in self.params if m in ("out", "var")]
        has_ret = self.ret not in ("HRESULT", "void")
        names = outs + ([(self.ret, "result")] if has_ret else [])
        if len(names) <= 1:
            got = {names[0][1] if names else "result": res}
        else:
            seq = list(res) if isinstance(res, (list, tuple)) else [res]
            got = {n: v for (t, n), v in zip(names, seq)}
        # an in/out value the caller passed is not echoed back; one left out is the answer (GetNodeCoord(2) -> Value)
        names = [(t, n) for t, n in names if not (n in given and any(m == "var" and nn == n for m, _, nn in self.params))]
        r = got.get("result")
        if has_ret and isinstance(r, int) and not isinstance(r, bool) and r < 0 and self.ret in ("long", "int"):
            raise ApiError("%s.%s: %s" % (self.iface, self.name, error_text(r, self.iface)),
                           "api.help('%s.%s')" % (self.iface, self.name))
        types = dict((n, t) for t, n in names)
        out = {n: _wrap(got[n], t) for t, n in names if n in got}
        return out[names[0][1]] if len(names) == 1 else (out or None)


def help(target, limit=12):
    """the reference for an object, a method, or a name ('IAxisVMLoadPanels.AddFromLineIDs', 'von mises')"""
    from . import apidocs
    if isinstance(target, Api):
        return apidocs.search(target.iface)
    if isinstance(target, _Method):
        return apidocs.search("%s.%s" % (target.iface, target.name))
    if isinstance(target, _Indexed):
        return apidocs.search(target._o)
    return apidocs.search(str(target), limit)


class Root:
    """`api` in run code: api.app, api.model, api.help(...), api.to_py(...)"""

    def __init__(self, app, model):
        self.app = Api(app, "IAxisVMApplication")
        self.model = Api(model, "IAxisVMModel")

    help = staticmethod(help)
    to_py = staticmethod(to_py)
    ApiError = ApiError

    def __repr__(self):
        return "<api: app, model, help(x)>"
