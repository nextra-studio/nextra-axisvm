"""AxisVM's own window: one API for what it shows (user requests, 2026-12-03: "AxisVM follows the work"; then "every tab
change and UI change as an API, not only the analysis results").

Two uses:
- automatic (follow): every tool turns AxisVM to what it just did, so the person sees it: an edit opens the tab of the
  change (Geometry, Elements, Loads, Mesh, Steel / Timber design), an analysis the result (Static deformed shape, the
  nonlinear one, a vibration or buckling mode), a results question its case, a design check the utilisation of the
  governing combination in the Steel or Timber design tab. The preference 'follow: off' turns the automatic part off.
- on request (the ops functions tab, show, view, show_selected; works also with follow: off): any tab, any result
  component as contours (2D/3D), iso-lines or diagrams on the deformed or undeformed shape, the view direction, wireframe /
  hidden / rendered, and only the selected elements.

Automatic calls never fail a tool call: AxisVM's display is a courtesy, the reply is the record. Requested calls report
what they did, or why they could not.
"""
import os
import re

from . import conn
from . import comkit as k
from .core import NxError

# ------------------------------------------------------------------ names the person (or a model) uses -> AxisVM's
TABS = {"geometry": "Geometry", "elements": "Elements", "loads": "Loads", "mesh": "Mesh", "static": "Static",
        "buckling": "Buckling", "vibration": "Vibration", "dynamic": "Dynamic", "rc": "RCDesign", "rc_design": "RCDesign",
        "steel": "SteelDesign", "steel_design": "SteelDesign", "timber": "TimberDesign", "timber_design": "TimberDesign",
        "masonry": "MasonryDesign", "wind": "Wind", "stages": "ConstructionStages"}
# result components: displacements, member forces, surface forces, design utilisation
RESULTS = {"ex": "rc_d_eX", "ey": "rc_d_eY", "ez": "rc_d_eZ", "er": "rc_d_eR",
           "nx": "rc_lfNx", "vy": "rc_lfVy", "vz": "rc_lfVz", "tx": "rc_lfTx", "my": "rc_lfMy", "mz": "rc_lfMz",
           "slab_mx": "rc_sfMx", "slab_my": "rc_sfMy", "slab_mxy": "rc_sfMxy", "slab_nx": "rc_sfNx", "slab_ny": "rc_sfNy",
           "slab_vxz": "rc_sfVxz", "slab_vyz": "rc_sfVyz"}
MEMBER_FORCES = {"nx", "vy", "vz", "tx", "my", "mz"}
DISPLAY = {"contour": "dmIsosurfaces2D", "contour_3d": "dmIsosurfaces3D", "isolines": "dmIsolines",
           "diagram": "dmDiagram", "diagram_filled": "dmDiagramFilled", "none": "dmNone",
           # results drawn on the solid (rendered) members of the line model, the section lines, averaged values
           "solid": "dmSolidModel", "section_line": "dmSectionLine", "section_filled": "dmSectionFilled",
           "diagram_avg": "dmDiagramAvgVals", "contour_avg": "dmIsosurfacesAvgVals",
           # AxisVM's own names
           "isosurface_2d": "dmIsosurfaces2D", "isosurfaces_2d": "dmIsosurfaces2D", "isosurface": "dmIsosurfaces2D",
           "isosurface_3d": "dmIsosurfaces3D", "isosurfaces_3d": "dmIsosurfaces3D", "contour_2d": "dmIsosurfaces2D",
           "solid_model": "dmSolidModel", "3d": "dmSolidModel"}
VIEWS = {"front": "vFront", "top": "vTop", "side": "vSide", "perspective": "vPerspective", "iso": "vPerspective", "3d": "vPerspective"}
RENDER = {"wireframe": "dWireframe", "lines": "dWireframe", "hidden": "dHidden", "rendered": "dRendered", "solid": "dRendered",
          "textured": "dTextured", "solid_result": "dSolidResult", "results": "dSolidResult"}
DESIGN_UTIL = {("steel", "uls"): "rc_sd_util_ULS", ("steel", "sls"): "rc_sd_util_SLS",
               ("timber", "uls"): "rc_td_util_ULS", ("timber", "sls"): "rc_td_util_SLS"}

_LOADS = re.compile(r"^\s*(load|case|combo|combos|group|temperature|panel)\b", re.I | re.M)
_ELEMENTS = re.compile(r"^\s*(beam|column|truss|bar|rib|slab|wall|plate|membrane|shell|support|release|set|sec|mat|use|rigid)\b", re.I | re.M)
_DESIGN = re.compile(r"^\s*design\s+(steel|timber)\b", re.I | re.M)
_MESH = re.compile(r"^\s*mesh\b", re.I | re.M)


def on():
    from .store import user_dir, _read
    prefs = _read(os.path.join(user_dir(), "preferences.md")) or ""
    m = re.search(r"(?im)^\s*[-*]?\s*(?:ui\s+)?follow\s*:\s*(\w+)", prefs)
    return not (m and m.group(1).lower() in ("off", "no", "false", "0"))


def _quiet(fn):
    """automatic use: only with follow on, and never an error"""
    def wrap(*a, **kw):
        if not on():
            return None
        try:
            fn(*a, **kw)
            return True
        except Exception:
            return False
    return wrap


def _win(s):
    W = s.model.Windows
    idx = W.ActiveWindowIndex or 1
    return W, idx


def _refresh(s):
    try:
        s.model.Windows.ReDraw()
    except Exception:
        try:
            s.model.Refresh()
        except Exception:
            pass


def _ext(A, component, display, deformed, results_type, nonlinear=False):
    wv = k.rec("RWriteValuesTo", Nodes=A.lbFalse, Lines=A.lbFalse, Surfaces=A.lbFalse, MinMaxOnly=A.lbTrue)
    basic = k.rec("RBasicDisplayParameters", ResultComponent=getattr(A, component), Scale=1.0,
                  DisplayMode=getattr(A, display), DisplayShape=A.dsDeformed if deformed else A.dsUndeformed, WriteValuesTo=wv)
    return k.rec("RExtendedDisplayParameters", BasicDispParams=basic, DisplayAnalysisType=A.datNonLinear if nonlinear else A.datLinear,
                 ResultsType=getattr(A, results_type), MinMaxType=A.mtMinMax, CriticalResCombinationType=0,
                 SectPlaneContour=A.lbFalse, DisplayedEnvelopes=0)


def _rc_ok(res):
    c = k.code(res)
    return not (isinstance(c, int) and c < 0)


# ------------------------------------------------------------------ the API (raises on bad input; callers decide)
def set_tab(s, name):
    key = str(name or "").strip().lower().replace(" ", "_")
    t = TABS.get(key) or TABS.get(key.replace("_design", ""))
    if not t:
        raise NxError("unknown tab '%s'" % name, "tabs: " + ", ".join(sorted(set(TABS))))
    _open(s, t)
    return t


def _open(s, t):
    """MainFormTab, checked: AxisVM 27 R1b ignores some tabs (Timber design, and tabs the model has nothing for: Dynamic,
    Masonry, Wind, Construction stages) and quietly stays on Geometry (seen 2026-12-03)"""
    want = getattr(conn.ax(), "mft" + t)
    s.app.MainFormTab = want
    try:
        if int(s.app.MainFormTab) != int(want):
            raise NxError("AxisVM did not open the %s tab through its API (AxisVM 27 R1b refuses Timber design, and tabs the "
                          "model has no results for); click the tab in AxisVM" % t)
    except NxError:
        raise
    except Exception:
        pass


def set_static(s, case_id, combo=False, result="ez", display=None, deformed=True, nonlinear=False):
    """the Static tab with one result component of a load case or combination"""
    A = conn.ax()
    rkey = str(result or "ez").lower()
    if rkey not in RESULTS:
        raise NxError("unknown result '%s'" % result, "results: " + ", ".join(RESULTS))
    disp = str(display or ("diagram" if rkey in MEMBER_FORCES else "contour")).lower()
    if disp not in DISPLAY:
        raise NxError("unknown display '%s'" % display, "display: " + ", ".join(DISPLAY))
    _open(s, "Static")
    W, idx = _win(s)
    p = _ext(A, RESULTS[rkey], DISPLAY[disp], deformed, "rtLoadCombination" if combo else "rtLoadCase", nonlinear)
    if not _rc_ok(W.SetStaticDisplayParameters(idx, p, int(case_id), [])):
        raise NxError("AxisVM did not take that display (results of this case may be missing: analyse first)")
    _refresh(s)
    return "%s of %s %d as %s%s" % (rkey, "combination" if combo else "case", int(case_id), disp,
                                    " (nonlinear)" if nonlinear else "")


def set_design(s, kind, case_id, combo=True, limit="uls"):
    """the Steel or Timber design tab with the utilisation of a combination (or case)"""
    A = conn.ax()
    kind = str(kind).lower()
    comp = DESIGN_UTIL.get((kind, str(limit or "uls").lower()))
    if not comp:
        raise NxError("design display: steel | timber, uls | sls")
    note = ""
    try:
        _open(s, "SteelDesign" if kind == "steel" else "TimberDesign")
    except NxError:
        note = " (AxisVM did not switch to the %s design tab through its API; the display is set, click the tab to see it)" % kind
    W, idx = _win(s)
    p = _ext(A, comp, "dmDiagram", False, "rtLoadCombination" if combo else "rtLoadCase")
    fn = W.SetSteelDesignDisplayParameters if kind == "steel" else W.SetTimberDesignDisplayParameters
    if not _rc_ok(fn(idx, p, int(case_id), [])):
        raise NxError("AxisVM did not take the %s design display (analyse first)" % kind)
    _refresh(s)
    return "%s design utilisation (%s) of %s %d%s" % (kind, limit.upper(), "combination" if combo else "case", int(case_id), note)


def set_mode(s, kind, mode=1, case_id=1):
    """the Vibration or Buckling tab with one mode shape"""
    A = conn.ax()
    vib = str(kind).lower().startswith("vib")
    _open(s, "Vibration" if vib else "Buckling")
    W, idx = _win(s)
    p = _ext(A, "rc_d_eR", "dmIsosurfaces2D", True, "rtLoadCase")
    fn = W.SetVibrationDisplayParameters if vib else W.SetBucklingDisplayParameters
    if not _rc_ok(fn(idx, p, int(case_id or 1), int(mode or 1), [])):
        raise NxError("AxisVM did not take that mode (run the %s analysis first)" % ("vibration" if vib else "buckling"))
    _refresh(s)
    return "%s mode %d" % ("vibration" if vib else "buckling", int(mode or 1))


def set_view(s, direction=None, render=None):
    A = conn.ax()
    W, idx = _win(s)
    w = W.Item[idx]
    done = []
    if direction:
        v = VIEWS.get(str(direction).lower())
        if not v:
            raise NxError("unknown view '%s'" % direction, "views: front, top, side, perspective")
        w.View = getattr(A, v)
        done.append(str(direction).lower())
    if render:
        d = RENDER.get(str(render).lower())
        if not d:
            raise NxError("unknown render '%s'" % render, "render: wireframe, hidden, rendered, textured, solid_result")
        w.Display = getattr(A, d)
        done.append(str(render).lower())
    _refresh(s)
    return " · ".join(done) or "nothing to change"


def set_only_selected(s, only=True):
    A = conn.ax()
    W, idx = _win(s)
    W.Item[idx].ShowOnlySelected = A.lbTrue if only else A.lbFalse
    _refresh(s)
    return "only the selected elements shown" if only else "every element shown"


# ------------------------------------------------------------------ automatic (follow)
@_quiet
def tab(s, name):
    set_tab(s, name)


@_quiet
def after_ops(s, text):
    """the tab of what the batch changed: design > loads > mesh > elements > geometry"""
    t = text or ""
    d = _DESIGN.search(t)
    set_tab(s, d.group(1).lower() + "_design" if d else "loads" if _LOADS.search(t) else "mesh" if _MESH.search(t)
            else "elements" if _ELEMENTS.search(t) else "geometry")


@_quiet
def show_case(s, case_id, combo=False, nonlinear=False):
    """the Static tab with the deformed shape (eZ contours on the deformed structure) of a load case or combination"""
    if case_id:
        set_static(s, case_id, combo, "ez", "contour", True, nonlinear)


@_quiet
def show_design(s, kind, case_id, combo=True):
    if case_id:
        set_design(s, kind, case_id, combo)


@_quiet
def show_mode(s, kind, mode=1, case_id=1):
    set_mode(s, kind, mode, case_id)
