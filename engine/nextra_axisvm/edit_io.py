"""edit {import|export}: DXF, IFC, AXS, PDF and Rhino AxisBridge JSON in; DXF and IFC out (split out of edit.py, phase R)."""
import os

from . import comkit as k
from . import conn
from .core import NxError


def do_import(s, path, opt, r):
    path = os.path.abspath(path)
    if not os.path.exists(path):
        raise NxError("file not found: " + path)
    m = s.model
    a = conn.ax()
    ext = os.path.splitext(path)[1].lower()
    add = a.fimAdd if opt.get("mode", "add") == "add" else a.fimOverwrite
    if ext == ".json":
        if not s.host:
            raise NxError("the Rhino import runs inside the NextraAxisVM add-on; this AxisVM has none", "run Setup.bat, restart AxisVM")
        import json
        res = s.host.call("RhinoImport", path, json.dumps(opt))
        d = json.loads(res)
        if not d.get("ok"):
            raise NxError("Rhino import failed: %s" % d.get("error"))
        c = d["created"]
        r.line("Rhino import (%s): read %s → created %s" % (d["units"], d["read"], ", ".join("%s %d" % kv for kv in c.items() if kv[1])))
        if d.get("attribute_errors"):
            r.line("attribute problems: %d" % d["attribute_errors"])
        for n in d.get("notes", [])[:25]:
            r.line("  note: " + n)
        if len(d.get("notes", [])) > 25:
            r.line("  … %d more notes" % (len(d["notes"]) - 25))
        return
    if ext == ".dxf":
        p = a.RDXFimportParameters()
        p.CoordinateUnit = getattr(a, "lu_" + opt.get("unit", "m"))
        p.MaxDeviation = float(opt.get("max_deviation", 0.01))
        p.GeometryCheckTolerance = float(opt.get("tolerance", 0.001))
        p.CoordinateScaleFactor = float(opt.get("scale", 1.0))
        p.ImportAs = a.fiaBackgroundLayer if opt.get("as") == "background" else a.fiaActualNodes
        p.ImportMode = add
        p.BasePlane = {"xy": a.fipPlaneXY, "xz": a.fipPlaneXZ, "yz": a.fipPlaneYZ}.get(opt.get("plane", "xy"), a.fipPlaneXY)
        p.VisibleLayersOnly = a.lbFalse
        p.ImportHatch = a.lbFalse
        p.ActivateDXFonAllDrawings = a.lbFalse
        rc = m.ImportDXF(path, p)
    elif ext == ".ifc":
        p = a.RIFCimportParameters()
        p.ImportMode = add
        p.ImportMethod = a.iimArchitecturalModelObjects if opt.get("method") == "architectural" else a.iimStaticModel
        p.MaxDeviation = float(opt.get("max_deviation", 0.01))
        p.ByAngle = float(opt.get("by_angle", 10))
        p.JoinIfObjectsAreCloserThan = float(opt.get("join", 0.05))
        p.ImportAs = a.fiaBackgroundLayer if opt.get("as") == "background" else a.fiaActualNodes
        rc = m.ImportIFC(path, p)
    elif ext == ".axs":
        p = a.RAXSimportParameters()
        off = opt.get("place", [0, 0, 0])
        p.Place = k.rec("RPoint3d", x=off[0], y=off[1], z=off[2])
        p.CheckTolerance = float(opt.get("tolerance", 0.001))
        p.MergeLoadCases = a.lbTrue
        p.UserInteraction = a.lbFalse
        p.IgnoreDesignCode = a.lbTrue
        p.MergeLayers = a.lbTrue
        rc = m.ImportAXS(path, p)
    elif ext == ".pdf":
        p = a.RPDFimportParameters()
        p.PageNumber = int(opt.get("page", 1))
        p.MaxDeviation = float(opt.get("max_deviation", 0.01))
        p.GeometryCheckTolerance = float(opt.get("tolerance", 0.001))
        p.Scale = float(opt.get("scale", 1.0))
        p.ImportAs = a.fiaBackgroundLayer if opt.get("as", "background") == "background" else a.fiaActualNodes
        p.ImportMode = add
        p.BasePlane = a.fipPlaneXY
        rc = m.ImportPDF(path, p, opt.get("font", "Arial"))
    else:
        raise NxError("import supports .dxf .ifc .axs .pdf and Rhino AxisBridge .json", path)
    k.check(rc, "import of " + os.path.basename(path))
    r.line("imported %s" % path)


def export(s, path, r):
    path = os.path.abspath(path)
    a = conn.ax()
    m = s.model
    ext = os.path.splitext(path)[1].lower()
    if ext == ".dxf":
        rc = m.ExportToDXF(path, a.dxfR2000, a.lu_m, 1.0)
    elif ext == ".ifc":
        rc = m.ExportToIFC(path, a.ifc2x3, a.lbFalse, a.lbFalse, a.lbFalse, a.RIFCExportReinforcementParams())
    else:
        raise NxError("export supports .dxf and .ifc (save .axs with save:'path')")
    k.check(rc, "export to " + path)
    r.line("exported %s" % path)
