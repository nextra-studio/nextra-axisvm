"""AxisVM's own window follows what the tools do (user request, 2026-12-03), so the person sees what is happening: the tab of
the change (Geometry, Elements, Loads, Mesh), after a linear analysis the Static tab with the deformed shape of a load case,
after vibration / buckling their tabs, and a results query shows that case. Preference 'follow: off' turns it off.
Never fails a tool call: AxisVM's display is a courtesy, the reply is the record."""
import os
import re

from . import conn
from . import comkit as k

_LOADS = re.compile(r"^\s*(load|case|combo|combos|group|temperature|panel)\b", re.I | re.M)
_ELEMENTS = re.compile(r"^\s*(beam|column|truss|rib|slab|wall|plate|membrane|shell|support|release|set|sec|mat|use|design|rigid)\b", re.I | re.M)
_MESH = re.compile(r"^\s*mesh\b", re.I | re.M)


def on():
    from .store import user_dir, _read
    prefs = _read(os.path.join(user_dir(), "preferences.md")) or ""
    m = re.search(r"(?im)^\s*[-*]?\s*(?:ui\s+)?follow\s*:\s*(\w+)", prefs)
    return not (m and m.group(1).lower() in ("off", "no", "false", "0"))


def tab(s, name):
    if not on():
        return
    try:
        A = conn.ax()
        s.app.MainFormTab = getattr(A, "mft" + name)
    except Exception:
        pass


def after_ops(s, text):
    """the tab of what the batch changed: loads > elements > geometry"""
    t = text or ""
    tab(s, "Loads" if _LOADS.search(t) else "Mesh" if _MESH.search(t) else "Elements" if _ELEMENTS.search(t) else "Geometry")


def show_case(s, case_id, combo=False):
    """the Static tab with the deformed shape (eZ contours on the deformed structure) of a load case or combination"""
    if not on() or not case_id:
        return
    try:
        A = conn.ax()
        m = s.model
        s.app.MainFormTab = A.mftStatic
        W = m.Windows
        idx = W.ActiveWindowIndex or 1
        wv = k.rec("RWriteValuesTo", Nodes=A.lbFalse, Lines=A.lbFalse, Surfaces=A.lbFalse, MinMaxOnly=A.lbTrue)
        basic = k.rec("RBasicDisplayParameters", ResultComponent=A.rc_d_eZ, Scale=1.0, DisplayMode=A.dmIsosurfaces2D,
                      DisplayShape=A.dsDeformed, WriteValuesTo=wv)
        p = k.rec("RExtendedDisplayParameters", BasicDispParams=basic, DisplayAnalysisType=A.datLinear,
                  ResultsType=A.rtLoadCombination if combo else A.rtLoadCase, MinMaxType=A.mtMinMax,
                  CriticalResCombinationType=0, SectPlaneContour=A.lbFalse, DisplayedEnvelopes=0)
        W.SetStaticDisplayParameters(idx, p, int(case_id), [])
        try:
            m.Refresh()
        except Exception:
            pass
    except Exception:
        pass
